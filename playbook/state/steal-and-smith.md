---
type: state
status: active
updated: 2026-12-16
---

# Steal and Smith

## Now
- Version 4 (16 Dec, commit `6777d9d`) is on the private page: universe 10788635152, place 100891239222041 (https://www.roblox.com/games/100891239222041), HarmonyGames, Studio seat 2. Only the group's owner can play it until it is made public.
- Code: private repo `cayleb-james2008/steal-and-smith` (main), linked at `~/Work/projects/steal-and-smith`.
- The loop matches its four reference games: walk out, timed swing, carry the ore, run home while the golem chases, forge at an anvil (first forge takes 1 ore), treadmill training, Auto Mine toggle, Drop. No test shortcuts (`tests/heist_rules.spec.luau`).
- Proof: `tools/loop_probe.py` (walks, presses E, clicks; 23 of 23 on 16 Dec).

## Open
- Run the player panel on version 4, then fix what it finds. Carried over from the v3 panel: the Passes tab shows only COMING SOON; the second forge plays like the first.
- No art bible or yes/no examples yet (taste).
- The server trusts the forge timing score from the client; time the taps on the server.
- Studio test driver grants gear; with API access on, a Studio session could save it to the real profile.
- No Discord server yet (Discord asks a human check when the bot joins).
- Ask first: making it public, ads, pass prices.

## Status
- No shipped numbers yet. Checks and build commands are in `playbook/games.json`; evidence under `~/Work/scratch/factory/proof/steal-and-smith/`.

## Run log
- 2026-12-16 version 3 (78cd40d): used player panel on this build (3 of 3 stayed and would return), verify, Studio capture; added to the playbook: nothing new for the playbook
- 2026-12-16 version 4 (6777d9d): used loop matched to the reference games; verify; tools/loop_probe.py in Studio (walk, E, clicks); Studio capture; added to the playbook: test shortcuts hid a broken Mine prompt and a reveal card that ignored its own keys; play the loop with real input before release
