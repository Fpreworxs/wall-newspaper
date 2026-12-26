# De Muurkrant: wall newspaper for an e-ink display

A static, black-and-white newspaper page for an Onyx Boox Note Max (13.3", 3200x2400)
mounted on the wall and shown full-screen in Fully Kiosk Browser.

Live: https://fpreworxs.github.io/wall-newspaper/

- Masthead with the Dutch date and the time of the last update
- Weather for Middelburg from [Open-Meteo](https://open-meteo.com/): now, today high/low,
  rain chance, sunrise/sunset, next 3 days
- **Vooruitgang & techniek**: positive tech and progress news from RSS feeds
- **Zeeland**: local news from Omroep Zeeland

No JavaScript, no images, no cookies, no analytics. The page reloads itself every 30 minutes
(`<meta http-equiv="refresh" content="1800">`). Portrait and landscape are both supported
through CSS; portrait is the default design.

## How it updates

`.github/workflows/build.yml` runs `build.py` at 06:00, 12:00 and 17:00 Europe/Amsterdam
and on demand (Actions > Build wall newspaper > Run workflow). It commits the new
`index.html` and `data.json` to `main`, and GitHub Pages publishes them.

GitHub cron is in UTC and ignores daylight saving time, so the workflow schedules both
UTC offsets (04, 05, 10, 11, 15 and 16 UTC) and skips the runs that do not land on a target
hour in Amsterdam. GitHub can start scheduled runs late; the guard allows up to about an hour.

## Editing the feeds

Edit [`feeds.json`](feeds.json):

- `sections[].feeds`: name, RSS/Atom URL and language. Add or remove feeds here.
- `sections[].max_per_feed`: how many stories one feed may contribute.
- `negative_keywords`: headlines containing these words are dropped from sections with
  `"filter_negative": true` (the tech section). Words of 6+ letters also match the end of
  Dutch compounds, e.g. "nachtmerrie" matches "securitynachtmerrie".
- `skip_title_patterns`: headlines containing these are dropped everywhere in that check
  (job ads, software-update posts, reading lists).
- `max_age_days`: ignore older items.

A push that changes `feeds.json` or `build.py` rebuilds the page.

Build locally: `python3 build.py` (Python 3.9+, standard library only).

## Boox setup

See [SETUP-BOOX.md](SETUP-BOOX.md).

Weather data by Open-Meteo.com (CC BY 4.0). Headlines and summaries belong to their publishers.
