---
type: preset
status: active
updated: 2026-12-16
---

# Anime Pixel X production preset (was Anime Card Legends)

Active game (owner, 15 Dec). Pixel art follows the "Current route" block in [02 Art pipeline](../workflows/02-art-pipeline.md), which replaces the older pixel art methods written below. Ownership checked 14 Dec: publishes under the ResonanceGames group.

owner(2026-12-11): the game is now branded **Anime Pixel X**. The repo (`anime-card-legends`), Roblox place and group keep their old names; every "ACL" / "Anime Card Legends" mention below means the same game. Launch notes are in the game repo's `docs/` (`desktop-note-gameplay.md`, `funnels-and-ad-tags.md`, `HANDOFF-20261211.md`).

Target: `~/Work/projects/anime-card-legends` and its own delegated worktrees only; keep assets and changes there. Studio seat 1. Give this preset and the task's skills to every delegated worker and check their evidence. Visual work runs [44 Taste check](../workflows/44-taste-gate.md).

owner(2026-12-09): Anime Pixel Legends is the primary visual, UI, gameplay and playability reference; combine it with Anime Card Clash and an incremental idle tower climber, with events and updates built around these loops. owner(2026-12-09): "YESSS, thats what we need to restore and build off of" (the recovered Anime Card Legends baseline). Read `~/Work/handoff/acl/m1-watch-map/pixel-idle-map.md`, `~/Work/handoff/acl/m3-style-lock/STYLE-LOCK.md`, and this game's `docs/CCU-ENGINEERING-BLUEPRINT.md`; the existing baseline is not a license to add unverified features or claim research was playtested. Existing research is evidence, not a ban on copying the requested reference style or layout.

Recover the visual baseline from `~/Work/handoff/acl/m4-pixel-world-ui/m4-hud-1920x1080.png` and `m4-hud-844x390.png`, alongside the modal captures in that folder. Compare every UI revision to those captures and actual Anime Pixel Legends visual references: a readable pixel battlefield, clear floor/wave and boss progression, a four-card ultimate hand, persistent left navigation, summon access, compact currency display, and accessible auto/speed controls. Verify desktop and mobile in Studio; screenshots alone do not prove gameplay. UI, game feel and presentation follow Anime Pixel Legends as the primary reference, with the recovered ACL design as the starting point.

The play loop is summon and collect recognizable anime heroes, form a four-unit frontline/backline squad, fight automatically or use ultimates manually, collect and improve units, then advance waves and floors. Preserve three waves per floor, a boss every tenth floor, and a realm every 50 floors, with AFK-friendly auto-next, low-FX controls and claim-all. Card Clash informs the card collection, tactical card hand and ultimate interactions; keep its features distinct from facts verified in Anime Pixel Legends. Build event, seasonal boss and update proposals around these loops, measured against real player feedback and playtests. Planned progression is not evidence a feature already works.

owner(2026-12-09): "NO FAKE ANIME IPS INCLUDED GENERIC BS FROM CHATGPT IMAGE GEN IS NOT ACCEPTABLE, REFERENCES FROM PINTEREST ARE ALWAYSA REQWWUIRED"; clarified: every generated visual, including UI, icons and thumbnails. Find a relevant Pinterest pin, inspect and save its actual image inside this project, record the pin URL and image, and attach it to every generation. A URL without an attached image is not a reference. For characters, the reference must depict the specific real character requested; no invented or generic substitute. Inspect results at full size against the character reference; reject incorrect likeness or anatomy.

Pixel art (current): [02](../workflows/02-art-pipeline.md) "Current route": local image model, a 4x3 sheet per animation, keep shipped kits. owner(2026-12-14): "gojo is leaking out in those sheets", so never attach another hero's kit as the style anchor; use the own-art baseline plus the character's pin. Kit bar: about 112 to 120 logical px tall on a 128x128 canvas (bosses 192x192; owner(2026-12-11): "definitely like 2x the amount of pixels and generation effort. this is way too pixelated by default"), 1px dark ink, binary alpha, no dithering, VFX a separate layer, the approved 12-hero lineup and palette in `~/Work/handoff/acl/m3-style-lock/`. Never use Untitled's 740x1024 card pipeline here. No card, hero or content is added before its real art exists and passes review. Older method text: [history](../references/anime-pixel-x-art-history.md).

owner(2026-12-10), on a smooth Killua remake: "that looks more like a minifigure and less like our pixelated character". Keep the 2D sprite's proportions, silhouette and visible pixels; never replace existing art until a candidate is shown to be better. Install and spend rules are in [standing rules](../rules/standing-rules.md).

Use in-universe epithets or accurate descriptors for public display names; keep existing internal IDs and save keys. Keep outputs, references and review records in this game. Build and test updates against this game's state and cadence. Tested updates may publish under the standing yes in [standing rules](../rules/standing-rules.md); ask before Discord posts, spending, price changes and ads.

## Launch features (required)
Titan boss on wave 3 of every stage, X pairs from hero tags, funnels and ad tags. Numbers, timings and slots: [launch features](../references/anime-pixel-x-features.md). Cutscene panels are optional; any Flow spend needs his yes.

## Polish loop

When the game is judged basically done it enters [03b](../workflows/03b-polish-loop.md), which is not optional and outranks new content; start from [the checklist](../workflows/03b-polish-loop-checklist.md). APX debt goes on its B8 list: deferred Studio passes are paid before any new feature slice, and the game's `docs/QOL-AUDIT.md` items enter only as unranked candidates.

## Stretch targets (delusional goals, `rules/delusional-goals.md`)

owner(2026-12-11): "Good but expand it so much further than that." Every measurable brief for this game starts from these, with the three conditions (prove the floor, don't touch tests or graders, measure before and after) and a goal report that passes `scripts/goal_report.py check`. Where it says "measure first", the first job is the baseline on the named benchmark.

| Area | Stretch target | Benchmark | Today |
|---|---|---|---|
| Art | Fresh blind grader 9/10 or more on reads-as-the-move, drawn into the sprite, and clarity at game size, every action | `pixel-keyframe` grader brief, old vs new contact sheets | 6 to 8 (Dec 11) |
| Art throughput | Whole cast's idle, attack, skill, ultimate, hit in one day, `cover` clean on every character | wall-clock from sheet to merged clips | measure first |
| Performance | Steady 60 fps (1% low) on a low-end phone | 5-minute floor-10 boss wave, ultimates on, Studio low-end Android emulation, MicroProfiler | measure first |
| Load | Playable within 5 s of join on that phone | join to first input accepted, same device setting | measure first |
| Memory | Client under 600 MB | same benchmark, Developer Console memory | measure first |
| Gameplay | Day-1 retention 40%, first session 25 min median | first-session sim (`workflows/07-launch-loop.md`), then live analytics | measure first |
| Ads | Click-through 5%, cost per play under $0.02 | Ads Manager per creative (spending stays his word) | measure first |
| Pipeline cost | 0 Flow credits per character (frame by frame); Omni fallback at most 1 clip per action | credit log per character | 0 for frame-by-frame kits |
| Workflow throughput | An update every 3 days; idea to private playtest in 48 h | release log | measure first |

