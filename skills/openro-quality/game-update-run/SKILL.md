---
name: game-update-run
description: Run a bug-fix, polish or update patch on one of the Roblox games the Open-Ro way, and record what the run added to the playbook. Use for any patch, update run, release or bug-fix batch on a game.
---

# Game update run

0. Open the integration ledger (vault `projects/open-ro-integration.md`) and land this game's open rows in this run ([source intake](../../../playbook/workflows/27-source-intake.md)).
1. Read [the workflow](../../../playbook/workflows/23-update-run.md) in full and follow it.
2. Read the target game's `playbook/state/<game>.md` and preset before changing anything.
3. Run the [game feel gate](../../../playbook/workflows/26-game-feel-gate.md) on what a new player sees (`proposed(claude, 2026-12-14)`).
4. Before you call the run done, write its run line: which workflows you used and what you added to the playbook (`nothing` if nothing).
