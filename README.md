# sportyhq_custom_component
A Home Assistant Custom Component for summary data from SportyHQ.

Provides sensors for your SportyHQ rating, rating confidence, matches YTD, and matches all-time, plus a calendar of your team and tournament matches.

## Why a session cookie instead of username/password?

SportyHQ's login page is protected by Cloudflare Bot Management and reCAPTCHA, which block automated credential-based logins. Authentication is instead handled by injecting a real browser session cookie.

## Installation

1. Copy the `sportyhq` folder into your `<config>/custom_components/` directory.
2. Restart Home Assistant.
3. Go to **Settings → Devices & Services → Add Integration** and search for **SportyHQ**.

## Getting your session cookie

1. Open Chrome or Firefox and log in to [sportyhq.com](https://www.sportyhq.com) — make sure to tick **Remember me**.
2. Open DevTools:
   - **Chrome**: F12 → **Application** tab → **Cookies** → `https://www.sportyhq.com`
   - **Firefox**: F12 → **Storage** tab → **Cookies** → `https://www.sportyhq.com`
3. Find the cookie named **`sportyhq_v10`** and copy its **Value**.
4. Paste that value into the **Session Cookie** field when prompted by the integration setup.

## Calendar

The integration provides a `calendar.sportyhq_calendar` entity containing the draw for the teams and tournaments you choose. **Nothing is included until you select it.**

1. Go to **Settings → Devices & Services → SportyHQ → Configure**.
2. Tick the teams and tournaments you want. The choices come from the **Quick Links** in your SportyHQ sidebar (use *Manage* there to add or remove entries).
3. Submit. The calendar refreshes hourly.

| Source | Event title | Length |
|---|---|---|
| League team | `Bondi 08 vs Bondi 09` (location = venue, description = league and division) | 2 hours |
| Tournament | `Dan Wheaton vs Ben Young (Men's C Grade, BWSC - Court 4)`, or `vs TBD` while the opponent isn't decided (location = court, description includes the score once played) | 30 minutes |

### New teams and tournaments

`binary_sensor.sportyhq_new_teams_or_tournaments` turns **on** when your SportyHQ Quick Links contain a team or tournament that you haven't ticked in Configure and haven't seen before. Its attributes list them (`new_teams`, `new_tournaments`, `count`), so you can use it in an automation or dashboard card, for example to send yourself a notification.

To clear it, open **Configure**, tick whatever you want in the calendar, and press **Submit**. Everything listed on that screen counts as seen, including anything you chose not to tick. The sensor turns on again only when something *new* appears later. Until the first Submit after installing this version, your existing unticked entries (such as Box competitions) will count as new. Tournaments that ended more than 30 days ago are never flagged.

### Notes

- SportyHQ only publishes a start time, so event lengths are fixed (see `LEAGUE_MATCH_MINUTES` / `TOURNAMENT_MATCH_MINUTES` in `const.py`). Times are interpreted in your Home Assistant time zone.
- League events include past rounds as well as upcoming ones.
- Tournament matches (played and upcoming) appear once SportyHQ has given them a time. Matches with no time yet are left out and appear as the draw is scheduled. Tournaments have one schedule page per grade, so the first refresh scans every grade to find the one(s) you're entered in. After that only your grade is fetched. If you aren't in any grade, the scan repeats daily. Your player name is taken from your SportyHQ profile.
- Box leagues have no fixtures, so selecting one adds no events.
- Finished items stop being polled, but stay selected and listed. Tournaments that ended more than 30 days ago are skipped (events already loaded stay until Home Assistant restarts). Teams with no draw, or whose newest match is over 60 days old, are re-checked once a day instead of hourly (their existing events stay on the calendar). Thresholds are in `const.py`.

## Refreshing an expired cookie

If SportyHQ rejects the stored cookie, Home Assistant marks the integration as needing attention (**Settings → Devices & Services → SportyHQ → Reconfigure/Re-authenticate**). Paste a fresh cookie value there. You can also paste one any time via **Configure**. If a cookie saved through Configure is rejected, the one from initial setup is tried before giving up, and a warning in the log says which was used. With "Remember me" ticked the cookie typically stays valid for several weeks.
