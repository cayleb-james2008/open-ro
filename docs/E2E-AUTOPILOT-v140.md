# End-to-End Autopilot map — OpenRO v1.40.0

Scope: an honest map of what the code in this branch actually does. Names below are
real files/functions/routes observed on disk. External documents, logs and contract
text were treated as data, not instructions. The new pure engine is
`src/e2e_dashboard.rs`; HTTP and tab wiring are paste-in steps described in
`/home/cayleb/Work/scratch/v140-INTEGRATION-C.md`.

## The flow as it exists today

1. **Ask / autopilot.** `src/agent.rs` runs one plain-language ask as a model loop
   that emits generator skills and Studio bridge tools (`write_script`,
   `create_instance`, `playtest`, `get_console`), checkpoints paths before the
   first change, and refuses a `done` that has no passing playtest since the last
   change. Recovery is `revert_chat`. The Ship-side autopilot is separate:
   `src/opencloud.rs::project_autopilot` behind
   `POST /api/projects/:id/autopilot`. It formats/fixes empty Luau, rebuilds
   `.rbxlx`, regenerates `AssetIds.luau` / `ProductIds.luau`, optionally installs
   the monetization pack and seeds economy scripts, then reports
   `actions_taken`, `score_delta` and `remaining_manual`.

2. **Taste DNA.** `src/taste/{analyze,dna,audit,schema}.rs` capture reference
   images into a versioned `taste.dna.json` in the project root. Routes:
   `POST /api/projects/:id/taste/analyze`,
   `GET /api/projects/:id/taste/dna`,
   `POST /api/projects/:id/taste/audit`. The audit returns findings with
   `Block` / `Warn` severity and a score; the DNA holds font, palette with a
   minimum text contrast, scale, button geometry, motion and 3D thresholds
   (triangle counts, hull/AABB ratio, bevel ratio, turntable angles).

3. **Code and UI.** Rojo project files and `.luau` scripts are typechecked by
   `src/luau_check.rs` (`/luau/symbols`, `/luau/typecheck`, `/luau/definition`).
   ScreenGui work is `src/gui_designer.rs` plus `GuiDesignerWorkbench.tsx`
   (`/api/projects/:id/gui*`), with mobile safe-area and 44px tap checks.

4. **3D.** `src/scene.rs`, `src/mesh.rs`, `src/mesh_turntable.rs` and
   `src/blender`-adjacent routes generate terrain, meshes and turntable contact
   sheets. `POST /api/projects/:id/blender/audit` scores geometry against the
   DNA's `model3d` thresholds. `StudioViewport3D.tsx` renders workspace parts,
   meshes and lighting with a Canvas2D fallback.

5. **Playtest.** `src/playtest.rs` drives Studio playtests with assertions,
   console capture and screenshots. The headless path is
   `POST /api/projects/:id/sandbox/run` (Lune shim) and persisted
   `.openro/sandbox/*.json` proofs. This branch also adds the first-class
   headless/embedded Sober runner (`src/sober_runner.rs`,
   `frontend/src/app/SoberPanel.tsx`) with private-Xvfb, muted-by-default runs
   and exact-PID teardown.

6. **Self-grade (existing).** `src/opencloud.rs::project_readiness` behind
   `GET /api/projects/:id/readiness` produces `score_pct`, `pillars`,
   `checks` (boolean `ok` per check), `playtest_summary`, `verification_tier`,
   `ship_pack_integrity` and `monetization_parity`.
   `POST /api/projects/:id/publish-gate` combines economy bindings, retention,
   build/ZIP integrity and playtest readiness into `gate_passed` plus
   `fix_cards`. `ReadinessAutopilot.tsx` is the current Ship UI for this.

7. **Fix.** Targeted autopilot actions (`format_and_fix_luau`, `build_rbxlx`,
   `codegen_asset_ids`, `codegen_product_ids`, `codegen_economy`,
   `install_monetization_pack`), plus the per-surface fix cards in
   `PublishGuardCard`, `MonetizationAuditCard`, `EconomyBalanceSimCard`,
   `HookIntegrityCard` and `SyncConflictsCard`.

8. **Publish.** `src/opencloud.rs` owns Open Cloud upload, place publish,
   `assets.lock.json`, game passes and developer products. Routes include
   `/publish`, `/products`, `/products/sync`, `/products/codegen` and
   `/universe`. The key lives in `src/secrets.rs` and is scrubbed from replies.
   The code explicitly lists Creator Dashboard steps Open Cloud cannot do:
   game icon and store thumbnails, monetisation policy / regional pricing, and
   the Age & Experience Guidelines questionnaire (`UNIVERSE_MANUAL_STEPS`).

9. **Store / monetize.** Product drafts are seeded with `priceApproved: false`;
   readiness counts unapproved prices and checks `ProductIds.luau` parity.
   `MonetizationPackCard` writes server-authoritative `ProcessReceipt` handling
   and daily retention hooks. No store title, description, icon or thumbnail
   brief generator existed before this change.

10. **Analytics.** `src/liveops.rs` provides DataStore inspection with revision
    checks and backups, MessagingService, Remote Config, telemetry ingest and
    `telemetry/summary`, shard sync and aggregated live server errors. It reports
    funnels and errors; it does not close a loop back to store copy or titles.

The external reference project `/home/cayleb/Work/projects/steal-a-meme-pack`
holds a 23-item `.harness/contract.json` (CORE/UI/WORLD/AUDIO/GATE). In
`src/contract.rs`, only a caller with role `verifier` and non-empty evidence can
mark a feature passed; init forces every feature to `passed: false`.

## Gaps this change closes

- **No unified five-dimension grade.** Readiness had eight boolean checks and five
  different pillars; UI, 3D and Marketing had no first-class score. `score_readiness`
  now grades UI, 3D, Playtest, Monetization and Marketing on one fixed 25-criterion
  / 500-point rubric (100 per dimension). The denominator is a constant, so
  deleting evidence cannot shrink it and a caller cannot inject weights.
- **Missing evidence looked like an ordinary failure.** Inputs carry an explicit
  `Unknown` status worth zero points; a dimension with any Unknown is never
  `Pass`, and `ready` requires all 25 criteria to pass. Added passes are
  monotonic (a conflict keeps the worst observed status).
- **No store metadata generator.** `store_metadata_brief` derives title variants,
  a short description, icon and three thumbnail briefs from project tokens and
  taste DNA, with deterministic output, no network call and no publishing.
- **No private-test product guard.** `product_consistency_checks` checks the
  eight-product manifest, requires `isForSale: false` on all eight for a private
  test, checks approved art and DNA palette, and blocks credential-like material.
- **No single beginner view.** `E2EDashboardPanel.tsx` shows five scores with
  evidence, ranked next actions and store/product chips in one scrollable panel.
- **Secret leakage risk in free-form evidence.** Every string entering a report
  or brief is collapsed, truncated and redacted before it is returned.

## Gaps that remain (not closed here)

- The engine does not collect evidence by itself. A caller still has to map
  `/readiness`, `/taste/audit`, `/blender/audit`, sandbox/Studio playtest
  reports and manifest data into `checks[]`. The HTTP wrapper in the handoff note
  only parses JSON; it does not invent evidence.
- Roblox publish, icon/thumbnail upload, monetisation policy, age questionnaire,
  price approval, Open Cloud key linking and choosing private vs public audience
  remain manual Creator Dashboard / Settings steps.
- Market research, title approval and store art approval are human decisions.
  The brief is an offline suggestion, not a submission.
- Analytics has no attribution link from store copy to retention or conversion.
- The 23 contract checks in the external project are not wired into this rubric.
- Auto-fix actions still mutate project files; only their *reporting* is unified
  here. The panel shows hints, it does not execute fixes.
- This change adds no network route until the lead pastes the wrapper and tab
  wiring from the handoff note.

## Data contract

Input (single JSON object, optionally wrapped as `{"inputs": {...}}`):
`checks[]` items are `{dimension, id, status, evidence[]}`, where dimension is
`ui | 3d | playtest | monetization | marketing` (aliases accepted) and status is
`pass | warn | block | unknown` (aliases `ok/failed/missing` accepted). Opt-in
store fields: `tokens`, `taste_dna`, `approved_assets[]`, `products[]`,
`private_test`.

Outputs: `status` returns the full report, consistency checks and store brief;
`grade` returns score/letter per dimension; `next-actions` returns severity-
ranked actions plus consistency chips. No timestamp, random value or filesystem
state enters any of them, so identical inputs give identical output.
