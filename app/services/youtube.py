import asyncio
import logging
import os
import time

import yt_dlp
from yt_dlp.networking.impersonate import ImpersonateTarget

from app.config import RATE_LIMIT_COOLDOWN, STREAM_URL_TTL
from app.services import jar_store

log = logging.getLogger(__name__)

# yt-dlp refreshes cookies into this writable copy (the Gist is remote and
# read-only here). Seeded once per container from the Gist, never re-copied:
# replaying the Gist on every extraction would present stale session tokens
# until the next scheduled browser refresh lands.
RUNTIME_COOKIE_FILE = "/tmp/youtube-cookies.txt"

# yt-dlp error substrings that mean the session is dead rather than merely
# refused by a rate limiter. Matched case-insensitively.
_LOGIN_MARKERS = (
    "sign in to confirm",
    "not a bot",
    "please sign in",
    "login required",
    "confirm your age",
)

# Substrings that mean YouTube throttled this egress IP rather than rejecting
# the session. Matched against the raised message *and* the warnings yt-dlp
# emitted during the attempt: yt-dlp folds the 429/403 into warnings and then
# raises a bare "Failed to extract any player response" that carries no status
# code, so the exception alone can never tell a rate limit apart.
_RATE_LIMIT_MARKERS = (
    "http error 429",
    "http error 403",
    "too many requests",
    "rate limit",
    "quota exceeded",
)

# Shared by every stream: the limit is keyed on the server's egress IP, so one
# blocked resolve means the next one would be blocked too. Written while the
# global extraction lock is held, and read before any YouTube request is made.
_rate_limited_until = 0.0


class ReloginRequiredError(RuntimeError):
    """YouTube rejected the cookie jar; a fresh export is needed."""


class RateLimitedError(RuntimeError):
    """YouTube is rate-limiting this server's egress IP; we are backing off."""


# source URL -> (resolved manifest URL, monotonic expiry)
_cache: dict[str, tuple[str, float]] = {}

# Extraction is serialized globally, for two reasons: every call touches the
# same RUNTIME_COOKIE_FILE (concurrent calls would corrupt the cookie jar), and
# yt-dlp is expensive enough that running several at once on a small instance
# starves everything else.
_extract_lock = asyncio.Lock()


def seed_cookie_file() -> None:
    """Populate RUNTIME_COOKIE_FILE, re-pulling from the Gist when it is stale.

    The Gist is the single source of truth for the cookie jar. If it is
    unconfigured, unreachable, or does not hold a usable jar, this fails loud
    at startup rather than silently falling back to a stale baked cookie --
    a dead jar would otherwise surface as a 503 on the first stream request.

    The runtime file is not trusted just because it exists: a jar written by
    a previous run (or a corrupted export) is re-pulled from the Gist, so a
    bad Gist never has to survive as a bad runtime file across restarts.
    """
    if os.path.exists(RUNTIME_COOKIE_FILE):
        try:
            with open(RUNTIME_COOKIE_FILE) as fh:
                if jar_store._looks_like_jar(fh.read()):
                    return
        except OSError:
            pass

        log.info("Runtime cookie jar is invalid; re-pulling from gist store")

    if not jar_store.configured():
        raise RuntimeError(
            "Cookie jar unavailable: JAR_GIST_ID and JAR_GITHUB_TOKEN are not "
            "set. Seed the Gist (yt-cookies.txt) or configure the gist store."
        )

    remote = jar_store.pull()

    if remote is None:
        raise RuntimeError(
            "Cookie jar unavailable: the Gist is configured but returned no "
            "usable jar. Seed yt-cookies.txt in the Gist or check the token."
        )

    log.info("Seeding cookie jar from gist store")

    with open(RUNTIME_COOKIE_FILE, "w") as fh:
        fh.write(remote)


def _sync_jar() -> None:
    """Intentionally a no-op.

    The scheduled playwright-gist-updater job is the sole writer to the Gist.
    Pushing from here too would race it: both would PATCH the same file, and a
    lost race would discard either side's refresh for no benefit. The job
    runs on a fixed cadence that bounds staleness better than an unbounded
    push-per-extraction ever could, so the relay stays read-only on the Gist.
    """
    return


class _YDLCapture:
    """Routes yt-dlp's message stream into this module's logger.

    Supplied as the `logger` param, which takes precedence over stderr. That
    redirect is the point: yt-dlp reports the HTTP status behind a failure as a
    warning and then raises an exception that omits it, so the warning stream
    is the only place a 429/403 survives long enough to act on.
    """

    def __init__(self) -> None:
        self.warnings: list[str] = []

    def debug(self, message: str) -> None:
        log.debug(message)

    def warning(self, message: str) -> None:
        self.warnings.append(message)
        log.warning(message)

    def error(self, message: str) -> None:
        log.error(message)


_impersonation_known = False
_impersonation_target: ImpersonateTarget | None = None


def _impersonate_target() -> ImpersonateTarget | None:
    """Return a Chrome impersonation target, or None when curl_cffi is unusable.

    Without it yt-dlp sends a stock Python TLS/HTTP2 fingerprint, which is what
    YouTube's bot checks score hardest and the usual trigger for the player API
    returning403. Probed once because yt-dlp raises from YoutubeDL() for a
    target that has no handler rather than falling back, so the option is only
    attached when it will actually take effect.
    """
    global _impersonation_known, _impersonation_target

    if not _impersonation_known:
        candidate = ImpersonateTarget.from_str("chrome")

        try:
            yt_dlp.YoutubeDL({"impersonate": candidate})
        except Exception:
            log.error(
                "Browser impersonation unavailable; YouTube requests will use a "
                "default fingerprint. Install a curl_cffi build supported by "
                "this yt-dlp version to enable it."
            )
        else:
            _impersonation_target = candidate

        _impersonation_known = True

    return _impersonation_target


def _is_rate_limited(message: str, warnings: list[str]) -> bool:
    """Whether YouTube throttled this egress IP rather than rejecting the session."""
    text = "\n".join((message, *warnings)).lower()

    # Per-stream failures are not an IP-level condition, even when a 403
    # warning is in the mix.
    if "no video formats found" in text:
        return False
    if any(marker in text for marker in _LOGIN_MARKERS):
        return False

    return any(marker in text for marker in _RATE_LIMIT_MARKERS)


def get_stream_url(url: str, format_id: str) -> str:
    """Resolve a livestream URL to a playable manifest URL.

    Blocking. Prefer resolve_stream_url() from async code.
    """
    global _rate_limited_until

    # Back off before spending a cookie refresh or a YouTube request we already
    # know will be refused. A 429's timer restarts on every attempt, so probing
    # again only extends the block -- for this stream and for every other one
    # sharing this server's egress IP.
    remaining = _rate_limited_until - time.monotonic()

    if remaining > 0:
        raise RateLimitedError(
            f"YouTube rate limit still active ({remaining:.0f}s left)"
        )

    seed_cookie_file()

    captured = _YDLCapture()
    options = {
        "format": format_id,
        "quiet": True,
        "no_warnings": False,
        "cachedir": False,
        "cookiefile": RUNTIME_COOKIE_FILE,
        "remote_components": ["ejs:github"],
        "logger": captured,
        # Client is pinned rather than left to yt-dlp's default for two
        # reasons. The default `web` client is the one YouTube challenges
        # hardest from a datacenter IP, and it serves a DASH ladder whose
        # format ids (229-270) omit 91 entirely, so the pinned UPSTREAM_FORMAT
        # would fail format selection even when extraction succeeds. `mweb`
        # and `web_embedded` are the clients that return the muxed live HLS
        # ladder 91-96; either satisfies the pin, so listing both gives a
        # fallback. The usual advice of `tv,web_safari` does not apply here:
        # those clients return no formats at all for a live stream.
        "extractor_args": {
            "youtube": {"player_client": ["mweb", "web_embedded"]}
        },
    }

    impersonation = _impersonate_target()

    if impersonation is not None:
        options["impersonate"] = impersonation

    try:
        with yt_dlp.YoutubeDL(options) as ydl:
            info = ydl.extract_info(url, download=False)
    except yt_dlp.utils.DownloadError as exc:
        message = str(exc).lower()

        # Login markers first: a dead session needs a human, not a backoff.
        if any(marker in message for marker in _LOGIN_MARKERS):
            raise ReloginRequiredError(
                "YouTube rejected the cookie jar; a fresh export is needed"
            ) from exc

        if _is_rate_limited(message, captured.warnings):
            _rate_limited_until = time.monotonic() + RATE_LIMIT_COOLDOWN

            raise RateLimitedError(
                "YouTube rate-limited this server; "
                f"backing off for {RATE_LIMIT_COOLDOWN:.0f}s"
            ) from exc

        raise

    if "url" not in info:
        raise RuntimeError("yt-dlp did not return a stream URL")

    _sync_jar()

    return info["url"]


def _cached(url: str) -> str | None:
    entry = _cache.get(url)

    if entry is None:
        return None

    stream_url, expires_at = entry

    if expires_at <= time.monotonic():
        return None

    return stream_url


def invalidate(url: str) -> None:
    """Drop a cached manifest URL so the next resolve re-extracts."""
    _cache.pop(url, None)


async def resolve_stream_url(
    url: str,
    format_id: str,
    *,
    force: bool = False,
) -> str:
    """Resolve a livestream URL, reusing a recent result when possible.

    Runs the blocking yt-dlp extraction in a worker thread so it never stalls
    the event loop -- a stall there would starve every in-flight relay, which
    then falls behind the HLS live edge and dies.
    """
    if force:
        invalidate(url)
    else:
        cached = _cached(url)

        if cached is not None:
            return cached

    async with _extract_lock:
        # Another request may have resolved this while we waited for the lock.
        cached = _cached(url)

        if cached is not None:
            return cached

        log.info("Resolving stream URL: %s", url)
        started = time.monotonic()

        stream_url = await asyncio.to_thread(get_stream_url, url, format_id)

        log.info(
            "Resolved %s in %.1fs",
            url,
            time.monotonic() - started,
        )

        _cache[url] = (stream_url, time.monotonic() + STREAM_URL_TTL)

        return stream_url
