# <img src="docs/logo.svg" alt="OpenRO Studio logo" width="28" height="28" align="absmiddle" /> OpenRO (`v2.3.0`)

[![Release](https://img.shields.io/github/v/release/cayleb-james2008/open-ro)](https://github.com/cayleb-james2008/open-ro/releases/latest)
[![CI](https://img.shields.io/github/actions/workflow/status/cayleb-james2008/open-ro/release.yml?branch=main&label=build)](https://github.com/cayleb-james2008/open-ro/actions)
[![License](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Stack](https://img.shields.io/badge/stack-Rust%20%2B%20React%2019%20%2B%20TypeScript-0f172a.svg)](#architecture)
[![M8ven Score](https://m8ven.ai/badge/mcp/cayleb-james2008/open-ro)](https://m8ven.ai/mcp/cayleb-james2008/open-ro?s=readme)

OpenRO is a single-binary Roblox Studio IDE written in Rust with a React 19 interface. It builds, checks, executes headless Luau journeys, monetizes, and publishes Roblox games from Rojo project folders or an embedded Local Place engine, with an offline browser demo (`web-dist/index.html`) that runs the same workflows locally with no external network requests.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/hero-dark.png" />
    <img src="docs/screenshots/hero-light.png" alt="OpenRO three-pane Studio IDE showing geometric Studio icon, Explorer, Agent thread, and Viewport" width="100%" />
  </picture>
</p>

## What it does

- Semantic Luau workspace typechecking, symbol indexing, and cross-file contract proving (`src/luau_check.rs`, `src/projects.rs`, `src/project_api.rs`, `CodeDiffWorkbench.tsx`, `luauAudit.ts`, and offline `web-engine/install.ts` parity) index functions, exported types, `RemoteEvent`/`RemoteFunction` definitions, and `require()` edges across the whole workspace (`GET /api/projects/:id/luau/symbols`), run the strict built-in contract prover alongside external `luau-analyze` when installed (`POST /api/projects/:id/luau/typecheck`), and resolve cross-file F12 / `Go to Definition` jumps (`GET /api/projects/:id/luau/definition`) for `require()` modules, exported functions, and remote handlers while surfacing clickable line-gutter mismatch tooltips (`missing_export`, `arity_mismatch`, `remote_arg_mismatch`, `strict_type_error`) and a filterable `Symbols & Exports` outline rail.
- Bidirectional Studio Sync and Prefab Model Import (`src/studio_sync.rs`, `src/place.rs`, `src/projects.rs`, `SyncConflictsCard.tsx`, `AssetsPanel.tsx`, and offline `web-engine/install.ts` parity) fetch cursor-paginated 64 KiB Studio snapshots (`scripts`, `script_meta`, `instances`, `lighting`), run 3-way diffs against local files and `.openro/sync-baseline.json`, preview unified hunks, and apply selective `merge_non_conflicting`, `take_studio` (requiring `confirm_overwrite: true` on conflicts), or `keep_local` resolutions atomically, including `.model.json` script overlays that preserve part parenting. Uploading `.rbxmx`, `.rbxm`, or `.rbxlx` files (`<= 16 MiB`, XXE-hardened) decomposes models into `scene/models/<slug>.model.json` and extracted `.luau` scripts, wires `default.project.json`, and surfaces clickable model chips in the 3D viewport.
- The WebGL2 3D viewport (`frontend/src/app/viewport/`, `StudioViewport3D.tsx`, `src/scene.rs`, and offline `web-engine/install.ts` parity) renders workspace parts, `.obj` meshes, `.png`/`.jpg` textures, sky and fog lighting, water planes, and up to 8 dynamic `PointLight`, `SpotLight`, and `SurfaceLight` sources with an automatic Canvas2D fallback. You can generate `flat`, `hills`, `island`, or `canyon` terrain in `scene/terrain.json` (which also emits `src/server/OpenROTerrain.server.luau`), paint material boxes, insert and toggle scene lights, reparent instances, and manipulate objects with 3D Move, Scale, and Rotate gizmos while `GET /api/projects/:id/mesh-asset?file=` serves project meshes and textures inside `assets/meshes/` and `art/` with symlink and path-traversal checks.
- The LiveOps control plane and telemetry workbench (`src/liveops.rs`, `LiveOpsPanel.tsx`, `/api/projects/:id/liveops/*`, and offline `web-engine/install.ts` parity) lets you inspect and edit Open Cloud v2 standard and ordered DataStores with `expected_revision` conflict checks, pre-mutation backups in `.openro/liveops/ds-backups/`, and explicit `confirm: true` gates. You can broadcast `MessagingService` payloads up to 1024 bytes, manage Remote Config (`liveops/remote-config.json` capped at 64 KiB) with deterministic `--!strict` `src/shared/LiveConfig.luau` generation, install `--!strict` `LiveTelemetry.luau` and `LiveTelemetryFlush.server.luau` collectors (`opencloud_datastore` or SSRF-guarded `webhook_relay`), run idempotent Open Cloud shard syncs via `.openro/liveops/telemetry-sync-state.json`, filter `All`, `Live Production`, and `Headless Sandbox` telemetry, and inspect aggregated `Live Server Errors` with one-click script jump.
- The visual ScreenGui and HUD designer (`src/gui_designer.rs`, `GuiDesignerWorkbench.tsx`, `/api/projects/:id/gui*`, `/api/studio/gui*`, and the `gui_save` and `gui_compile` tools) lets you drag and resize a 12-class Roblox UI hierarchy (`Frame`, `TextLabel`, `TextButton`, `ImageLabel`, `ImageButton`, `ScrollingFrame`, `UICorner`, `UIStroke`, `UIListLayout`, `UIGridLayout`, `UIAspectRatioConstraint`, `UIPadding`) over Desktop (`1920x1080`), Tablet (`1024x768`), and Mobile Landscape (`844x390`) viewports. Live overlays check the 58px TopBar inset, Mobile thumbstick and jump zones, offscreen bounds, and 44x44px tap targets, while `Compile to Luau` emits deterministic `--!strict` `ScreenModule.create(parent, callbacks)` scripts and Rojo `.model.json` files validated by `luau_check` and `stylua`.
- The headless local Luau runtime sandbox (`POST /api/projects/:id/sandbox/run`, `GET /api/projects/:id/sandbox/{runs,latest}`, `POST /api/studio/sandbox/run`, and the `sandbox_playtest` tool) materializes your Rojo project or in-memory Local Place into an isolated scratch run and executes Server and Client Luau scripts via Lune `0.11.1` (`lune_roblox_shim`) against an embedded Roblox `DataModel`, `DataStoreService`, `MarketplaceService.ProcessReceipt`, `RemoteEvent`, `RemoteFunction`, 3D OBB/AABB spatial queries (`Raycast`, `GetPartsInPart`, `GetPartBoundsInBox`, `GetPartBoundsInRadius`), time-stepped tweens, `Touched`, `ProximityPrompt`, `ClickDetector`, `UserInputService`, `http_mocks`, and `PlayerGui` shims. Persisted `.openro/sandbox/*.json` proofs satisfy Readiness, Publish Gate, Study Status, and Teamwork `game_code` verification with a `Headless Sandbox` tier badge when Roblox Studio is not open (`Live Studio` still takes precedence when present), mirrored offline in `browser_sim`.

- The three-pane workspace puts the Place explorer on the left, the Agent/Plan/Ask thread in the middle, and tabbed panels (`Viewport`, `Code`, `UI`, `Assets`, `Ship`, `Swarm`) on the right. Opening a Rojo project populates Explorer (`Services` and `Files`), `Code` (saving directly to `.luau` files on disk and jumping straight to reported line numbers), Lighting controls, and the 3D Viewport from `scene/workspace.model.json` via `/api/projects/:id/{workspace,scene/mutate,mesh-asset}` while `projects::builtin_rbxlx` natively serializes `CFrame`, `Enum`, `Content`, `Color3uint8`, and `Lighting` properties.
- The economy balance and progression simulator parses Luau earn, price, rebirth, and GamePass constants to project a deterministic 60-minute player progression curve, flagging paywall dead-ends, runaway inflation, or under-2-minute exhaustion with a 1-click balance suggestion preview and safe tuning apply.
- The monetization and retention safety audit checks Luau scripts for missing `MarketplaceService.ProcessReceipt` idempotency (`PurchaseId` ledger and `PurchaseGranted` return), missing `DataStore` `BindToClose` shutdown flushes, unguarded `PromptGamePassPurchase` or `UserOwnsGamePassAsync` calls without `pcall`, and missing first-60s onboarding or daily streak hooks, with one-click jump and safe snippet repair.
- Before exporting or publishing, the preflight Luau and asset readiness guard checks for orphan asset refs (`rbxassetid://0`, local file paths, or missing `AssetIds` keys), broken `RemoteEvent` and `require()` bindings, unsafe `loadstring`, `getfenv`, `setfenv`, or numeric `require()` calls, and empty spawn or shop hooks, with one-click Jump to Issue and Apply Safe Autofix actions.
- Before publishing, the Rojo live-sync conflict resolver compares local `.luau` files on disk against your synced Place baseline, shows line diffs, and lets you accept local changes, restore the Place version, or save a backup snapshot in one click.
- The preflight hook-integrity check catches dropped Robux GamePass or DevProduct IDs, `ProcessReceipt` handlers, `Workspace.SpawnLocation`, and `--!strict` headers against your last verified snapshot, restoring missing hooks without overwriting new feature scripts.
- Playable snapshots track script diffs and assertion deltas between checkpoints so you can roll back to a verified build after taking an automatic safety checkpoint.
- The dependency audit and monetization tools inspect `require()` edges, remove unused ModuleScripts or orphan remotes, run deterministic economy funnel projections (`ARPDAU`, `D1`/`D7` retention, GamePass conversion), and keep Robux pricing gated until an owner approves it (`priceApproved: false`).
- Deterministic playtest suites verify Luau syntax, runtime logs, core loop checks, and economy wiring, with one-click fixes that rebuild `.rbxl` and verify Ship Pack `.zip` archives.
- The fail-closed E2E Game Proof Engine (`src/e2e_prove.rs`, `POST /api/projects/:id/e2e-prove`, `e2e_prove_game`) enforces real Play Solo `RunService:IsRunning()` checks (`src/studio_plugin.rs`), zero-tolerance UI craft gates (`UI.TEXT_TRUNCATED`, `UI.MODAL_HUD_COLLISION`, `UI.EMPTY_VIEWPORT`, `UI.EDGE_OVERFLOW`), World density & Lighting/Atmosphere audits, pure-Rust screenshot glare/void/contrast & ACHX style checks, and live functional locomotion/prompt/companion/console verification (`build/reports/e2e-prove-latest.{json,html}`).
- The Blender Stylized Anime World, Foliage & Hair Kit (`src/bin/anime_world_kit.py`, `src/world_kit.rs`, `world_kit_generate`, `anime_face_generate`) builds 12 clean-room UV-mapped `.mesh v2.00` + diffuse `.png` assets (`village_house_timber`, `grand_shrine_tower`, `arched_village_bridge`, `cliff_backdrop_segment`, `layered_sakura_tree`, `layered_pine_tree`, `ornate_summon_shrine`, `village_lantern_post`, `crate_prop_cluster`, `hair_spiky_shonen`, `hair_swept_rival`, `hair_ronin_tail`) plus `512x512` cel-shaded face decals (`art/ui/faces/*.png`).

## Growth: Discord and Roblox Ads

The Growth section of the Ship panel holds two owner tools. Everything it shows comes from this computer's OpenRO server.

- **Discord.** Save the bot token in the panel (it goes to the secret store and only a mask is ever shown; Settings no longer takes it), then the application and server ids. You can preview and apply a community setup that only adds what is missing, pause all Discord changes, read the change log, and ask a Discord helper that has Discord actions only. It runs the server on its own: after reading member messages it can still moderate, within Discord's rate caps and the app's own caps on bans, kicks, timeouts, deletes and pings, and every change goes in the change log. Welcomes and tickets run about once a minute while connected and not paused. Owner steps that a bot cannot do: create the server, create the app and bot in the Discord Developer Portal, turn on the Message Content intent, and invite the bot with the panel's link.
- **Member messages and AI.** Letting the AI helper read member messages is off by default. Discord's developer terms neither allow nor ban sending message content to an AI provider outright. As we read them (not legal advice), it fits only if the provider counts as your service provider: it has agreed in writing to handle the messages just for you, with no training or other use of its own, and deletes them when you stop. A personal chat plan, a free tier that trains on inputs or a coding CLI subscription usually does not give that promise. Training any model on message content needs Discord's express permission. Your bot also needs a privacy policy that names what is shared and with whom, and the Message Content intent switched on in the Developer Portal (no review below 10,000 users). Telling members in the server that an AI reads messages is recommended. Check those before turning it on.
- **Roblox Ads.** Ads are a dry run until you type a **Spending cap** (US dollars, the currency Roblox Ads budgets use) in the Roblox Ads section and save it. Empty or 0 turns real spending off again. The cap bounds the sum of every campaign you approve or raise: a lifetime budget counts in full, a daily budget counts times its days, and a campaign with no end date is never approved. The panel shows how much is committed against the cap. Pausing a campaign or lowering its budget does not free room. An approval that would go over the cap is refused with what to change, and two approvals at once cannot both slip under it. If Roblox never answers a create (a timeout or a server error), the campaign may exist, so its budget stays counted and OpenRO does not send it again; check Ads Manager. Lowering the cap below what is committed pauses every campaign approved in OpenRO and names any it could not pause. Creating a campaign, resuming one and raising a budget still need your click on Approve. Reading campaigns, uploading a thumbnail from the project folder, proposals and pausing work without a cap. The optimiser only pauses ads.
- **Asking the agent.** The chat agent can check Discord and ads status, preview and apply the server setup, pause Discord changes, pass a request to the Discord helper (its answer is treated as data), list campaigns and campaign options, validate a campaign, upload a thumbnail, make a spend proposal, pause and lower a budget. It cannot approve or resume spend, set the spending cap, change the bot token or server, or turn member reading on; proposals wait in the panel for your click. Plan previews and team workers do not get these tools.
- **When ads are paused.** Ads are judged on click rate, not plays: the Ads API reports no plays per ad, and players who arrive from ads do not count for Home recommendations, so check an ad's plays in Ads Manager before trusting a pause. An ad is paused for its click rate only from day 4 of serving, never while Roblox is learning, on whole UTC days at least 48 hours old, when every serving ad has data, the best has 100 clicks on at least 2,000 views, the loser has 2,000 views (enough to expect 60 clicks at the best rate), its rate is below best / 1.5 and the gap passes z 2.58. At most one such pause a day, and at least two ads stay serving, so a campaign with one or two thumbnails is never pruned this way. Over-approval pauses have no waits. Nothing raises a budget; the panel only says when a raise of up to 25% could be considered (after day 7, 3 days apart) and a raise needs your approval. Proposals to create or raise are refused below the minimum budget Roblox gives in `campaign-options`. These thresholds are this product's choice, not Roblox rules.
- **Protection.** Agent file tools, project file routes and git staging cannot read or change the secrets folder, `<data_dir>/discord/`, or anything else in the data folder outside `<data_dir>/projects/`. The model key lives in the secrets folder and is sent only to the address it was saved for; changing the model address without typing a key for it drops the key. A model address with `user@`, backslashes or escapes is refused. Request bodies cannot choose where the image keys go, and only the app's own page can name a program to run (a Blender path, a CLI adapter command or a Studio MCP command). Every program OpenRO starts goes through `src/spawn.rs`, which runs Python without the working folder on its import path, Blender without `.blend` auto-run, and yt-dlp without config files. Lune scripts and the sandbox runner (agent-written code) run under bubblewrap on a read-only view of the machine: only the project folder is writable, its `.git` is read-only, `/tmp` is private, every OpenRO data folder looks empty and there is no network. That code also starts with a short fixed environment, not the server's, so keys passed to OpenRO through environment variables do not reach it, and the home folder looks empty apart from tool folders (`~/.local/bin`, `~/.local/lib`, `~/.cargo/bin` and the Rokit, Aftman and Foreman tool folders, read-only). A Python or Blender installed elsewhere under the home folder (a venv, pyenv, uv or an unpacked Blender) is not visible to it. So a script cannot plant a program that OpenRO later runs outside the sandbox, such as a git hook or the Studio MCP wrapper. OpenRO's own git commands never run project hooks or `core.fsmonitor`. The project loader, which builds, Studio sync and publishing use to read the place tree, skips links, and rojo is not started when a `$path` or nested project file reaches outside the folder (tested for builds; other readers of project files were not all checked). Rojo builds, CLI adapters and the Antigravity and OpenCode model backends keep a writable home folder and the network (they need their caches and settings) but run with the protected folders hidden. `~/.local/bin` is bound read-only for them, which only slows a program down: one that renames `~/.local` can still put its own Studio MCP wrapper there, and OpenRO starts that wrapper without a sandbox. The `/api/discord/*` and `/api/ads/*` routes, the spending cap, the Open Cloud key and every setting that names a program answer only same-origin requests from the app's own page on this computer. Another program on this computer can forge those headers; that is an accepted trade-off, so OpenRO asks for no passphrase or start-up switch. The agent's tools, project files and sandboxed code cannot send them, and an HTTP adapter cannot send `Sec-*`, `Origin`, `Host` or `Referer` headers.
- **Programs.** CLI adapters saved on the Adapters screen, the Studio MCP command saved in Settings (or typed on the page) and the Blender path saved in Tool Library run with nothing else to set. Where bubblewrap is missing (non-Linux, or user namespaces off), agent scripts and Lune scripts run without a sandbox, as before: they get the fixed environment but can read and change what your account can, including OpenRO's data folder. See the CHANGELOG for the full list.

## Feature gallery

<table>
  <tr>
    <td width="50%" align="center">
      <strong>Hardened Cycle 4 LiveOps, Studio sync, and Luau workbench (`v1.30.0`)</strong>
      <br /><br />
      <picture>
        <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/hardening-c4h1-dark.png" />
        <img src="docs/screenshots/hardening-c4h1-light.png" alt="OpenRO v1.30.0 Cycle 4 hardened LiveOps DataStores inspector, Explorer, and Studio thread" width="100%" />
      </picture>
    </td>
    <td width="50%" align="center">
      <strong>Semantic Luau code workbench and symbols outline (`v1.29.0`)</strong>
      <br /><br />
      <picture>
        <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/luau-types-ide-c4e3-dark.png" />
        <img src="docs/screenshots/luau-types-ide-c4e3-light.png" alt="OpenRO v1.29.0 CodeDiffWorkbench showing Check Types badge, Symbols & Exports outline rail, and clickable line-gutter contract mismatch tooltip" width="100%" />
      </picture>
    </td>
  </tr>
  <tr>
    <td width="50%" align="center">
      <strong>Ship readiness autopilot and pre-publish gate</strong>
      <br /><br />
      <picture>
        <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/ship-readiness-dark.png" />
        <img src="docs/screenshots/ship-readiness-light.png" alt="OpenRO Ship Readiness Autopilot, 5-pillar score, and Pre-Publish Gate" width="100%" />
      </picture>
    </td>
    <td width="50%" align="center">
      <strong>Monetization tier and 48h comeback retention designer</strong>
      <br /><br />
      <picture>
        <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/monetization-dark.png" />
        <img src="docs/screenshots/monetization-light.png" alt="OpenRO Monetization Tier and Retention Curve Designer" width="100%" />
      </picture>
    </td>
  </tr>
  <tr>
    <td width="50%" align="center">
      <strong>Production LiveOps telemetry collector and sync (`v1.28.0`)</strong>
      <br /><br />
      <picture>
        <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/liveops-telemetry-c4e2-dark.png" />
        <img src="docs/screenshots/liveops-telemetry-c4e2-light.png" alt="OpenRO v1.28.0 LiveOps Telemetry Collector codegen, Open Cloud sync cursor, and source filter" width="100%" />
      </picture>
    </td>
    <td width="50%" align="center">
      <strong>LiveOps funnel cohort and live server errors (`v1.28.0`)</strong>
      <br /><br />
      <picture>
        <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/liveops-errors-c4e2-dark.png" />
        <img src="docs/screenshots/liveops-errors-c4e2-light.png" alt="OpenRO v1.28.0 LiveOps funnel alerts and aggregated Live Server Errors with script jump" width="100%" />
      </picture>
    </td>
  </tr>
  <tr>
    <td width="50%" align="center">
      <strong>Two-way Studio sync and 3-way conflict preview (`v1.27.0`)</strong>
      <br /><br />
      <picture>
        <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/bidirectional-sync-c4e1-dark.png" />
        <img src="docs/screenshots/bidirectional-sync-c4e1-light.png" alt="OpenRO v1.27.0 Two-Way Studio Sync dialog showing 3-way pull diff, strategy picker, and hunk preview" width="100%" />
      </picture>
    </td>
    <td width="50%" align="center">
      <strong>Prefab model import and WebGL2 3D inspector (`v1.27.0`)</strong>
      <br /><br />
      <picture>
        <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/prefab-import-3d-c4e1-dark.png" />
        <img src="docs/screenshots/prefab-import-3d-c4e1-light.png" alt="OpenRO v1.27.0 Prefab Model Import rendered in WebGL2 3D viewport with model chip and extracted Luau script" width="100%" />
      </picture>
    </td>
  </tr>
  <tr>
    <td width="50%" align="center">
      <strong>Hardened 3-pane Studio and WebGL2 viewport (`v1.26.0`)</strong>
      <br /><br />
      <picture>
        <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/hardening-c3-dark.png" />
        <img src="docs/screenshots/hardening-c3-light.png" alt="OpenRO v1.26.0 hardened 3-pane Studio, Explorer, WebGL2 terrain and dynamic PointLight viewport" width="100%" />
      </picture>
    </td>
    <td width="50%" align="center">
      <strong>Headless sandbox verifier and readiness tiers (`v1.25.0`)</strong>
      <br /><br />
      <picture>
        <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/headless-sandbox-dark.png" />
        <img src="docs/screenshots/headless-sandbox-light.png" alt="OpenRO v1.25.0 Headless Sandbox Verifier and Readiness tier badges" width="100%" />
      </picture>
    </td>
  </tr>
  <tr>
    <td width="50%" align="center">
      <strong>WebGL2 3D viewport, terrain, and dynamic lighting (`v1.24.0`)</strong>
      <br /><br />
      <picture>
        <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/viewport-webgl-dark.png" />
        <img src="docs/screenshots/viewport-webgl-light.png" alt="OpenRO v1.24.0 WebGL2 3D Viewport with procedural terrain, paint box, and dynamic scene lighting" width="100%" />
      </picture>
    </td>
    <td width="50%" align="center">
      <strong>LiveOps control plane and player telemetry (`v1.23.0`)</strong>
      <br /><br />
      <picture>
        <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/liveops-dark.png" />
        <img src="docs/screenshots/liveops-light.png" alt="OpenRO v1.23.0 LiveOps Control Plane with DataStores, MessagingService, Remote Config, and Telemetry Funnel" width="100%" />
      </picture>
    </td>
  </tr>
</table>

## Architecture

![OpenRO Architecture](docs/architecture.svg)

## Verified benchmarks (`v1.30.0` vs `v1.2.0`)

| Metric | `v1.2.0` baseline | `v1.30.0` verified (pinned) | Delta |
| --- | --- | --- | --- |
| Release binary size | `19.00 MB` | **`10.25 MiB`** (`10,744,760 B`) | **`-46.1%`** |
| Initial `/` payload | `~1,368 KB` raw / `~459 KB` gz | **`237.6 KB`** raw (`243,337 B`) / **`56.7 KB`** gz (`58,111 B` wire) | **`-87.6%` wire** |
| Cold boot (pinned) | `1,470 ms` | **`449.75 ms`** | **`-69.4%`** |
| Peak RSS (`VmHWM`) | `115.20 MB` | **`13.38 MB`** (`13,696 KB`, `scale-audit` + 10 SSE) | **`-88.4%`** |
| Concurrent HTTP (`16w`) | `875 req/s` (`141.7 ms` p95) | **`6,443.7 req/s`** Python cold (`2.28 ms` p50, `2.99 ms` p95, `0/16,116` errs) | **`7.36x` (`-97.9%` p95)** |
| Security and UI gates | `43/43` fuzz | **`43/43` fuzz, `10/10` SSE, UI audit 0 findings (`65` files + render), `380/380` Rust tests (`6/6` `v130_cycle4_hardening`), `gate 221/221`, `replay 11/11`** | Pass |

## Install

Linux and macOS (Apple Silicon): open a terminal (the app called Terminal) and paste

```sh
curl -fsSL https://raw.githubusercontent.com/cayleb-james2008/open-ro/main/scripts/install.sh | sh
```

Windows: open PowerShell (search for it in the Start menu) and paste

```powershell
irm https://raw.githubusercontent.com/cayleb-james2008/open-ro/main/scripts/install.ps1 | iex
```

Both download the app from the [latest release](https://github.com/cayleb-james2008/open-ro/releases/latest), check it against the published checksum and install it. You can also download the file for your system there by hand. OpenRO opens in its own window (or at <http://127.0.0.1:8077>) and walks you through picking an AI. Your games are kept in your user folder (`~/.local/share/openro`, `~/Library/Application Support/OpenRO` or `%APPDATA%\OpenRO`), or in an `openro-data` folder if you already have one where you start it.

## Quick start (build from source)

```sh
# 1. Build the embedded single-file frontend and Rust release binary
npm --prefix frontend run build
touch src/lib.rs src/server.rs && cargo build --release --locked

# 2. Launch OpenRO (opens chromeless Studio window at http://127.0.0.1:8077; use --no-open for headless)
./target/release/openro-rs --no-open --port 8077

# 3. Verify Rust tests, Windows cross-check, and UI gates
cargo test -- --test-threads=1
cargo xwin check --target x86_64-pc-windows-msvc
npm --prefix frontend run check:ui
```

## Platform notes

OpenRO builds for Linux (`x86_64`, `aarch64`, `Xvfb`/Vinegar Studio embed), Windows (`x86_64-pc-windows-msvc`), and macOS (`aarch64-apple-darwin`). API references live in [Projects, Sync & Playtest](docs/API-V011.md), [Multi-Agent Teamwork](docs/API-V011-teamwork.md), [Creator Hub & Open Cloud](docs/API-V011-creator-hub.md), [Assets & Mesh](docs/API-V011-assets.md), [Study Ledger](docs/API-V011-study.md), and [Tool Adapters](docs/API-V011-adapters.md).
