# De Muurkrant: wall display for an e-ink screen

A static, black-and-white page for an Onyx Boox Note Max (13.3", 3200x2400)
mounted on the wall and shown full-screen in Fully Kiosk Browser.

Live: https://fpreworxs.github.io/wall-newspaper/

Top to bottom:

1. Slim masthead with the Dutch date and the time of the last update
2. **Deze week**: today plus the next 6 days, with agenda items and times (all-day items marked "hele dag")
3. **Nieuws**: 2 detailed SpaceX Starship development updates from the last 14 days, from YouTube trackers (favouring What About It!?) and space news articles, filled up with positive tech/progress news when needed

Portrait and landscape are both supported through CSS; portrait is the default design.
On phones and other narrow screens (up to 700 px wide) the page stacks into one column and scrolls.
The page loads no external fonts, scripts, images or analytics.

## Privacy of the agenda

The repo and the page are public, so the agenda is never stored in plaintext.
`agenda.py` reads the Outlook calendar from the secret `OUTLOOK_ICS_URL`, builds the week
overview, and encrypts it with AES-256-GCM (random 12-byte IV) using the secret `MUURKRANT_KEY`.
Only the ciphertext and IV are embedded in `index.html`. `data.json` contains only news.

The browser decrypts it with the Web Crypto API when the URL has `#k=<base64url key>`.
The fragment is never sent to the server. Without the key, or with a wrong key, the page shows
"Agenda vergrendeld". The build logs only counts, never event titles or the calendar URL.

The private start link is kept outside the repo. Don't commit it.

Recurring events, exceptions, all-day events and time zones (including Outlook's
"W. Europe Standard Time") are handled with `icalendar` and `recurring-ical-events`;
times are shown in Europe/Amsterdam.

## How it updates

`.github/workflows/build.yml` runs `build.py` at 06:00, 12:00 and 17:00 Europe/Amsterdam, and
about every 2 hours in daytime (08, 10, 14, 16, 18, 20, 22), plus on demand
(Actions > Build wall newspaper > Run workflow). It commits the new `index.html` and `data.json`
to `main`, and GitHub Pages publishes them.

GitHub cron is in UTC and ignores daylight saving time, so the workflow runs hourly from 04 to
21 UTC and a guard step keeps the runs that land on a target hour in Amsterdam, or the hour after
if GitHub started late.

If the calendar can't be fetched, the previous encrypted agenda stays on the page.

## Editing the feeds

Edit [`feeds.json`](feeds.json):

- `sections[].feeds`: name, RSS/Atom URL and language.
- `negative_keywords`: headlines dropped from sections with `filter_negative` enabled.
- Items without a useful description are skipped; feeds where fewer than half of the items have useful descriptions are ignored.
- `skip_title_patterns`: headlines dropped, such as job ads and software-update posts.
- `max_age_days`: ignore older items.

Build locally (needs `icalendar`, `recurring-ical-events`, `cryptography`):

```
OUTLOOK_ICS_FILE=/path/to/calendar.ics MUURKRANT_KEY=... python3 build.py
```

## Boox setup

See [SETUP-BOOX.md](SETUP-BOOX.md).

Headlines and summaries belong to their publishers.
