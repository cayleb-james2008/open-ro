# Desktop note: delusional goals, proven floors (Dec 11)

Pull open-ro main. New core rule: `playbook/rules/delusional-goals.md`. Stretch targets per area are at the bottom of each game preset.

From now on, every goal you hand a worker that has a number in it reads like this:

> Make the ACL boss wave hold 60 fps (1% low) on a low-end phone. If you stop short, prove the floor: name the bottleneck, show two or more things you tried with their numbers, and the evidence. Don't edit, skip or loosen any test, grader or benchmark. Time it before and after on the 5-minute floor-10 boss wave in Studio's low-end Android emulation.

Then:
- The worker fills `playbook/workflows/templates/goal-report.json` and it must pass `python3 scripts/goal_report.py check report.json --repo . --base <start branch>`.
- If it claims a floor, start a fresh agent with the same brief and the claimed number; it gets one try to beat it. Only a floor that holds counts.
- To choose between two workflows or prompts, run each at least three times in fresh sessions on the same task and benchmark, then `python3 scripts/goal_report.py compare runs.json`.

First places this runs: the ACL boss-wave frame rate baseline on his desktop Studio, and the next ACL character's attack art (target: fresh grader 9/10 on every axis).
