# OpenRO v1.39.0 — plan (execution sub-orchestrator)

Bar (from owner): 4 Ropilot-class upgrades shipped as `v1.39.0` with green gates, then a
private re-publish of Steal a Meme Pack that measurably fixes UI taste, motion and 3D.

## Baseline (verified 2026-11-28)
- open-ro dirty checkout sha256: `7c77441bafcd5d859718c0e1050aa9fa46ef84d67a68c86d57ed19b8d59ab0a3` (MUST NOT CHANGE)
- worktree `/home/cayleb/Work/scratch/openro-v1.39.0` branch `release/v1.39.0` @ `cdc11eb` (v1.38.1)
- CARGO_TARGET_DIR `/home/cayleb/Work/scratch/cargo-target-openro-1390`
- local Blender 5.2.2 LTS at `/usr/bin/blender`; Xvfb/ffmpeg/pactl/wpctl present; Vinegar + Sober flatpaks present

## What already exists (do NOT rebuild)
- `src/studio_embed.rs`: Xvfb `:99` containment + ffmpeg x11grab MJPEG viewport stream into the desktop app.
- `src/mesh.rs`: headless Blender pipeline (`blender_status`, `generate`, `generate_for_project`, `build_map_kit`).
- `src/playtest.rs`: `verify_studio_ui_craft`, `offline_ui_craft_audit`, `ui_craft_gate`,
  `UI_CRAFT_REPORT_REL = ops/ui/studio-ui-craft-verify.json`.
- `src/ui_kit.rs`: `ui_craft_rules`, `visual_skins`, `wcag_contrast_ratio`.
- Route style: `try_route_project_studio` / `try_route_project_blender` in `src/server.rs`.

## Gaps to close in v1.39.0
1. **Taste DNA analyzer** (NEW `src/taste/`): `taste.dna.json` schema + deterministic analyzer
   + compliance auditor. Routes `POST /api/projects/:id/taste/analyze`, `GET .../taste/dna`,
   `POST .../taste/audit`.
2. **Elevated verify-ui-craft**: add text-fit/overflow, min-legible-screen-proportion (1080p/720p/844x390),
   taste-DNA adherence and motion/juice-coverage rules to the static audit; alias route
   `POST /api/projects/:id/verify-ui-craft`; fresh receipt with screenshots.
3. **Blender turntable + 3D quality gate**: multi-angle turntable PNG contact sheets for every
   `.glb`; silhouette/quality gate (tri floor, connected components, convex-hull/AABB ratio,
   silhouette variance, bevel ratio). Routes `POST /api/projects/:id/blender/build`, `.../blender/audit`.
4. **Embedded + muted-by-default Studio**: containment already exists (Xvfb). Add `audio_mode`
   (`muted` default / `unmuted` explicit) with PipeWire/PulseAudio per-process mute on launch.

## Gates (all must exit 0)
`cargo test` / `cargo xwin check --target x86_64-pc-windows-msvc --locked --offline` / `npm run check:ui`
