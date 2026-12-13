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
- Cluttered HUD panels or game-title slop banners hide the core action or duplicate physical shops on the map.
- Physical shops face backwards, have no animated shopkeeper, or lack bright step-on pads and plain overhead signs.
- Characters stand statically during AFK training, flights, or walking instead of playing crisp animations.
- Cryptic dev jargon (`Direct-Seal`, `Grand Celestial Launch Dais`) or stray dev hotkeys (`Q`, `C`, `X`) hijack the experience.
- Iconic anime characters look off-model or wear fan-merch shirts/plushie backblings of themselves.

## The 6 Blind Playtest Personas

| # | Persona | Target Archetype | Primary Audit Focus |
|---|---|---|---|
| 01 | [Impatient Dopamine Kid](01-impatient-dopamine-kid.md) | 11yo speedrunner & dopamine chaser | 0–30s hook, card-flip hype, `[1 in ___]` casino escalation, VFX & sound punch |
| 02 | [Anime Otaku Purist](02-anime-otaku-purist.md) | 15yo anime IP purist & flexer | Character accuracy (zero self-merch), custom mount animations, cool factor |
| 03 | ["Steal a ___" Veteran](03-steal-a-blank-veteran.md) | *Snipe for Animals* / *Steal a Brainrot* vet | Front-of-pen AFK training, forward shops, no HUD shop dupes, lock-on aim, risk-run thrill |
| 04 | [AFK Grinder & Optimizer](04-afk-grinder-optimizer.md) | 15–20m progression & math optimizer | Evolving AFK trainer animations, unique weights/seals, multiplier clarity, Rebirth flow |
| 05 | [Confused First-Timer](05-confused-first-timer.md) | 9yo casual / mobile algorithm player | Zero jargon, mystery icons, backwards booths, step pads/signs, stray keys, phone legibility |
| 06 | [Completionist Collector Whale](06-completionist-collector-whale.md) | Index completionist & Robux spender | Clipped Index/Drawer windows, Shiny prismatic glow, Hero Inspector, Cash vs Deals shop split |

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
