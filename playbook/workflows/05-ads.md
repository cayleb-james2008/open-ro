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
- Deliver **6 `1920x1080` ad/thumbnail PNGs** (`ad01_poster_a.png`, `ad02_poster_b.png`, `ad03_ref_a.png`, `ad04_ref_b.png`, `ad05_fresh_a.png`, `ad06_fresh_b.png`) plus a crisp **`512x512` game icon**:
  1. **2 UACG Poster-Method Ads (`ad01`, `ad02`):** Style-locked to the proven Untitled Anime Card Game posters (`memento_card`, `akira_shibuya`, `ensemble_bear`, `ascension_truman`, `roster_crt`). **Explicitly ban** the mid torn-paper Sukuna thumbnail pattern (`thumb_04`).
  2. **2 Reference-Game Style Ads (`ad03`, `ad04`):** Replicate the top-charting reference simulator's proven high-CTR thumbnail grammar (giant glowing rarity/multiplier callouts, bold high-contrast focal hero/scene, clean subject separation).
  3. **2 Fresh High-CTR Concepts (`ad05`, `ad06`):** Original dramatic compositions engineered specifically for Roblox discovery click-through.
- Review every 6-ad contact sheet at full size before launch; regenerate any illegible text, bare torso, gore, or weak focal framing immediately.
- Never write the word `"Discord"` in Roblox Store descriptions or ad copy — always use `"Community Server"`.
