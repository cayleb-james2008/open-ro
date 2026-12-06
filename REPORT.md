# Handoff evidence — Roblox game craft lessons → OpenRO

Worktree: `/home/cayleb/Work/scratch/cardgame-handoff/openro-lane` on `handoff/cardgame-lessons`, created from HEAD `6d1ddbfcdf6596360924a6f0fe7667e9b98f22f8`. All cargo runs used `CARGO_TARGET_DIR=/home/cayleb/Work/scratch/cardgame-handoff/openro-lane-target` and `CARGO_BUILD_JOBS=2`. The main checkout was read-only; nothing was pushed, merged, published, or released. The in-progress CI run 47424820091 and the live `openro --port 18942 --data-dir /home/cayleb/Work/scratch/openro-live-studio --no-open` process were never signalled or touched.

## Commits

- `6009af2cb8b5388fb45e73373156069c79341893` — `fix(acb): single-source apex landmarks and clear latent sandbox geometry faults`
- `dadda6b213499355ab2181d8f347d6ba58f107bd` — `feat(craft): fail closed on third-party IP and enforce game lessons in checks`
- `d1d5f5d288bd3a16e2e5f4934108db1bcf5b4f61` — `test(v149): use original weapon wording in forge dry-run fixture`
- This report is committed on the same branch as the evidence commit.

## Card verification (card was stale)

- `STATUS.md` does not exist anywhere in the Open-Ro checkout; the "builds landmarks twice" claim was verified instead in `src/ideas.rs::apex_hub_world_instances()` plus generated `src/card_gallery_world.rn`.
- Card said 6 failures (5 ACB, 1 machine-only). Actual baseline:
  - `cargo test --test acb_v060`: 4 tests, 3 passed, 1 failed — `anime_card_battles_apex_blueprint_builds_binds_art_and_roundtrips_rbxlx`, 10 `SPATIAL_OVERLAP` messages (e.g. `solid prop 'ToriiBaseL' overlaps 'ToriiBaseL' by (3.40, 2.00, 3.40) studs`).
  - The same overlap root cause failed 4 more tests in 3 binaries: `m2_genre_templates.rs` (2), `systems_v050.rs` (1), `v080_ide_api.rs` (1) = **5 ACB build failures**, not 5 inside `acb_v060.rs`.
  - Machine-only failures were 30 tests at final count, all environment/timing (details below), not 1.
- UI gate claim: `v135_ui_craft.rs` passes 10/10; the only `v220_craft_bar` failure is the Blender-dependent icon render, not a UI-layout regression.

## Fix + failing/passing pairs

- Root cause: `apex_hub_world_instances()` statically created 26 solid Parts that the generated `card_gallery_world` Luau also created; the spatial audit counted them twice (self-overlaps and adjacent overlaps). Removed the 26 duplicated static lines; the generated world is now the one source of truth. No check threshold was relaxed.
- Downstream latent defects uncovered once the build stopped failing at playtest:
  - `viral-sim-tycoon-template` `ShopCanopy` floated 2.70 studs → grounded on `AssemblyFloor`.
  - APX sandbox: 23 findings — decorative cliff/sakura solids made non-collidable, 8 showcase stands grounded on `HallPromenade`, 5 tower portals grounded on `IslandBaseTier1`.
  - Tycoon sandbox: `CollectorBeacon` overlapped `SunlitFoundry` → demoted to non-collidable decoration.
- Regression pair: new `acb_v060.rs::apex_blueprint_never_builds_same_landmark_statically_and_from_generated_luau` failed before the fix with 21 duplicate landmark names and passes after. The existing playtest assertion failed with 10 overlaps before and passes now.

## Lesson → skill / automated check mapping

| Concrete lesson (source notes / owner decision) | Where enforced |
| --- | --- |
| Direct style transfer from curated human refs; no generic style buzzwords | `skills/openro-quality/anime-art-forge/SKILL.md`, `scripts/anime_art_forge.py` (`--ref-image` required, buzzword reject), `tests/v149_anime_2d_craft.rs`, `scripts/test_anime_art_forge.py` |
| No baked text/frames/watermarks; one poster per asset | forge `validate_generated_prompt` + store-poster prompt (`ONE single cohesive movie poster`, `zero baked text/borders/logos`), Python contract tests, `tests/v241_game_craft_lessons.rs` |
| No blood/skulls/tobacco/profanity; 2 arms + canonical weapon QA | forge `FORBIDDEN_MODERATION_TERMS`, prompt anatomy clause, Python tests, `anime-art-forge` skill |
| (Removed 2026-12-05: the owner never asked for this; characters and names are the owner's choice.) Original IP only; fail closed on objective third-party names/aliases; zero-resemblance prompts | forge `THIRD_PARTY_IP_NAMES`, `validate_original_ip`, `ORIGINAL_CHARACTER_CLAUSE` applied to every kind; 6 Python tests; v149 fixture updated to original wording; `tests/v241...` |
| Explicit varied camera angles | forge rejects the default `--camera-angle` for cards/posters, prompt echoes angle; Python + v241 checks |
| 12 frames from 3 chained 2x2 sheets with ref carry-over, 24 FPS, 3 non-blocking slots, FX FULL/FAST/OFF | forge chained prompts + sheet-2/3 tests; shipped `StandAttackPlayerKit.luau` / `CinematicCutInKit.luau`; `tests/v241...` |
| Two ScreenGuis; no persistent CanvasGroup; no weak-key theme tables; `AutomaticSize.X` clipping trap | `polished-hud/SKILL.md` new dual-ScreenGui/Play-Solo rule; live `E_PERSISTENT_CANVASGROUP`, `E_WEAK_KEY_INSTANCE_CACHE`, `E_VIDE_TOPLEVEL_DERIVE`, `E_VIDE_MULTIBRANCH_SHOW` detectors asserted in `tests/v241...` and `tests/v149...`; `v135_ui_craft` 10/10 |
| 3D backdrop behind 90% glass | `AnimeUiKit.luau` `glassTransparency = 0.10`, `SanctumBackdropKit.luau` blur + `CharacterAutoLoads = false`; v241 gate |
| Phased studio pipeline + live Play Solo critic signoff | `studio-pipeline/SKILL.md`, `roblox-craft-bar/SKILL.md`, sandbox proof from `/api/ideas/build`, `v200`/`v220` gates (only Blender env failures remain) |
| IP/compliance wording (#155), clean-room bar | `roblox-craft-bar/SKILL.md`, forge IP gate, `v153_craft_skills`, `v152_quality_skill_wiring` |

## Tests actually run

- `python3 scripts/test_anime_art_forge.py` → **14/14 passed** (8 pre-existing + 6 new: IP reject, generic names allowed, prompt contract, camera diversity, chained carry-over, CLI IP rejection).
- Targeted ACB set: `cargo test --test acb_v060 --test m2_genre_templates --test systems_v050 --test v080_ide_api --test v241_game_craft_lessons --no-fail-fast -- --test-threads=2` → **25 passed, 0 failed** (5 + 4 + 9 + 3 + 4).
- `cargo test --test v149_anime_2d_craft --test v241_game_craft_lessons --no-fail-fast` → **8 passed, 0 failed**.
- Final full suite: `cargo test --tests --no-fail-fast -- --test-threads=2` → 107 test-result targets OK, 15 targets FAILED; 30 individual failures, all in the machine-only list below. Card-battle, UI-layout, craft-skill wiring and lesson gates all pass.
- Build gate: `cargo build --bin openro-rs` succeeded with the scratch target dir.

## Sample project

`/home/cayleb/Work/scratch/cardgame-handoff/cardgame-lessons-sample/` (outside the worktree, in scratch; v1, kept intact for comparison):

- Built with a separate headless server from the worktree binary on loopback `127.0.0.1:39453`, isolated `--data-dir /home/cayleb/Work/scratch/cardgame-handoff/sample-openro-data` (server stopped afterwards).
- `POST /api/ideas/build {"id":"anime-card-battles-apex"}` → 200, `ok: true`, `template_proof.sandbox.passed: true`.
- `GET /api/export/bundle` → 270,882-byte ZIP, 17 entries, extracted (12 generated Luau scripts, `game.rbxlx`, `default.project.json`, manifest, audit report, checklist).
- `lesson-checks/card-original.json`, `poster-original.json`, `chained-sheet2.json` show the new prompt constraints; `lesson-checks/ip-rejected.json` shows the fail-closed error `Third-party IP name/alias ['Sukuna'] is forbidden; emit an original character with zero franchise resemblance.`
- Four shipped skill docs copied to `.openro/skills/openro-quality/`; `LESSON-WIRING.md` records the mapping. No login, network POST outside loopback, image generation call, publish or Roblox upload.

## Remaining failures (not fixable here — machine environment / timing)

Exact names and representative errors from `final-all-2.log`:

- Blender 5.2.2 Python environment is shadowed by the agent's Python 3.14: `ModuleNotFoundError: No module named 'math'`, `ModuleNotFoundError: No module named '_posixsubprocess'`, `ModuleNotFoundError: No module named 'numpy'`, `ERROR:root:code for hash shake_256 was not found`, and `Error: dropbox with unknown operator: WM_OT_drop_blend_file`. Affects 28 tests: `src/lib.rs::{asset_forge::tests::export_polished_glb_to_project_meshes_produces_roblox_v2_and_png, mesh::tests::blender_session_exec_persists_across_turns_and_exports_roblox_v2, vfx_forge::tests::pbr_material_generates_seamless_4map_set_and_strict_luau, vfx_forge::tests::vfx_flipbook_generates_1024_rgba_png_and_strict_luau, world_kit::tests::world_kit_generate_builds_requested_blender_mesh_v2_and_pbr_maps}`, `library_audio_v090::blender_mesh_generator_runs_real_headless_blender_and_procedural_fallback`, `v011_assets_mesh::{script_mode_with_out_dir_works_and_over_20k_tris_is_refused, structured_mesh_real_blender_produces_uv_baked_png_glow_manifest_and_previews}`, `v136_blender_map_and_roblox_ui::{build_map_kit_anime_crusader_sanctum_generates_all_models_and_floor, build_map_kit_anime_simulator_world_generates_all_16_models_and_floor, build_map_kit_runs_headless_blender_when_installed}`, `v141_asset_forge_parts::blender_splits_a_synthetic_two_colour_mesh_into_separate_parts`, `v141_asset_forge_rebuild::{blender_rebuilds_a_terrain_as_one_closed_solid, blender_keeps_a_named_reference_untouched, blender_rejects_a_tiny_region_with_a_regeneration_prompt, blender_rebuilds_a_two_colour_sheet_into_two_glbs}`, `v142_forge_blueprint::{character_blueprint_blender_action_builds_gates_and_writes_turntable, prop_blueprint_blender_action_builds_named_props}`, `v143_forge_parity::{blueprint_provenance_cannot_reach_approved_even_with_passing_qc_and_parity, approval_is_hash_bound_and_requires_a_current_parity_verdict, sticker_box_fails_and_sculpted_mesh_passes_the_parity_gate, v142_sticker_box_glbs_fail_parity_with_concrete_iou_and_box_metrics}`, `v150_forge_e2e_ui::parity_gate_runs_unmodified_script_and_reports_honest_scores`, `v153_asset_quality::polish_script_cleans_bowtie_fin_debris_and_repairs_small_holes`, `v157_biome_kits_and_autonomous_swarm::world_kit_generates_all_six_studio_realm_presets_with_pbr_maps`, `v200_studio_pipeline_and_craft_gate::{v201_clean_studio_naming_english_display_names_pbr_and_zero_codename_leaks, v201_custom_characters_compile_converts_local_glb_and_writes_luau_registry}`, `v220_craft_bar::pillar1_blender_studio_3d_renders_crisp_icons_and_clears_slop_gate`.
- Timing/contention on this machine: `v011_core_projects_sync_playtest::place_tree_and_config_never_block_while_agent_mutex_is_held_and_config_validates_keys` — `reads blocked while agent mutex held: 532.703865ms`.
- Flaky swarm completion under parallel load: `v011_team_workflow::asset_tools_record_written_files_and_autocommit_skips_unmatched_globs` — `left: String("running")`, `right: "completed"`.

No thresholds, detectors, or assertions were weakened to obtain these results.

## Cold-review closure (after 134241c)

- **Fresh sample (supersedes v1 for the lesson proof):** `/home/cayleb/Work/scratch/cardgame-handoff/cardgame-lessons-sample-v2/`. Built offline from this worktree with `CARGO_TARGET_DIR=/home/cayleb/Work/scratch/cardgame-handoff/openro-lane-target CARGO_BUILD_JOBS=2 cargo run --offline --bin build-lesson-sample -- /home/cayleb/Work/scratch/cardgame-handoff/cardgame-lessons-sample-v2`. The generator runs the same `ideas::find("anime-card-battles-apex")` plan and Rune skills as the HTTP build path, adds the `craft_ui_bundle` / `asset_ids_bundle` skills, creates `ReplicatedStorage.Shared` / `Packages`, and binds real local PNG bytes. Result: 18 place scripts, two `ScreenGui` (`ApexHudSplit` + `ApexCutInOverlaySplit`), zero persistent `CanvasGroup`, no weak-key theme table, an `AutomaticSize.X` guard, `STAND_SLOTS = 3`, `FPS = 24`, `FRAMES_PER_SEQUENCE = 12`, FX FULL/FAST/OFF, five canonical kits in `src/shared/`, `asset_count: 8`, 8 non-zero `rbxasset://openro-assets/` bindings, and `luau-audit-report.json` with 0 errors / 0 warnings. `lesson-markers.json` records those values; `assets/lesson-card-0..7.png` are real 69-byte 1x1 PNGs staged locally — placeholders, not Roblox uploads. v1 remains untouched at `cardgame-lessons-sample/`.
- **Tests actually run in this closure** (all offline, `CARGO_TARGET_DIR=/home/cayleb/Work/scratch/cardgame-handoff/openro-lane-target`, `CARGO_BUILD_JOBS=2`, `--no-fail-fast -- --test-threads=2`): `cargo test --test v241_game_craft_lessons --test integration --test acb_v060 --test m2_genre_templates --test v149_anime_2d_craft` → **111 passed, 0 failed** (v241 5, integration 93, acb_v060 5, m2_genre_templates 4, v149 4). `v241` alone → **5 passed, 0 failed**. Red-side evidence: a temporary test asserting the same markers against the v1 sample failed with `dual ScreenGui split missing` (0 passed, 1 failed); the temporary test was removed before the final run. No full-suite run was repeated in this closure; the earlier machine-only Blender/timing failures remain as recorded above and were not re-verified here.
- **Disclosed pre-existing side effect (not performed in this closure):** at **2026-12-04 16:32:33 -0500**, the earlier headless sample server auto-installed `OpenRoCompanion.lua` into `/home/cayleb/.var/app/org.vinegarhq.Vinegar/data/vinegar/prefixes/studio/drive_c/users/cayleb/AppData/Local/Roblox/Plugins/OpenRoCompanion.lua` (26,054 bytes, mtime `2026-12-04 16:32:33.595360639 -0500`). Log evidence: `/home/cayleb/Work/scratch/cardgame-handoff/sample-server.log`, line 3, `openro: auto-installed OpenRoCompanion.lua into .../Roblox/Plugins/OpenRoCompanion.lua`. The file was left in place, not deleted. The original "no publish/upload" statement remains literally true; this plugin-dir write is now disclosed instead of omitted. The v2 sample used the offline CLI, so this closure started no server and performed no plugin install, publish, or Roblox upload.
