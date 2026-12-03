# Open-Ro v1.54 Hardening Spec (`openro-hardener` + `openro-3d-baker`)

Canonical contract: `/home/cayleb/Work/projects/open-ro/.harness/contract.json` (default-FAIL; only `verifier` may mark features passed).

## 0. Non-Negotiable Guardrails & Zero-Conflict Strategy

1. **Preserve ALL uncommitted parallel-session edits** in:
   - `src/audio_synth.rs`, `src/vfx_forge.rs`, `src/liveops.rs`, `src/projects.rs`, `src/studio_plugin.rs`, `src/agent.rs`, `src/server.rs`, `src/asset_library.rs`, `frontend/`, `assets/`.
   - `src/lib.rs`: add ONLY `pub mod spatial_audit;` in alphabetical order; keep existing `+pub mod asset_library;` untouched.
   - **Why zero conflict with `src/projects.rs`:** `projects::check_project_with_full_options` (`src/projects.rs:2654`) already delegates directly to `crate::luau_check::analyze_place(&scripts, &instances)`. Calling `spatial_audit` inside `luau_check::analyze_place` wires it into `project_check` AND `project_check_local` with ZERO edits to `src/projects.rs`, `src/agent.rs`, or `src/server.rs`!
2. **NEVER edit frozen validators:**
   - `src/bin/asset_forge_parity.py` (`sha256: 2306b3d06c587c865e2e38a54b518b30b938026e58c9501d3abf276a43311cd5`)
   - `src/bin/asset_forge_sheet_validate.py` (`sha256: 18a4035a70013d8e50c7e03df4ea517bff42813226490861a1ee9127959cde1b`)
3. **Strict worker ownership:**
   - `openro-3d-baker` ONLY owns `src/bin/asset_forge_polish.py` (in this repo).
   - `openro-hardener` ONLY owns `src/spatial_audit.rs`, `src/lib.rs` (1-line add), `src/luau_check.rs`, `src/sandbox.rs`, `src/sandbox_runtime.luau`, `src/teamwork.rs`, `src/swarm_default.rs`, `skills/openro-quality/*/SKILL.md`, and `tests/v154_spatial_and_interactive_audit.rs`.

---

## 1. Root Cause of *Neon Dojo Shuriken Clash* Failures (Measured Evidence)

Forensic inspection of `/home/cayleb/openro-data/projects/neon-dojo-shuriken-clash` + Open-Ro's sandbox revealed **5 compounding defects** we must permanently close:

1. **Silent `pcall(require)` swallows & `FindFirstChild` replication race (`src/client/Main.client.luau:42-58`):**
   - `tryStartOptional` calls `clientRoot:FindFirstChild(moduleName)` (instead of `WaitForChild`) and `local ok, mod = pcall(require, inst); if not ok ... then return nil end` with **ZERO `warn()` or `error()`**. Any missing or failing UI controller silently leaves `shopToggleHandler`/`summonToggleHandler` `nil` so clicking HUD buttons does nothing.
2. **Unwired `ProximityPrompt`s + `E` key collision (`src/server/WorldBuilder.luau:730-737` & `src/client/CombatController.luau:649`):**
   - All 3 Hub NPCs (`Summon Master`, `Arsenal Keeper`, `Quests Sage`) spawn `ProximityPrompt` named `InteractPrompt` with **ZERO `.Triggered:Connect(...)` or `ProximityPromptService.PromptTriggered:Connect(...)` handler anywhere in `src/`**. Worse, `CombatController` binds `Enum.KeyCode.E` to throwing shurikens.
3. **Sandbox `moduleCache` name-collision + rejoin stale-cache blindness (`src/sandbox_runtime.luau:3319, 3614` + `src/teamwork.rs:6228`):**
   - `sandbox_runtime.luau:3319` keyed `moduleCache` by `tostring(target)` (just `target.Name`, e.g., `"UiKit"`!), colliding `ReplicatedStorage.Shared.UiKit` with `StarterPlayerScripts.Client.UiKit` and causing `SummonStoreController.luau:716: attempt to index nil with 'ModalIn'` + cascading `ShopController` crash at `L718: attempt to index nil with 'ModalOut'`.
   - `removePlayer` (`L3614`) never purged `:client:<uid>` from `moduleCache` on `rejoin`, so `HudController.Init()` hit `if initialized then return end` and produced `player_gui_tree: [{"children": []}]` (`core_loop.hud = {tested: false, passed: false}`), yet `sandbox_playtest` returned `passed: true, error_count: 0` and `teamwork.rs:6228` passed the verifier gate without clicking a single button or triggering a single `ProximityPrompt`!
4. **Overhanging, floating, and overlapping geometry (`src/server/WorldBuilder.luau:756-1028`):**
   - All 16 `ColonnadeBay` arches placed at `bayRadius = 90` overhang completely off the rectangular decks (`±48` courtyard, `±87` side decks) into void (`2/4`–`4/4` corners unsupported).
   - `SpiritBrazier_1,2,5,6` and Hub NPCs placed at hardcoded `Y = 3.6` above `MainCourtyard` `topY = 1.0` float `2.6` studs in mid-air.
   - `CrystalFallsCliff` (`(66,-1,46)`), `CrystalPool` (`(52,0.7,52)`), and `GroveTree_1,2` (`(±30,6,-56)`) have `2/4`–`3/4` corners overhanging into void.
5. **Fake Part-stack "R15" rigs (`WorldBuilder.luau:550-738`, `RivalAIService.luau:290-440`):**
   - Hand-stacked `Instance.new("Part")` boxes named `UpperTorso`/`LowerTorso`/`LeftUpperArm`/`RightUpperLeg` instead of authentic Roblox `Players:CreateHumanoidModelFromDescription(desc, Enum.HumanoidRigType.R15)`.

---

## 2. Deliverable F1: `src/spatial_audit.rs` + `src/luau_check.rs` + `src/sandbox.rs`

Create standalone `src/spatial_audit.rs` (exported via `pub mod spatial_audit;` in `src/lib.rs`) with clean, deterministic static + runtime-snapshot checks:

### Public API
- `pub struct SpatialFinding { pub path: String, pub line: usize, pub severity: Severity, pub code: &'static str, pub message: String }`
- `pub struct SpatialAuditReport { pub passed: bool, pub error_count: usize, pub warning_count: usize, pub findings: Vec<SpatialFinding>, pub metrics: Value }`
- `pub fn audit_place_scripts(scripts: &BTreeMap<String, String>, instances: &BTreeMap<String, Value>) -> SpatialAuditReport`
- `pub fn audit_workspace_snapshot(workspace_parts: &[Value]) -> Vec<SpatialFinding>` (consumes live `Workspace` part/model/prompt geometry dumped by `sandbox_runtime.luau` after `WorldBuilder.Build()`!)
- `pub fn audit_project_dir(dir: &Path) -> Result<SpatialAuditReport, String>`

### Required Detectors (all emitting clear diagnostic codes & line numbers)
1. **`SPATIAL_OVERHANG` (Error):**
   - **Static:** Parse deck/platform definitions (`buildSandstoneDeck`, `Size = Vector3.new(...)`, `CFrame.new(...)`, circular deck radius constants) AND static `instances` `Part`/`MeshPart` boxes; flag any solid landmark/prop whose 2D footprint extends > `1.5` studs outside all supporting deck surfaces (excluding explicit `VistaIsland`/`Sky`/`Cloud`/`Background` decorative horizon meshes placed beyond `120` studs with `CanCollide = false`).
   - **Runtime (`sandbox_runtime.luau` Workspace dump -> `audit_workspace_snapshot`):** Inspect every anchored `Model`/`BasePart` inside `Workspace` (excluding floors/decks, `SpawnLocation`, `Terrain`, non-collidable distant vista props `dist > 110`, and VFX/camera helpers): verify all 4 bottom-footprint corners (or center + 4 cardinal rim points for cylinders) project onto a solid floor/deck surface below (`gap <= 0.6` studs) and do not hang over void (`> 20%` unsupported corner overhang -> Error).
2. **`SPATIAL_FLOATING` (Error):**
   - **Runtime (`audit_workspace_snapshot`):** Any grounded building, altar, NPC `Model` (`Humanoid`), prop, lamp, brazier, or tree whose bounding-box `minY` sits `> 0.5` studs above the highest supporting floor/terrain surface directly underneath (excluding intentionally airborne items tagged with attribute `AllowFloating = true`, VFX particles, or distant vista islands) -> Error!
   - **Static:** Flag hardcoded elevated `Y` prop/NPC placements on decks when a script omits raycast/ground-snap helpers (`WorldPlacement` / `Workspace:Raycast`) and places props > `0.75` studs above declared deck `topY`.
3. **`SPATIAL_OVERLAP` (Error):**
   - **Runtime (`audit_workspace_snapshot`):** Pairwise 3D AABB intersection check between distinct top-level solid landmark/building/NPC `Model`s (excluding shared floor decks, attached accessories inside the same `Model`, and `CanCollide = false` trigger volumes/pads): any solid intersection volume with penetration `> 0.75` studs on all 3 axes (`dx, dy, dz > 0.75`) -> Error!
4. **`RIG_FAKE_PART_STACK` (Error):**
   - **Static:** Flag any Luau file that constructs `>= 4` anatomical Roblox limb `Part`s (`UpperTorso`, `LowerTorso`, `LeftUpperArm`, `RightUpperArm`, `LeftUpperLeg`, `RightUpperLeg`, `LeftFoot`, `RightFoot`, `Torso`, `Left Arm`, `Right Arm`) via `Instance.new("Part")` / helper `makeRigPart`/`makeLimb` WITHOUT calling `Players:CreateHumanoidModelFromDescription` (or `HumanoidDescription`) — catches Neon Dojo `WorldBuilder.luau:566-685` and `RivalAIService.luau:325-365` with 100% precision!
   - **Runtime:** Flag any `Model` with a `Humanoid` whose rig lacks `HumanoidDescription` (or has `RigType == R15` built purely from untagged raw `Part`s without `CreateHumanoidModelFromDescription` marker).
5. **`PROMPT_UNWIRED` (Error):**
   - **Static (cross-script):** If ANY script creates `Instance.new("ProximityPrompt")` (or static `instances` contain class `"ProximityPrompt"`), verify at least one `.Triggered:Connect` OR `ProximityPromptService.PromptTriggered:Connect` exists across the place AND specifically match named prompts (e.g. `prompt.Name = "InteractPrompt"`): if a prompt is created in a function/file that never connects `prompt.Triggered` AND no script connects `ProximityPromptService.PromptTriggered` or listens to that prompt name -> Error!
   - **Runtime (`sandbox_runtime.luau`):** Inspect every `ProximityPrompt` in `Workspace` — if `prompt.Triggered` has `0` listeners AND `ProximityPromptService.PromptTriggered` has `0` listeners -> Error (`PROMPT_UNWIRED`)!
6. **`SILENT_REQUIRE_SWALLOW` (Error):**
   - **Static:** Catch `pcall(require, ...)` or `pcall(function() return require(...) end)` where the failure branch (`if not ok ... then return nil` or empty/ignored error branch) does NOT call `error(...)` AND does NOT log with `warn(...)`! Also warn/error on `tryStartOptional` / `FindFirstChild` swallowing client UI controllers (`HudController`, `ShopController`, `SummonStoreController`, `UiController`, `ModalManager`).

### Wiring Points (Zero Conflict with Parallel WIP)
- `src/luau_check.rs`: Inside `analyze_place(&scripts, &instances)`, invoke `crate::spatial_audit::audit_place_scripts(scripts, instances)` and map each finding into `report.diagnostics`. Thus `projects::check_project` and `project_check` run it automatically!
- `src/sandbox.rs`: Run `crate::spatial_audit::audit_project_dir` + `audit_workspace_snapshot` on `report["state_snapshot"]["workspace_spatial"]`, emit top-level `report["spatial_audit"]`, and set `passed = false` when `spatial_audit.error_count > 0`!

---

## 3. Deliverable F2: Interactive UI & Prompt Verifier + Skills + Intake

### A. `src/sandbox_runtime.luau` Fixes & Interactive Probes
1. **Fix `moduleCache` collision (`L3319`):** Replace `tostring(target)` with `tostring(INST_STATE[target].id)` (unique numeric instance ID!) so `Shared.UiKit` and `Client.UiKit` (or any identically named `ModuleScript`s) NEVER collide.
2. **Fix `rejoin` stale client cache (`L3614`):** In `removePlayer(uid)`, delete all `moduleCache` entries ending with `":client:" .. tostring(uid)` so rejoined clients cleanly re-execute `LocalScript`s and rebuild `PlayerGui`!
3. **Shim `Players:CreateHumanoidModelFromDescription(desc, rigType)`:** Return a realistic R15 `Model` with `Humanoid`, `HumanoidRootPart`, `Head`, `UpperTorso`, `LowerTorso`, limbs, `Animator`, and cloned `HumanoidDescription` child (tagged with `AuthenticHumanoidRig = true`) so R15 games run cleanly in headless sandbox!
4. **Workspace Spatial Snapshot (`workspace_spatial`):** Export all top-level `Workspace` `Model`s & `BasePart`s (bounding boxes, `CanCollide`, `Anchored`, `AllowFloating` attribute, `Humanoid` / `AuthenticHumanoidRig`, and every `ProximityPrompt` with `has_triggered_listener` boolean).
5. **Automatic Interactive UI & Prompt Pass (`auto_interactive_ui` in `auto_journey` + explicit journey ops):**
   - After client scripts boot and before `rejoin`:
     - Snapshot initial `PlayerGui` (`hasGui` must be true whenever client UI scripts exist!).
     - Discover clickable `TextButton`/`ImageButton` nodes in `PlayerGui` whose name matches HUD navigation/modal buttons (`*Button`, `*Pill`, `*Tile`, `Store*`, `Summon*`, `Units*`, `Shop*`, `Traits*`, `Quests*`, `Codes*`, `Battlepass*`, `Profile*`) and fire `.Activated` / `.MouseButton1Click` -> verify zero console errors AND track how many distinct modals/frames toggled `Visible = true`!
     - Discover all `ProximityPrompt`s in `Workspace` -> fire `prompt.Triggered:Fire(player)` and `ProximityPromptService.PromptTriggered:Fire(prompt, player)` -> verify `has_listener == true` (fail if any `ProximityPrompt` has `0` listeners!) and `0` console errors!
   - Report structured `"interactive_audit": { "buttons_clicked": N, "modals_opened": [...], "prompts_found": M, "prompts_wired": K, "unwired_prompts": [...], "passed": bool }`.
   - Ensure `core_loop.hud` reflects pre-rejoin AND post-rejoin `PlayerGui` state accurately (`hud.passed == true` ONLY if `PlayerGui` actually has rendered `ScreenGui` children AND `0` console errors!).

### B. `src/teamwork.rs` Verifier Gate Upgrade
- In verifier task pass gate (`L6225-6285`):
  - Refuse passing game-code tasks if `sandbox_playtest` reports `core_loop.hud.passed == false` (when client scripts exist), `spatial_audit.passed == false`, or `interactive_audit.unwired_prompts` is non-empty!
  - Update verifier/builder system prompt rules in `teamwork.rs` to require:
    1. `WorldPlacement` raycast-snap & deck-containment math (0 overhanging, 0 floating, 0 overlapping).
    2. Authentic R15 `Players:CreateHumanoidModelFromDescription` avatars (zero Part-stack characters).
    3. Zero silent `pcall(require)` swallows.
    4. Every `ProximityPrompt` and HUD rail button/hotkey verified opening/closing its real modal.
    5. Zero-death Safe Hub + 60s guided onboarding.

### C. `src/swarm_default.rs` & `skills/openro-quality/` Updates
- `src/swarm_default.rs`:
  - Add `"acx_tower_defense"` (`Anime Crusaders X Tower Defense — Safe Hub + Wave Defense Stage + R15 Summon Heroes + Traits`) as a first-class option in `build_clarifying_questions` and `plan_from_chat` briefs!
  - Embed non-negotiable ACX guardrails (R15 `HumanoidDescription` rigs, zero-overhang/float `WorldPlacement`, Safe Hub with zero lobby damage, 60s guided onboarding beam + 4-step tracker, 100% interactive menu/prompt verification) into generated worker briefs.
- `skills/openro-quality/{anime-craft-bar,polished-hud,trending-simulator-systems,acx-monetization-and-pages,world-craft-bar}/SKILL.md`:
  - Codify the permanent lessons:
    - Single canonical `Shared/UiKit.luau` + `ModalManager` (zero duplicate `Client/UiKit.luau`, zero `ModalOut` race, zero silent `pcall(require)`).
    - Mandatory `Players:CreateHumanoidModelFromDescription` R15 rigs (zero Part-stack NPCs/rivals).
    - Circular Safe Hub mathematical containment (`dist2D + radius <= deckRadius - 1.5`) + `WorldPlacement.SnapToGround` raycast flush seating + zero lobby combat.
    - Mandatory interactive click/hotkey/`ProximityPrompt` verification before signoff.
    - 60s guided floor-beam onboarding + Anime Crusaders X Tower Defense gameplay & monetization standard.

---

## 4. Verification Checklist (`openro-hardener`)

1. `tests/v154_spatial_and_interactive_audit.rs` covers planted-bug tests for all 6 `spatial_audit` codes (`SPATIAL_OVERHANG`, `SPATIAL_FLOATING`, `SPATIAL_OVERLAP`, `RIG_FAKE_PART_STACK`, `PROMPT_UNWIRED`, `SILENT_REQUIRE_SWALLOW`), plus live `sandbox_playtest` tests proving:
   - Duplicate `Shared.UiKit` vs `Client.UiKit` no longer collide in `moduleCache`.
   - `rejoin` preserves/rebuilds `PlayerGui` cleanly (`core_loop.hud.passed == true`).
   - Unwired `ProximityPrompt` fails `sandbox_playtest` and `project_check`.
   - Clicking HUD buttons & firing wired `ProximityPrompt`s opens modals with `0` errors.
2. Run with non-`/tmp` `CARGO_TARGET_DIR=/home/cayleb/Work/scratch/cargo-target-openro-1530`:
   - `cargo test --lib`
   - `cargo test --test v154_spatial_and_interactive_audit`
   - `cargo test --test v153_asset_quality`
   - `cargo xwin check --target x86_64-pc-windows-msvc`
   - `cargo build --release`
3. Verify frozen SHA-256 checksums unchanged and `git diff` preserves all parallel WIP untouched!
