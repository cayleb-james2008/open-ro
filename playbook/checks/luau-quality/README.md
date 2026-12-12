---
type: check
status: active
updated: 2026-12-11
---

# Luau anti-slop and Studio-mock audit

Deterministic, read-only Trust Pyramid audit for Roblox/Luau game repositories (`scripts/luau_slop_audit.py`, Python 3 stdlib only, zero external dependencies).

## Usage

```sh
python3 scripts/luau_slop_audit.py <path-to-game-repo>
python3 scripts/luau_slop_audit.py <path-to-game-repo> --json
python3 scripts/luau_slop_audit.py --json
```

Optional: `--max-lines N` changes the oversized-file threshold (default `1000`).

## What it flags (non-test Luau source)

| Category | Pattern | Why it matters |
| --- | --- | --- |
| `oversized_files` | `.luau`/`.lua` files over 1,000 lines (skips tests and `.d.luau` ambient defs) | Giant screens and service monoliths resist safe edits and invite ad-hoc conditionals |
| `studio_mocks` | `RunService:IsStudio()` (and `:IsStudio()`) branches in production code | Studio mocks hide live-server failures (such as the solo-server AFK teleport bug) |
| `wait_hacks` | Legacy bare `wait(...)`, zero/tiny `task.wait()` (`<= 0.1s`), and clusters of 3+ `task.wait(...)` calls within 20 lines | Timing workarounds mask race conditions and get copied across the codebase |
| `type_bypasses` | `--!nocheck`, `luacheck: ignore`, and `:: any` casts | Disables Luau's static safety net right where runtime errors slip through |
| `workaround_comments` | `-- workaround`, `-- hack`, `-- quick fix`, `-- do not remove`, `-- FIXME` | Unresolved weeds that future agents treat as house patterns |
| `duplicate_handlers` | Duplicate `.server.luau`/`.client.luau` entry script names or multiple `OnServerEvent:Connect`/`OnServerInvoke =` handlers on the same remote | Prevents silent double-firing merges, purchases, and rewards when an agent leaves a stale duplicate script |
| `beta_only_apis` | `ParticleEmitter2D` and the ParticleEmitter Detail / Warp / `AlphaErosion` properties (Studio beta, Dec 2026) | Live servers ignore them, so an effect that relies on them looks plain to players; each use needs a passing beta-off look (`vfx-model-pipeline`) |
| `has_feature_map` | Presence of `features/README.md` or `docs/feature-map.md` | Gives agents and owners one user-POV verification map (see `playbook/workflows/templates/game-feature-map.md`) |

## Safety and scope

- Skips hidden dotfiles/dotdirs, build outputs, archive folders, Wally package directories (`Packages/`, `ServerPackages/`, `DevPackages/`), and secret/key/wallet filenames.
- Enforces symlink containment (never follows symlinked files or directories) and scrubs home directory paths from errors and reports.

## Self-test

```sh
python3 scripts/test_luau_slop_audit.py
# or
pytest -q scripts/test_luau_slop_audit.py
```