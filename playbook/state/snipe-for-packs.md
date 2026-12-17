---
type: state
status: active
updated: 2026-12-17
---

# Snipe For Packs

## Now
- **STRICTLY PRIVATE (`never public` until owner playtests and approves).** Place `134477062755701`, Universe `10788778102`, HarmonyGames, Studio Seat 2.
- Code: `~/Desktop/Open-Ro/games/creature-heist` (commit `50763fc` on `main`). Checks: `bash tools/verify.sh` + `tools/build_safe.py` (`swap == safe`).

## Status
- Creature revamp, zone landmarks, polish (`#199`/`#231`), and cold verification **PASS** (`50763fc`):
  - `106/106` NB3 mythical creature roster (`0` humanoids/hair/real IP), `8` stepped-voxel zone landmarks (`0` non-voxel violations), `#199` + `#231` polish/HUD/perf fixes (`Chat '/?'` `0..325 x 0..26` HUD clearance + `atFiringLineSign()`, `0` raw emojis across `src/`, O(1) live `FiringZone` lookup).
  - Offline specs: `63/63` PASS (`2m50.678s`, `holiday_ui` `12.423s`), `pool_health` `0/0`, `safe_publish_gate` PASS, `tools/swap_characters.py --get == safe`, `tools/build_safe.py` exit `0` -> `build/creature-heist-safe.rbxlx`.
  - Studio Seat 2 (`task-3223`): `tools/studio_landmarks_proof.py` exit `0` (`landmarks=8 active=106 preview=true`, `0` console errors; Phone + Desktop Meadow screenshots visually verified).
  - Cold Sentinel `@verifier-sfp` (`#239`): `[verified] PASS`.

## Next
- Owner playtest of private build in Studio Seat 2; address any owner feedback and iterate; keep Universe `10788778102` strictly private until explicit owner sign-off.

## Run log
- 2026-12-17 (`50763fc`): 106/106 NB3 voxel creature roster, 8 zone landmarks (`0` non-voxel violations), `#199` + `#231` HUD/emoji/perf fixes, `63/63` specs PASS, Studio Seat 2 visual proof (`0` errors), `@verifier-sfp` cold PASS (`#239`), safe build generated cleanly (`swap == safe`, private).
- 2026-12-17 version 2 (79aaaf6): used playbook 45 launch-today, safe-set publish gate, player panel (DeepSeek via Go), two cold reviews (DeepSeek verifier), Studio smoke and hands-on drives on the safe build; added to the playbook: build_safe must protect Roblox engine names (SourceSansBold), comments are scrubbed and every built script is compile-checked, a panel playthrough of the shipped file finds what specs and gates cannot
