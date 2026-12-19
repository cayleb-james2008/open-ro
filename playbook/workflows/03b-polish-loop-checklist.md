---
type: workflow
status: active
updated: 2026-12-12
---

# Polish loop checklist — copy per game

Copy into the game's task folder or state/<game>.md. One copy per game, kept current. Protocol: 03b-polish-loop.md. "Pass" needs an evidence path (capture, log, video timestamp, measurement) — a bare yes is not a pass. Numbers are measured or labelled modeled.

## Baseline (all must be yes, auditor-signed, before polish starts)
- Game / build or commit:
- Date / builder / auditor (different agents):

| ID | Item | Yes/No | Evidence | Notes |
|---|---|---|---|---|
| B1 | Boots to first playable screen on target device class, inside load budget |  |  |  |
| B2 | Core loop end-to-end for real (core action -> reward -> progression/save -> rejoin) |  |  |  |
| B3 | Time-to-fun: fresh player reaches first reward/core moment unaided (record seconds + stalls) |  |  |  |
| B4 | Game gates green on this build; no known P0 defect |  |  |  |
| B5 | Studio-verified desktop + mobile, real clicks, verified captures; gameplay video if near publish |  |  |  |
| B6 | Performance measured on named low-end target (fps/1% low, memory, load) or labelled modeled |  |  |  |
| B7 | Funnels at named transitions + ad tags if shipping (or "n/a pre-ship" stated) |  |  |  |
| B8 | Known-defect + debt list written (deferred Studio passes, placeholders, unproven paths) |  |  |  |

Auditor baseline verdict: pass / fail — signed, date:

## Candidate queue (re-ranked by auditor each cycle)
| # | Candidate (fix / fun / UI / arch) | Reach | Gain | Evidence (live/Studio/playtest/modeled) | Cost | Risk | Leverage | Source |
|---|---|---|---|---|---|---|---|---|
| 1 |  |  |  |  |  |  |  |  |

## Slice record (one per slice, hypothesis before building)
- Slice #: / candidate #:
- Hypothesis: if we change ____, then ____ improves, measured by ____ (before: ____)
- Change made (commit):
- Verification: Studio devices/viewports, real clicks, captures, save/perf checks as applicable:
- Fresh-state player check: start a new save and play the real path past the first screen, recording for each tester the turn of first reward, stuck turns, and the exact on-screen text; any prompt clipped mid-sentence, close/action button that does nothing when pressed, or free action that never reacts after repeated tries is a defect, not a pass.
- Result vs hypothesis (after: ____): kept / reverted / parked, why:
- Route kill rule: grade early against owner-confirmed anchors in the real target; if one approach grades below the anchor in two slices, drop the route instead of trying a third variant.
- Owner visual gate (where player-visible): shown date, verdict:
- New debt taken on (deferred passes owed): none / list:

## Auditor report (after baseline, then every 3 slices or weekly, and before "complete")
- Auditor (fresh context, not the builder): / date / slices covered:
- Baseline re-check B1-B8: pass / fail (evidence per changed row):
- Deferred debt owed, oldest first:
- Drift findings ([finding, evidence, severity, reproduced yes/no]): gate-chasing, deferred Studio debt, test-pin creep, repeating rework, quality erosion, leverage inflation
- Auditor's re-ranked top 3 (scores + modeled/measured labels):
- Next slice approved (builder may not self-approve):
- Disagreements escalated to owner:

## Stop check (all must hold)
- [ ] Owner says complete, OR auditor-certified queue exhausted (top gain <= cost+risk, scores recorded)
- [ ] Fresh baseline re-check passes on final build, auditor-signed
- [ ] No P0 open; remaining P1s listed with dispositions
- [ ] Deferred Studio/visual/perf debt = zero