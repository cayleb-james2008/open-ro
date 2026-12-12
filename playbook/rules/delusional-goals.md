---
type: rule
status: active
updated: 2026-12-11
---

# Delusional goals, proven floors (core principle)

owner(2026-12-11), sending Hassan's test of Lauren Tan's post that prompts "should feel a little delusional": "Good but expand it so much further than that". The test, in the reel's words: a log parser took about seventeen seconds; "Make it faster" got 24 to 42 times faster; "Make it a hundred times faster" got 50 to 60 times and stopped, saying 100x was not possible; the same ask with "If you're saying that that's the floor, you have to prove that it's the floor, number one. Number two, no touching the test, and number three, you have to time everything" beat 100x. "Delusional goals do actually work, but you have to ask the AI to prove where the limit is."

## The rule, for every brief with anything measurable

Frame time, load time, memory, a grader's score, retention, click-through, credits or minutes per character, games or updates shipped: if it is a number, the brief carries:

1. **An extreme target.** Aim well past what seems reasonable (the stretch targets in each game's preset are the starting point). A brief with no number is not finished.
2. **Prove the floor.** Stopping short is allowed only with proof: the bottleneck named, at least two things tried with their measured results, and the evidence (a profile, a measurement, the math). "It's not possible" without that is not an answer.
3. **Don't touch the tests.** Never edit, skip, delete or loosen a test, grader, rubric or benchmark to get a better number. Adding new tests is fine.
4. **Measure everything.** One fixed, named benchmark, run before and after. A result claimed without a before and after number on that benchmark doesn't count.

## A floor is checked, not believed

A claimed floor stands only after a fresh agent, who did not do the work, gets one try to beat it with the same benchmark and the same rules. If it beats it, that was not the floor: carry on from the new number.

## The automatic check

Every such result ships with a goal report (`workflows/templates/goal-report.json`) and passes `python3 scripts/goal_report.py check report.json --repo <checkout> --base <branch it started from>`. It fails a report with no target, no named benchmark, no before or after number, a different benchmark before and after, an unchallenged or beaten floor claim, or an edited, renamed or deleted test, grader, rubric or benchmark file.

## Picking between workflows or prompts

Use the reel's test design, not impressions: the same task, each variant run at least three times in fresh sessions, measured on the same benchmark. `python3 scripts/goal_report.py compare runs.json` ranks them by median and says whether the win is clear or the runs overlap.

## Briefs and desktop notes

State the goal as an outcome with its number and the three conditions, never as a step script: "Make the ACL boss wave hold 60 fps on a low-end phone. If you stop short, prove the floor. Don't touch tests or graders. Time it before and after on the 5-minute boss-wave benchmark." Template: `workflows/templates/goal-brief.md`.
