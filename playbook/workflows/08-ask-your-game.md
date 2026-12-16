---
type: workflow
status: active
updated: 2026-12-09
---

# Ask your game a question
Skills: `launch-loop`.
1. Take the user's plain question ("why do people quit at level 3?") and answer it from real numbers: `python3 scripts/roblox_analytics.py <game>` (or `factory.py measure` with a Creator Hub reading, see [00](00-factory-loop.md)), then the funnel notes in `state/<game>.md` and the creator dashboard. Say what the data can and can't show, and whether the window mixes versions.
2. Suggest exactly one retention or monetization test: what to change, the metric, the number to beat, how long to run it. Run it only after the owner's yes if it touches Robux or prices.
3. Log the result and the lesson.
   - Write the lesson to the `Lessons (what failed, why, fix):` line in `state/<game>.md` in that format: what failed, why, and the fix, so the next question starts from a usable lesson.
