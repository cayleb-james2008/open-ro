---
type: workflow
status: active
updated: 2026-12-15
---

# Live-ops safety
Skills: `game-update-run`, `launch-loop`.
proposed(claude, 2026-12-15): the method below is a suggestion, not an owner gate. Roblox facts carry their source; owner rules are in [standing rules](../rules/standing-rules.md).

A publish reaches real players and real saves. Release steps: [35](35-release.md).

## Before publishing
- **Flags:** every new system, event or offer has a switch read by the server, default off for anything risky, that can be turned off without a new feature build.
- **Save compatibility:** servers on the old version keep running for a while beside the new one. Only add fields; never rename, retype or delete one that live saves use. Load a saved fixture from each earlier schema in the specs ([36](36-server-authority-and-saves.md)).
- **Remotes and ids:** keep old remote names, item keys and product ids working.
- **Backup:** note the live version number; download the place before a large change.

## After publishing
- `scripts/live_diff.py` parity, then the error report, purchase failures and save errors.
- Broken: switch the flag off first. Otherwise roll the place back in Creator Hub > Version History. A rollback restores code, **not data**: saves written by the new version must still load in the old one.
- Record what happened in `state/<game>.md` and add the check that would have caught it.

## Dated Roblox changes
Check these on every release until done.
| Date | Change | Do |
|---|---|---|
| 15 Dec 2026 on | Mobile pre-roll ads (free games only) start gradually with a small group in games needing no changes; games needing changes from 15 Feb 2027 | [test join timing](39-analytics-and-onboarding.md) |
| 21 Jan 2027 | `GetProductInfoAsync` returns `ProductId` 0 for assets and passes ([notice](https://devforum.roblox.com/t/5027794)) | use the id you passed in |
| 18 Feb 2027 | Avatar Joint Upgrade on for every R15 game, no opt out ([notice](https://devforum.roblox.com/t/5011479)) | test animation, ragdoll, accessories, weapons; code that expects `Motor6D`, `C0`/`C1` or `AccessoryWeld` on player avatars must change |
