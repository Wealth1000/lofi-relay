# Lofi Relay

Continuous lofi radio from YouTube livestreams, played straight from
YouTube's CDN by a small shell client. No relay server, no container, no
hosted fallback.

A GitHub Actions cron resolves every configured channel to a signed stream
URL and commits them to [`data/streams.json`](data/streams.json). The `.lofi`
client reads that document, plays the URL directly, and falls back to a local
`yt-dlp` resolve when the published entry is muxed or its URL has expired.

## How it works

```text
GitHub Actions cron (every 30 min, fresh runner IP)
  │  yt-dlp + cookie-jar Gist
  ▼
data/streams.json (public)
  │
  ▼
.lofi client ──► YouTube CDN (audio only when available)
     │
     └─ muxed or expired? resolve locally with yt-dlp on this machine
```

* **Resolver** (`tools/resolve_streams.py`, run by
  `.github/workflows/resolve-streams.yml`): resolves all streams in
  `app/config.py::STREAMS`, prefers the audio-only HLS rungs
  (`234/233/bestaudio/best`), and publishes a merge-preserved document. A
  failed refresh keeps the last known-good URL instead of blanking it.
* **Client** (`lofi-bash` / `lofi-zsh`): fetches the document, derives cover
  art from the video ID (`i.ytimg.com`), and plays through `ffmpeg` + `cava`.
  If the entry is `muxed-fallback` or the signed URL no longer fetches, it
  resolves locally first. A residential IP usually gets the audio-only rung,
  so the client line stays at roughly 16 KB/s instead of paying for video
  bytes.

### About data cost

Audio-only HLS is pure AAC at roughly 130 kb/s (about 16 KB/s). That is the
normal case but not a guarantee:

* Datacenter runner IPs are often denied the audio-only rungs, so the
  document can contain `muxed-fallback` entries (itag 96, video + audio).
  The client resolves those locally rather than playing them directly.
* Signed URLs expire after roughly 24 hours. Until the next cron publish,
  the client's local resolve is what keeps playback working.
* `christmas-lofi` and `halloween-lofi` are seasonal; when their channel is
  offline the document correctly records `url: null` plus an error.

## Client

```bash
source lofi-bash   # bash 5.x; or source lofi-zsh from ~/.zshrc
lofi               # help
lofi -y            # Lofi House
lofi -R            # random stream
lofi -health       # document status + audio-only probe
```

Per-stream flags are listed by `lofi -h`. Required commands: `ffmpeg`, `cava`,
`curl`, `jq`. `yt-dlp` is needed for local resolves (muxed/expired entries);
`ffprobe` enables the stream probe in `lofi -health`.

The client also provides `ytcava <URL>` for any `yt-dlp`-supported URL.

## Streams

The canonical list is `STREAMS` in [`app/config.py`](app/config.py) (22
channels) with display names in `STREAM_LABELS`. To add one, add a key to
`STREAMS`, a label to `STREAM_LABELS`, and a `flag:name:label` line to both
client scripts.

## Resolver

The workflow runs every 30 minutes on a fresh runner, pulls the cookie jar
from a private Gist (optional: public channels resolve jar-less), resolves
each source with `yt-dlp`, and commits the document. It needs no card and no
hosted service.

Run it locally:

```bash
pip install -r requirements.txt
python -m tools.resolve_streams --dry-run   # print, do not write
python -m tools.resolve_streams             # write data/streams.json
```

Tests (stubbed `yt-dlp`, assertions on the published document):

```bash
pip install -r requirements.txt -r requirements-dev.txt
python -m pytest
```

## Configuration

Environment variables used by the resolver and tests:

| Variable | Default | Purpose |
| --- | --- | --- |
| `JAR_GIST_ID` | unset | Gist holding the cookie jar |
| `JAR_GITHUB_TOKEN` | unset | Read-only gist-scoped PAT |
| `JAR_TIMEOUT` | `15` | Gist API timeout (seconds) |
| `LOG_LEVEL` | `INFO` | Logging verbosity |
| `RATE_LIMIT_COOLDOWN` | `120` | Pause after a YouTube rate limit |

The cookie jar lives in a private GitHub Gist (`yt-cookies.txt`) and is
refreshed every 6 hours by the separate `playwright-gist-updater` job. It is
armor against flagged IPs, not a gate.

## Project structure

```text
lofi-relay/
├── app/
│   ├── config.py             # STREAMS, STREAM_LABELS, jar env config
│   └── services/
│       └── jar_store.py      # cookie-jar Gist client
├── tools/
│   └── resolve_streams.py    # standalone resolver
├── tests/
│   └── test_resolver.py
├── .github/workflows/
│   └── resolve-streams.yml   # 30-min cron
├── data/
│   └── streams.json          # published URLs (committed by the cron)
├── lofi-bash                 # bash client
├── lofi-zsh                  # zsh client
├── requirements.txt
└── requirements-dev.txt
```

## Notes

* The published document is public on purpose: it holds public stream sources
  and hours-lived signatures, no secrets.
* Signed URLs embed the resolving IP. Cross-IP playback has worked so far
  (verified 2026-10-15), and the client's local resolve covers the case where
  YouTube stops allowing it.
* `fly.toml`, the Render relay, the Docker image and the Cloudflare Worker were
  retired; direct playback plus local resolve replaced them.

## Tech stack

Python, yt-dlp, Deno (yt-dlp's JS challenge solver on the runner), GitHub
Actions, and a bash/zsh client using ffmpeg, cava, curl and jq.

## License

MIT — see [LICENSE](LICENSE).
