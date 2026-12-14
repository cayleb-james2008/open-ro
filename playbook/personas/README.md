---
type: moc
status: active
updated: 2026-12-13
---

# Synthetic Player Personas ("Steal a ___" Niche)

We are not building for "everyone on Roblox." We are building to dominate one high-retention niche: the **"Steal a ___" / Anime Collector-Risk-Casino** loop (*Steal a Brainrot*, *Snipe for Animals*, *Steal an Egg*, *Fly Anime into Space*, *Seal an Anime*, *Anime Pixel X*).

## Niche Psychology: `Grind -> Risk -> Reward -> Flex/Revenge`

1. **Front-of-Base AFK Grind:** Players expect to stand right outside their own base pen, watch their character visibly animate (lifting weights, channeling aura/speed) on an evolving personal machine, and see numbers climb immediately without hiking across an empty map.
2. **High-Adrenaline Precision / Theft Risk:** Leaving the safe line — aiming down a canyon with real target lock-on, blasting off a launch pad into orbital rings, or sprinting into a guarded shrine to snatch a pre-sealed prize while dodging a patrolling boss — creates the heart-rate spike that keeps sessions alive.
3. **Variable-Ratio Casino Escalation (`[1 in ___]`):** Every catch must pay off with unmistakable dopamine: pixel-art Silver/Gold/Diamond Fate Cards flipping and multiplying (`×2 × ×5 × ×6 = ×60 LUCK!`), transforming the catch into a glowing Seal Capsule or Cosmic Egg that climbs an iterative `[1 in ___]` Evolution & Trait ladder with suspense pauses, swells, and rising chimes.
4. **Social Status, Flex & Index Mastery:** Returning to a lively base pen showcasing animated, cel-outlined, authentic real-anime units (never weird self-merch tees/plushies), filling clipped `Anime Index` silhouettes, and climbing populated 3D leaderboards.

## The 0–60s & 5-Minute Drop-Off Funnel

Roughly 45% of Roblox discovery players bounce in the first 30 seconds if:
- **Blocked `0s` spawn sightline:** an arch, pillar, gate, or loiter board blocks the view within `60 studs` of spawn, or the first glowing station takes `>15s` (`>240 studs`) to reach.
- Cluttered HUD panels, `>8`-word objectives, competing arrows, or game-title slop banners hide the core action or duplicate physical shops on the map.
- Mobile-unsafe UI breaks readability: drawn text `<12px`, tap targets `<44px`, or overlapping text/badges on compact viewports.
- Physical shops face backwards, have no animated shopkeeper, or lack bright step-on pads and plain overhead signs.
- Characters stand statically during AFK training, flights, or walking instead of playing crisp animations.
- VFX look flat, muddy-grey, or stamped (missing 3-tone dark-ink/body/white-core value stack or expanding-while-fading ground rings), combat/catches lack crisp hit-stop weight, camera shake jitters (`>0.45 studs` or uncapped 30 fps noise), or repetitive celebration cutscenes eat `>10%` of the play session.
- Cryptic dev jargon (`Direct-Seal`, `Grand Celestial Launch Dais`) or stray dev hotkeys (`Q`, `C`, `X`) hijack the experience.
- Iconic anime characters look off-model or wear fan-merch shirts/plushie backblings of themselves.

## Cross-Persona Quality Thresholds (from `fwjelaa-vault` & [22-object-modeling-and-vfx.md](../workflows/22-object-modeling-and-vfx.md))

Every blind persona playtest grades these measurable bars in addition to its archetype focus:
- **Sightline & FTUE Flow:** `0s` spawn-to-hero sightline (zero arches/pillars blocking the first `60 studs` ahead of spawn), `<15s` walk (`<=240 studs`) to the first glowing station, first reward `<60s`, strictly 1 active pointer, and **`<=8`-word objectives**.
- **VFX, Feel & Celebration Pacing:** 3-tone VFX value stack (saturated dark ink + element body + thin white core, untinted character silhouette), **expanding-while-fading ground rings** (never pop-in stamps), perceptible hit-stop weight (`>=66 ms` on Heavy hits), **smooth damped camera shake (`<=0.45 studs`, smooth decay, zero 30 fps jitter)**, and **capped celebration durations (`<=10%` of play session**, reserving world dim + HUD hide for the Top 1–2 tiers).
- **Mobile-Safe UI Polish:** **`>=12px` drawn text**, **`>=44px` tap targets**, `>=8px` gaps, **zero overlapping text/badges**, safe-area separation, and readable greyscale/no-shadow contrast.

## Cycle-1 Real-Run Bug Signatures (Mandatory Checks on Every Game)

Graduated directly from real live blind-playtest catches (`seal-pass2`, 145 actions):
1. **Leaked `[DEV]` / debug chrome** visible anywhere on the HUD in normal Play Solo (`CaptureDebugHotkeys = OFF`).
2. **3D plaza billboard vs live HUD desync** (e.g., 3D `LIVE WEATHER` board stuck on `SUNNY SKIES` while snow falls and the HUD reads `BLIZZARD`).
3. **Timing / skill bar label obscuring or misrepresenting the green sweet-spot zone** (label printed over the target bar or green zone mismatched to visual colour).
4. **Stray keys (`q`, `c`, `x`) hijacking camera or training** while standing on AFK/hub pads.
5. **Overlapping dual `ProximityPrompt`s** (`[E]` + `[R]` colliding on one pad) or **missing `YOUR PLOT` eye-level owner tags** on personal plot pads.
6. **Broken number/currency formatting** (e.g., `EVOLVE (.0K)` instead of `$1.0K` / `$500`).
7. **Cryptic card/stat shorthand** on shop cards (`2S +1L`, `1G 1S`) instead of plain-English labels.
8. **Oversized distance-scaling overhead `BillboardGui`s** on pen units blowing up across the plaza (must clamp `MaxDistance` + fixed sane scale).
9. **Kiosks tucked behind trainers or awnings clipping overhead sign text** (every shop must sit cleanly on the open walkway with signs raised above roof crests).

## The 6 Blind Playtest Personas

| # | Persona | Target Archetype | Primary Audit Focus |
|---|---|---|---|
| 01 | [Impatient Dopamine Kid](01-impatient-dopamine-kid.md) | 11yo speedrunner & dopamine chaser | 0–30s hook, card-flip hype, `[1 in ___]` casino escalation, VFX & sound punch |
| 02 | [Anime Otaku Purist](02-anime-otaku-purist.md) | 15yo anime IP purist & flexer | Character accuracy (zero self-merch), custom mount animations, cool factor |
| 03 | ["Steal a ___" Veteran](03-steal-a-blank-veteran.md) | *Snipe for Animals* / *Steal a Brainrot* vet | Front-of-pen AFK training, forward shops, no HUD shop dupes, lock-on aim, risk-run thrill |
| 04 | [AFK Grinder & Optimizer](04-afk-grinder-optimizer.md) | 15–20m progression & math optimizer | Evolving AFK trainer animations, unique weights/seals, multiplier clarity, Rebirth flow |
| 05 | [Confused First-Timer](05-confused-first-timer.md) | 9yo casual / mobile algorithm player | Zero jargon, mystery icons, backwards booths, step pads/signs, stray keys, phone legibility |
| 06 | [Completionist Collector Whale](06-completionist-collector-whale.md) | Index completionist & Robux spender | Clipped Index/Drawer windows, Shiny prismatic glow, Hero Inspector, Cash vs Deals shop split |
| 07 | [Casual Phone Player](07-casual-mobile.md) | 12yo, one thumb, short bursts | Legibility, what to tap, long walks |
| 08 | [Careful Spender](08-careful-spender.md) | 17yo who buys passes in games they like | Shop clarity, price timing, paywalls |
| 09 | [Returning Player](09-returning-player.md) | 14yo on day two | Welcome back, daily reward, next goal |
| 10 | [Older Teen Strategist](10-older-teen-strategist.md) | 17yo card and tower player | Choices that matter, comparing units |

07 to 10 fit any game. All ten can play in the [player panel](../workflows/24-player-panel.md).

## Running a 15–20 Minute Blind Persona Playtest

Follow [21-synthetic-persona-playtest.md](../workflows/21-synthetic-persona-playtest.md) using `scripts/persona_playtest.py`:

```sh
python3 scripts/persona_playtest.py start --place build/game.rbxlx \
    --persona playbook/personas/01-impatient-dopamine-kid.md --out scratch/pt-kid --minutes 15
python3 scripts/persona_playtest.py look --session scratch/pt-kid
python3 scripts/persona_playtest.py act --session scratch/pt-kid --move w --sec 2.0
python3 scripts/persona_playtest.py note --session scratch/pt-kid \
    --severity major --category ftue --text "No clear arrow telling me where to step first."
python3 scripts/persona_playtest.py report --session scratch/pt-kid
python3 scripts/persona_playtest.py stop --session scratch/pt-kid
```
