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

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import agenda
from zoneinfo import ZoneInfo

UA = "wall-newspaper/1.0 (+https://github.com/Fpreworxs/wall-newspaper)"
ATOM = "{http://www.w3.org/2005/Atom}"

DAYS_NL = ["maandag", "dinsdag", "woensdag", "donderdag", "vrijdag", "zaterdag", "zondag"]
MONTHS_NL = ["januari", "februari", "maart", "april", "mei", "juni", "juli",
             "augustus", "september", "oktober", "november", "december"]
DAYS_NL_SHORT = ["ma", "di", "wo", "do", "vr", "za", "zo"]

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


def esc(s):
    return html.escape(s or "", quote=True)


CSS = r"""
:root { --ink: #000; --paper: #fff; }
* { box-sizing: border-box; margin: 0; padding: 0; }
html, body { width: 100%; height: 100%; background: var(--paper); color: var(--ink); overflow: hidden; }
body { font-family: "Noto Serif", "Liberation Serif", "Times New Roman", Times, Georgia, serif; line-height: 1.22; }
.page {
  height: 100vh; height: 100dvh; width: 100%;
  display: grid; grid-template-columns: minmax(0, 1fr);
  grid-template-rows: auto minmax(0, 1fr) auto auto;
  padding: 1.2vh 2vw 0.8vh; overflow: hidden;
}
@media (min-width: 701px) {
  .page.fitted { height: var(--visible-height); }
}
.sans { font-family: "Noto Sans", "Liberation Sans", Arial, Helvetica, sans-serif; }

/* 1. Slim masthead */
.masthead {
  flex: 0 0 auto; display: flex; flex-wrap: wrap; justify-content: space-between; align-items: baseline;
  gap: 0.3em 1.5vw; border-bottom: 0.3vh solid #000; padding-bottom: 0.5vh;
}
.masthead h1 { flex: 0 0 auto; font-size: clamp(26px, 3.6vmin, 76px); font-weight: 900; line-height: 1.05; white-space: nowrap; }
.mast-line { flex: 1 1 auto; min-width: 0; display: flex; flex-wrap: wrap; justify-content: flex-end; gap: 0.2em 2.2vw; align-items: baseline; font-size: clamp(14px, 1.8vmin, 38px); font-variant: small-caps; letter-spacing: 0.04em; }
.mast-line span { white-space: nowrap; }
.mast-line .date { font-weight: 700; }
.muted { font-style: italic; }

/* Headings */
.col-title {
  flex: 0 0 auto; display: flex; flex-wrap: wrap; justify-content: space-between; align-items: baseline; gap: 0 1em;
  font-size: clamp(15px, 2vmin, 42px); text-transform: uppercase; letter-spacing: 0.14em; font-weight: 700;
  border-bottom: 0.18vh solid #000; padding-bottom: 0.25vh; margin-bottom: 0.6vh;
}
.col-title .range { letter-spacing: 0.04em; font-weight: 400; text-transform: none; font-variant: small-caps; }

/* 2 + 3. Private part */
.private { flex: 1 1 auto; min-height: 0; display: flex; flex-direction: column; padding-top: 1vh; overflow: hidden; }
.locked-msg { display: none; font-size: clamp(18px, 2.6vmin, 54px); font-style: italic; padding: 2vh 0; text-align: center; }
body.locked .private-inner { display: none; }
body.locked .locked-msg { display: block; }
.private-inner { flex: 1 1 auto; min-height: 0; display: grid; grid-template-columns: minmax(0, 1fr); grid-template-rows: minmax(0, 1fr) fit-content(42%); }
.week { flex: 1.25 1 0; min-height: 0; display: flex; flex-direction: column; overflow: hidden; }
.days { flex: 1 1 auto; min-height: 0; display: grid; overflow: hidden; }
.day { min-height: 0; min-width: 0; overflow: hidden; display: flex; }
.day-head { font-weight: 700; }
.day-head .dw { text-transform: uppercase; letter-spacing: 0.06em; }
.ev { min-width: 0; }
.ev .et { flex-shrink: 0; font-weight: 700; white-space: nowrap; font-variant-numeric: tabular-nums; }
.ev.allday .et { font-weight: 700; font-style: italic; }
.ev .en, .todo-list .tn { flex: 1 1 0; min-width: 0; word-break: normal; overflow-wrap: break-word; hyphens: manual; }
.ev .el { font-style: italic; }
.none { font-style: italic; }
.more { font-style: italic; }

.todo { flex: 0.75 1 0; min-height: 0; display: flex; flex-direction: column; overflow: hidden; border-top: 0.25vh solid #000; padding-top: 0.8vh; margin-top: 0.6vh; }
.todo-list { flex: 1 1 auto; min-height: 0; overflow: hidden; list-style: none; counter-reset: todo; }
.todo-list li { display: flex; flex-wrap: nowrap; gap: 0.8em; align-items: baseline; border-bottom: 0.06vh solid #000; padding: 0.45vh 0; min-width: 0; }
.todo-list li::before { counter-increment: todo; content: counter(todo) "."; font-weight: 700; flex: 0 0 1.4em; }
.todo-list .tt { flex-shrink: 0; font-weight: 700; white-space: nowrap; font-variant-numeric: tabular-nums; }
.todo-list .tr { flex-shrink: 0; font-style: italic; white-space: nowrap; text-align: right; margin-left: auto; }
.todo-list .tl { font-style: italic; }

/* 4. News strip */
.news { display: block; visibility: visible; flex: 0 0 auto; min-height: min-content; border-top: 0.25vh solid #000; padding-top: 0.6vh; margin-top: 0.6vh; overflow: hidden; }
.news .col-title { margin-bottom: 0.4vh; }
.news-list { display: grid; overflow: hidden; }
.news-item { min-width: 0; overflow: hidden; display: flex; flex-direction: column; gap: 0.15em; }
.news-item h3 { font-weight: 700; line-height: 1.12; display: -webkit-box; -webkit-box-orient: vertical; -webkit-line-clamp: 2; overflow: hidden; word-break: normal; overflow-wrap: break-word; }
.news-item .meta { display: block; font-family: "Noto Sans", "Liberation Sans", Arial, Helvetica, sans-serif; text-transform: uppercase; letter-spacing: 0.05em; line-height: 1.3; flex: 0 0 auto; }
footer.foot {
  flex: 0 0 auto; padding-top: 0.35vh; margin-top: 0.35vh;
  display: flex; flex-wrap: wrap; justify-content: space-between; gap: 0 1em;
  font-family: "Noto Sans", "Liberation Sans", Arial, Helvetica, sans-serif;
  font-size: clamp(9px, 1vmin, 22px); letter-spacing: 0.03em;
}

/* Portrait: 7 day rows */
@media (orientation: portrait) {
  .days { grid-template-columns: 1fr; grid-template-rows: repeat(7, minmax(min-content, 1fr)); align-content: stretch; }
  .day { border-bottom: 0.06vh solid #000; padding: 0.6vh 0; align-items: center; }
  .day-head { flex: 0 0 19vw; padding-right: 1vw; font-size: clamp(16px, 2.2vmin, 46px); line-height: 1.1; }
  .day-head .dd { display: block; font-weight: 400; font-size: clamp(13px, 1.6vmin, 34px); }
  .day-items { flex: 1 1 auto; min-width: 0; display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); column-gap: 2vw; align-content: start; }
  .day-items .ev:only-child { grid-column: 1 / -1; }
  .ev { display: flex; gap: 0.6em; font-size: clamp(15px, 2vmin, 42px); line-height: 1.18; padding: 0.15vh 0; align-items: baseline; }
  .ev .et { min-width: 3em; }
  .day.today { background: #000; color: #fff; padding-left: 0.8vw; padding-right: 0.8vw; }
  .day .none { font-size: clamp(14px, 1.7vmin, 36px); }
  .todo-list { display: grid; grid-template-columns: minmax(0, 1fr); align-content: start; grid-auto-rows: max-content; }
  .todo-list li { font-size: clamp(17px, 2.25vmin, 48px); }
  .todo-list .tt { width: auto; min-width: 7.6em; }
  .todo-list .tr { font-size: clamp(14px, 1.8vmin, 38px); }
  .news-list { grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); gap: 0.5vh 2vw; }
  .news-item h3 { font-size: clamp(14px, 1.75vmin, 36px); }
  .news-item .meta { font-size: clamp(10px, 1.15vmin, 24px); }
  .news-item:nth-child(n+5) { display: none; }
}

/* Landscape: 7 day columns */
@media (orientation: landscape) {
  .days { grid-template-columns: repeat(7, minmax(0, 1fr)); grid-template-rows: 1fr; }
  .day { flex-direction: column; padding: 0 0.7vw; border-left: 0.06vh solid #000; }
  .day:first-child { border-left: none; padding-left: 0; }
  .day-head { flex: 0 0 auto; border-bottom: 0.12vh solid #000; padding-bottom: 0.2vh; margin-bottom: 0.5vh; font-size: clamp(15px, 2vmin, 42px); }
  .day-head .dd { display: block; font-weight: 400; font-size: clamp(12px, 1.6vmin, 34px); }
  .day.today .day-head { background: #000; color: #fff; padding: 0.2vh 0.5vw; }
  .day-items { flex: 1 1 auto; min-height: 0; overflow: hidden; }
  .ev { font-size: clamp(13px, 1.8vmin, 38px); line-height: 1.16; margin-bottom: 0.6vh; padding-bottom: 0.4vh; border-bottom: 0.05vh solid #000; }
  .ev .et, .ev .en { display: block; }
  .day .none { font-size: clamp(12px, 1.5vmin, 32px); }
  .private-inner { display: grid; grid-template-columns: minmax(0, 1fr); grid-template-rows: minmax(0, 1fr) fit-content(42%); }
  .todo-list { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); column-gap: 2.4vw; align-content: start; grid-auto-rows: max-content; }
  .todo-list li { font-size: clamp(15px, 2vmin, 42px); }
  .todo-list .tt { width: auto; min-width: 7.6em; }
  .todo-list .tr { font-size: clamp(12px, 1.6vmin, 34px); }
  .todo { flex: 0.8 1 0; }
  .week { flex: 1.2 1 0; }
  .news-list { grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 0 1.6vw; }
  .news-item h3 { font-size: clamp(13px, 1.7vmin, 36px); }
  .news-item .meta { font-size: clamp(9px, 1.1vmin, 24px); }
  .news-item + .news-item { border-left: 0.06vh solid #000; padding-left: 1.2vw; }
}

/* Phones and narrow windows: normal vertical scrolling */
@media (max-width: 700px) {
  html, body { height: auto; min-height: 100%; overflow: visible; }
  .page { display: flex; flex-direction: column; height: auto; min-height: 100vh; width: 100%; padding: 12px 14px 16px; overflow: visible; }
  .masthead { flex-direction: column; align-items: flex-start; gap: 6px; border-bottom-width: 3px; padding-bottom: 8px; }
  .masthead h1 { font-size: 32px; white-space: normal; }
  .mast-line { flex: 0 1 auto; width: 100%; justify-content: flex-start; gap: 2px 12px; font-size: 15px; letter-spacing: 0.02em; }
  .mast-line span { white-space: normal; }
  .mast-line .date { flex-basis: 100%; }
  .col-title { font-size: 17px; letter-spacing: 0.08em; border-bottom-width: 2px; padding-bottom: 4px; margin-bottom: 4px; }
  .col-title .range { font-size: 15px; }
  .private { flex: 0 0 auto; overflow: visible; padding-top: 12px; }
  .private-inner { display: flex; flex-direction: column; }
  .week, .todo { flex: 0 0 auto; overflow: visible; }
  .days { display: block; overflow: visible; }
  .day { display: block; overflow: visible; border: 0; border-bottom: 1px solid #000; padding: 10px 0; }
  .day:first-child { padding-left: 0; }
  .day-head { display: flex; flex-wrap: wrap; align-items: baseline; gap: 0 8px; border: 0; padding: 0; margin: 0 0 4px; font-size: 17px; }
  .day-head .dd { display: inline; font-size: 15px; margin: 0; }
  .day.today { background: #000; color: #fff; padding: 10px 8px; }
  .day.today .day-head { background: transparent; color: #fff; padding: 0; }
  .day-items { display: block; overflow: visible; }
  .ev { display: flex; align-items: baseline; gap: 10px; font-size: 17px; line-height: 1.25; margin: 0; padding: 3px 0; border: 0; }
  .ev .et { display: inline-block; flex: 0 0 auto; min-width: 4.3em; }
  .ev .en { display: block; }
  .day .none { font-size: 16px; }
  .todo { border-top: 3px solid #000; margin-top: 14px; padding-top: 12px; }
  .todo-list { display: block; overflow: visible; }
  .todo-list li { display: flex; flex-wrap: wrap; gap: 2px 8px; font-size: 17px; line-height: 1.25; padding: 8px 0; border-bottom: 1px solid #000; }
  .todo-list li::before { flex: 0 0 1.3em; }
  .todo-list .tt { width: auto; font-size: 15px; }
  .todo-list .tr { font-size: 15px; }
  .todo-list .tn { order: 1; flex: 0 0 calc(100% - 1.3em - 8px); margin-left: calc(1.3em + 8px); }
  .news { overflow: visible; border-top: 3px solid #000; margin-top: 14px; padding-top: 12px; }
  .news-list { display: block; overflow: visible; }
  .news-item { overflow: visible; padding: 8px 0; border-bottom: 1px solid #000; }
  .news-item + .news-item { border-left: 0; padding-left: 0; }
  .news-item h3 { display: block; -webkit-line-clamp: unset; overflow: visible; font-size: 18px; line-height: 1.2; margin-bottom: 2px; }
  .news-item .meta { font-size: 12px; }
  footer.foot { flex-direction: column; gap: 2px; font-size: 12px; margin-top: 12px; }
}
"""

JS = r"""
(function () {
  "use strict";
  var body = document.body;
  var DAYS = ["zondag", "maandag", "dinsdag", "woensdag", "donderdag", "vrijdag", "zaterdag"];
  var DAYSSHORT = ["zo", "ma", "di", "wo", "do", "vr", "za"];

  function lock() { body.className = (body.className.replace(/\blocked\b/g, "") + " locked").trim(); }
  function unlock() { body.className = body.className.replace(/\blocked\b/g, "").trim(); }

  function b64uToBytes(s) {
    s = String(s).replace(/-/g, "+").replace(/_/g, "/");
    while (s.length % 4) s += "=";
    var bin = atob(s), out = new Uint8Array(bin.length);
    for (var i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i);
    return out;
  }
  function readKey() {
    var h = location.hash || "";
    var m = /(?:^#|[#&])k=([A-Za-z0-9_-]{43})(?:&|$)/.exec(h);
    if (m) {
      try { sessionStorage.setItem("mk", m[1]); } catch (e) {}
      return m[1];
    }
    try { return sessionStorage.getItem("mk"); } catch (e) { return null; }
  }
  function el(tag, cls, text) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text !== undefined && text !== null) e.textContent = text;
    return e;
  }
  function pad(n) { return (n < 10 ? "0" : "") + n; }
  function ymd(d) { return d.getFullYear() + "-" + pad(d.getMonth() + 1) + "-" + pad(d.getDate()); }
  function parseLocal(iso) { return new Date(iso); }
  function dayDiff(a, b) {
    var da = new Date(a.getFullYear(), a.getMonth(), a.getDate());
    var db = new Date(b.getFullYear(), b.getMonth(), b.getDate());
    return Math.round((db - da) / 86400000);
  }

  function relative(todo, now) {
    var start = parseLocal(todo.start), end = parseLocal(todo.end);
    var dd = dayDiff(now, start);
    var hm = pad(start.getHours()) + ":" + pad(start.getMinutes());
    if (todo.allDay) {
      if (end <= now && dd < 0) return "vandaag";
      if (dd <= 0) return "vandaag";
      if (dd === 1) return "morgen";
      return "over " + dd + " dagen";
    }
    if (start <= now && end > now) return "nu bezig";
    if (dd <= 0) {
      var mins = Math.round((start - now) / 60000);
      if (mins < 1) return "nu";
      if (mins < 60) return "over " + mins + " min";
      var hrs = Math.round(mins / 60);
      if (mins < 360) return "over " + hrs + " uur";
      return "vandaag " + hm;
    }
    if (dd === 1) return "morgen " + hm;
    return "over " + dd + " dagen";
  }

  function renderWeek(data, now) {
    var wrap = document.getElementById("days");
    wrap.textContent = "";
    var todayStr = ymd(now);
    var portrait = window.innerHeight >= window.innerWidth;
    var maxItems = portrait ? 4 : 7;
    if (window.innerWidth <= 700) maxItems = Infinity;
    data.days.forEach(function (d) {
      var day = el("div", "day" + (d.date === todayStr ? " today" : ""));
      var head = el("div", "day-head");
      var dateObj = new Date(d.date + "T12:00:00");
      var name = d.date === todayStr ? "Vandaag" : DAYS[dateObj.getDay()];
      head.appendChild(el("span", "dw", name));
      head.appendChild(el("span", "dd", d.num + " " + d.month));
      day.appendChild(head);
      var items = el("div", "day-items");
      if (!d.items.length) {
        items.appendChild(el("div", "none", "–"));
      }
      d.items.slice(0, maxItems).forEach(function (it) {
        var ev = el("div", "ev" + (it.allDay ? " allday" : ""));
        ev.appendChild(el("span", "et", it.t));
        var n = el("span", "en", it.title);
        if (it.loc) { n.appendChild(el("span", "el", " · " + it.loc)); }
        ev.appendChild(n);
        items.appendChild(ev);
      });
      if (d.items.length > maxItems) items.appendChild(el("div", "more", "+ " + (d.items.length - maxItems) + " meer"));
      day.appendChild(items);
      wrap.appendChild(day);
    });
    var r = document.getElementById("week-range");
    if (r && data.days.length) {
      var a = data.days[0], b = data.days[data.days.length - 1];
      r.textContent = a.num + " " + a.month + " – " + b.num + " " + b.month;
    }
  }

  function renderTodos(data, now) {
    var list = document.getElementById("todo-list");
    list.textContent = "";
    var todos = data.todos.filter(function (t) {
      var end = parseLocal(t.end), start = parseLocal(t.start);
      if (t.allDay) return end > now;
      return end > now || (end.getTime() === start.getTime() && start >= now);
    });
    if (!todos.length) {
      var li = el("li", "none");
      li.appendChild(el("span", "tt", ""));
      li.appendChild(el("span", "tn", "Niets gepland voor de komende dagen."));
      list.appendChild(li);
      return;
    }
    todos.forEach(function (t) {
      var li = el("li");
      var start = parseLocal(t.start);
      var prefix;
      if (t.allDay) prefix = "hele dag";
      else prefix = pad(start.getHours()) + ":" + pad(start.getMinutes());
      var dd = dayDiff(now, start);
      if (dd >= 1 && !t.allDay) prefix = (dd === 1 ? "morgen" : DAYSSHORT[start.getDay()]) + " " + prefix;
      if (dd >= 1 && t.allDay) prefix = (dd === 1 ? "morgen" : DAYSSHORT[start.getDay()]) + " · hele dag";
      li.appendChild(el("span", "tt", prefix));
      var n = el("span", "tn", t.title);
      if (t.loc) n.appendChild(el("span", "tl", " · " + t.loc));
      li.appendChild(n);
      li.appendChild(el("span", "tr", relative(t, now)));
      list.appendChild(li);
    });
  }

  var current = null;
  function renderAll() {
    if (!current) return;
    var now = new Date();
    renderWeek(current, now);
    renderTodos(current, now);
  }

  function start() {
    var blobEl = document.getElementById("agenda-enc");
    var keyStr = readKey();
    if (!blobEl || !keyStr || !(window.crypto && crypto.subtle)) { lock(); schedule(); return; }
    var blob;
    try { blob = JSON.parse(blobEl.textContent); } catch (e) { lock(); schedule(); return; }
    if (!blob || !blob.iv || !blob.ct) { lock(); schedule(); return; }
    crypto.subtle.importKey("raw", b64uToBytes(keyStr), { name: "AES-GCM" }, false, ["decrypt"])
      .then(function (key) {
        return crypto.subtle.decrypt({ name: "AES-GCM", iv: b64uToBytes(blob.iv) }, key, b64uToBytes(blob.ct));
      })
      .then(function (plain) {
        current = JSON.parse(new TextDecoder().decode(plain));
        unlock();
        renderAll();
        schedule();
      })
      .catch(function () { lock(); schedule(); });
  }

  // Reload every 30 minutes while keeping the #k= fragment (location.reload keeps the URL intact).
  function schedule() {
    setTimeout(function () { location.reload(); }, 30 * 60 * 1000);
  }
  // Fit the one-screen layout to the actually visible area (mobile browser bars
  // can cover the bottom of a 100vh page, e.g. a phone requesting the desktop site).
  function fitViewport() {
    var page = document.querySelector(".page");
    if (!page) return;
    if (window.innerWidth <= 700) { page.classList.remove("fitted"); return; }
    var h = window.innerHeight;
    var vv = window.visualViewport;
    if (vv && Math.abs(vv.scale - 1) < 0.05 && vv.height > 0) h = Math.min(h, vv.height);
    if (h > 0) {
      document.documentElement.style.setProperty("--visible-height", Math.round(h) + "px");
      page.classList.add("fitted");
    }
  }
  fitViewport();
  window.addEventListener("resize", function () { fitViewport(); renderAll(); });
  window.addEventListener("orientationchange", fitViewport);
  if (window.visualViewport) window.visualViewport.addEventListener("resize", fitViewport);
  start();
})();
"""


def render_news_item(it, now):
    meta = esc(it["source"])
    age = age_label(it["date"], now)
    if age:
        meta += " · " + esc(age)
    return f'<article class="news-item"><h3>{esc(it["title"])}</h3><span class="meta">{meta}</span></article>'


def pick_news(sections, n=4):
    tech = list(sections.get("tech", {}).get("items", []))
    local_items = list(sections.get("local", {}).get("items", []))
    epoch = dt.datetime.min.replace(tzinfo=dt.timezone.utc)
    tech.sort(key=lambda i: i["date"] or epoch, reverse=True)
    out = []
    # 3 recent tech/progress + 1 local, filled up from whichever has more
    out += tech[:3]
    out += local_items[:1]
    for extra in tech[3:] + local_items[1:]:
        if len(out) >= n:
            break
        out.append(extra)
    return out[:n]


def render_html(cfg, sections, now_local, built_iso, blob=None):
    title = cfg.get("title", "De Muurkrant")
    loc = cfg["location"]["name"]
    news = pick_news(sections, 4)
    news_html = "\n".join(render_news_item(it, now_local) for it in news) or '<p class="muted">Geen berichten beschikbaar.</p>'
    updated = now_local.strftime("%H:%M")
    blob_json = json.dumps(blob, separators=(",", ":")) if blob else "null"
    blob_json = blob_json.replace("</", "<\\/")
    return f"""<!DOCTYPE html>
<html lang="nl">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="refresh" content="1800">
<meta name="referrer" content="no-referrer">
<meta name="color-scheme" content="light only">
<meta name="robots" content="noindex">
<title>{esc(title)} · {esc(loc)}</title>
<style>{CSS}</style>
</head>
<body class="locked">
<div class="page">
<header class="masthead">
  <h1>{esc(title)}</h1>
  <div class="mast-line"><span class="date">{esc(dutch_date(now_local))}</span><span class="place">{esc(loc)}</span><span class="updated">Bijgewerkt {esc(updated)}</span></div>
</header>
<main class="private">
  <p class="locked-msg">Agenda vergrendeld</p>
  <div class="private-inner">
    <section class="week">
      <h2 class="col-title">Deze week <span class="range" id="week-range"></span></h2>
      <div class="days" id="days"></div>
    </section>
    <section class="todo">
      <h2 class="col-title">Te doen</h2>
      <ol class="todo-list" id="todo-list"></ol>
    </section>
  </div>
</main>
<section class="news">
  <h2 class="col-title">Nieuws</h2>
  <div class="news-list">
{news_html}
  </div>
</section>
<footer class="foot"><span>Nieuws via RSS van de genoemde bronnen</span><span>Agenda alleen zichtbaar met de persoonlijke link</span></footer>
</div>
<script type="application/json" id="agenda-enc">{blob_json}</script>
<script>{JS}</script>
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

    index_path = os.path.join(args.out, "index.html")
    blob, agenda_status = agenda.make_blob(now_local, index_path)
    print(agenda_status)

    html_out = render_html(cfg, sections, now_local, now_utc.isoformat(), blob)
    os.makedirs(args.out, exist_ok=True)
    with open(index_path, "w", encoding="utf-8") as f:
        f.write(html_out)

    def ser(it):
        return {
            "title": it["title"], "summary": it["summary"], "link": it["link"],
            "source": it["source"],
            "published": it["date"].astimezone(dt.timezone.utc).isoformat() if it["date"] else None,
        }
    # data.json holds only public data (news). The agenda is never written here.
    data = {
        "built_at": now_utc.isoformat(),
        "built_at_local": now_local.isoformat(),
        "sections": {k: {"title": v["title"], "items": [ser(i) for i in v["items"]]} for k, v in sections.items()},
        "feeds": report,
        "agenda": "encrypted" if blob else "unavailable",
    }
    with open(os.path.join(args.out, "data.json"), "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")
    for k, v in sections.items():
        print(f"section {k}: {len(v['items'])} items")


if __name__ == "__main__":
    main()
