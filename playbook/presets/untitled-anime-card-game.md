---
type: preset
status: active
updated: 2026-12-16
---

# Untitled Anime Card Game production preset

Active game (owner, 15 Dec). No new money into its ads for now (owner, 15 Dec: "Not any more than we already have for untitled anime card game").

Target: `~/Work/projects/untitled-anime-card-game-v2` and its own delegated worktrees only; keep assets and changes there. Studio seat 2 (`Chrono_H3X`). Give this preset and the task's skills to every delegated worker and check their evidence. Visual work runs [44 Taste check](../workflows/44-taste-gate.md).

owner(2026-12-09): "NO FAKE ANIME IPS INCLUDED GENERIC BS FROM CHATGPT IMAGE GEN IS NOT ACCEPTABLE, REFERENCES FROM PINTEREST ARE ALWAYSA REQWWUIRED"; clarified: every generated visual, including UI, icons and thumbnails. Find a relevant Pinterest pin, inspect and save its actual image inside this project, record the pin URL and image, and attach it to every generation. A URL without an attached image is not a reference. For characters, the reference must depict the specific real character requested; no invented or generic substitute. Inspect results at full size against the character reference; reject incorrect likeness or anatomy.

owner(2026-12-09): the original Untitled Anime Card Game cards were made with the special ChatGPT image-generation method and Pinterest references, not the accidental pixel-art workflow. Read this game's `docs/ROBLOX-2D-UI-CRAFT-NOTES.md` section 5, `docs/ART-CRAFT-NOTES.md`, and the `chatgpt-image-gen` skill. Recover the established illustrated style from `assets/images/cards/_cards_waveb_contact.png` and existing full-resolution original portraits such as `assets/images/cards/shadow_monarch.png`; do not take the later Blade Corps pixel cards as the style anchor.

For each character card, inspect and attach exactly one curated Pinterest fanart image depicting that same character; use ChatGPT image generation in edit mode with `--ref-image` and `--character-art`, following the attached image's likeness, pose, brushwork, palette and lighting. Do not stack a second style image or replace the character with a generic invention. Finish as a full-resolution illustrated 740x1024 portrait; do not use `pixel_sprite`, 185x256 pixel downsampling, limited-palette quantization or Legends' 4x3 hero kits for this game. Inspect the result at full size against the source for likeness, canonical details and anatomy; record the Pinterest pin, exact output hash and review before approval. No baked card text, borders or watermarks. Keep existing art unchanged until a reviewed replacement is ready, and archive rather than delete it. Do not add a card, hero or other content until its real art exists and passes review.

Use in-universe epithets or accurate descriptors for public display names; keep existing internal IDs and save keys. Keep outputs, references and review records in this game. Build and test updates against this game's state and cadence. Tested updates to this game have the existing owner approval; ask before spending, price changes and Discord posts. Never treat an untested update as ready to publish.

## Game bar (moved from the standing rules, 16 Dec)
- Pacing target: dedicated player (about 3h a day active plus 24/7 AFK) reaches about 99% in roughly a week, a typical new player in two weeks at most, then an Infinite farm. Each update adds about an hour of endgame content.
- Quality over speed: game should feel premium, no waiting timers, AFK-able with auto modes, no cheap-looking glows or colored panel edge lines.

## Stretch targets (delusional goals, `rules/delusional-goals.md`)

owner(2026-12-11): "Good but expand it so much further than that." Every measurable brief for this game (card art in place of pixel actions: grader 9/10 on likeness, style lock and clarity at card size) starts from these, with the three conditions (prove the floor, don't touch tests or graders, measure before and after) and a goal report that passes `scripts/goal_report.py check`. Where it says "measure first", the first job is the baseline on the named benchmark.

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

