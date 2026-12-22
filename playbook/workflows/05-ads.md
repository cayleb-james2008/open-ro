---
type: workflow
status: active
updated: 2026-12-22
---

# Ads and store art
Skills: `ads-optimizer`, `launch-loop`, `anime-art-forge`.

## Money and spending
1. The owner approves publishing a campaign and any Robux spend; tell him the exact amount first. Never enter a code that authorizes spending. Cap 1,000 Robux unless he says otherwise.
2. owner(2026-12-15): "new games + new small ad budget until one of the games picks up, then we go all in on more ads + stronger updates". No new money into Untitled Anime Card Game for now.
3. Before spending: the game has a custom thumbnail and a gameplay video, the first five minutes hold up in play, and every claim on a thumbnail matches the game's real odds.
4. Read Ads Manager daily, pause losers, log each decision in `state/<game>.md` ([ads-optimizer](../../skills/openro-quality/ads-optimizer/SKILL.md), `docs/ADS-OPTIMIZER.md`). Trust a click-through rate only after 1,000 impressions and start the next batch from what won. Every game saves its picture numbers daily from launch and reads them as one page ([47](47-art-testing.md), `roblox_art_stats.py`).

A custom thumbnail is also required for Home: games with only the default one get no homepage recommendations ([Roblox, 19 Oct 2026](https://devforum.roblox.com/t/4945086); 16:9, ideally 1920x1080, up to five).

## What each game ships
- **Store art and ad set: 2+2+2**, six `1920x1080` images and a `512x512` icon. owner(2026-12-13): "6 ad graphics per game, 2 using our poster method we used for untitled anime card game (Except for the sukuna thumbnail art, that ones mid), 2 that are copies of the same style thumbnails/ads the original reference game had, and 2 fresh concepts based on whatever you think will work best, this is how i expect all games to get there ad graphics, and thumbnail graphics." Asked again, owner(2026-12-16): "copying the exact composition and feel of snipe for animals is a good idea, but this is way too similair, we need a different layout/you gotta use my 2/2/2 thumbnail art strat + iterate on this profile picture."
  1. 2 movie-poster images, a fresh poster each (next section). owner(2026-12-16), after seeing a set: "do make 2 custom poster ones".
  2. 2 in the reference game's thumbnail style: its feel and click grammar, a clearly different layout (the 16 Dec words replace "copies").
  3. 2 fresh concepts.
- **No stretching**: packs, items and characters keep their real proportions. owner(2026-12-16): "I like all the ones you made so they just need some fixing in terms of stretched res". Keep the images he likes and fix them.
- Per major update after launch: **2 new `1920x1080` thumbnails** tied to that update and **1 new `512x512` icon**. owner(2026-12-15): "for each major update made start doing 2 new peices of thumbnail art per update relevant to it, + changing the icon to fit the new update, new art". Archive the old icon.
- The old four-ad batch (two poster swaps plus two copies of reference ads) is retired. His 16 Dec ask for 2+2+2 is newer and replaces the 15 Dec line "thumbnails are original concepts, each from a poster reference" for the six-image set: only the two poster images need a poster. Update thumbnails still start from one.
- Video ads follow the references he sends, "from music, to visuals, to pacing, stylization, fonts, spacing", set in our game's world (owner, 16 Dec; [game taste](../rules/game-taste.md)).

## Poster reference (one new poster per poster-method or update image)
- owner(2026-12-15): "Every single batch gets a new thumbnail poster per image."
- Search only the generic words `movie poster` on the owner's signed-in Pinterest, in a quiet background tab (`scripts/cdp_quiet_tab.py`). Never a film title. owner(2026-12-15): "you're just supposed to look up movie posters because Pinterest autoadapts to my taste".
- Before use: `python3 scripts/poster_dedupe_check.py check --search-query "movie poster" --pin-url <url> --poster-file <poster.jpg>` (fails on any reused pin, image or title, also within the batch). After approval: `poster_dedupe_check.py record`.
- Pick with taste: clean, iconic compositions that suit key art. Keep the poster's texture, palette, light, empty space and title type; swap the subject and setting.
- Icons start from a fresh poster too, plus the reference game's own icon (owner, 14 Dec), saved with its URL under `art/references/competitors/`.

| Game | Reference game whose icon to attach |
|---|---|
| Steal and Smith | the leaders named in its [preset](../presets/steal-and-smith.md) |
| Anime Pixel X | Anime Pixel Legends first, then Anime Card Clash |
| Untitled Anime Card Game | Anime Crusaders X (inferred from the game's UI notes; not the owner's words) |

## Making the image
- ChatGPT image generation first (`chatgpt-image-gen`). When its quota is out, use Nano Banana 3 with more references and a stricter review (owner, 16 Dec: "I don't want production to stop"; replaces 15 Dec "Get off Nano Banana"; [fallback](02-art-pipeline.md)).
- Every character is a **blocky Roblox R6/R15 character** in all ads, thumbnails, icons and short videos, for every game, including ones whose in-game art is pixel or illustrated (owner, 15 Dec).
- Every game: real, named IP characters and places only — anime, superheroes, fiction, memes (owner, 16 Dec, [ART-018](../../decisions/ART-018-real-ip-always.md)) — a massive variety of different recognizable IPs people love in variety games, everything on the niche's IP branding in niche games. Each with stylized fan art attached (saved under `art/references/pinterest/` with pin URL and hash). No generic, invented or public-domain stand-in characters. No 3D dice.
- Attach: the poster, a Studio screenshot of our own character, the fan art, and a top thumbnail from the same niche for style. When matching an attached style, ask for that style and add no style adjectives.
- One readable idea per image. Fix a good one with an edit pass instead of starting over; when he asks for a redo, regenerate from scratch with the old image not attached (owner, 16 Dec; [game taste](../rules/game-taste.md)).
- Before showing or launching: full-size review, a `150px` check for icons, compare beside references (`scripts/bar_check.py`), content safety. Reject glossy plastic 3D, unreadable text, broken faces and weak framing. Never ship a weak image live.
- Validate the full launch package before release or live-ops spend: `python3 scripts/launch_package_gate.py audit --game-root <game> --json` (checks `512x512` icon, `6` `2+2+2` `1920x1080` graphics, `150px` legibility, `scripts/poster_dedupe_check.py` compliance, content-safety receipts, numeric claim truth, `scripts/gameplay_video.py` `>= 18` unique FPS / `<= 30 MB` silent preview, and `listing.json` `iconTest` + `homeThumbnails`). For batch image generation, route through `scripts/nb_batch_adapter.py` (ChatGPT primary, Nano Banana 3 batch queue fallback with manifest tracking).
- Store descriptions and ad copy say "Community Server", never "Discord".

## Video and pacing
owner(2026-12-09): "copy the pacing of the ad anime pixel legends had ... i just dont want the intro on that preview video because people have clicked of by the time there done waiting."
- No intro card or logo build: the first frame is real gameplay.
- Open on the rarest pull or strongest clash, show the loop, end on an ultimate or rare hit.
- Hover previews follow the same rule; Home gameplay videos follow [09](09-gameplay-video.md). Sponsored campaigns carry the game's uploaded gameplay video, so upload it before spending and check the campaign shows it.

## New game at 16+ (learned 14 Dec)
- Check Creator Hub > Publish Settings > Manage Audience first. A game is 16+ only until it has enough highly engaged players, and signed-out search does not return it.
- The Ads Manager goal "Roblox Kids and Select" targets the players who count toward that number; a plain Plays campaign does not. Goal and audience cannot be edited after publishing.
- Ads Manager's campaign forecaster shows what a budget buys for this game. On one new 16+ anime game, plays stopped growing as the budget rose, so read the forecast before paying more.
- Plays from ads do not count in Home ranking, which uses only players who arrived from Home ([discovery](https://create.roblox.com/docs/discovery)). Ads get a game seen; they do not replace retention.
