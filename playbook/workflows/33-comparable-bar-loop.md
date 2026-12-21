---
type: workflow
status: active
updated: 2026-12-21
---
# Comparable bar loop: prove visual, motion, UI & sightline parity against the niche leader

owner(2026-12-15): "be absolutely sure we have the HIGHEST quality workflow based on what actually gets us to bar, and making sure our bar is easily analyzable and comparable for the agent to really fucking make sure there the same. I got told alot that our shit was up to bar when it obviously wasnt. im fine with as much iteration as you want aslong as its up to bar, and made as a permanent, efficient workflow for us to put in open-ro while producing games."

Tools: `scripts/bar_views.py`, `scripts/bar_check.py`, `scripts/player_panel.py`, `scripts/feel_gate.py`, `feel-gauntlet` skill (`~/.agents/skills/feel-gauntlet/SKILL.md`).

Never self-certify ("looks good") from memory or from a unit test stub. A game moment, UI screen, or map counts as **at bar** ONLY when real Studio captures (desktop `1920x1080` + phone `844x390` + real-time motion strips) pass all 6 comparable-bar dimensions beside the niche reference.

## 0. View gate first: reference-matched screens with numbers (`scripts/bar_views.py`)

proposed(claude, 2026-12-21): a build is not ready for the owner while any matched view fails this gate. It exists
because the other gates passed builds he rejected on sight: nothing that ran compared the player's screen with the
reference and could fail.

```bash
python3 scripts/bar_views.py <game>/tools/bar/views.json --ours <capture dir> -o bar_sheet.jpg --json bar_report.json
```

- One row per screen (spawn hub, first aim, impact, the reward object, reveal, base earning): the reference frame, our
  capture from the same moment, crops that cut HUD, facecams and letterboxes, and limits (`min_saturation`,
  `max_brightness`, `min_detail_ratio` against that reference).
- **Calibrate before trusting it:** run it on a build the owner rejected (it must fail) and on the references
  themselves (they must pass). A gate that passes the rejected build is not a gate; change the limits or the views.
- Keep the rejected captures and his words beside the manifest (private repo or vault, never this public repo).
- Wire it into the game's capture script so every capture prints it, and read the side-by-side sheet yourself. Numbers
  catch washed-out, empty and flat screens; they cannot see ugly, so a fresh judge still scores the sheet (step 3).

## 1. Lock the niche reference before building
1. Pull the niche leaders' public pages, icons, thumbnails, pass prices, and gameplay video frames (`27-source-intake.md`), plus live isolated Sober playtest captures via [34 Live-play reference scout](34-live-play-reference-scout.md) (`scripts/live_play_scout.py`) whenever a live Place ID exists (pairing human clips on any `twitch_chase_mechanic` beat).
2. Save measured frame sheets under `~/Work/vault/references/feel/<game>/` and HUD/icon style notes under `~/Work/vault/references/roblox-icon-style/<game>/`.
3. Write `bar_contract.json` in the game repo listing every comparable moment (`spawn_sightline`, `core_action`, `minigame_burst`, `reveal_ladder`, `desktop_hud`, `phone_hud`, `shop_modal`, `index_modal`), each mapped to its exact reference sheet/clip path.

**Stills:** the model grade scores motion and map on every input, so a still picture fails even against itself (checked 16 Dec). Judge stills with [44 Taste check](44-taste-gate.md). Pass the judge as `--grade claude-agent/sonnet`.

## 2. Capture real Studio play (never web mocks)
- Capture desktop (`1920x1080`) and phone (`844x390`) stills plus real-time frame strips (`>= 10` frames across each beat) in real Studio Play Solo (`studio_seat.py` / `rbx_studio_mcp.py`).
- Never send GIFs to models; pass PNG frames, MP4 clips, or PNG contact sheets.

## 3. Run the 6-dimension comparable bar gate (`scripts/bar_check.py`)

```bash
# Full parity (matching look/palette too):
python3 scripts/bar_check.py <reference_frames_or_clip> <our_studio_frames_or_clip> \
  -o bar_compare_sheet.png --json-out bar_report.json --grade claude-agent/sonnet

# Dynamic unique-theme parity (skip exact color cloning while strictly gating motion, UI, map depth & craft):
python3 scripts/bar_check.py <reference_frames_or_clip> <our_studio_frames_or_clip> \
  --skip-palette --dimensions motion,ui,map,judge \
  -o bar_compare_sheet.png --json-out bar_report.json --grade claude-agent/sonnet
```
Or pass `--contract bar_contract.json` with `"ignore_palette": true` and `"dimensions": ["motion", "ui", "map", "judge"]`.

What `scripts/bar_check.py` measures and gates (strict exit `1` on any active failure):
1. **Look / SSIM / Palette Parity (`look_ssim_palette`, optional via `--skip-palette` / `ignore_palette: true`):** Wang et al. Gaussian-window SSIM, 2D Hue-Saturation cosine similarity, saturation, brightness, and edge detail parity. Skip this whenever our game intentionally owns a distinct theme/palette (e.g. *Steal and Smith*'s Blacksmith Cave palette vs *Melt & Steal an Egg*'s snowy forest).
2. **Optical-Flow / Motion-Curve / Snap / Stutter Parity (`motion_optical_flow`):** Dense Farneback optical flow (`opencv-python-headless` Apache-2.0 when present, `scipy` dense Lucas-Kanade fallback in minimal envs), RGB pixel-delta curve, trajectory correlation, `action_seconds`, `peak_at`, `snap`, and `stutter`.
3. **UI Layout / Clutter / Mobile Readability Parity (`ui_layout_readability`):** Center viewport openness, outer HUD rail density, contrast span, and extreme-border clipping detection (catches `UIListLayout + AutomaticSize.X` overflow).
4. **Map Sightline / Depth Parity (`map_sightline_depth`):** Foreground/midground/upper-band depth spread, upper-band saturation, and empty flat-gray horizon/void detection.
5. **Cold Strong-Model Structured JSON Rubric (`cold_judge_rubric`):** Isolated `--standalone` vision judge (different from the builder) first passes a live vision probe (`can_see`), then scores `look_palette`, `motion_feel`, `ui_layout_readability`, `map_sightline_depth`, and `overall_bar_parity` on `0..10`. When `ignore_palette=true`, the judge grades **craft polish, lighting contrast, model/map detail density, animation punch, and unique visual appeal** instead of deducting points for different colors. **Fail-closed:** exits `1` if ANY score `< 8.0` or ANY `player_noticeable_gaps` item is returned, regardless of prose verdict.
6. **Strict Exit Gate (`strict_exit_gate`):** `bar_report.json` records `production_bar_certified: true` ONLY when dimensions 1–4 and the cold `--grade` rubric all pass.

## 3b. Map Composition & Breathing-Room Standard (never prop-stuffed tunnels)
3D Roblox hubs and biome runs must read cleanly in motion instead of crowding players inside prop-stuffed archways:
- **Negative Space (`40–60%` calm floor/sky):** Maintain `40–60%` calm, uncluttered visual breathing room (open grass/ground/sky) so landmarks, enemies, and glowing objectives pop immediately.
- **Unobstructed Spawn-to-Goal Center Sightlines:** Keep at least `>= 36` studs of clear open run lane through every zone/biome and `>= 42` studs of open center courtyard from Spawn to the first portal/goal.
- **Outer-Edge Landmark Placement (`>= 18` studs spacing):** Push booths, stations, ore carts, lanterns, and trees outward along flanks/walls with `>= 18` studs of open separation between adjacent hub buildings.
- **Single High Entrance Arches (`Y >= 24` studs):** Use at most one tall open entrance arch per biome gate (`Y >= 24` clear span); never stack repeated mid-lane overhead arches, low beams, or hanging chain clutter across the run lane.
- **Automated Gate (`scripts/map_quality_audit.py` + `scripts/bar_check.py`):** Run `python3 scripts/map_quality_audit.py audit ... --composition-standard --json` alongside `bar_check.py ... --grade` (both `RUBRIC_PROMPT` and `RUBRIC_PROMPT_UNIQUE_THEME` grade `map_sightline_depth` against these exact standards).

## 4. Fix ranked gaps & iterate (max 3 attempts per approach)
- For 2D pixel sprite sheets, also pass `--sprite-grid COLS ROWS` to `scripts/bar_check.py` (or run `scripts/sprite_bleed_check.py`) so border bleed, cross-seam aura continuity, detached edge fragments, flat hard-cropped aura edges, and off-screen viewport FX clipping fail automatically with exit `1`. Never slice/crop an aura flat to pass; regenerate with margin, use fewer frames per sheet (`3x2`/`4x2`/`4x3`), or touch up individual frames.
- Open `bar_compare_sheet.png` and `bar_report.json` first. Fix the highest-impact player-noticeable gaps, re-capture in real Studio, and re-run `scripts/bar_check.py ... --grade`.
- Same gap failing after 3 tuning tries: stop tuning numbers and change the underlying method, rig, shader/lighting, or re-measure the reference (`feel-gauntlet` rule).
- Pair with [26 Game feel gate](26-game-feel-gate.md) (`scripts/feel_gate.py`) and [24 Player panel](24-player-panel.md) (`scripts/player_panel.py`) before any owner review or publish ([23 Update run](23-update-run.md)).
