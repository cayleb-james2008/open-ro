---
type: template
status: active
updated: 2026-12-11
---

# Goal brief (delusional target, proven floor)

Goal: <outcome in plain words>, measured as <metric>, <lower|higher> is better.
Target: <a number well past what seems possible; start from the preset's stretch target>.
Benchmark: <one fixed, named benchmark: command, scene, device, data set>; run it before you change anything and after.
Why: <who it's for and what it changes for them>.

Conditions:
1. If you stop short of the target, prove the floor: name the bottleneck, list at least two things you tried with their measured results, and show the evidence. A fresh agent will get one try to beat it.
2. Don't edit, skip, delete or loosen any test, grader, rubric or benchmark. New tests are fine.
3. Time and measure everything on the benchmark, before and after.

Done: `python3 scripts/goal_report.py check report.json --repo <checkout> --base <start branch>` passes, and the owner sees the before and after (screenshot, GIF, clip or the two numbers).
