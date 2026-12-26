"""Agenda + to-do payload from an ICS calendar, encrypted with AES-256-GCM.

Privacy: nothing in this module prints event data. Callers must only log counts.
The ICS URL comes from OUTLOOK_ICS_URL (or OUTLOOK_ICS_FILE for local tests),
the key from MUURKRANT_KEY (base64url, 32 bytes).
"""
import base64
import datetime as dt
import json
import os
import urllib.request
from zoneinfo import ZoneInfo

AMS = ZoneInfo("Europe/Amsterdam")
DAYS_NL = ["maandag", "dinsdag", "woensdag", "donderdag", "vrijdag", "zaterdag", "zondag"]
DAYS_NL_SHORT = ["ma", "di", "wo", "do", "vr", "za", "zo"]
MONTHS_NL_SHORT = ["jan", "feb", "mrt", "apr", "mei", "jun", "jul", "aug", "sep", "okt", "nov", "dec"]

WINDOWS_TZ = {
    "W. Europe Standard Time": "Europe/Amsterdam",
    "Central Europe Standard Time": "Europe/Budapest",
    "Central European Standard Time": "Europe/Warsaw",
    "Romance Standard Time": "Europe/Paris",
    "GMT Standard Time": "Europe/London",
    "Greenwich Standard Time": "Atlantic/Reykjavik",
    "UTC": "UTC",
    "Eastern Standard Time": "America/New_York",
    "Pacific Standard Time": "America/Los_Angeles",
}


def b64u(b):
    return base64.urlsafe_b64encode(b).decode().rstrip("=")


def b64u_decode(s):
    s = s.strip()
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def load_key():
    k = os.environ.get("MUURKRANT_KEY", "").strip()
    if not k:
        return None
    raw = b64u_decode(k)
    if len(raw) != 32:
        raise ValueError("MUURKRANT_KEY must be 32 bytes (base64url)")
    return raw


def load_ics():
    """Return ICS bytes or None. Never raises with the URL in the message."""
    path = os.environ.get("OUTLOOK_ICS_FILE", "").strip()
    if path:
        with open(path, "rb") as f:
            return f.read()
    url = os.environ.get("OUTLOOK_ICS_URL", "").strip()
    if not url:
        return None
    if url.lower().startswith("webcal://"):
        url = "https://" + url[9:]
    req = urllib.request.Request(url, headers={"User-Agent": "wall-newspaper/1.0"})
    with urllib.request.urlopen(req, timeout=40) as r:
        return r.read()


def _tz_for(tzid):
    if not tzid:
        return AMS
    name = WINDOWS_TZ.get(tzid, tzid)
    try:
        return ZoneInfo(name)
    except Exception:
        return AMS


def _to_local(value, tzid_hint=None):
    """Return (aware datetime in Amsterdam, all_day_flag_if_date)."""
    if isinstance(value, dt.datetime):
        if value.tzinfo is None:
            value = value.replace(tzinfo=_tz_for(tzid_hint))
        return value.astimezone(AMS), False
    # date -> all day, midnight Amsterdam
    return dt.datetime(value.year, value.month, value.day, tzinfo=AMS), True


def _prop_tzid(comp, name):
    p = comp.get(name)
    if p is None:
        return None
    try:
        return p.params.get("TZID")
    except Exception:
        return None


def parse_events(ics_bytes, window_start, window_end):
    """Expand events (incl. recurrences) overlapping [window_start, window_end)."""
    import icalendar
    import recurring_ical_events

    cal = icalendar.Calendar.from_ical(ics_bytes)
    occurrences = recurring_ical_events.of(cal).between(window_start, window_end)
    events = []
    for comp in occurrences:
        if str(comp.get("STATUS", "")).upper() == "CANCELLED":
            continue
        ds = comp.get("DTSTART")
        if ds is None:
            continue
        start, all_day = _to_local(ds.dt, _prop_tzid(comp, "DTSTART"))
        if str(comp.get("X-MICROSOFT-CDO-ALLDAYEVENT", "")).upper() == "TRUE":
            all_day = True
        de = comp.get("DTEND")
        if de is not None:
            end, _ = _to_local(de.dt, _prop_tzid(comp, "DTEND"))
        elif comp.get("DURATION") is not None:
            end = start + comp.get("DURATION").dt
        else:
            end = start + (dt.timedelta(days=1) if all_day else dt.timedelta(0))
        if all_day and end <= start:
            end = start + dt.timedelta(days=1)
        title = str(comp.get("SUMMARY", "") or "").strip() or "(geen titel)"
        title = " ".join(title.split())
        location = " ".join(str(comp.get("LOCATION", "") or "").split())
        events.append({
            "start": start,
            "end": end,
            "all_day": all_day,
            "title": title,
            "location": location,
        })
    # de-duplicate identical occurrences
    seen = set()
    uniq = []
    for e in sorted(events, key=lambda e: (not e["all_day"], e["start"], e["title"])):
        k = (e["start"], e["end"], e["title"])
        if k in seen:
            continue
        seen.add(k)
        uniq.append(e)
    return uniq


def _day_label(d, today):
    if d == today:
        return "Vandaag"
    if d == today + dt.timedelta(days=1):
        return "Morgen"
    return f"{DAYS_NL[d.weekday()]} {d.day} {MONTHS_NL_SHORT[d.month - 1]}"


def build_payload(events, now_local, days=7, todo_days=4, max_todos=9):
    today = now_local.date()
    day_list = []
    for i in range(days):
        d = today + dt.timedelta(days=i)
        d_start = dt.datetime(d.year, d.month, d.day, tzinfo=AMS)
        d_end = d_start + dt.timedelta(days=1)
        items = []
        for e in events:
            if e["start"] < d_end and (e["end"] > d_start or (e["end"] == e["start"] and e["start"] >= d_start)):
                if e["all_day"]:
                    t = "hele dag"
                elif e["start"] < d_start:
                    t = "loopt door"
                else:
                    t = e["start"].strftime("%H:%M")
                items.append({
                    "t": t,
                    "end": e["end"].strftime("%H:%M") if (not e["all_day"] and e["end"] > e["start"] and e["end"] <= d_end and e["start"] >= d_start) else "",
                    "allDay": e["all_day"],
                    "title": e["title"],
                    "loc": e["location"],
                    "start": e["start"].isoformat(),
                })
        items.sort(key=lambda x: (not x["allDay"], x["start"]))
        day_list.append({
            "date": d.isoformat(),
            "dow": DAYS_NL_SHORT[d.weekday()],
            "num": d.day,
            "month": MONTHS_NL_SHORT[d.month - 1],
            "label": _day_label(d, today),
            "today": i == 0,
            "items": items,
        })

    horizon = dt.datetime.combine(today + dt.timedelta(days=todo_days), dt.time(0), tzinfo=AMS)
    todos = []
    for e in events:
        if e["all_day"]:
            # all-day items count until the end of their last day
            if e["end"] <= now_local.replace(hour=0, minute=0, second=0, microsecond=0):
                continue
        elif e["end"] <= now_local and e["end"] > e["start"]:
            continue
        elif e["end"] == e["start"] and e["start"] < now_local:
            continue
        if e["start"] >= horizon:
            continue
        todos.append({
            "start": e["start"].isoformat(),
            "end": e["end"].isoformat(),
            "allDay": e["all_day"],
            "title": e["title"],
            "loc": e["location"],
        })
    todos.sort(key=lambda x: (x["start"][:10], not x["allDay"], x["start"]))
    return {
        "v": 1,
        "built": now_local.isoformat(),
        "today": today.isoformat(),
        "days": day_list,
        "todos": todos[:max_todos],
        "todoTotal": len(todos),
    }


def encrypt_payload(payload, key):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    iv = os.urandom(12)
    pt = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    ct = AESGCM(key).encrypt(iv, pt, None)
    return {"v": 1, "alg": "A256GCM", "iv": b64u(iv), "ct": b64u(ct)}


def decrypt_blob(blob, key):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    pt = AESGCM(key).decrypt(b64u_decode(blob["iv"]), b64u_decode(blob["ct"]), None)
    return json.loads(pt.decode("utf-8"))


def extract_previous_blob(index_path):
    """Reuse the previously published ciphertext if the calendar cannot be fetched."""
    try:
        s = open(index_path, encoding="utf-8").read()
    except OSError:
        return None
    marker = '<script type="application/json" id="agenda-enc">'
    i = s.find(marker)
    if i < 0:
        return None
    j = s.find("</script>", i)
    try:
        blob = json.loads(s[i + len(marker):j])
    except Exception:
        return None
    if blob and blob.get("ct") and blob.get("iv"):
        return blob
    return None


def make_blob(now_local, previous_index_path):
    """Return (blob_or_None, status_string_without_private_data)."""
    try:
        key = load_key()
    except Exception as e:
        return None, f"agenda: bad key ({type(e).__name__})"
    if key is None:
        prev = extract_previous_blob(previous_index_path)
        return prev, "agenda: no key available; " + ("kept previous encrypted agenda" if prev else "no agenda embedded")
    try:
        ics = load_ics()
    except Exception as e:
        ics = None
        err = f"calendar fetch failed ({type(e).__name__}{' ' + str(getattr(e, 'code', '')) if getattr(e, 'code', '') else ''})"
    else:
        err = "no calendar configured"
    if ics is None:
        prev = extract_previous_blob(previous_index_path)
        return prev, f"agenda: {err}; " + ("kept previous encrypted agenda" if prev else "no agenda embedded")
    today = now_local.date()
    ws = dt.datetime(today.year, today.month, today.day, tzinfo=AMS) - dt.timedelta(days=1)
    we = ws + dt.timedelta(days=9)
    try:
        events = parse_events(ics, ws, we)
        payload = build_payload(events, now_local)
        blob = encrypt_payload(payload, key)
    except Exception as e:
        prev = extract_previous_blob(previous_index_path)
        return prev, f"agenda: parse/encrypt failed ({type(e).__name__}); " + ("kept previous encrypted agenda" if prev else "no agenda embedded")
    n_items = sum(len(d["items"]) for d in payload["days"])
    return blob, f"agenda: encrypted ok ({len(events)} occurrences in window, {n_items} day entries, {len(payload['todos'])} to-dos)"
