"""CI probe: can a GitHub runner fetch YouTube transcripts? Prints only status and lengths."""
import json, sys, urllib.request

VIDEOS = ["iWveneYZ1Vo", "IwYtjbOY2WQ"]

def via_api(vid):
    from youtube_transcript_api import YouTubeTranscriptApi
    t = YouTubeTranscriptApi().fetch(vid, languages=["en", "en-US", "en-GB"])
    return " ".join(s.text for s in t)

def via_ytdlp(vid):
    import yt_dlp
    opts = {"skip_download": True, "writesubtitles": True, "writeautomaticsub": True,
            "subtitleslangs": ["en", "en-US", "en-orig"], "quiet": True, "no_warnings": True}
    with yt_dlp.YoutubeDL(opts) as y:
        info = y.extract_info("https://www.youtube.com/watch?v=" + vid, download=False)
    subs = info.get("subtitles") or {}
    auto = info.get("automatic_captions") or {}
    tracks = subs.get("en") or auto.get("en") or auto.get("en-orig") or []
    fmt = next((t for t in tracks if t.get("ext") == "json3"), None) or (tracks[0] if tracks else None)
    if not fmt:
        return ""
    req = urllib.request.Request(fmt["url"], headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        data = r.read().decode("utf-8", "replace")
    if fmt.get("ext") == "json3":
        j = json.loads(data)
        return " ".join("".join(s.get("utf8", "") for s in e.get("segs", [])) for e in j.get("events", []))
    return data

for vid in VIDEOS:
    for name, fn in (("youtube-transcript-api", via_api), ("yt-dlp", via_ytdlp)):
        try:
            txt = fn(vid)
            print(f"{vid} {name}: OK chars={len(txt)} words={len(txt.split())}")
        except Exception as e:
            msg = str(e).replace("\n", " ")[:220]
            print(f"{vid} {name}: FAILED {type(e).__name__}: {msg}")
