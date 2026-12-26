# Boox Note Max setup: wall newspaper

Goal: the Onyx Boox Note Max hangs on the wall and always shows
https://fpreworxs.github.io/wall-newspaper/ full-screen in Fully Kiosk Browser.

Menu names below come from the BOOX Help Center and the Fully Kiosk documentation
(checked December 2026). Firmware versions differ, so if a menu is somewhere else on
your device, the note says so.

## 1. First start and Wi-Fi

1. Charge the Note Max and turn it on. Pick language and region.
2. Connect to your home Wi-Fi when the setup asks for it. Later you can change it in the
   system settings under Wi-Fi (the exact menu name can differ per firmware).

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
| Web Content Settings | **Start URL** | `https://fpreworxs.github.io/wall-newspaper/` |
| Device Management | **Keep Screen On** | on |
| Device Management | **Launch on Boot** | on |
| Device Management | **Force Screen Orientation** | Portrait, or Landscape if you hang it sideways |
| Web Auto Reload | **Auto Reload on Idle** | e.g. 1800 (seconds). Reloads after 30 min without touches |
| Web Auto Reload | **Auto Reload after Page Error** | e.g. 60 (seconds), so it retries when Wi-Fi drops |
| Web Auto Reload | **Auto Reload on Network Reconnect** | on |
| Toolbars and Appearance | **Show Status Bar**, **Show Navigation Bar**, **Show Action Bar**, **Show Address Bar** | off (fullscreen) |

Notes:

- The page itself also reloads every 30 minutes (`<meta http-equiv="refresh" content="1800">`),
  so even without Fully's auto reload it picks up new editions.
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
  reload. With three updates a day and a reload every 30 minutes, ghosting should stay small in
  HD Mode. If you see faint leftovers, lower the Full Refresh Frequency or tap Full Refresh.

## 6. Orientation on the wall

- Boox: **Control Center > Rotate**, then pick the orientation under **Manual rotation**.
- Also set Fully's **Force Screen Orientation** to the same orientation so it doesn't flip.

## 7. Optional: privacy and fewer distractions

- Don't sign in to a BOOX account if you don't need cloud sync.
- In Android app settings you can deny Fully permissions it doesn't need (camera, microphone,
  location). The newspaper page doesn't use any of them.
- Turn off notifications for other apps so nothing pops up over the page.

## 8. Mount and check

1. Start Fully, check the newspaper fills the screen with no bars.
2. Restart the Note Max once and check that Fully opens the newspaper by itself.
3. Leave it for a day and check that it doesn't sleep and that "Bijgewerkt" changes after
   06:00, 12:00 and 17:00.
