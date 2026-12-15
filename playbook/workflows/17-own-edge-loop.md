---
type: workflow
status: active
updated: 2026-12-12
---

# Own-edge loop: beyond what is public

owner(2026-12-12): "Additionally everything we learned and are adding from the discord servers/online is the currently top, publically available work, so beating 99.9% but we really wanna push that top 0.0000001% of profitable roblox developers. this honestly applies to our whole harness, what we learn online by really digging deep beyond whats just on youtube or around on discord, reddit, etc... its still only better that 99%, and we need to build the ability to scale that 1% while also intaking whats online which may move faster then our own research and improvements can keep up. we are literally just trying to keep up and go a bit beyond that proactively and autonomously. ALSO discord doesnt top the stuff youve learned from professional engineers from youtube when it comes to true ai/harness engineering work a majority of time/use descresion."

Public methods (YouTube, Discord, Reddit, the DevForum, free kits) are the baseline any serious developer can copy. The edge is what only our own games and tests can tell us, and the speed of the loop: outside methods arrive daily through the harness intake (the watched channels include Tap's interviews with profitable Roblox developers), and each one is measured instead of debated. Every Open-Ro workflow follows this loop.

## The loop

1. **Intake, continuously.** Outside methods land as candidates in the vault inbox: `fleet ratchet scout` (watched releases), the self-improvement run's web scout, saved references (`fleet ref add`) and community re-audits such as [16-community-methods](16-community-methods.md). A candidate is never a default.
2. **Rank by source and evidence.** For Roblox craft, measured results from profitable games (ours first) outrank creator or Discord tips. For agent and harness engineering, professional engineers' talks, official docs and releases, papers and measured evals usually outrank Discord tips. Use judgement. Prefer what is specific, measured and not yet common knowledge.
3. **Test it on our own work, with an extreme target.** Per [delusional goals](../rules/delusional-goals.md): one fixed benchmark, a before and after number, and a target well past what seems reasonable; stopping short needs a proven floor. To pick between our method and an outside one, run the same task with each at least three times in fresh sessions and rank them with `python3 scripts/goal_report.py compare runs.json`; a claimed win passes `goal_report.py check`. Benchmarks: asset quality score and rounds to pass, map QA numbers (triangles, draw calls, walk test), MicroProfiler ms per frame, and for live games the funnel in [07-launch-loop](07-launch-loop.md) (click-through, first-minute exit, D1 and D7, playtime) read from Creator Hub.
   **Trap:** for a self-invented route (not a method comparison), grade early against owner-confirmed anchors in the real target and drop the route after two sub-bar rounds instead of grinding more rounds; three rounds once went into a self-invented 3D route (sheet-carve voxels, code-built voxels, image-to-3D) that never came close.
4. **Keep or drop.** A win becomes the default in the matching workflow with its evidence linked. A loss is written down so nobody retries it blindly.
5. **Ledger.** Every test, win or loss, goes in the vault (`~/Work/vault/projects/roblox.md` Log, or the game's own note), so the next session starts from our results rather than the public baseline.

## Candidates queued on 12 Dec 2026

From the fwjelaa vault and kits (notes CC BY 4.0, kits ask for credit to fwjelaa; the private review is `~/Work/assets/fwjelaa-vault/REVIEW.md`) and the kel's vault re-audit:

| Candidate | Where it would land | Test and pass bar |
|---|---|---|
| Quality ledger for assets: a pre-flight from past wins, a 0-10 score with hard caps, fix the lowest item, distil recipes every ~10 entries | [02-art-pipeline](02-art-pipeline.md) | Next 20 assets: first-draft score rises and rounds to pass fall |
| Map QA numbers: shot list, two-client walk test, phone and PC triangle and draw-call budgets | `skills/openro-quality/world-craft-bar` | One simulator map in a test game passes the walk test inside budget |
| Luau bench harness: warm-up, median of 7, heap delta, per-frame budget | [03-qa-and-playtest](03-qa-and-playtest.md) | One hot system; wins under 0.1 ms per frame are ignored |
| Ragdoll fixes (stumble, knockdown, get-up) | a new skill only after the test | Two-client sandbox; ideas only, the kit has no licence |
| Faceted-blocky wording, reference folder, Toolbox base (already defaults from kel's vault) | [16-community-methods](16-community-methods.md) | Measure them on the next 10 models instead of assuming |