---
type: workflow
status: active
updated: 2026-12-16
---

# Art testing: which icon and thumbnail works best
Owner, 16 Dec: "We should setup a method for auto-rotating them or trying them all and figuring out which icon style/format works best". For any group game with a `listing.json`.

## What Roblox does itself (checked 16 Dec 2026)
| | Thumbnails | Icon |
|---|---|---|
| Built-in test | Yes: [personalization](https://create.roblox.com/docs/production/publishing/thumbnails#home-page-personalization), 2 to 5 on Home, best one per audience | None. [Still a feature request](https://devforum.roblox.com/t/3274267) |
| Set by API | [Thumbnail Personalization API](https://create.roblox.com/docs/cloud/reference/features/thumbnail-personalization) (scopes `universe.thumbnail:read`, `:write`) | [Update Asset on the place](https://create.roblox.com/docs/cloud/guides/experience-icons-and-thumbnails) (`asset:read`, `:write`) |
| Results by API | [Per thumbnail](https://create.roblox.com/docs/cloud/guides/analytics/metrics): impressions, qualified plays, qualified PTR, winning segments; hourly or daily, kept 30 days | Nothing per icon. Game-wide daily impression users and qualified-play users, by traffic source |
| Catch | Roblox [confirmed](https://devforum.roblox.com/t/4947121) on 23 Oct that some mobile impressions and plays were missing from per-thumbnail data; no fix seen | Days are UTC days, so an icon can only be compared day by day |

**Where the icon is seen.** Not on Home recommendations, and since March 2026 [not in Search](https://devforum.roblox.com/t/4525356) (both show 16:9; Search shows the first game-page thumbnail). It is on Charts, Continue and other small tiles. So an icon test says little for a game that is not on Charts: spend the first effort on thumbnails.

## Method
1. Put candidates in `listing.json`: `"iconTest"` (2+ square png) and `"homeThumbnails"` (2 to 5, 16:9, **under 3 MB**). Finished art only, passed by the [taste gate](44-taste-gate.md). Vary one idea per candidate (layout, character, palette) so a winner teaches a style.
2. `python3 scripts/roblox_art_test.py plan listing.json` checks them and prints the schedule. Sends nothing.
3. After the game is public and with the owner's yes:
   ```sh
   python3 scripts/roblox_art_test.py thumbnails listing.json --yes --thumbnail-key <key file>
   cp scripts/templates/openro-icon-rotate@.{service,timer} ~/.config/systemd/user/
   systemctl --user daemon-reload && systemctl --user enable --now openro-icon-rotate@<game folder>.timer
   ```
4. Weekly: `python3 scripts/roblox_art_test.py results listing.json`.
5. Thumbnails: keep them all active and replace the weakest with a new idea. Icon: when a winner is named, disable the timer, set it as `"icon"` in the listing, `roblox_listing.py apply`, and note what style won in the game's state file.

## Rules of the icon test
- One icon per whole UTC day. Each icon gets each weekday once every 7 x (number of icons) days, so **2 or 3 icons at a time**; 4 takes four weeks.
- Only days the log proves count: a late switch, a change by hand or a stopped timer drops the day, and the rotation makes it up. Results also leave out the newest 2 days.
- A winner needs every weekday for each icon, 1,000 impression users each, a lead too large for chance (stricter with more icons) and a higher median day. Otherwise it says why not.
- It is a time split, not a true A/B test: an update, ads or an event in the middle also moves the numbers. Do not change thumbnails, title or price during a round.
- Judged on Charts traffic by default; `--sources chart,continue` or `--sources all` widens it. Returning players (Continue) already know the game.
- Do not run `roblox_listing.py apply` for `icon` while the timer is on.

## Once per machine or game
- The analytics key needs the game: `roblox_analytics_key.py` ([39](39-analytics-and-onboarding.md)).
- The thumbnail key needs `universe.thumbnail` read and write on the game. The icon key needs asset read and write (`opencloud_api_key_chrono` for HarmonyGames).
- The log is `listing.arttest.jsonl` beside the listing: commit it with the game.
- Built and tested against a stand-in Roblox only; no icon or thumbnail has been sent yet. After the first real turn, open the game page and check the icon.
