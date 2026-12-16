---
type: workflow
status: active
updated: 2026-12-16
---

# Launch today: idea to public in one run
Skills: `launch-loop`, `monetization-and-pages`.
proposed(claude, 2026-12-16): the order is a suggestion. Roblox facts carry their source (checked 16 Dec 2026); owner rules are in [standing rules](../rules/standing-rules.md).

Needs the owner's yes: prices, the first public release, spending (fee, ads), Discord posts.

## What tonight can and cannot reach
A new game opens to **age-checked players 16 and older** ([release requirements](https://create.roblox.com/docs/production/publishing/publish-games-and-places#release-requirements)). Under-16 audiences (Kids and Select) need, on top of the whole questionnaire with a Minimal, Mild or Moderate rating: an age or ID check, 2-step verification, either 2 months of Plus or Premium or a refundable 1,000 Robux fee per game, and then 100 highly engaged players within 60 days ([Kids and Select](https://create.roblox.com/docs/production/publishing/kids-and-select)). So plan launch day marketing (TikTok, Discord, ads) at 16+, and make the first five minutes good enough to earn those 100.

Other limits: 5 never-released games may go public per day; genre changes once every 30 days.

## The run
1. **Pick.** What is charting and what is breaking out, then how crowded the idea is:
   ```sh
   python3 scripts/roblox_charts.py snapshot                      # games under 45 days old, by players now
   python3 scripts/roblox_charts.py competitors "steal anime"     # named matches, their players, how new
   ```
   Write the player, the reference game and the novel mechanic into the state note ([07](07-launch-loop.md)).
2. **Repo, place, bot folder.**
   ```sh
   python3 scripts/factory.py scaffold ~/Desktop/Open-Ro/games/<slug> --name "<Name>" --register
   python3 scripts/roblox_new_experience.py "<Name>" --group 346985076 --key <slug>_key   # private
   ```
   Add the printed `universeId`, `placeId` and `"groupId": 346985076` to the game's entry in [games.json](../games.json).
3. **Community server, early**, because its invite goes on the game page:
   ```sh
   python3 scripts/discord_new_game.py <slug> --name "<Name>"      # then the four clicks it prints
   ```
4. **Build** ([38](38-core-loop-design.md), [36](36-server-authority-and-saves.md), [40](40-mobile-ui-and-performance.md)). Copy [the analytics module](../modules/analytics/) in with the first script ([39](39-analytics-and-onboarding.md)); events that are not in the launch build are data you never get.
5. **Store** ([37](37-monetization.md)). Write `products.json`, show the owner the plan and prices, then create them and the ids the code reads:
   ```sh
   python3 scripts/roblox_products.py plan  products.json
   python3 scripts/roblox_products.py apply products.json --yes --luau src/shared/ProductIds.luau
   ```
6. **Art**: a 512x512 icon and the 2+2+2 set of 1920x1080 thumbnails ([05](05-ads.md), up to ten allowed); content depth and event framing per [game taste](../rules/game-taste.md); a gameplay video ([09](09-gameplay-video.md)).
7. **Game page.** Write `listing.json` (name, description, serverSize, studioApiAccess, icon, thumbnails, socialLink):
   ```sh
   python3 scripts/roblox_listing.py plan  listing.json --asset-key opencloud_api_key_chrono
   python3 scripts/roblox_listing.py apply listing.json --yes --asset-key opencloud_api_key_chrono
   ```
   Never write "Discord" in the description; Roblox turns the whole text into `####`.
8. **Prove it** ([35](35-release.md)): `factory.py gate <slug> --full`, Studio playtest, player panel. Then publish the build to the still-private place: `python3 scripts/game_run.py <slug> --publish`.
9. **The person's steps** (checklist below).
10. **Open it.** `python3 scripts/roblox_listing.py status <universeId>` shows what still blocks. With the owner's yes: `python3 scripts/roblox_listing.py public <universeId> --yes`, or Creator Hub > Audience > Manage access.
    Once it is public, start the icon and thumbnail tests ([47](47-art-testing.md)).
11. **Measure tonight.** Creator Hub > Analytics > Funnel, Economy or Custom > **View Events** shows events within minutes; charts take about a day ([event types](https://create.roblox.com/docs/production/analytics/event-types)). `python3 scripts/roblox_analytics_key.py "<Name>"` once, then `roblox_analytics.py <slug>`.
12. **Bring players**: short videos with a code per video ([12](12-short-form-and-attribution.md)), server posts ([06](06-discord.md)), ads after the first five minutes hold ([05](05-ads.md)). List the codes in `AnalyticsList.codes` so arrivals are counted by code.

## Only a person (or the signed-in browser by hand)
| Step | Where | What to press |
|---|---|---|
| Maturity questionnaire (no API) | Creator Hub > game > Publish settings > Content ratings | **Get a rating**, answer for the most extreme thing a player can see, **Send**. Paid random items, violence and user chat are asked about. |
| Genre and subgenre (no API) | Publish settings > Game Details | pick once, **Save Changes** (locked for 30 days) |
| Age or ID check, 2-step verification (once per account) | account settings | needed for any release; ID and 2-step for under-16 audiences |
| Under-16 fee, if the owner wants it | Audience > Reach > Refundable publishing fee | **Pay** (1,000 Robux, refundable) |
| Social link, if no key with `universe:write` | Engagement > Social Links | type Discord, the permanent invite, title "Community Server", **Save** |
| Community server | Discord | **+ > Create My Own**, then **Authorize** on the Open-Ro card, then make a never-expiring invite |
| Prices, first public release, ad budget | chat | say yes |

## Keys and routes
- `roblox_products.py` and `roblox_listing.py` use the signed-in browser, so a new game needs no new key for passes, products, name, description, server size or going public.
- Icon and thumbnails use Open Cloud. `opencloud_api_key_chrono` may write assets for HarmonyGames (read from Roblox 16 Dec; the upload itself has not been run yet).
- To drive the store by key instead, make one in Creator Hub with `game-pass` and `developer-product` read and write on the new game; `roblox_products.py scopes products.json --key-file <file>` says what a key is missing.
- `public` and the browser writes follow Roblox's own endpoints ([cloud reference](https://create.roblox.com/docs/cloud)) and have been tested against a stand-in, not yet on a real game. Read `status` after each.
