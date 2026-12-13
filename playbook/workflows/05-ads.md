---
type: workflow
status: active
updated: 2026-12-13
---

# Ads
Skills: `ads-optimizer`, `launch-loop`, `anime-art-forge`.
1. Spend cap is 1,000 Robux unless the owner says otherwise. The owner approves publishing a campaign and any Robux spend. Never enter a code that authorizes spending.
2. Gate on the thumbnail first (CTR, A/B) using the thumbnail recipe in `02-art-pipeline`.
3. Read plays from Ads Manager daily, pause losers, log each decision in `state/<game>.md`. Details in `skills/openro-quality/ads-optimizer/SKILL.md` and `docs/ADS-OPTIMIZER.md`.

## Creative pacing (owner direction, 2026-12-09)
Owner's words: "copy the pacing of the ad anime pixel legends had ... i just dont want the intro on that preview video because people have clicked of by the time there done waiting."
- No intro card: the first frame is real gameplay, never a title or logo build.
- Beat order: the rarest pull or strongest combat clash first, then the other gameplay beats, and the last frame is an ultimate effect or a rare hit, not a logo card.
- Hover preview videos for the game tile follow the same rule: actual gameplay, ending on the ultimate/rare moment that entices the click.
- Roblox Home gameplay videos keep their own rules in `09-gameplay-video.md`.
- **Sponsored now carries the gameplay video.** Roblox Sponsored campaigns automatically include the experience's uploaded gameplay video alongside the ad thumbnails, so the day-0 no-intro hover preview (first frame real combat -> core loop -> ultimate/rare climax, per `09-gameplay-video.md`) is a launch multiplier, not an optional extra. Ship and upload it before spending on Sponsored; check in Ads Manager / Creator Hub that the campaign is actually carrying the video.

## `2+2+2` 6-Ad Graphic & Thumbnail Standard (owner direction, 2026-12-13)
owner(2026-12-13): "6 ad graphics per game, 2 using our poster method we used for untitled anime card game (Except for the sukuna thumbnail art, that ones mid), 2 that are copies of the same style thumbnails/ads the original reference game had, and 2 fresh concepts based on whatever you think will work best, this is how i expect all games to get there ad graphics, and thumbnail graphics."
owner(2026-12-13): "you gotta change the first 2 poster esc thumbnails/ads with original movie poster references from pinterest, 2 fresh ones + anime characters in the anime pixel character style, they should be still be there anime pixel character/whatever the character is for the game, except applied to the same method,."
- Deliver **6 `1920x1080` ad/thumbnail PNGs** (`ad01_poster_a.png`, `ad02_poster_b.png`, `ad03_ref_a.png`, `ad04_ref_b.png`, `ad05_fresh_a.png`, `ad06_fresh_b.png`) plus a crisp **`512x512` game icon**:
  1. **2 Fresh Pinterest Movie-Poster Ads (`ad01`, `ad02`):** MUST use **2 fresh original iconic movie poster references sourced from Pinterest** per game, saved under `art/references/pinterest/` with their pin URL and sha256 — **NEVER recycle old game posters from UACG or earlier games**, and explicitly ban the mid torn-paper Sukuna thumbnail pattern (`thumb_04`).
  2. **2 Reference-Game Style Ads (`ad03`, `ad04`):** Replicate the top-charting reference simulator's proven high-CTR thumbnail grammar (giant glowing rarity/multiplier callouts, bold high-contrast focal hero/scene, clean subject separation).
  3. **2 Fresh High-CTR Concepts (`ad05`, `ad06`):** Original dramatic compositions engineered specifically for Roblox discovery click-through.
- **ZERO Generic/Stereotypical Anime Characters & Stylized Pinterest Fanart Lock (Mandatory Across ALL Ads & Icons):** owner(2026-12-13): `"Also remove the stereotypical/generic anime characters form ALL THUMBNAIL ART. ITS NOT ALLOWED. Only Real IP Characters. attach stylized references of the characters you want to be included from pinterest fanart."` EVERY character in ALL thumbnails, ads, and game icons MUST be an **unmistakable Real IP Anime Character** grounded by **stylized Pinterest fanart `--ref-image` inputs** saved under `art/references/pinterest/` with pin URL + sha256 manifest (ZERO generic knights, paladins, or invented warriors). **ZERO 3D dice in ads** — use glowing pixel-art Gold & Diamond Multiplier Cards (`×6`, `×10`, `×12`) + Seal Capsule / Cosmic Egg. Every poster, reference-style, and fresh-concept ad MUST strictly preserve **that target game's own native character art style** — e.g., crisp **2D anime pixel-art sprites** for pixel games like Anime Pixel X, and **blocky Roblox R15+UGC** characters for 3D R15 games like Fly/Seal. Always pass **BOTH** the fresh Pinterest reference AND a native game character asset/screenshot as `--ref-image` inputs.
- Review every 6-ad contact sheet at full size before launch; regenerate any illegible text, bare torso, gore, wrong character style, or weak focal framing immediately.
- Never write the word `"Discord"` in Roblox Store descriptions or ad copy — always use `"Community Server"`.
