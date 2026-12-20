import os

# Remote store for the cookie jar (a private GitHub Gist). This is the single
# source of truth: the resolver pulls a fresh copy on every run and is kept
# fresh by the scheduled playwright-gist-updater job. YouTube rotates session
# cookies, so the jar must survive across runs. Set both to enable; leave both
# unset to run jar-less (extraction then has no cookies and some streams will
# require a signed-in session).
JAR_GIST_ID = os.getenv("JAR_GIST_ID")
JAR_GITHUB_TOKEN = os.getenv("JAR_GITHUB_TOKEN")

# Timeout for gist API calls, so a hung call cannot stall a resolve run.
JAR_TIMEOUT = float(os.getenv("JAR_TIMEOUT", "15"))

LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO").upper()

# How long to stop calling YouTube after it rate-limits this runner's egress
# IP. The 429 budget is keyed per IP and its timer restarts on every attempt,
# so retrying during the window extends the block for every stream at once.
RATE_LIMIT_COOLDOWN = float(os.getenv("RATE_LIMIT_COOLDOWN", "120"))

# Display labels for the media widget / help text. Canonical stream names are
# the STREAMS keys below: the resolver's published document, the client's flag
# table (.lofi) and this map must all key off the same names.
STREAM_LABELS = {
    "lofi-house": "Lofi House",
    "relax-study": "Relax / Study",
    "summer-lofi": "Summer Lofi",
    "sleep-dream": "Sleep / Dream",
    "synth-ambient": "Synth Ambient",
    "study-with-me": "Study With Me",
    "sad-rainy": "Rain / Sad",
    "asian-relax-study": "Asian Relax / Study",
    "jazz-chill-study": "Jazz / Chill Study",
    "sleep-chill": "Sleep Chill",
    "piano-focus": "Piano / Focus",
    "christmas-lofi": "Christmas Lofi",
    "classical-study": "Classical Study",
    "relaxing-jazz": "Relaxing Jazz",
    "halloween-lofi": "Halloween Lofi",
    "fireplace-ambience": "Fireplace Ambience",
    "chill-guitar": "Chill Guitar",
    "sleep-ambient": "Sleep Ambient",
    "medieval-lofi": "Medieval Lofi",
    "gentle-rain": "Gentle Rain",
    "dark-ambient": "Dark Ambient",
    # 4xDzrJKXOOY is the channel the README has long called "Chill Game"; the
    # key was renamed to match the channel's actual branding.
    "synthwave": "Chill Game",
}

STREAMS = {
    "lofi-house": "https://www.youtube.com/watch?v=3PFJ9SETS4M",
    "relax-study": "https://www.youtube.com/watch?v=rFZHOHl-L8A",
    "summer-lofi": "https://www.youtube.com/watch?v=0muHFBSiybw",
    "sleep-dream": "https://www.youtube.com/watch?v=VAlMDl00mYY",
    "synth-ambient": "https://www.youtube.com/watch?v=GSfT7H87zq4",
    "study-with-me": "https://www.youtube.com/watch?v=qGohtGC5Rtk",
    "sad-rainy": "https://www.youtube.com/watch?v=CwPCy1GLS38",
    "asian-relax-study": "https://www.youtube.com/watch?v=1Tl2FtV06qo",
    "jazz-chill-study": "https://www.youtube.com/watch?v=E2vONfzoyRI",
    "sleep-chill": "https://www.youtube.com/watch?v=JD-kMIpDfnY",
    "piano-focus": "https://www.youtube.com/watch?v=N0snMcR6aaA",
    "christmas-lofi": "https://www.youtube.com/watch?v=XSXEaikz0Bc",
    "classical-study": "https://www.youtube.com/watch?v=jXAEIWcGXwE",
    "relaxing-jazz": "https://www.youtube.com/watch?v=A8jDx9TLMQc",
    "halloween-lofi": "https://www.youtube.com/watch?v=3GQY80jyysQ",
    "fireplace-ambience": "https://www.youtube.com/watch?v=q_4KI-ChIIs",
    "chill-guitar": "https://www.youtube.com/watch?v=E_XmwjgRLz8",
    "sleep-ambient": "https://www.youtube.com/watch?v=xORCbIptqcc",
    "medieval-lofi": "https://www.youtube.com/watch?v=IxPANmjPaek",
    "gentle-rain": "https://www.youtube.com/watch?v=-OekvEFm1lo",
    "dark-ambient": "https://www.youtube.com/watch?v=S_MOd40zlYU",
    "synthwave": "https://www.youtube.com/watch?v=4xDzrJKXOOY",
}
