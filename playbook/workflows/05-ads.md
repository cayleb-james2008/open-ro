---
type: workflow
status: active
updated: 2026-12-15
---

# Ads
Skills: `ads-optimizer`, `launch-loop`, `anime-art-forge`.
1. Spend cap is 1,000 Robux unless the owner says otherwise. The owner approves publishing a campaign and any Robux spend. Never enter a code that authorizes spending.
2. Gate on the thumbnail first (CTR, A/B) using the thumbnail recipe in `02-art-pipeline`.
3. Read plays from Ads Manager daily, pause losers, log each decision in `state/<game>.md`. Details in `skills/openro-quality/ads-optimizer/SKILL.md` and `docs/ADS-OPTIMIZER.md`.

## New game at 16+: read these before spending (learned 2026-12-14)
- Open Creator Hub > Publish Settings > Manage Audience first. Until the game has its highly engaged players it is 16+ only, and signed-out search does not return it.
- Ads Manager has a "Roblox Kids and Select" goal that targets the players who count toward that number. A plain Plays campaign does not aim at them. Goal and audience cannot be edited after publishing.
- Ads Manager > Campaign forecaster gives the plays a budget can buy for this game. On 2026-12-14 one new 16+ anime game read 18-38 plays/day at 2.40 and stopped growing at 113-148/day above 50, so more money did not buy more plays.
- Before launch, check every claim written on a thumbnail against the game's real odds.

## Creative pacing (owner direction, 2026-12-09)
Owner's words: "copy the pacing of the ad anime pixel legends had ... i just dont want the intro on that preview video because people have clicked of by the time there done waiting."
- No intro card: the first frame is real gameplay, never a title or logo build.
- Beat order: the rarest pull or strongest combat clash first, then the other gameplay beats, and the last frame is an ultimate effect or a rare hit, not a logo card.
- Hover preview videos for the game tile follow the same rule: actual gameplay, ending on the ultimate/rare moment that entices the click.
- Roblox Home gameplay videos keep their own rules in `09-gameplay-video.md`.
- **Sponsored now carries the gameplay video.** Roblox Sponsored campaigns automatically include the experience's uploaded gameplay video alongside the ad thumbnails, so the day-0 no-intro hover preview (first frame real combat -> core loop -> ultimate/rare climax, per `09-gameplay-video.md`) is a launch multiplier, not an optional extra. Ship and upload it before spending on Sponsored; check in Ads Manager / Creator Hub that the campaign is actually carrying the video.

## Poster thumbnails (owner, 2026-12-14)
owner(2026-12-14): "So use different posters. You're using the same posters that we've already used for other past thumbnail art. I want a fresh poster for each thumbnail art." and "take original Pinterest poster references, and then you also add the anime character references ... make the nice thumbnail".
- Inputs per image: one original poster reference, the base Roblox model sheet, the character's fan art. The poster style wins; the character is drawn as the Roblox version.
- **ONLY search the generic query `movie poster` on Cayleb's signed-in Pinterest (owner, 2026-12-14 & 2026-12-15):** `"I also said in my last session you're not supposed to look up specific movie posters, you're supposed to just look up movie posters because Pinterest autoadapts to my taste and will bring up the most creatively pleasant ones according to what I think is good looking. You're fucking this up, man. Turn it around."` NEVER search Pinterest for a specific film title (`"John Wick"`, `"Spider-Verse"`, `"Dune"`, etc.) — open Cayleb's signed-in Pinterest in a quiet background tab (`cdp_quiet_tab.py`) and search ONLY generic `movie poster` so his taste algorithm picks the posters.
- A fresh poster for every thumbnail — **NEVER reuse ANY poster across batches or games (ZERO-REUSE HARD GATE, owner 2026-12-15).** Every single thumbnail in every 2-thumbnail batch MUST use a brand-new, never-before-used Pinterest poster pin + image verified fail-closed via `python3 scripts/poster_dedupe_check.py check --search-query "movie poster" --pin-url <url> --poster-file <poster.jpg>` against `~/Work/vault/references/used-thumbnail-posters.json` (and `references/used-posters.md`), then recorded via `poster_dedupe_check.py record` once approved. Both specific-film `--search-query` values and intra-batch duplicates fail exit `1`.
- **100% ChatGPT Image Gen for store art, icons, and UACG cards — ZERO Nano Banana (owner, 2026-12-15):** `"Get off Nano Banana. It is worse than ChatGPT in stylization and everything really."` Generate all thumbnails, game icons, UI icons, and illustrated cards exclusively via `chatgpt-imagegen` (using `cdp_quiet_tab.py` silent background tabs; if ChatGPT quota is temporarily out, stage brand-new unused Pinterest refs + `art_hotswap_manifest.json` and wait for quota reset rather than shipping Nano Banana art).
- **Icons also take the reference game's own icon.** owner(2026-12-14): "the icons should also take reference from whatever the reference game was. so youd take the original profile game picture from the original reference game we built it off". Attach it beside the fresh poster; save it with its URL under `art/references/competitors/`. Seal's approved icon stays.

| Game | Reference game whose icon to attach |
|---|---|
| Fly Anime into Space | [Throw An Egg Into Space](https://www.roblox.com/games/128516664027669) |
| Seal an Anime | Snipe For Animals first (it started as a recreation of it); also [Throw Food For Animals](https://www.roblox.com/games/120219252362013), [Steal An Egg](https://www.roblox.com/games/107778070777162) |
| Anime Pixel X | Anime Pixel Legends first, then Anime Card Clash |
| Untitled Anime Card Game | Anime Crusaders X (inferred from the game's own "ACX" UI notes, claude 2026-12-14; not the owner's words) |
- Icons also start from a fresh movie poster, like every thumbnail; our older icons are a quality bar to compare against, not an input. owner(2026-12-14): "my intention wasnt for you to use our previous games as references for the profile pictures, you also have to pull movie posters for those"
- One readable idea per image; drop any concept that needs explaining.

## Thumbnail and ad art: original concepts, made the video's way (owner direction, 2026-12-14)
owner(2026-12-14): "I want to take away my 2-poster, 2-copy strat, but then for the couple that you generate and iterate on yourself and that are original, out of the thumbnails and the ad art, those should be made with this kind of workflow." (video: https://youtu.be/TbUPmX9HoVA)
- Deliver per game **2 original concepts** `1920x1080` (`ad05_fresh_a.png`, `ad06_fresh_b.png`) plus the **`512x512` game icon**. The movie-poster pair and the reference-copy pair (`ad01` to `ad04`) are retired for new work.
  1. Screenshot the thumbnails of games in our niche that have a few thousand players right now; save them with game URL and date under `art/references/competitors/`.
  2. The writing model turns them into a very detailed image prompt. It does not draw the image.
  3. The image model gets a reusable style board (Gemini Nano Banana Pro "style", or the same references attached each time): one top thumbnail for the style, a Studio screenshot of **our** character so it copies the real model, and the fan art of the character.
  4. One moment readable at thumbnail size: close or first-person action, a face that reacts, motion blur and speed streaks, blurred background, real blocky Roblox materials. Reject the glossy generic "3D render" look.
  5. Fix with an edit pass on the good one instead of starting over. New thumbnails build on earlier accepted ones.
  6. Compare beside the references (`scripts/bar_check.py`) before showing or launching. Trust a click-through rate only after 1,000 impressions, and start the next batch from what won.
- **ALL Marketing Art Uses Blocky Roblox-Esque Characters + 100% ChatGPT Image Gen + Zero-Reused-Poster Gate (owner, 2026-12-15):** `"The Synergy Rift, that's not even a fucking Roblox character. Even if our cards are more realistic in-game, having the Roblox-esque character would definitely be better for marketing across the board"` + `"Get off Nano Banana. It is worse than ChatGPT in stylization and everything really."`
  1. **Every game thumbnail, store icon, ad, and TikTok graphic across ALL games (including APX & UACG, while in-game cards/sprites keep their native style!)** MUST feature stylized **blocky Roblox-esque R6/R15 characters** so viewers instantly know it is a Roblox game.
  2. **Generic `movie poster` Pinterest search + brand-new unique poster + Roblox-esque characters + ChatGPT Image Gen (`chatgpt-imagegen` ONLY):** search ONLY generic `movie poster` on Cayleb's signed-in Pinterest (`cdp_quiet_tab.py`, never specific film titles!), verify every candidate poster passes `python3 scripts/poster_dedupe_check.py check --search-query "movie poster"` (`exit 0`, zero reuse globally or intra-batch), attach the brand-new poster + Roblox R6/R15 character ref + real anime fanart ref, and generate exclusively via **`chatgpt-imagegen`** (ZERO Nano Banana — wait for ChatGPT quota reset with `art_hotswap_manifest.json` staged if temporarily out). Record newly used posters via `poster_dedupe_check.py record`.
  3. **If `Omni 1.2` video generation renders Roblox-esque keyframes/clips:** attach top-charting Roblox GFX refs (`vault/references/roblox-icon-style/` + `vault/projects/next-game-pictures/charting-thumbnails-20261214.jpg`), prompt explicitly for glossy beveled `SmoothPlastic` (`2x2x1` torso, `1x2x1` limbs, `1.2x1.2x1.2` rounded barrel head, expressive 2D Roblox anime face decal), dramatic low wide-angle lighting + bloom aura, positive-only descriptions. Never ship sub-bar store art live.
- **ZERO Generic/Stereotypical Anime Characters & Stylized Pinterest Fanart Lock (Mandatory Across ALL Ads & Icons):** owner(2026-12-13): `"Also remove the stereotypical/generic anime characters form ALL THUMBNAIL ART. ITS NOT ALLOWED. Only Real IP Characters. attach stylized references of the characters you want to be included from pinterest fanart."` EVERY character in ALL thumbnails, ads, and game icons MUST be an **unmistakable Real IP Anime Character** grounded by **stylized Pinterest fanart `--ref-image` inputs** saved under `art/references/pinterest/` with pin URL + sha256 manifest (ZERO generic knights, paladins, or invented warriors). **ZERO 3D dice in ads** — use glowing pixel-art Gold & Diamond Multiplier Cards (`×6`, `×10`, `×12`) + Seal Capsule / Cosmic Egg. Every ad MUST strictly preserve **that target game's own native character art style** — e.g., crisp **2D anime pixel-art sprites** for pixel games like Anime Pixel X, and **blocky Roblox R15+UGC** characters for 3D R15 games like Fly/Seal. Always pass **BOTH** the fresh Pinterest reference AND a native game character asset/screenshot as `--ref-image` inputs.
- Review every ad contact sheet at full size before launch; regenerate any illegible text, bare torso, gore, wrong character style, or weak focal framing immediately.
- **Per-major-update art refresh (owner, 2026-12-15):** `"Now for each major update made start doing 2 new peices of thumbnail art per update relevant to it, + changing the icon to fit the new update, new art"`. On every major update, ship **2 new update-relevant `1920x1080` thumbnails** + **1 new update-themed `512x512` game icon** featuring blocky Roblox-esque characters matching the niche-leader icon style (`vault/references/roblox-icon-style/`), generated exclusively via **`chatgpt-imagegen`** (ZERO Nano Banana) with brand-new unused Pinterest poster refs verified via `poster_dedupe_check.py`, `150px` readability check, fresh content-safety receipts, and old icon archived (never Qwen Image 2.1 for illustrated cards/icons).
- Never write the word `"Discord"` in Roblox Store descriptions or ad copy — always use `"Community Server"`.
