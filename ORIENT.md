# ORIENT — lofi-relay

Continuous lofi radio from YouTube livestreams. A GitHub Actions cron resolves
each channel to a signed stream URL; a shell client plays it directly from
YouTube's CDN. No relay, no container, no hosted fallback. Single end user
(the owner).

## What it does

- **Resolver** (`tools/resolve_streams.py`, run by the 30-minute cron):
  resolves every source in `app/config.py::STREAMS` with yt-dlp, preferring the
  audio-only HLS rungs (`234/233/bestaudio/best`), and publishes
  `data/streams.json`. Merge-preserved: a bad run never blanks a last-good URL.
- **Client** (`lofi-bash`, `lofi-zsh`): reads the document, shows cover art from
  `i.ytimg.com`, plays via ffmpeg + cava. When the entry is `muxed-fallback` or
  the signed URL no longer fetches, it resolves locally with yt-dlp first.

There are no HTTP endpoints and no server-side code left.

## Architecture

```text
GitHub Actions cron (30 min, fresh runner each run)
  → yt-dlp (audio-only rungs first, Chrome impersonation,
     cookie jar pulled fresh from the Gist)
    → data/streams.json (committed; signed URLs live ~24h)
      → .lofi client
          → direct m3u8 → YouTube CDN
          → muxed/expired? local yt-dlp resolve (residential IP) → CDN
```

## Key files

| File | Role |
| --- | --- |
| `app/config.py` | `STREAMS` (22 channels), `STREAM_LABELS`, jar/env config |
| `app/services/jar_store.py` | GitHub Gist cookie-jar client (pull only) |
| `tools/resolve_streams.py` | Standalone resolver; video-ID extraction lives here |
| `.github/workflows/resolve-streams.yml` | 30-min cron + manual dispatch |
| `data/streams.json` | Published URLs; public, committed by the cron |
| `tests/test_resolver.py` | Stubbed yt-dlp; asserts on document shape/status/exit code |
| `lofi-bash` | bash client: document playback, local resolve, cover art, cava |
| `lofi-zsh` | zsh edition of the same client |

## Operational facts

- **Document:** public, committed every 30 minutes. Signed URLs expire in
  ~24 h, so a stale document still plays only if the client resolves locally.
- **Audio-only vs muxed:** the resolver prefers audio-only rungs, but datacenter
  runner IPs are often denied them, so entries are frequently
  `muxed-fallback` (itag 96 = video + audio). The client treats that as a
  reason to resolve locally, not to play video bytes.
- **Cookie jar:** single source of truth is the private Gist. The resolver
  pulls a fresh copy each run. `JAR_GIST_ID` / `JAR_GITHUB_TOKEN` are optional;
  public channels resolve jar-less.
- **Rate-limit posture:** a 429 cools down once (120 s) and defers the rest of
  the batch. A session rejection publishes `status: stale` over the last good
  data and exits non-zero.
- **Seasonal channels:** `halloween-lofi` and `christmas-lofi` are offline most
  of the year; `url: null` + error is correct, not a resolver bug.
- **Cross-IP caveat:** signed URLs embed the resolver IP. Cross-IP playback
  passed 2026-10-15, and the client's local resolve covers the case where
  YouTube stops allowing it.

## Open issues

1. Nearly every published entry is `muxed-fallback` (all 21 on 2026-12-20):
   the runner rarely gets audio-only rungs. The client's local resolve is
   what keeps the line audio-only; a plain player pointed at the document
   would pull video bytes.
2. The zsh client was edited on a machine without zsh installed; run
   `zsh -n lofi-zsh` and a real playback test on the host.
3. No browser playback: raw HLS/ADTS is meant for the shell client.

## Session restart instructions

- The user is the only end user; do not ask about broader audience.
- Re-read this file + `README.md` before exploring the codebase again.
- Verify the document's freshness with `lofi -health` before assuming a bug is
  in the client or resolver.
