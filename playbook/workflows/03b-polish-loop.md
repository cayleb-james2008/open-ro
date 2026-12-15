---
type: workflow
status: active
updated: 2026-12-12
---

# Polish loop — baseline, then highest-leverage slices

Trigger: you think the game is done, or the owner says "complete the game". From that moment the job is no longer "add the next feature". The job is: prove a solid baseline, then keep taking the single highest-leverage improvement (fix, fun change, UI refactor, architectural change — nothing is off limits) until the owner stops you or the evidence says there is nothing left worth taking.

Skills: studio-pipeline, game-feel-juice, ui-critic-rubric, launch-loop, watch-and-map (load the ones the slice touches; naming one in words does not count).
Reads with this: 03-qa-and-playtest.md (how to prove a build), 07-launch-loop.md (funnels, D1/D7, discovery), 01-economy-and-balance.md (reward cadence, difficulty). This workflow does not replace any gate in them.

owner(2026-12-11): "Now I want to integrate a polish step to open-ro games that when you think your done, or the user wants the game completed. you must find a solid baseline level of completion for the game, then continuously iterate on the game with the HIGHEST leverage improvements, fixes, changes, ui refactors, architectural changes, literally nothing is off limits towards creating a more fun, tuned game for the roblox algorithm and actual AAA game studio standards. Now making sure each change is high leverage is the hard part so youll have to have a seperate agent audit you/analyze what methods we have defaulted to avoid losing high quality changes over long horizon tasks."

Three roles, never collapsed into one person/agent on the same slice:
- Builder — proposes and builds slices, gathers before/after evidence.
- Auditor — a separate fresh-context agent who checks the baseline, re-ranks leverage, and hunts method drift. The builder cannot self-approve a leverage ranking or a baseline pass.
- Owner — the only one who can say "complete", and the visual gate for player-visible/art/UI changes. Spend, upload, publish, ads and posting still need his explicit yes per rules/standing-rules.md; "nothing off limits" expands the kind of change considered, never the authority to ship it.

## 1. Baseline bar — no polish before this passes

"Solid baseline" is observable, not a feeling. All rows must be yes with evidence, verified by the auditor, before the first polish slice. Copy the template (03b-polish-loop-checklist.md) into the game's state/<game>.md or task folder and fill it per game.

| ID | Baseline item | Pass looks like |
|---|---|---|
| B1 | Boots | Cold join/boot reaches the first playable screen on the target device class, inside the game's load budget (preset or state number; if none exists yet, record the measured time and set the budget now) |
| B2 | Core loop end-to-end | Join -> first core action -> reward -> progression/save -> rejoin, walked for real (real clicks, live path, save intact, no duplicate reward). Genre example (card/idle): join -> first summon -> squad/battle -> floor advance -> rejoin |
| B3 | Time-to-fun | A fresh player reaches the first satisfying reward/core moment unaided, timed in a playtest. Record seconds and where they stalled; a stall with no recovery is a no |
| B4 | Gates green | The game's own verify/release gates pass on the exact build being baselined; capture checks pass (scripts/verify_captures.py); no P0 defect known (P0 = blocks play, loses/corrupts save or currency, soft-lock, crash loop). Open P1s are listed and become polish candidates, not secrets |
| B5 | Studio-verified on target devices | Desktop + mobile viewports (e.g. 1920x1080 and 844x390, or the preset's set), real Studio clicks and verified captures per 03-qa-and-playtest.md; gameplay video cut from the core loop if the game is near publish |
| B6 | Performance budgets measured | FPS (with 1% low if available), memory and load time measured on the named low-end target (emulation setting recorded). Numbers are measured or labelled modeled — never presented as measured when they are not |
| B7 | Instrumentation if it will ship | Named funnels at the main transitions (join -> first core action -> first progression step -> return) and ad tags where ads are planned, per 07-launch-loop.md / 11-release-packaging.md. A prototype that will not ship yet may mark B7 "n/a — pre-ship" and say so |
| B8 | Known-defect list | Every known defect and debt item (deferred Studio passes, placeholder art, unproven paths) written down with severity. "None known" must mean someone looked, and the auditor says where |

Any no = baseline-fix work comes first, taken through the same one-slice loop below. Claiming "basically done" with a baseline no is gate-chasing, not completion.

## 2. The iterate loop — one highest-leverage slice at a time

Repeat until section 4 says stop:

1. Generate candidates widely. Sources: playtest notes and captures, funnel drop-offs, live analytics (CTR, first-minute exit, D1/D7, session length), competitor teardown, bug/QoL audits, performance profiles, owner play notes. When a competitor looks better, capture the specific screen and write the delta list into state/<game>.md (what theirs has, ours lacks, how the fix will be measured) before it can become a candidate — "make it cooler" is not a candidate (xQc series, Part 4 0:55:45-0:57:25; see `14-vibe-coding-lessons.md` K2). Fixes, tuning, UI refactors and architectural changes all compete in the same queue — an architectural change that removes a whole class of bugs can outrank ten cosmetic fixes. UI/art slices are scoped as sheet generations matched to the game's one theme reference and sliced in post, never solo-generated icon by icon (per-character card/banner art excepted; see 02b-pixel-fast-path.md).
2. Rank by leverage (auditor-checked, section 3). Score each candidate 1-5 on:
   - Reach — how many players/sessions hit this. Evidence: funnel counts, live analytics, or playtest frequency, in that order of strength.
   - Gain — player-visible value if it works: fun moment added, churn/stuck point removed, seconds saved, crash/confusion gone, perceived quality up.
   - Evidence strength — measured live (x1.0) > measured in Studio/playtest (x0.8) > blind-playtest observation (x0.6) > modeled estimate (x0.4). A modeled gain is labelled modeled everywhere it is quoted.
   - Cost — build + verify + owner-review time.
   - Risk — regression surface: save/economy, performance, other screens, asset churn.

   Leverage = (Reach x Gain x Evidence) / (Cost + Risk). The arithmetic is a sorting aid, not truth: the auditor re-scores independently, and any candidate whose ranking depends on one person's unchecked estimate gets flagged, not promoted.
3. Judge "Roblox-algorithm / AAA quality" from evidence we can actually get. Roblox discovery rewards retention and session behaviour, so the usable proxies are: session-loop length and repeat sessions (D1/D7 when live), reward cadence (time to first reward, gap to the next), difficulty curve (win/fail/floor-advance shape), onboarding time-to-fun and churn at each named transition (B3/B7 funnels), and performance budgets (B6) — a beautiful game that loads slowly or janks on phones loses the same players. "AAA standard" is translated the same way into observable bars from the preset and QA workflow: no placeholder shipped as final, readable-at-a-glance UI, consistent art density/scale, honest toggles, audio present and permitted. Before a game is live, all of these are Studio/playtest measurements or explicitly modeled estimates — there is no algorithm score to cite, and nobody invents one.
4. Take exactly one slice: the top-ranked candidate. Write its hypothesis in state/<game>.md first: "if we change X, then Y (observable) improves by Z, measured by <before/after method>." Smallest complete change that tests it; do not bundle the next slice in.
5. Verify on the real path. Real Studio clicks on both target viewports, verified captures, save/economy checks if touched, performance re-measure if the slice touches perf/art, and the owner visual gate where the change is player-visible. Before/after numbers recorded — or "no live data yet, modeled" written plainly.
6. Record and re-queue. Result vs hypothesis, evidence paths, what it cost. Failed hypothesis = revert or park the slice, keep the lesson in state/. Then regenerate/re-rank the queue (a finished slice often exposes the next one).
7. Pay Studio debt before claiming progress. A slice merged on script/CI evidence alone carries a deferred-Studio-pass debt line in the checklist. Debt older than one auditor cycle blocks taking new feature slices until the passes are run and recorded.

Worked example (game-generic despite the names): in the Anime Pixel X takeover, thin-wrapper merges and a ranked QoL audit (W15, docs/QOL-AUDIT.md in the game repo) produced good candidates, but several Studio passes were deferred. Under this loop those audit items enter the queue unranked until the auditor re-ranks them, and the deferred passes are baseline/debt repayment (B5/B8), not optional extras after new features.

## 3. The separate auditor — drift control over long horizons

Who: a fresh-context agent who did not build the slices under review. Not the builder's session, not a rubber stamp reading the builder's summary — it reads the diffs, evidence files and state/<game>.md itself, and reproduces any finding it relies on before stating it as fact.

Cadence: (a) after the baseline checklist is first claimed complete, (b) after every 3 polish slices or one week of polish work, whichever comes first, (c) before anyone claims the game is complete or ship-ready. The auditor signs the baseline and each leverage re-ranking; the builder may propose, never self-approve.

Hunts specifically for method drift:
- Gate-chasing vs player-visible value — slices that exist to turn a check green with no observable player gain, outranking real fun/confusion fixes.
- Deferred verification debt — merged slices whose Studio/device pass, capture, or owner visual is still owed (B5/B8 lines aging unchecked).
- Test-pin / spec-correction creep — pins, expected values or specs edited to match new output instead of fixing the cause; any such edit needs the reason recorded and the auditor's eye on it.
- Rework causes repeating — the same failure class (mock-proven paths, unverified art wired early, mobile never opened) appearing in slice after slice.
- Quality erosion — performance, art density, UI glanceability, or placeholder creep drifting down while the queue celebrates counts of finished slices.
- Leverage inflation — modeled gains quoted as measured, Reach/Gain scores nobody can source, high-risk slices ranked by enthusiasm.

Output (one report per audit, kept with the game state, e.g. state/<game>.md or docs/polish-audits/<date>.md):

Auditor report — <game>, <date>, auditor <session/agent>, slices covered <n>
Baseline re-check: B1..B8 yes/no (evidence path per row; changed verdicts explained)
Debt: deferred Studio/visual/perf passes owed, oldest first
Drift findings: [finding, evidence (file:line / capture / log), severity, reproduced yes/no]
Leverage re-rank: auditor's top 3 with Reach/Gain/Evidence/Cost/Risk scores and modeled-vs-measured labels
Next slice: ONE recommendation (or "pay debt first: <items>")
Builder disagreements: <item, builder's claim, auditor verdict, owner tie-break if escalated>

A drift finding with no reproduced evidence is recorded as a suspicion, not a fact. The auditor can veto the builder's next-slice pick and send it back to the queue; disputes the builder will not accept go to the owner with both positions written down.

## 4. Stop / continue

Continue while any of these hold: the owner says keep polishing; the re-ranked queue still has a candidate whose expected gain clearly beats its cost+risk on sourced evidence; baseline debt (B5/B8) is unpaid.

The loop stops (polish complete, not automatically published) when all hold:
- The owner says the game is complete, or the auditor-certified queue is exhausted: the top remaining candidate's sourced gain no longer beats its cost+risk (record the scores and the evidence behind them).
- A fresh baseline re-check (B1-B8) passes on the final build, auditor-signed.
- No P0 defect open; every remaining P1 is listed with an owner-visible disposition (fixed later, accepted, or cut).
- Deferred Studio/visual/perf debt is zero.

Three failed attempts at the same slice: stop that slice, record what was learned, change method or re-queue it — do not keep grinding the same approach. Publishing, uploading, ads and announcements are separate owner-approved acts under rules/standing-rules.md and 03-qa-and-playtest.md; finishing the polish loop never substitutes for them.