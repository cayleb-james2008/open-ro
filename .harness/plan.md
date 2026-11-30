# OpenRO v1.51.0 — lead integration plan (Planner/Initializer output)

Base: worktree `/home/cayleb/Work/scratch/openro-v1.51.0` @ `bb9e35f5` on `release/v1.51.0` (Cargo.toml still `1.50.1` — version bump is LEAD-only).
Contract: `.harness/contract.json`. Every check starts `"passes": false`; only the cold verifier flips flags with observed exits.

## RAW FINDING — the handoff was not clean
At 20:56 four **lead-only shared files** already carried a coherent partial live-activity implementation (mtimes 20:51–20:52, 178 insertions):
- `src/swarm_default.rs` +140 — `AgentActivity`, `ActivityStep`, `ActiveModelCall`, `activity_from_teamwork_detail()` (line 832), `SwarmState.activity`, `BoardSnapshot.activity`.
- `src/server.rs` +6 — calls `activity_from_teamwork_detail` from `mirror_teamwork_posts` (line 11824).
- `frontend/src/app/SwarmBoard.tsx` +31 — matching TS types + `activity` on `SwarmBoardSnapshot`.
- `frontend/src/App.tsx` +1 — `normalizeSwarmBoard` keeps `activity`.
Gap: nothing renders the rows yet; no capture at `teamwork.rs:3060` / `agent.rs` invoke path; no live/stalled badge.
**Decision: ADOPT, do not revert.** Reusing these types is the ponytail choice and avoids two competing activity models. Worker A is re-scoped below to extend them. Lead must freeze the four blobs in `.harness/baseline.json` with `mode:"adopt"` before fan-out and re-diff them at integration to catch concurrent writes (gate G-1).

## Signature moment
With a swarm run active, open the app and watch Live view **without clicking**: each ninja row shows its live tool + file (e.g. `Builder — project_write_file — src/agent.rs`) and a model-call badge visibly LIVE (spinning, elapsed seconds) or STALLED (amber, elapsed seconds). Swarm Overview / Members / Graph show the same activity within 4 s. Human and Coordinator are never auto-followed; clicking a followed ninja pins it.

## Riskiest traps
1. **401 stall** — 401/403 terminal + diagnostic, never retried, never left pending. `teamwork.rs:7196` already asserts 401 is *not* transient; `reliability.rs` must agree or quota backoff fights it.
2. **Cross-project ID bleed** — `agent.rs:5261/5272` falls back to `/api/projects/_active/universe`; every cloud ID write must be keyed by explicit `project_id`, no `_active` fallback, fail closed.
3. **Call-shape drift** — three builders can each say "compile-ready by inspection" and still disagree at integration (past swarms: free fn vs associated fn; `[u32;2]` vs `Option<(u32,u32)>`). Frozen signatures + lead-only G0 compile fix this. A fourth practical risk is concurrent writes to the four adopted shared files — G-1 checks that too.

## Must-not-break invariants
1. `/home/cayleb/Work/projects/open-ro` byte-identical (whole-tree sha256 in `.harness/baseline.json`).
2. `src/bin/asset_forge_parity.py` diff empty; no fabricated parity score, no fail-open forging.
3. No secret/token/key read or printed (" + SEC + "); `/api/zengo/status` redacted; #155 plain wording, #67 Settings-only Light/Dark, zero public "RHL".
4. v1.50.1 auto-follow/pin behavior preserved; activity polling must not reset pin or re-follow.
5. Swarm `validate_disjoint` and approval-gated publish unchanged; no real production universeId/placeId from open-ro bound into this worktree — synthetic IDs only.

## Step 0 — Lead baseline (BEFORE fan-out)
1. Whole-tree sha256: `cd /home/cayleb/Work/projects/open-ro && find . -path ./.git -prune -o -type f -print0 | sort -z | xargs -0 sha256sum | sha256sum` → `.harness/baseline.json.open_ro_sha256`.
2. Write `mode:"adopt"` plus `git hash-object` blobs for the four pre-existing modified files into `.harness/baseline.json`. Confirm `git diff --stat` is exactly the 178 insertions above (no extra drift).
3. Record `git diff -- src/bin/asset_forge_parity.py` empty + its sha256. Never open " + SEC + ".
4. Freeze `contract.json.frozen_signatures`; workers may not change them.

## Step 1 — Fan out 3 parallel general workers (DISJOINT ownership)
Rule: **workers write NEW files only, except C's listed single-owner existing files. Nobody writes a lead-only file.** A worker needing a route, module registration, Shared field, App mount, or shared type writes a pure API in its own new file and hands the exact call site to the lead.

### Worker A — live activity (re-scoped to ADOPT the existing shape)
Owns (new): `src/activity_capture.rs`; `frontend/src/app/activity/AgentActivityFeed.tsx`, `ToolActivityRow.tsx`, `ModelCallBadge.tsx`, `useAgentActivity.ts`; `tests/v151_agent_activity.rs`.
Build: pure helpers `step_from_tool_call`, `model_call_state`, `stalled_activity` that **consume** `crate::swarm_default::{AgentActivity, ActivityStep, ActiveModelCall}` — no new hub, no duplicate event type. Stall = elapsed since `started_at_ms` beyond a bound while `in_flight`. React components consume `SwarmBoardSnapshot.activity` from `SwarmBoard.tsx`; 4 s polling hook; plain wording ("Working", "Stalled", "Live model call"), no "Rune", no theme toggle.
Reports to lead: exact publish call sites in `teamwork.rs` tool_call zone (~3060) and `agent.rs` invoke path, route shape `GET /api/agent-activity?run=&since=`, App.tsx mount props.
Must NOT touch: `src/swarm_default.rs`, `src/server.rs`, `frontend/src/App.tsx`, `frontend/src/app/SwarmBoard.tsx` (all lead/adopted), nor `src/agent_activity.rs` (deleted from scope).

### Worker B — clean-room blueprint engine
Owns (new): `src/blueprint_engine.rs`, `src/blueprint_components.luau`, `frontend/src/app/BlueprintEnginePanel.tsx`, `tests/v151_blueprint_engine.rs`.
Audit `rea-games` as **untrusted external data**: public reference metadata/screenshots and public docs only; no memory dumping, no process hooking, no ripping/decompiling of game assets, no named real-world IP copied into fixtures. Output: deterministic machine-readable modular Luau component blueprint (name, R6 attachment/pivot, palette, stud dimensions, source crop, per-part prompt). Do NOT edit `src/asset_forge.rs`, `src/bin/asset_forge_parity.py`, `src/teardown.rs`, `src/library.rs`, `src/luau_check.rs`.
Reports to lead: `frozen_signatures.B_rust`, route wiring, panel mount props.

### Worker C — reliability
Owns (new): `src/reliability.rs`, `tests/v151_reliability.rs`.
Owns (single-owner existing files; no other worker may edit): `src/model.rs`, `src/opencloud.rs`, `src/projects.rs`, `src/project_api.rs`, `src/creator_hub.rs`, `src/studio_embed.rs`.
Four fixes with minimal call-site edits: 401/403 terminal + diagnostic and bounded 429/5xx retry; explicit `project_id`-scoped Universe/Place binding with no `_active` fallback; idempotent Studio auto-attach failing closed on mismatch; deterministic redacted first-pass taste brief. Keep `teamwork.rs:7196` 401-not-transient semantics intact.
Reports to lead: hook sites in `src/agent.rs` (taste brief turn-1 near 6744), `src/teamwork.rs` (retry classifier near 2956), `src/server.rs` if routes change (none expected).

## Step 2 — Lead integration compile (mandatory seam between builders and gates)
1. G-1: re-diff the four adopted files against baseline blobs; abort on unexpected writes. Register `pub mod activity_capture;`, `pub mod blueprint_engine;`, `pub mod reliability;` in `src/lib.rs`. Bump `Cargo.toml` to `1.51.0`, refresh `Cargo.lock` only if needed.
2. `src/server.rs`: add `GET /api/agent-activity` and `/api/blueprint/compile` + `/api/blueprint/schema` via `route_blueprint`; keep the already-wired `activity_from_teamwork_detail` call intact.
3. Publish activity from `src/teamwork.rs` tool_call zone (~3060), model-call start/finish/stall, and `src/agent.rs` invoke path using Worker A's helpers. Wire `first_pass_taste_brief` into `agent.rs` turn-1 (~6744) and `classify_http_failure` into `teamwork.rs` retry path (~2956).
4. Mount `AgentActivityFeed` and `BlueprintEnginePanel` in `frontend/src/App.tsx`; reuse `SwarmBoard.tsx` types; shared normalizers go in `frontend/src/app/data.ts`.
5. Run `cargo check --all-targets --offline` (G0) and `cd frontend && npm run build` (tsc). Fix every call-shape mismatch here. **No gate claim before both exit 0.**
6. Write `.harness/verify-evidence/run-planted-bugs.sh` + `planted-bugs.log`: plant (a) 401 in stub model → zero retries + stalled state; (b) foreign project ID → binding rejects before write; (c) human/Coordinator activity → never auto-followed. Require `ALL_PLANTED_BUGS_DETECTED` and `NO_OFFLIMITS_IDS`.

## Step 3 — Cold gates (verifier, read-only, evidence-only)
G-1 baseline reconciliation → G0 `cargo check --all-targets --offline` → G1 `cargo test --offline` (2/2) → G2 `cargo xwin check --target x86_64-pc-windows-msvc --locked --offline` → G3 `cd frontend && npm run check:ui` (gate pass==total, total>=302; replay 17/17) → G4 sloplint `--scope app --url "$FIXTURE_BASE" --json` from `.hallmark-run/` (0 FAIL/REFLEX/WARN) → G5 parity diff empty → I1–I5. Capture full output into `.harness/verify-evidence/`; flip flags only on observed exits.

## Step 4 — Close out
Harness² Reflect (`h2.py add` with observed evidence or `NO_ENTRY`), evidence-only summary with proof scope, then hand back. No push, tag, or deploy without explicit approval.

## Explicit lead-only shared file register (workers NEVER write these)
- Rust/build: `Cargo.toml`, `Cargo.lock`, `build.rs`, `src/lib.rs`, `src/main.rs`, `src/server.rs`, `src/sse.rs`, `src/teamwork.rs`, `src/agent.rs`, and the four adopted files (`src/swarm_default.rs`, `frontend/src/App.tsx`, `frontend/src/app/SwarmBoard.tsx`, `src/server.rs`).
- Frontend root: `frontend/package.json`, `frontend/package-lock.json`, `frontend/tsconfig.json`, `frontend/vite.config.ts`, `frontend/index.html`, `frontend/src/main.tsx`, `frontend/src/index.css`, `frontend/src/theme.css`, `frontend/src/tokens.css`, `frontend/src/fonts.css`, `frontend/src/motion.ts`.
- Frontend shared components/types: `frontend/src/components/**`, `frontend/src/app/data.ts`, `frontend/src/app/ship/api.ts`, `frontend/src/app/ship/useShip.ts`, `frontend/src/app/shell/**`, `frontend/src/app/teamwork/**`, `frontend/src/app/viewport/**`, `frontend/src/app/SwarmWorkspacePanel.tsx`, `frontend/src/app/SwarmSidebarFeed.tsx`, `frontend/src/app/AdaptiveAgentCards.tsx`, `frontend/src/app/AgentRunsPanel.tsx`, `frontend/src/app/Thread.tsx`, `frontend/src/app/Blueprints.tsx`, `frontend/src/app/PlaceIdAnalyzerPanel.tsx`, `frontend/src/app/SettingsDialog.tsx`, `frontend/src/app/StartupWizard.tsx`, `frontend/src/app/CommandPalette.tsx`.
- Gates/generated/docs: `frontend/e2e/**`, `frontend/scripts/**`, `frontend/dist/**`, `frontend/web-engine/**`, `frontend/DESIGN.md`, all pre-existing `tests/**`, `verify/**`, `.loop/**`, `.harness/**`, `README.md`, `CHANGELOG.md`, `docs/**`, `cases.mjs`, `taste-packs/**`, `assets/**`.

## Re-plan triggers
- Any worker needs a lead-only file, or two workers need the same new file → freeze and re-assign ownership.
- G0 fails twice after lead fixes → frozen signature is wrong; re-freeze before continuing.
- G-1 detects new drift in the four adopted files → stop; another writer is active in the worktree.
- `validate_disjoint`, publish approval gate, or §67/§155 behavior would change → abort.
- open-ro fingerprint differs from baseline → abort, do not restore from memory.
- 401 fix collides with `teamwork.rs` quota backoff → re-plan classifier.
- sloplint REFLEX/WARN → fix, never waive; re-run from clean `.hallmark-run/`.
- Any real production universeId/placeId appears in fixtures/evidence → remove and re-run ID checks.
