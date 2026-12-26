#!/usr/bin/env python3
"""Build the static wall newspaper (index.html + data.json) from feeds.json.

Standard library only. No secrets, no personal data.
Usage: python3 build.py [--config feeds.json] [--out .] [--offline DIR]
"""
import argparse
import datetime as dt
import email.utils
import html
import json
import os
import re
import sys
import urllib.request
import xml.etree.ElementTree as ET
from zoneinfo import ZoneInfo

UA = "wall-newspaper/1.0 (+https://github.com/Fpreworxs/wall-newspaper)"
ATOM = "{http://www.w3.org/2005/Atom}"

DAYS_NL = ["maandag", "dinsdag", "woensdag", "donderdag", "vrijdag", "zaterdag", "zondag"]
MONTHS_NL = ["januari", "februari", "maart", "april", "mei", "juni", "juli",
             "augustus", "september", "oktober", "november", "december"]
DAYS_NL_SHORT = ["ma", "di", "wo", "do", "vr", "za", "zo"]

# WMO weather interpretation codes -> Dutch description
WMO_NL = {
    0: "Helder", 1: "Overwegend helder", 2: "Half bewolkt", 3: "Bewolkt",
    45: "Mist", 48: "Aanvriezende mist",
    51: "Lichte motregen", 53: "Motregen", 55: "Dichte motregen",
    56: "Lichte ijzel", 57: "IJzel",
    61: "Lichte regen", 63: "Regen", 65: "Zware regen",
    66: "Lichte ijsregen", 67: "IJsregen",
    71: "Lichte sneeuw", 73: "Sneeuw", 75: "Zware sneeuw", 77: "Sneeuwkorrels",
    80: "Lichte buien", 81: "Buien", 82: "Zware buien",
    85: "Lichte sneeuwbuien", 86: "Sneeuwbuien",
    95: "Onweer", 96: "Onweer met hagel", 99: "Zwaar onweer met hagel",
}


def fetch(url, timeout=30):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def clean_text(s):
    if not s:
        return ""
    s = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", s)
    s = re.sub(r"<[^>]+>", " ", s)
    s = html.unescape(s)
    s = s.replace("\u00a0", " ").replace("\u200b", "")
    s = re.sub(r"\s+", " ", s).strip()
    # Quanta and others append "The post ... appeared first on ..."
    s = re.sub(r"\s*The post .*?(appeared first|first appeared) on .*?\.?$", "", s)
    s = re.sub(r"\s*(Read more|Lees meer|Continue reading)\b.*$", "", s, flags=re.I)
    return s.strip()


def shorten(s, n=190):
    if len(s) <= n:
        return s
    cut = s[:n].rsplit(" ", 1)[0].rstrip(",;:.-–— ")
    return cut + "…"


def parse_date(s):
    if not s:
        return None
    s = s.strip()
    try:
        d = email.utils.parsedate_to_datetime(s)
        if d is not None:
            if d.tzinfo is None:
                d = d.replace(tzinfo=dt.timezone.utc)
            return d
    except Exception:
        pass
    try:
        d = dt.datetime.fromisoformat(s.replace("Z", "+00:00"))
        if d.tzinfo is None:
            d = d.replace(tzinfo=dt.timezone.utc)
        return d
    except Exception:
        return None


def local(tag):
    return tag.split("}")[-1] if "}" in tag else tag


def parse_feed(data):
    root = ET.fromstring(data)
    items = []
    nodes = [n for n in root.iter() if local(n.tag) in ("item", "entry")]
    for n in nodes:
        fields = {}
        link = ""
        for c in n:
            name = local(c.tag)
            if name == "link":
                href = c.get("href")
                if href:
                    if c.get("rel") in (None, "alternate") or not link:
                        link = href
                elif c.text:
                    link = c.text.strip()
            elif name not in fields and c.text is not None:
                fields[name] = c.text
            elif name not in fields and len(c):
                fields[name] = "".join(c.itertext())
        title = clean_text(fields.get("title", ""))
        title = re.sub(r"^(Achtergrond|Review|Preview|Opinie|Column|Video|Podcast)\s+-\s+", "", title)
        desc = ""
        for key in ("description", "summary", "subtitle"):
            if fields.get(key):
                desc = clean_text(fields[key])
                if desc:
                    break
        date = None
        for key in ("pubDate", "published", "updated", "date"):
            if fields.get(key):
                date = parse_date(fields[key])
                if date:
                    break
        if title:
            items.append({"title": title, "summary": desc, "link": link, "date": date})
    return items


def norm_title(t):
    t = t.lower()
    t = re.sub(r"^(software-update|achtergrond|review|preview|opinie)\s*[-:]\s*", "", t)
    t = re.sub(r"[^a-z0-9à-ÿ]+", " ", t)
    return t.strip()


def similar(a, b):
    wa, wb = set(a.split()), set(b.split())
    if not wa or not wb:
        return False
    j = len(wa & wb) / len(wa | wb)
    return j >= 0.7


def compile_keywords(words):
    # Short words match whole words only; longer ones (6+ letters) may also end a
    # Dutch compound, e.g. "nachtmerrie" matches "securitynachtmerrie".
    short = sorted({re.escape(w.lower()) for w in words if len(w) < 6}, key=len, reverse=True)
    long_ = sorted({re.escape(w.lower()) for w in words if len(w) >= 6}, key=len, reverse=True)
    alts = []
    if short:
        alts.append(r"(?<![\w])(?:" + "|".join(short) + r")(?![\w])")
    if long_:
        alts.append(r"(?:" + "|".join(long_) + r")(?![\w])")
    return re.compile("|".join(alts), re.I)


def age_label(d, now):
    if d is None:
        return ""
    secs = (now - d).total_seconds()
    if secs < 0:
        secs = 0
    mins = int(secs // 60)
    if mins < 60:
        return "zojuist" if mins < 5 else f"{mins} min geleden"
    hours = mins // 60
    if hours < 24:
        return f"{hours} uur geleden"
    days = hours // 24
    if days == 1:
        return "gisteren"
    if days < 14:
        return f"{days} dagen geleden"
    weeks = days // 7
    return f"{weeks} weken geleden"


def dutch_date(d):
    return f"{DAYS_NL[d.weekday()]} {d.day} {MONTHS_NL[d.month - 1]} {d.year}"


def get_weather(loc, offline=None):
    url = (
        "https://api.open-meteo.com/v1/forecast"
        f"?latitude={loc['latitude']}&longitude={loc['longitude']}"
        "&current=temperature_2m,weather_code,wind_speed_10m"
        "&daily=weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max,sunrise,sunset"
        f"&timezone={urllib.request.quote(loc.get('timezone', 'Europe/Amsterdam'))}&forecast_days=4"
    )
    try:
        if offline:
            with open(os.path.join(offline, "weather.json"), "rb") as f:
                raw = f.read()
        else:
            raw = fetch(url)
        w = json.loads(raw)
        cur = w["current"]
        daily = w["daily"]
        days = []
        for i, day in enumerate(daily["time"]):
            d = dt.date.fromisoformat(day)
            days.append({
                "date": day,
                "label": "Vandaag" if i == 0 else DAYS_NL_SHORT[d.weekday()] + " " + str(d.day),
                "code": daily["weather_code"][i],
                "desc": WMO_NL.get(daily["weather_code"][i], ""),
                "max": daily["temperature_2m_max"][i],
                "min": daily["temperature_2m_min"][i],
                "rain": daily["precipitation_probability_max"][i],
                "sunrise": daily["sunrise"][i][-5:],
                "sunset": daily["sunset"][i][-5:],
            })
        return {
            "ok": True,
            "temp": cur["temperature_2m"],
            "code": cur["weather_code"],
            "desc": WMO_NL.get(cur["weather_code"], ""),
            "wind": cur.get("wind_speed_10m"),
            "days": days,
        }
    except Exception as e:
        print("weather failed:", e, file=sys.stderr)
        return {"ok": False}


def collect(section, cfg, now, offline, seen, report):
    neg = compile_keywords(cfg.get("negative_keywords", [])) if section.get("filter_negative") else None
    skip = [p.lower() for p in cfg.get("skip_title_patterns", [])]
    max_age = dt.timedelta(days=cfg.get("max_age_days", 21))
    per_feed = []
    for feed in section["feeds"]:
        name, url = feed["name"], feed["url"]
        try:
            if offline:
                safe = re.sub(r"[^a-z0-9]+", "_", url.lower())
                with open(os.path.join(offline, safe), "rb") as f:
                    raw = f.read()
            else:
                raw = fetch(url)
            items = parse_feed(raw)
            status = f"ok ({len(items)} items)"
        except Exception as e:
            items = []
            status = f"FAILED: {e}"
        report.append({"section": section["id"], "name": name, "url": url, "status": status})
        kept = []
        dropped = 0
        for it in items:
            tl = it["title"].lower()
            if any(p in tl for p in skip):
                dropped += 1
                continue
            if it["date"] and now - it["date"] > max_age:
                continue
            if neg and neg.search(it["title"]):
                dropped += 1
                continue
            it = dict(it)
            it["source"] = name
            kept.append(it)
        kept.sort(key=lambda x: x["date"] or dt.datetime.min.replace(tzinfo=dt.timezone.utc), reverse=True)
        report[-1]["kept"] = len(kept)
        report[-1]["filtered"] = dropped
        per_feed.append(kept[: max(section.get("max_per_feed", 3) * 3, 10)])

    # Round-robin across feeds, newest first within each feed, capped per feed.
    chosen = []
    counts = [0] * len(per_feed)
    idx = [0] * len(per_feed)
    cap = section.get("max_per_feed", 3)
    limit = section.get("max_items", 12)
    progress = True
    while len(chosen) < limit and progress:
        progress = False
        for fi, feed_items in enumerate(per_feed):
            if len(chosen) >= limit:
                break
            while idx[fi] < len(feed_items) and counts[fi] < cap:
                it = feed_items[idx[fi]]
                idx[fi] += 1
                nt = norm_title(it["title"])
                if any(nt == s or similar(nt, s) for s in seen):
                    continue
                seen.append(nt)
                chosen.append(it)
                counts[fi] += 1
                progress = True
                break
    return chosen


def fmt_temp(v):
    if v is None:
        return "–"
    return f"{round(v)}°"


def esc(s):
    return html.escape(s or "", quote=True)


def render_story(it, now, lead=False):
    meta = esc(it["source"])
    age = age_label(it["date"], now)
    if age:
        meta += f" · {esc(age)}"
    summary = shorten(it["summary"], 260 if lead else 200)
    if summary and norm_title(summary) == norm_title(it["title"]):
        summary = ""
    cls = "story lead" if lead else "story"
    out = [f'<article class="{cls}">', f"<h3>{esc(it['title'])}</h3>"]
    if summary:
        out.append(f"<p>{esc(summary)}</p>")
    out.append(f'<p class="meta">{meta}</p>')
    out.append("</article>")
    return "\n".join(out)


def render_weather(w, loc_name):
    if not w.get("ok"):
        return f'<section class="weather"><h2 class="section-title">Weer {esc(loc_name)}</h2><p class="muted">Weerbericht tijdelijk niet beschikbaar.</p></section>'
    today = w["days"][0] if w["days"] else {}
    parts = ['<section class="weather">']
    parts.append('<div class="now">')
    parts.append(f'<h2 class="section-title">Weer {esc(loc_name)}</h2>')
    parts.append(f'<div class="now-temp">{fmt_temp(w["temp"])}</div>')
    parts.append(f'<div class="now-desc">{esc(w["desc"])}</div>')
    if w.get("wind") is not None:
        parts.append(f'<div class="now-wind">Wind {round(w["wind"])} km/u</div>')
    parts.append("</div>")
    parts.append('<div class="today">')
    parts.append('<div class="day-label">Vandaag</div>')
    parts.append(f'<div class="today-desc">{esc(today.get("desc", ""))}</div>')
    parts.append(f'<div class="hilo"><span class="hi">{fmt_temp(today.get("max"))}</span> <span class="lo">{fmt_temp(today.get("min"))}</span></div>')
    rain = today.get("rain")
    parts.append(f'<div class="rain">Neerslagkans {rain if rain is not None else "–"}%</div>')
    if today.get("sunrise"):
        parts.append(f'<div class="sun">Zon op {esc(today["sunrise"])} · onder {esc(today["sunset"])}</div>')
    parts.append("</div>")
    parts.append('<div class="forecast">')
    for d in w["days"][1:4]:
        parts.append('<div class="fday">')
        parts.append(f'<div class="day-label">{esc(d["label"])}</div>')
        parts.append(f'<div class="fdesc">{esc(d["desc"])}</div>')
        parts.append(f'<div class="hilo"><span class="hi">{fmt_temp(d["max"])}</span> <span class="lo">{fmt_temp(d["min"])}</span></div>')
        r = d.get("rain")
        parts.append(f'<div class="rain">{r if r is not None else "–"}% neerslag</div>')
        parts.append("</div>")
    parts.append("</div>")
    parts.append("</section>")
    return "\n".join(parts)


CSS = r"""
:root { --ink: #000; --paper: #fff; }
* { box-sizing: border-box; margin: 0; padding: 0; }
html, body { width: 100%; height: 100%; background: var(--paper); color: var(--ink); overflow: hidden; }
body {
  font-family: "Noto Serif", "Liberation Serif", "Times New Roman", Times, Georgia, serif;
  line-height: 1.25;
}
.page {
  height: 100vh; width: 100vw;
  display: flex; flex-direction: column;
  padding: 1.4vh 2vw 0.8vh;
}
/* Masthead */
.masthead { text-align: center; border-bottom: 0.35vh solid #000; padding-bottom: 0.6vh; flex: 0 0 auto; }
.masthead h1 {
  font-weight: 900;
  font-size: clamp(44px, 7vmin, 150px);
  line-height: 1; letter-spacing: 0.005em;
}
.mast-line {
  display: flex; justify-content: space-between; align-items: baseline;
  border-top: 0.12vh solid #000; margin-top: 0.6vh; padding-top: 0.4vh;
  font-size: clamp(14px, 1.7vmin, 36px);
  font-variant: small-caps; letter-spacing: 0.04em;
}
.mast-line .place { font-weight: 700; }
/* Weather */
.weather {
  display: grid; grid-template-columns: 1.1fr 1.3fr 3fr;
  gap: 0 2vw; align-items: stretch;
  border-bottom: 0.25vh solid #000;
  padding: 0.8vh 0 0.9vh; flex: 0 0 auto;
}
.section-title {
  font-size: clamp(13px, 1.55vmin, 32px); text-transform: uppercase; letter-spacing: 0.12em;
  font-weight: 700; margin-bottom: 0.3vh;
}
.now { border-right: 0.1vh solid #000; padding-right: 1.5vw; }
.now-temp { font-size: clamp(40px, 6.6vmin, 140px); font-weight: 700; line-height: 1; }
.now-desc { font-size: clamp(16px, 2.2vmin, 44px); font-weight: 600; }
.now-wind, .sun, .rain { font-size: clamp(13px, 1.6vmin, 32px); }
.today { border-right: 0.1vh solid #000; padding-right: 1.5vw; }
.day-label { font-weight: 700; text-transform: uppercase; letter-spacing: 0.08em; font-size: clamp(13px, 1.6vmin, 32px); }
.today-desc, .fdesc { font-size: clamp(15px, 1.9vmin, 38px); }
.hilo { font-size: clamp(20px, 3vmin, 60px); line-height: 1.15; }
.hilo .hi { font-weight: 700; }
.hilo .lo { font-weight: 400; }
.hilo .lo::before { content: "/ "; font-weight: 400; }
.forecast { display: grid; grid-template-columns: repeat(3, 1fr); gap: 0 1.5vw; }
.fday + .fday { border-left: 0.08vh solid #000; padding-left: 1.5vw; }
/* Content */
.content { flex: 1 1 auto; min-height: 0; display: grid; gap: 0 2vw; padding-top: 0.9vh; overflow: hidden; }
.tech, .local { min-height: 0; overflow: hidden; display: flex; flex-direction: column; }
.col-title {
  flex: 0 0 auto;
  font-size: clamp(15px, 2vmin, 40px); text-transform: uppercase; letter-spacing: 0.14em;
  border-bottom: 0.18vh solid #000; padding-bottom: 0.3vh; margin-bottom: 0.8vh;
}
.stories { flex: 1 1 auto; min-height: 0; overflow: hidden; }
.story { break-inside: avoid; margin-bottom: 1.1vh; padding-bottom: 0.8vh; border-bottom: 0.06vh solid #000; min-height: min-content; }
.story h3 {
  font-size: clamp(17px, 2.2vmin, 46px); line-height: 1.1; font-weight: 700; margin-bottom: 0.25vh;
  display: -webkit-box; -webkit-box-orient: vertical; -webkit-line-clamp: 3; overflow: hidden;
}
.story p {
  font-size: clamp(14px, 1.65vmin, 34px); line-height: 1.24;
  display: -webkit-box; -webkit-box-orient: vertical; -webkit-line-clamp: 2; overflow: hidden;
}
.story .meta {
  display: block;
  font-family: "Noto Sans", "Liberation Sans", Arial, Helvetica, sans-serif;
  font-size: clamp(11px, 1.25vmin, 26px); text-transform: uppercase; letter-spacing: 0.06em;
  margin-top: 0.35vh;
}
.story.lead { flex: 0 0 auto; border-bottom: 0.2vh solid #000; padding-bottom: 0.9vh; margin-bottom: 1vh; }
.story.lead h3 { font-size: clamp(28px, 4.2vmin, 88px); line-height: 1.03; margin-bottom: 0.4vh; -webkit-line-clamp: 3; }
.story.lead p { font-size: clamp(16px, 2vmin, 42px); -webkit-line-clamp: 2; }
.tech-stories .story:nth-child(even), .local-stories .story:nth-child(even) { border-left: 0.08vh solid #000; padding-left: 1.6vw; margin-left: -0.8vw; }
.tech-stories .story:nth-child(odd), .local-stories .story:nth-child(odd) { padding-right: 0.8vw; }
footer.foot {
  flex: 0 0 auto;
  border-top: 0.12vh solid #000; padding-top: 0.3vh; margin-top: 0.3vh;
  display: flex; justify-content: space-between;
  font-family: "Noto Sans", "Liberation Sans", Arial, Helvetica, sans-serif;
  font-size: clamp(10px, 1.1vmin, 24px); letter-spacing: 0.03em;
}

/* Portrait (default): lead across the top, tech in 2 columns, Zeeland below in 2 columns */
@media (orientation: portrait) {
  .content { grid-template-columns: 1fr; grid-template-rows: 1.75fr 1fr; row-gap: 0.8vh; }
  .tech-stories { display: grid; grid-template-columns: 1fr 1fr; grid-auto-flow: row; grid-auto-rows: max-content; align-content: start; gap: 0 2.2vw; }
  .local { border-top: 0.25vh solid #000; padding-top: 0.8vh; }
  .local-stories { display: grid; grid-template-columns: 1fr 1fr; grid-auto-flow: row; grid-auto-rows: max-content; align-content: start; gap: 0 2.2vw; }
  .tech-stories .story:nth-child(n+7) { display: none; }
  .local-stories .story:nth-child(n+5) { display: none; }
}

/* Landscape: lead + tech in 2 columns on the left, Zeeland in a right rail */
@media (orientation: landscape) {
  .content { grid-template-columns: 2.6fr 1fr; grid-template-rows: 1fr; }
  .tech-stories { display: grid; grid-template-columns: 1fr 1fr; grid-auto-flow: row; grid-auto-rows: max-content; align-content: start; gap: 0 2vw; }
  .local { border-left: 0.2vh solid #000; padding-left: 1.6vw; }
  .local-stories { display: grid; grid-template-columns: 1fr; grid-auto-rows: max-content; align-content: start; }
  .local-stories .story:nth-child(even) { border-left: none; padding-left: 0; margin-left: 0; }
  .local-stories .story:nth-child(odd) { padding-right: 0; }
  .local-stories .story h3 { -webkit-line-clamp: 4; }
  .tech-stories .story:nth-child(n+7) { display: none; }
  .local-stories .story:nth-child(n+5) { display: none; }
  .weather { grid-template-columns: 0.9fr 1.1fr 3.2fr; }
}
"""


def render_html(cfg, weather, sections, now_local, built_iso):
    title = cfg.get("title", "De Muurkrant")
    loc = cfg["location"]["name"]
    tech = sections.get("tech", {"title": "", "items": []})
    local_s = sections.get("local", {"title": "", "items": []})
    items = list(tech["items"])
    # Lead = the most recent tech story (prefer one from the last 4 days).
    if items:
        epoch = dt.datetime.min.replace(tzinfo=dt.timezone.utc)
        newest = max(range(len(items)), key=lambda i: items[i]["date"] or epoch)
        items.insert(0, items.pop(newest))
    lead_html = render_story(items[0], now_local, lead=True) if items else ""
    tech_html = [render_story(it, now_local) for it in items[1:]]
    local_html = [render_story(it, now_local) for it in local_s["items"]]
    if not tech_html:
        tech_html.append('<p class="muted">Geen berichten beschikbaar.</p>')
    if not local_html:
        local_html.append('<p class="muted">Geen berichten beschikbaar.</p>')
    updated = now_local.strftime("%H:%M")
    return f"""<!DOCTYPE html>
<html lang="nl">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="refresh" content="1800">
<meta name="color-scheme" content="light only">
<meta name="robots" content="noindex">
<title>{esc(title)} · {esc(loc)}</title>
<link rel="manifest" href="manifest.webmanifest">
<style>{CSS}</style>
</head>
<body>
<div class="page">
<header class="masthead">
  <h1>{esc(title)}</h1>
  <div class="mast-line"><span class="date">{esc(dutch_date(now_local))}</span><span class="place">{esc(loc)}</span><span class="updated">Bijgewerkt {esc(updated)}</span></div>
</header>
{render_weather(weather, loc)}
<main class="content">
  <section class="tech">
    <h2 class="col-title">{esc(tech["title"])}</h2>
    {lead_html}
    <div class="stories tech-stories">
{chr(10).join(tech_html)}
    </div>
  </section>
  <section class="local">
    <h2 class="col-title">{esc(local_s["title"])}</h2>
    <div class="stories local-stories">
{chr(10).join(local_html)}
    </div>
  </section>
</main>
<footer class="foot"><span>Bronnen: weer Open-Meteo · nieuws via RSS van de genoemde bronnen</span><span>Koppen en samenvattingen zoals gepubliceerd door de bronnen</span></footer>
</div>
</body>
</html>
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "feeds.json"))
    ap.add_argument("--out", default=os.path.dirname(os.path.abspath(__file__)))
    ap.add_argument("--offline", default=None, help="directory with cached feeds (testing)")
    args = ap.parse_args()

    with open(args.config, encoding="utf-8") as f:
        cfg = json.load(f)
    tz = ZoneInfo(cfg["location"].get("timezone", "Europe/Amsterdam"))
    now_local = dt.datetime.now(tz)
    now_utc = now_local.astimezone(dt.timezone.utc)

    weather = get_weather(cfg["location"], args.offline)
    report, seen, sections = [], [], {}
    for section in cfg["sections"]:
        items = collect(section, cfg, now_utc, args.offline, seen, report)
        sections[section["id"]] = {"title": section["title"], "items": items}

    for r in report:
        print(f"{r['section']:6} {r['name']:24} {r['status']:20} kept={r.get('kept')} filtered={r.get('filtered')}  {r['url']}")
    ok_feeds = sum(1 for r in report if r["status"].startswith("ok"))
    if ok_feeds == 0:
        print("All feeds failed; not overwriting the previous page.", file=sys.stderr)
        sys.exit(1)

    html_out = render_html(cfg, weather, sections, now_local, now_utc.isoformat())
    os.makedirs(args.out, exist_ok=True)
    with open(os.path.join(args.out, "index.html"), "w", encoding="utf-8") as f:
        f.write(html_out)

    def ser(it):
        return {
            "title": it["title"], "summary": it["summary"], "link": it["link"],
            "source": it["source"],
            "published": it["date"].astimezone(dt.timezone.utc).isoformat() if it["date"] else None,
        }
    data = {
        "built_at": now_utc.isoformat(),
        "built_at_local": now_local.isoformat(),
        "weather": weather,
        "sections": {k: {"title": v["title"], "items": [ser(i) for i in v["items"]]} for k, v in sections.items()},
        "feeds": report,
    }
    with open(os.path.join(args.out, "data.json"), "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")
    for k, v in sections.items():
        print(f"section {k}: {len(v['items'])} items")


if __name__ == "__main__":
    main()
