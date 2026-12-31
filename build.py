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
import unicodedata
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
                candidate = clean_summary(fields[key])
                if candidate:
                    if not desc or useful_summary(title, candidate):
                        desc = candidate
                    if useful_summary(title, candidate):
                        break
        date = None
        for key in ("pubDate", "published", "updated", "date"):
            if fields.get(key):
                date = parse_date(fields[key])
                if date:
                    break
        if title:
            full = ""
            media_desc = ""
            for c in n:
                if local(c.tag) in ("encoded", "content"):
                    candidate = c.text if c.text else "".join(c.itertext())
                    if candidate and len(candidate) > len(full):
                        full = candidate
                if local(c.tag) == "group":
                    for m in c:
                        if local(m.tag) == "description":
                            media_desc = m.text or ""
            items.append({"title": title, "summary": desc, "link": link, "date": date,
                          "_full": full, "_media_description": media_desc})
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


INLINE_TAGS = r"(?:a|abbr|b|bdi|cite|code|em|font|i|mark|q|s|small|span|strong|sub|sup|time|u)"

def clean_summary(s):
    """Convert an RSS/Atom description into plain text, including escaped HTML."""
    if not s:
        return ""
    for _ in range(4):
        before = s
        s = re.sub(r"(?is)<(script|style|figure|figcaption)\b[^>]*>.*?</\1\s*>", " ", s)
        s = re.sub(r"(?s)<!--.*?-->", " ", s)
        s = re.sub(r"(?i)</?" + INLINE_TAGS + r"(?:\s[^<>]*?)?\s*/?>", "", s)
        s = re.sub(r"</?[A-Za-z][^<>]*>", " ", s)
        s = html.unescape(s)
        if s == before:
            break
    s = s.replace("\u00a0", " ").replace("\u200b", "").replace("\ufeff", "")
    s = re.sub(r"\s+", " ", s).strip()
    s = re.sub(r"\s+([,.;:!?])(?=\s|$)", r"\1", s)
    s = re.sub(r"\s*The post .*?(appeared first|first appeared) on .*?\.?$", "", s)
    s = re.sub(r"\s*Het bericht .*?verscheen (?:voor het )?eerst op .*?\.?$", "", s, flags=re.I)
    s = re.sub(r"\s*(?:Read more|Lees meer|Continue reading)\b.*$", "", s, flags=re.I)
    return s.strip()


ABBREVIATIONS = {
    "mr", "mrs", "ms", "dr", "drs", "dhr", "mevr", "mw", "prof", "ir", "ing",
    "nr", "st", "bijv", "bv", "ca", "o.a", "o.m", "d.w.z", "e.g", "i.e",
    "inc", "incl", "resp", "evt", "vs", "jhr", "ds", "a.s", "e.a", "z.s.m",
}

def sentence_ends(s):
    ends = []
    pattern = r'''[.!?]+["'’”’»)\]]*(?=\s|$)'''
    for m in re.finditer(pattern, s):
        end = m.end()
        if m.group().startswith("."):
            word = re.search(r"(\S+)$", s[:m.start()])
            token = word.group(1).strip("\"'‘’“”«(").lower() if word else ""
            if end < len(s) and (token in ABBREVIATIONS or (len(token) == 1 and token.isalpha())):
                continue
        rest = s[end:].lstrip()
        if rest and not (rest[0].isupper() or rest[0].isdigit() or rest[0] in "\"'‘“«("):
            continue
        ends.append(end)
    return ends


def summarize(s, n=215):
    """At most two sentences, ending at a sentence or whole word."""
    ends = sentence_ends(s)
    limit_text = s[:ends[1]] if len(ends) >= 2 else s
    if len(limit_text) <= n:
        return limit_text
    fitting = [e for e in ends[:2] if e <= n]
    # Prefer complete sentences when they already explain enough.
    if fitting and fitting[-1] >= 130:
        return s[:fitting[-1]]
    cut = s[:n - 1]
    if not s[n - 1].isspace():
        cut = cut.rsplit(" ", 1)[0] if " " in cut else cut
    # If a long sentence continues past the limit, prefer a nearby clause break.
    clauses = [m.start() for m in re.finditer(r"[,;:]\s", cut) if m.start() >= 150]
    if clauses:
        cut = cut[:clauses[-1]]
    cut = cut.rstrip(" ,;:.-–—")
    # Don't leave dangling articles, prepositions or conjunctions.
    dangling = {
        "de", "het", "een", "en", "of", "van", "in", "op", "te", "tot", "voor",
        "met", "aan", "bij", "door", "om", "dat", "die", "als", "naar", "uit",
        "the", "a", "an", "and", "or", "of", "to", "for", "with", "by",
        "zal", "zou", "worden", "werd", "werd", "is", "zijn", "heeft", "hebben",
    }
    words = cut.split()
    while len(words) > 1 and words[-1].lower().rstrip(",;:") in dangling:
        words.pop()
    return " ".join(words).rstrip(" ,;:.-–—") + "…"


def useful_summary(title, summary):
    if len(summary) < 60 or len(summary.split()) < 8:
        return False
    t, d = norm_title(title), norm_title(summary)
    if not d or d == t or d in t:
        return False
    tw, dw = set(t.split()), set(d.split())
    return len(dw - tw) >= 3


DUP_STOP = set("de het een en of van in op te tot voor met aan bij door om dat die als naar uit is zijn was na nog niet geen meer ook er zich heeft hebben wordt worden werd".split())

def story_words(it):
    words = set(norm_title(it["title"] + " " + it.get("summary", "")).split())
    return {w for w in words if len(w) > 2 and w not in DUP_STOP}

def same_story(a, b):
    ta = {w for w in norm_title(a["title"]).split() if len(w) > 2 and w not in DUP_STOP}
    tb = {w for w in norm_title(b["title"]).split() if len(w) > 2 and w not in DUP_STOP}
    common = ta & tb
    if len(common) >= 3 and len(common) / max(1, min(len(ta), len(tb))) >= 0.5:
        return True
    wa, wb = story_words(a), story_words(b)
    return bool(wa and wb and len(wa & wb) / len(wa | wb) >= 0.45)


STARSHIP_COMMON = set("""
a an and are as at be been by for from has have in into is it its of on or that the
their this to was were will with after new how what why spacex space x starship
starships starbase super heavy rocket rockets elon musk says
""".split())

def starship_words(text):
    words = set(norm_title(text.replace("’", "'")).split())
    return {w for w in words if len(w) > 2 and w not in STARSHIP_COMMON and w not in DUP_STOP}

def duplicate_story(a, b):
    if a.get("link") and a.get("link") == b.get("link"):
        return True
    ta, tb = norm_title(a["title"]), norm_title(b["title"])
    if ta == tb or similar(ta, tb):
        return True
    x, y = starship_words(a["title"]), starship_words(b["title"])
    common = x & y
    if len(common) >= 3 and len(common) / max(1, min(len(x), len(y))) >= 0.6:
        return True
    # Reports from different outlets often describe the same milestone differently.
    dates_close = False
    if a.get("date") and b.get("date"):
        dates_close = abs(a["date"] - b["date"]) <= dt.timedelta(days=4)
    if dates_close:
        fx = starship_words(a["title"] + " " + a.get("summary", ""))
        fy = starship_words(b["title"] + " " + b.get("summary", ""))
        overlap = fx & fy
        if len(overlap) >= 5 and len(overlap) / max(1, min(len(fx), len(fy))) >= 0.5:
            return True
        # Two articles both leading with the same distinctive event.
        for phrase in ("double catch", "first catch"):
            if phrase in (a["title"] + " " + a.get("summary", "")).lower() and phrase in (b["title"] + " " + b.get("summary", "")).lower():
                # Only treat as duplicates when the headlines themselves cover the event.
                event = {"catch", "catches", "caught", "double"}
                if (x & event) and (y & event):
                    return True
    return False


YOUTUBE_PREFIX = "https://www.youtube.com/feeds/videos.xml"

VIDEO_URL = re.compile(r"(?:https?://|www\.)\S+|\b(?:youtu\.be|[\w-]+\.(?:com|net|org|to|de|gg|space|be))/\S*", re.I)
VIDEO_PROMO = re.compile(
    r"\b(?:patreon|sponsor(?:ed|ship|s)?|merch(?:andise)?|subscribe|subscription|"
    r"discount|promo(?:tion)?\s+code|use\s+(?:my\s+)?code|coupon|affiliate|"
    r"free\s+trial|checkout|surfshark|incogni|deleteme|vpn|discord|"
    r"instagram|facebook|twitter|tiktok|paypal|venmo|cashapp|bitcoin|"
    r"become\s+a\s+member|join\s+(?:my|our|this)\s+channel|"
    r"thanks?\s+for\s+watching|thank\s+you\s+for\s+watching|"
    r"in\s+the\s+comments|follow\s+(?:me|us)|support\s+(?:me|us)|"
    r"read\s+full\s+article|read\s+the\s+full\s+article)\b|%\s*off\b",
    re.I,
)
VIDEO_FOOTER = re.compile(
    r"^(?:support\s+and\s+follow\b|support\s+us\b|sources?(?:\s+for\s+this\s+episode)?\s*:|"
    r"credits?\s*:?$|music\s+credits?\b|chapters\s*:?$|timestamps?\s*:?$|timecodes\s*:?$|"
    r"you\s+can\s+support\b|other\s+ways\s+you\s+can\s+support\b|"
    r"the\s+production\s+crew\b|special\s+thanks\s+to\b|"
    r"hosted\s+by\b|host\s*(?:[,:&]|:\s*)|editing\s*:|edited\s+by\b|"
    r"written\s+by\b|produced\s+by\b|photography\s*:|"
    r"please\s+consider\s+supporting\b|join\s+this\s+channel\b|"
    r"browse\s+our\s+online\s+stores|follow\s+(?:me|us)\b|"
    r"from\s+all\s+of\s+us\s+at\b|patreon\b|merch(?:andise)?\b)",
    re.I,
)

def strip_symbols(s):
    return "".join(
        "" if unicodedata.category(ch) in ("So", "Sk", "Cs") or ch in "\ufe0e\ufe0f\u200d"
        else ch for ch in s
    )


def split_text(s):
    parts = []
    start = 0
    for end in sentence_ends(s):
        part = s[start:end].strip()
        if part:
            parts.append(part)
        start = end
    tail = s[start:].strip()
    if tail:
        parts.append(tail)
    return parts


def clean_video_description(raw):
    """Keep the factual opening text of a YouTube description."""
    if not raw:
        return ""
    raw = html.unescape(raw)
    lines = []
    for original in raw.splitlines():
        line = strip_symbols(original).strip()
        line = re.sub(r"^[\s\-_•·▪►▶–—*]+", "", line).strip()
        if not line:
            continue
        if re.search(
            r"^(?:your support helps|become a member|join l2|if you are interested in using footage|"
            r"intro song|music used|all content copyright|nasaspaceflight \(nsf\) delivers|"
            r"starship news articles|hardcore starship fans|thanks for watching|"
            r"if you would like to get involved|l2 boca chica)",
            line, re.I,
        ) or re.match(r"^[A-Z0-9]{16}\b", line):
            break
        current_len = sum(len(x) for x in lines)
        if VIDEO_FOOTER.search(line):
            if current_len >= 120:
                break
            continue
        if re.match(r"^(?:\(\d{1,2}:)?\(?\d{1,2}:\d{2}(?::\d{2})?\)?\s*[-–—]?\s*", line):
            continue
        if len(re.findall(r"\b\d{1,2}:\d{2}\b", line)) >= 2 and not re.search(r"[.!?]$", line):
            continue
        if re.match(r"^launch\s+time\s*:", line, re.I):
            # Launch windows are useful; keep them without other stream boilerplate.
            pass
        kept = []
        for sentence in split_text(line):
            if VIDEO_PROMO.search(sentence):
                continue
            if VIDEO_URL.search(sentence):
                # Remove standalone link labels; retain a sentence only if it is
                # otherwise substantial and contains no linking label.
                continue
            sentence = re.sub(r"(?<!\w)#[\w]+", "", sentence, flags=re.U)
            sentence = re.sub(r"(?<!\w)@[\w.-]+", "", sentence)
            sentence = re.sub(r"\s+", " ", sentence).strip(" \t-–—|•")
            if sentence:
                kept.append(sentence)
        line = " ".join(kept).strip()
        if not line or line.endswith(":"):
            continue
        if len(line.split()) < 3:
            continue
        if not re.search(r"[.!?…\"'’”)]$", line):
            line += "."
        lines.append(line)
    return re.sub(r"\s+", " ", " ".join(lines)).strip()


def article_excerpt(raw):
    """Extract introductory paragraphs from full RSS/Atom article content."""
    if not raw:
        return ""
    raw = re.sub(r"(?is)<(script|style|figure|figcaption|aside|iframe|header|footer|nav)\b[^>]*>.*?</\1\s*>", " ", raw)
    raw = re.sub(r"(?is)<h[1-6]\b[^>]*>.*?</h[1-6]\s*>", " ", raw)
    paragraphs = re.findall(r"(?is)<p\b[^>]*>(.*?)</p\s*>", raw)
    if not paragraphs:
        paragraphs = [raw]
    out = []
    for p in paragraphs:
        text = clean_summary(p)
        if not text:
            continue
        text = re.sub(r"\s*(?:Read full article|Read the full article)\b.*$", "", text, flags=re.I).strip()
        if not text or VIDEO_PROMO.search(text):
            continue
        if len(text.split()) < 5:
            continue
        text = VIDEO_URL.sub("", text)
        if out and norm_title(text) == norm_title(out[-1]):
            continue
        out.append(text)
        if sum(len(x) for x in out) >= 1600:
            break
    return re.sub(r"\s+", " ", " ".join(out)).strip()


def detailed_summary(s, n=500):
    sentences = split_text(s)
    factual = [sentence for sentence in sentences if not sentence.rstrip().endswith("?")]
    if sum(len(x) for x in factual) >= 120:
        sentences = factual
    out = ""
    for idx, sentence in enumerate(sentences[:5]):
        candidate = (out + " " + sentence).strip()
        if len(candidate) <= n:
            out = candidate
            continue
        if len(out) >= 330:
            return trim_transition(out)
        # Extend into the next sentence at a whole-word boundary.
        available = n - 1
        cut = candidate[:available]
        if not candidate[available].isspace() and " " in cut:
            cut = cut.rsplit(" ", 1)[0]
        words = cut.rstrip(" ,;:.-–—").split()
        dangling = {"the","a","an","and","or","of","to","for","with","by","in","on",
                    "at","from","that","de","het","een","en","van","met"}
        while words and words[-1].lower().rstrip(",;:") in dangling:
            words.pop()
        return " ".join(words).rstrip(" ,;:.-–—") + "…"
    return trim_transition(out)


def trim_transition(out):
    parts = split_text(out)
    if len(parts) > 1:
        last = parts[-1]
        if re.match(r"^(?:but|however|meanwhile|and now|still)\b", last, re.I) and len(last) < 70:
            previous = " ".join(parts[:-1])
            if len(previous) >= 300:
                return previous
    return out


def skip_video(title, link, description):
    if "/shorts/" in link or "/live/" in link:
        return True
    if re.search(r"(?:#shorts?\b|\bshorts?\s*$)", title, re.I):
        return True
    if re.search(
        r"\b(?:live|livestream(?:ing)?|replay|scrub(?:bed)?|premiere|premiering|"
        r"upcoming|starting soon|countdown to launch)\b|24\s*/\s*7|\b(?:rover|web)?cam(?:era)?\b.*\b(?:starbase|live)\b",
        title, re.I,
    ):
        return True
    # Launch-stream descriptions often retain a pre-launch countdown template.
    if re.search(r"(?im)^\s*launch\s+time\s*:\s*NET\b", description) and re.search(
        r"\b(?:attempt|coast phase|return and catch|launches starship)\b", title, re.I
    ):
        return True
    if re.search(r"(?im)^\s*Target\s+T0\s*:", description):
        return True
    return False


def parse_detailed_feed(data, feed):
    root = ET.fromstring(data)
    is_video = feed.get("type") == "youtube"
    base = parse_feed(data)
    out = []
    for it in base:
        it = dict(it)
        if is_video:
            desc = it.get("_media_description", "")
            if skip_video(it["title"], it.get("link", ""), desc):
                continue
            cleaned = clean_video_description(desc)
            if len(cleaned) < 120:
                continue
            it["title"] = re.sub(r"\s+", " ", re.sub(r"(?<!\w)#\w+", "", it["title"])).strip()
            it["summary"] = cleaned
            it["video"] = True
            it["match_text"] = it["title"] + " " + cleaned
        else:
            excerpt = article_excerpt(it.get("_full", ""))
            description = it.get("summary", "")
            it["match_text"] = it["title"] + " " + description
            if excerpt and (len(excerpt) > len(description) or not description):
                it["summary"] = excerpt
            it["video"] = False
        it.pop("_full", None)
        it.pop("_media_description", None)
        out.append(it)
    return out


def collect(section, cfg, now, offline, seen, report):
    neg = compile_keywords(cfg.get("negative_keywords", [])) if section.get("filter_negative") else None
    skip = [p.lower() for p in cfg.get("skip_title_patterns", [])]
    max_age = dt.timedelta(days=section.get("max_age_days", cfg.get("max_age_days", 21)))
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
            items = parse_detailed_feed(raw, feed) if section.get("detailed") else parse_feed(raw)
            status = f"ok ({len(items)} items)"
        except Exception as e:
            items = []
            status = f"FAILED: {e}"
        report.append({"section": section["id"], "name": name, "url": url, "status": status})
        kept = []
        dropped = 0
        useful_count = sum(1 for it in items if useful_summary(it["title"], it.get("summary", "")))
        if items and not section.get("keep_partial_feeds") and useful_count < max(1, len(items) / 2):
            report[-1]["status"] = "skipped (no summaries)"
            report[-1]["kept"] = 0
            report[-1]["filtered"] = len(items)
            per_feed.append([])
            continue
        for it in items:
            if not useful_summary(it["title"], it.get("summary", "")):
                dropped += 1
                continue
            tl = it["title"].lower()
            if any(p in tl for p in skip):
                dropped += 1
                continue
            if it["date"] and now - it["date"] > max_age:
                continue
            keywords = section.get("require_keywords")
            if keywords:
                pattern = r"(?<!\w)(?:" + "|".join(re.escape(k) for k in keywords) + r")(?!\w)"
                text = it.get("match_text", it["title"] + " " + it.get("summary", ""))
                matched = bool(re.search(pattern, text, re.I))
                related = section.get("related_keywords", [])
                if not matched and related:
                    related_pattern = r"(?<!\w)(?:" + "|".join(re.escape(k) for k in related) + r")(?!\w)"
                    title = it["title"]
                    matched = bool(re.search(related_pattern, title, re.I) and re.search(r"\bSpaceX\b", text, re.I))
                if not matched:
                    dropped += 1
                    continue
                # Primary stories must have a known publication date.
                if not it["date"]:
                    dropped += 1
                    continue
            if neg and neg.search(it["title"]):
                dropped += 1
                continue
            it = dict(it)
            it.pop("match_text", None)
            it["summary"] = detailed_summary(it["summary"]) if section.get("detailed") else summarize(it["summary"])
            it["source"] = name
            it["priority"] = bool(feed.get("priority"))
            kept.append(it)
        kept.sort(key=lambda x: x["date"] or dt.datetime.min.replace(tzinfo=dt.timezone.utc), reverse=True)
        report[-1]["kept"] = len(kept)
        report[-1]["filtered"] = dropped
        per_feed.append(kept[: max(section.get("max_per_feed", 3) * 3, 10)])

    if section.get("sort") == "newest":
        merged = [it for feed_items in per_feed for it in feed_items]
        epoch = dt.datetime.min.replace(tzinfo=dt.timezone.utc)
        merged.sort(key=lambda x: x["date"] or epoch, reverse=True)
        favourite = next((it for it in merged if it.get("priority")), None)
        if favourite is not None:
            merged.remove(favourite)
            merged.insert(0, favourite)
        chosen = []
        for it in merged:
            if any(duplicate_story(it, old) for old in chosen):
                continue
            chosen.append(it)
            seen.append(norm_title(it["title"]))
            if len(chosen) >= section.get("max_items", 12):
                break
        return chosen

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

/* 2. Private part (Deze week) */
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
.ev .en { flex: 1 1 0; min-width: 0; word-break: normal; overflow-wrap: break-word; hyphens: manual; }
.ev .el { font-style: italic; }
.none { font-style: italic; }
.more { font-style: italic; }

/* 4. News strip */
.news { display: block; visibility: visible; flex: 0 0 auto; min-height: min-content; border-top: 0.25vh solid #000; padding-top: 0.6vh; margin-top: 0.6vh; overflow: hidden; }
.news .col-title { margin-bottom: 0.4vh; }
.news-list { display: grid; overflow: hidden; }
.news-item { min-width: 0; overflow: hidden; display: flex; flex-direction: column; gap: 0.15em; }
.news-item h3 { font-weight: 700; line-height: 1.15; display: block; word-break: normal; overflow-wrap: break-word; color: #000; }
.news-item .summary { color: #000; font-family: "Noto Sans", "Liberation Sans", Arial, Helvetica, sans-serif; line-height: 1.3; overflow-wrap: break-word; }
.news-item .meta { color: #000; display: block; font-family: "Noto Sans", "Liberation Sans", Arial, Helvetica, sans-serif; text-transform: uppercase; letter-spacing: 0.05em; line-height: 1.3; flex: 0 0 auto; }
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
  .day-head { flex: 0 0 19vw; padding-right: 1vw; font-size: clamp(16px, 2.7vmin, 58px); line-height: 1.1; }
  .day-head .dd { display: block; font-weight: 400; font-size: clamp(13px, 2vmin, 44px); }
  .day-items { flex: 1 1 auto; min-width: 0; display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); column-gap: 2vw; align-content: start; }
  .day-items .ev:only-child { grid-column: 1 / -1; }
  .ev { display: flex; gap: 0.6em; font-size: clamp(15px, 2.6vmin, 56px); line-height: 1.18; padding: 0.15vh 0; align-items: baseline; }
  .ev .et { min-width: 3em; }
  .day.today { background: #000; color: #fff; padding-left: 0.8vw; padding-right: 0.8vw; }
  .day .none { font-size: clamp(14px, 1.7vmin, 36px); }
  .news { min-height: 36vh; justify-content: flex-start; display: flex; flex-direction: column; }
  .news-list { flex: 1 1 auto; grid-template-columns: minmax(0, 1fr); grid-auto-rows: minmax(min-content, 1fr); gap: 0; }
  .news-item { display: grid; grid-template-columns: minmax(0, 1fr) auto; align-content: center; column-gap: 2vw; row-gap: 0.35vh; padding: 0.75vh 0; }
  .news-item + .news-item { border-top: 1px solid #000; }
  .news-item h3 { grid-column: 1 / -1; grid-row: 2; font-size: clamp(18px, 2.25vmin, 46px); }
  .news-item .summary { grid-column: 1 / -1; grid-row: 3; font-size: clamp(16px, 1.9vmin, 39px); }
  .news-item .meta { grid-column: 1 / -1; grid-row: 1; align-self: baseline; font-size: clamp(12px, 1.25vmin, 26px); }
}

/* Landscape: 7 day columns */
@media (orientation: landscape) {
  .days { grid-template-columns: repeat(7, minmax(0, 1fr)); grid-template-rows: 1fr; }
  .day { flex-direction: column; padding: 0 0.7vw; border-left: 0.06vh solid #000; }
  .day:first-child { border-left: none; padding-left: 0; }
  .day-head { flex: 0 0 auto; border-bottom: 0.12vh solid #000; padding-bottom: 0.2vh; margin-bottom: 0.5vh; font-size: clamp(15px, 2.4vmin, 52px); }
  .day-head .dd { display: block; font-weight: 400; font-size: clamp(12px, 1.6vmin, 34px); }
  .day.today .day-head { background: #000; color: #fff; padding: 0.2vh 0.5vw; }
  .day-items { flex: 1 1 auto; min-height: 0; overflow: hidden; }
  .ev { font-size: clamp(13px, 2.1vmin, 46px); line-height: 1.16; margin-bottom: 0.9vh; padding-bottom: 0.4vh; border-bottom: 0.05vh solid #000; }
  .ev .et, .ev .en { display: block; }
  .day .none { font-size: clamp(12px, 1.5vmin, 32px); }
  .news { min-height: 32vh; display: flex; flex-direction: column; }
  .news-list { flex: 1 1 auto; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 0 2vw; padding: 0.4vh 0; }
  .news-item { gap: 0.4em; }
  .news-item h3 { font-size: clamp(17px, 2.05vmin, 42px); }
  .news-item .summary { font-size: clamp(16px, 1.8vmin, 38px); }
  .news-item .meta { margin-top: auto; font-size: clamp(12px, 1.2vmin, 26px); }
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
  .week { flex: 0 0 auto; overflow: visible; }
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
  .news { min-height: 0; display: block; overflow: visible; border-top: 3px solid #000; margin-top: 14px; padding-top: 12px; }
  .news-list { display: block; overflow: visible; padding: 0; }
  .news-item { display: flex; flex-direction: column; gap: 5px; overflow: visible; padding: 12px 0; border-bottom: 1px solid #000; }
  .news-item + .news-item { border-left: 0; border-top: 0; padding-left: 0; }
  .news-item:last-child { border-bottom: 0; }
  .news-item h3 { display: block; -webkit-line-clamp: unset; overflow: visible; font-size: 20px; line-height: 1.2; margin-bottom: 2px; }
  .news-item .summary { font-size: 17px; line-height: 1.4; color: #000; }
  .news-item .meta { margin-top: 2px; font-size: 13px; }
  footer.foot { flex-direction: column; gap: 2px; font-size: 12px; margin-top: 12px; }
}
"""

JS = r"""
(function () {
  "use strict";
  var body = document.body;
  var DAYS = ["zondag", "maandag", "dinsdag", "woensdag", "donderdag", "vrijdag", "zaterdag"];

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

  var current = null;
  function renderAll() {
    if (!current) return;
    var now = new Date();
    renderWeek(current, now);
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
    meta = ("VIDEO · " if it.get("video") else "") + esc(it["source"])
    age = age_label(it["date"], now)
    if age:
        meta += " · " + esc(age)
    return (f'<article class="news-item"><h3>{esc(it["title"])}</h3>'
            f'<p class="summary">{esc(it["summary"])}</p>'
            f'<span class="meta">{meta}</span></article>')


def pick_news(sections, n=2):
    epoch = dt.datetime.min.replace(tzinfo=dt.timezone.utc)
    starship = sorted(sections.get("starship", {}).get("items", []),
                      key=lambda i: i["date"] or epoch, reverse=True)
    favourite = next((it for it in starship if it.get("priority")), None)
    if favourite is not None:
        starship.remove(favourite)
        starship.insert(0, favourite)
    tech = sorted(sections.get("tech", {}).get("items", []),
                  key=lambda i: i["date"] or epoch, reverse=True)
    out = []
    for kind, candidates in (("starship", starship), ("tech", tech)):
        for it in candidates:
            if len(out) >= n:
                return out
            if not useful_summary(it["title"], it.get("summary", "")):
                continue
            if any(duplicate_story(it, old) for old in out):
                continue
            chosen = dict(it)
            chosen["kind"] = kind
            out.append(chosen)
    return out


def render_html(cfg, sections, now_local, built_iso, blob=None):
    title = cfg.get("title", "De Muurkrant")
    loc = cfg["location"]["name"]
    news = pick_news(sections, 2)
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
        if section.get("fallback") and len(pick_news(sections, 2)) >= 2:
            items = []
        else:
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

    displayed = []
    for it in pick_news(sections, 2):
        entry = ser(it)
        entry["kind"] = it["kind"]
        displayed.append(entry)
    # data.json holds only public data (news). The agenda is never written here.
    data = {
        "built_at": now_utc.isoformat(),
        "built_at_local": now_local.isoformat(),
        "sections": {k: {"title": v["title"], "items": [ser(i) for i in v["items"]]} for k, v in sections.items()},
        "displayed": displayed,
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
