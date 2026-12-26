# Boox Note Max setup: wall newspaper

Goal: the Onyx Boox Note Max hangs on the wall and always shows the Muurkrant
full-screen in Fully Kiosk Browser.

The page address without a key shows weather and news, plus "Agenda vergrendeld".
The agenda and to-do list only appear when the page is opened with the private
start link, which ends in `#k=...`. That link is saved on the build computer in
`/workspace/muurkrant-private/boox-start-url.txt`. Keep it private: anyone who has
the link can read the agenda. Don't put it in the repo, in a shared document, or
in a chat with other people.

Menu names below come from the BOOX Help Center and the Fully Kiosk documentation
(checked December 2026). Firmware versions differ, so if a menu is somewhere else on
your device, the note says so.

## 1. First start and Wi-Fi

1. Charge the Note Max and turn it on. Pick language and region.
2. Connect to your home Wi-Fi when the setup asks for it. Later you can change it in the
   system settings under Wi-Fi (the exact menu name can differ per firmware).
   Optional: use the router's guest network, see "Privacy lockdown" below.

## 2. Install Fully Kiosk Browser

Two ways:

**A. Google Play (recommended, updates itself)**

1. Turn on Google Play. BOOX help for firmware 3.2 and newer:
   **Apps > App management > Enable Google Play > GSF ID**, then activate the Google account.
   BOOX says it can take 1 to 48 hours before you can sign in to Google Play.
   On older firmware (2.0.1 to 3.1) the path is **Settings > Apps > Enable Google Play > GSF ID**.
2. Open the Play Store, search for **Fully Kiosk Browser**, install it.

**B. APK from fully-kiosk.com (works right away, no Google account)**

1. In the Boox browser open https://www.fully-kiosk.com/docs/en/getting-started/downloads
   and download the **Fully Kiosk Browser** APK (Regular edition).
2. Open the downloaded file. Android will ask to allow installs from this source; allow it.
3. On Android 13, if you see **Restricted settings**, Fully's docs say: long-press the app icon,
   open App info, tap the three-dot menu and choose **Allow restricted settings**.

Fully Kiosk is free for the basics. Some options are marked PLUS (paid licence). None of the
settings below need PLUS, except where noted.

## 3. Fully Kiosk settings

Open Fully's settings menu. Fully opens it from a side menu inside the app; the exact gesture
is not described in the docs pages I checked, so try swiping in from the left edge.

| Where (Fully settings) | Setting | Value |
| --- | --- | --- |
| Web Content Settings | **Start URL** | the private link from `boox-start-url.txt` (starts with `https://fpreworxs.github.io/wall-newspaper/#k=`) |
| Device Management | **Keep Screen On** | on |
| Device Management | **Launch on Boot** | on |
| Device Management | **Force Screen Orientation** | Portrait, or Landscape if you hang it sideways |
| Web Auto Reload | **Auto Reload on Idle** | e.g. 1800 (seconds). Reloads after 30 min without touches |
| Web Auto Reload | **Auto Reload after Page Error** | e.g. 60 (seconds), so it retries when Wi-Fi drops |
| Web Auto Reload | **Auto Reload on Network Reconnect** | on |
| Toolbars and Appearance | **Show Status Bar**, **Show Navigation Bar**, **Show Action Bar**, **Show Address Bar** | off (fullscreen) |

Notes:

- Type or paste the whole private link, including `#k=` and everything after it.
  If the part after `#k=` is missing or wrong, the page shows "Agenda vergrendeld".
- The page itself reloads every 30 minutes (`<meta http-equiv="refresh" content="1800">`,
  plus a JavaScript `location.reload()` timer). The key stays in the address after a reload,
  and the page also remembers it for the current browser session.
- The layout switches between portrait and landscape automatically based on the screen shape.
  Portrait is the default design.
- Optional, paid: **Kiosk Mode** (PLUS) locks the device to Fully and also starts it on boot.
  Not needed for a wall display at home.

## 4. Boox power settings: never sleep

The screen is e-ink, so a static page uses almost no power, but the device must not go to sleep
or shut down, otherwise Wi-Fi and reloads stop.

- BOOX help (Sleep and Battery): advanced power settings, including **Auto Sleep** and
  **Auto Shutdown**, are under **Settings > Power**.
- BOOX help (Display Settings) also lists **Auto Sleep** and **Inactivity Shutdown** under
  **Settings > Display**.

Set both **Auto Sleep** and **Auto Shutdown / Inactivity Shutdown** to **Never** (or the longest
option). Check both places if you don't see them.

Keep the charger plugged in all the time. A short USB-C cable to a nearby socket is easiest.
E-ink only draws power when the picture changes, so this is gentle on the battery, but leaving a
lithium battery at 100% for months is not ideal. If the firmware has a charge limit option, use it.
I could not verify whether the Note Max has one.

## 5. Screen refresh and ghosting

- Refresh mode: open the **Control Center** (swipe down from the top right), tap **EinkWise**,
  and choose the refresh mode. BOOX lists **HD Mode** (default, "crispest texts with the least
  ghosting"), **Speed Mode** and **Regal Mode**. For a static newspaper use **HD Mode**.
  I did not find a mode called "Normal" in the current BOOX docs; older firmware used that name.
  The refresh mode can be set per app, so set it for Fully Kiosk Browser.
- Full refresh: BOOX can do a manual full refresh from the **Control Center > Full Refresh**
  button (also via the Navigation Ball, if enabled).
- **Settings > Display > Full Refresh Frequency** sets how often a full refresh happens.
- I did not find a documented Fully Kiosk setting that forces a Boox full refresh on every page
  reload. With several updates a day and a reload every 30 minutes, ghosting should stay small in
  HD Mode. If you see faint leftovers, lower the Full Refresh Frequency or tap Full Refresh.

## 6. Orientation on the wall

- Boox: **Control Center > Rotate**, then pick the orientation under **Manual rotation**.
- Also set Fully's **Force Screen Orientation** to the same orientation so it doesn't flip.

## 7. Privacy lockdown

The agenda is encrypted on the public page, but the tablet itself should also share as little
as possible.

**BOOX account and cloud**

- Don't sign in to an ONYX account. BOOX help: the account is under **Settings > ONYX Account**.
  Without an account, notes and reading data are not synced to the BOOX cloud.
- If you already signed in, sign out. BOOX documents account deletion
  (**Settings > tap your Profile > Account Security > Delete account**), but I could not find
  the sign-out menu name in the docs, so look for it on the same account page.
- Turn off cloud sync: in the Notes app, **Notes > hamburger menu > Sync Settings**, and turn off
  **Sync all notes to ONYX Account**. Don't use BooxDrop or Send2Boox (push.boox.com /
  eur.boox.com) on this device. I could not verify a single switch that turns off every BOOX
  cloud service.

**Network access per app**

- Leave network access on for Fully Kiosk Browser only. For every other app, block background
  data or network access.
- Android's per-app screen is usually **Settings > Apps > [app] > Mobile data & Wi-Fi**, with
  **Background data**. On BOOX this screen may be named differently or be missing; I could not
  verify the BOOX name.
- BOOX alternative: **Apps > hamburger menu > App Management > App Freeze**. BOOX says freezing
  "will prevent the app from any operation in the background". Freeze apps you don't use.
  Also check **Auto Start Settings** there and turn off auto-start for other apps.
- Don't freeze Fully Kiosk Browser, and don't freeze Android System WebView, which Fully uses
  to show pages.

**Analytics and usage statistics**

- BOOX says it does not collect personal information proactively; logs are only sent if you tick
  **Send Logs** when submitting feedback. Leave **Send Logs** unticked.
- I could not find a BOOX setting named "user experience improvement" or analytics in the docs.
  If you see one under Settings, turn it off.
- Fully Kiosk says it does not track users. Its **Daily Usage Statistics** (PLUS) are stored only
  on the device. Leave them off if you have PLUS.
- Fully sends an anonymous crash report if the app crashes; I found no setting to turn that off.

**Fully remote access**

- In Fully's **Remote Administration** settings, keep **Enable Remote Administration** off,
  and keep **Remote Admin from Fully Cloud** off. Don't add the device to Fully Cloud.
  Remote Administration is a PLUS feature, so in the free version it is off anyway.

**Network**

- Optional: connect the tablet to the router's guest network, so it can't reach other devices
  at home. It only needs internet access to fpreworxs.github.io.

**The page itself**

- The page makes no third-party requests: no external fonts, CDNs, analytics or images.
  It only loads its own HTML from GitHub Pages. Weather and news are fetched by GitHub when the
  page is built, not by the tablet.
- The key is only in the part of the link after `#`, which browsers never send to the server.
- GitHub Pages still sees normal web requests (IP address, time) for the page itself.

## 8. Mount and check

1. Start Fully, check the page fills the screen with no bars and shows "Deze week".
   If it says "Agenda vergrendeld", the Start URL is missing the `#k=` part or has a typo.
2. Restart the Note Max once and check that Fully opens the page by itself, still with the agenda.
3. Leave it for a day and check that it doesn't sleep and that "Bijgewerkt" changes after
   the scheduled updates.
