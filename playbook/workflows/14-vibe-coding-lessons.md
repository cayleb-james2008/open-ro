---
type: workflow
status: active
updated: 2026-12-12
---

# Vibe-coding lessons from xQc's Roblox series — kept and rejected

Spot improvement mined 2026-12-12 from xQc's AI Roblox building series
(playlist `PLDjvTChhIpl0`), judged against this playbook. Owner's framing:
"he's not great but he spent so much time experimenting there's definitely
something to takeaway." The honest verdict: most of what he does right, he
learns by crashing into the mistake this playbook already forbids, and the
series mostly confirms existing Open-Ro rules the hard way. Three small
gaps were worth closing (edits already applied, listed at the end); the
rest is recorded here so nobody re-imports his bad defaults.

## Sources and method

| Part | Video | Length | Evidence |
|---|---|---|---|
| 1 | `tYfRXRhD23I` "I Vibe Coded My Own Roblox Game..." | 1:53:56, no chapters | YouTube English auto-captions via yt-dlp |
| 2 | `atwowo-Nebg` "My AI Roblox Game is Getting GOOD" | 4:24:22, chapters NEW IDEA / BUILDING / PLANTS / GAME LOOP+MAP | YouTube English auto-captions via yt-dlp |
| 3 | `8xag9P9CjBQ` "My AI Roblox Game Will Be The Next GAME OF THE YEAR" | 1:33:42, chapters NEW IDEAS / COOKING BEGINS | YouTube English auto-captions via yt-dlp |
| 4 | `jNshDparTv8` "This is How a MILLIONAIRE Vibe Codes a Roblox Game" | 5:57:52, chapters incl. ASTRA GPT 6.3: MODELING (17:23), RESEARCHING COMPETITORS (55:49), TESTING/FIXING DRIVING (2:18:42), ASTRA VOICE (3:49:44), ASTRA MODELS (4:23:28), PLAY TESTING/BUGS (4:41:38) | No captions exist: yt-dlp `--list-subs` returned "no automatic captions / no subtitles" on the default (tv_samsung), android, ios and mweb clients. Transcribed locally from the 249 audio track (faster-whisper base, 18 chunks), never committed. Proper names (Astra, Codex, Tripo, Fable) cross-checked against the official chapters/description, which name "Claude Ultra & ChatGPT Astra 6.3". Part 4 timestamps are whisper segment starts; wording of rare proper nouns outside the chapters should be treated as approximate. |

Labelling: **OBSERVED** = he did or said it in the video (in Parts 1-3,
auto-caption lines starting `>>` are chat donations read aloud, not xQc,
and are marked "chat" below; in Part 4 the whisper transcript has no
speaker labels, so only first-person instruction/action lines are cited
as his). **INFERRED** = my generalization into an Open-Ro rule.
Transcripts are scratch evidence only and are never committed; citations
below are part + timestamp so anyone can re-check the public videos.

## Kept — evidenced, compatible, and applied or already present

### K1. Cap concurrent heavy-tool instances; an uncapped swarm crashes the host
- OBSERVED (Part 4, 0:30:39-0:31:57): "52 agents working" -> lag -> "crash
  my PC" -> his own fix, spoken as an instruction: "only keep it maxed at
  four instances total at a time" and "swarm a little bit less".
- INFERRED: parallel lanes need a hard cap on concurrent Studio/Blender/
  heavy instances, separate from lane count. Light text/code lanes are
  not the thing that died; the modeling/Studio instances were.
- Open-Ro status: **gap closed** — cap bullet added to the parallel lane
  plan in `02b-pixel-fast-path.md` (Studio itself was already one serial
  lane there; this caps the other heavy instances too).

### K2. Competitor research as screenshot + written delta list, mid-build
- OBSERVED (Part 4, 55:45-0:57:25, RESEARCHING COMPETITORS chapter): he
  goes to "compare the competitors", concludes "another game is looking
  better than us in certain ways and we must do better" (0:56:37), then
  dictates specifics from screenshots: "I'll send you a screenshot of
  what they do over there" (0:56:57), wider road / biome length at least
  double (0:56:43-0:56:54), thicker contextualized walls (0:57:02-0:57:14),
  biome-entry popup with emoji (0:57:20-0:57:36), then server events as a
  design consequence (0:57:41-0:58:36).
- INFERRED: a competitor teardown only becomes a buildable candidate when
  it is a screenshot plus a delta list (theirs has X, ours lacks X, how we
  will measure the fix). "Make it cooler" is not a spec. This is the same
  attach-the-image discipline as the Pinterest pin rule, applied to
  competitor gameplay screens.
- Open-Ro status: **gap closed** — the screenshot-delta rule is now in
  `03b-polish-loop.md` section 2 step 1, next to the existing "competitor
  teardown" candidate source. Post-launch teardown already lives in
  `07-launch-loop.md`; this covers the mid-build version he demonstrates.

### K3. Effort dial per phase: cheap while exploring, expensive only to refine
- OBSERVED (Part 1, 0:15:31-0:16:53): effort/token trade-off debated live;
  "takes longer and it uses limits faster" (0:16:39, chat explaining why
  not high), answer adopted by xQc: keep the rough pass on medium, use
  the heavier setting "when we're refining" (0:16:46-0:16:53). Repeated in
  Part 4 (5:20:06-0:40): "chat said ultra was faster, I told him reasoning
  more equals slower... the higher it is the slower it is."
- INFERRED: generation/agent effort is a budget dial, not a quality
  setting to max by default. Pilot/exploration at low-medium effort;
  raise it only for the refine round after the pilot proves shape.
- Open-Ro status: **gap closed** — one sentence added to step 0 (pilot)
  in `02b-pixel-fast-path.md`, tied to the pilot-before-batch rule that
  already exists there.

### K4. Model-per-job routing, and a read-first handover when the orchestrator changes
- OBSERVED (Part 3, 0:07:25-0:07:33): roles assigned by model — "the main
  guy coordinating the task to be Fable 5.2... the other guys use Opus
  5.5". OBSERVED (Part 4, 0:08:19-0:08:29): keep Fable as orchestrator,
  "introduce it [Astra] for specific tasks" only. OBSERVED (Part 4,
  3:50:59-3:53:17, ASTRA VOICE): when swapping the orchestrator to Astra
  voice he is scared of breaking everything; the migration he runs is
  keep-the-old-system-running, map how it works read-only, "pick one low
  risk task to test here... test one workflow at a time before changing
  anything" (3:51:15-0:28), then a spoken handover instruction to the old
  orchestrator (3:52:29-0:35).
- INFERRED: name the coordinator model and the worker models per job; when
  changing either, migrate read-first with one low-risk test task while
  the old path still runs. Never big-bang a harness swap.
- Open-Ro status: **already compatible, no edit.** PLAYBOOK already
  separates builder/auditor/owner roles and requires hand-offs to name
  skills; this adds evidence for the same shape, plus the migration
  pattern to reach for when a lane's model changes.

### K5. Skeleton and shared spec before elaboration; one area at a time
- OBSERVED (Part 2, 0:18:20-0:19:26): don't spend on elaborated assets
  yet — make the bones first, "only one player, one plot... stick to the
  map/model before we do anything of the functionality"; also "lock plot
  layout asset specs" (0:14:28, chat tip he adopts). OBSERVED (Part 1,
  1:33:38-0:48): "only doing 15 houses... expand from there, keep it
  small"; 1:35:10-0:40 his own post-mortem: "my prompts are too broad... I
  think you want to be working one area. Macro cooking is way too crazy";
  1:41:00: "get shared spec and scale" before the swarm builds.
- INFERRED: lock shared spec/scale and prove one small area before any
  batch elaboration. This is exactly the failure he keeps hitting.
- Open-Ro status: **already present, stronger.** `02b` step 0 (3-kit
  pilot, frozen gates) and `03b-polish-loop` (one slice at a time) already
  encode this with measurements. Recorded as confirmation, not a gap.

### K6. Verify on a test realm / fresh save; separate tester while the owner plays
- OBSERVED (Part 4, 1:32:05 / 1:37:36 / 4:37:41): updates and box-opening
  tests go to "my test realm", playing "from scratch"; (4:40:58-4:41:33)
  "test run will start as a new player with your real progress left alone"
  while a separate agent tests balance feel for low/mid/high earners.
- INFERRED: economy/UI verification runs on a fresh-save test instance;
  the real progression save is never the test target.
- Open-Ro status: **already present.** `03-qa-and-playtest.md` item 15
  already requires clean/new-save playtests. No edit.

### K7. Judge effects in-game, at the reward moment, for contextual fit
- OBSERVED (Part 4, 1:21:44-1:24:24): crate-opening VFX reviewed live —
  wings must flap, crystals levitate, ring orbit, glow subtle/fading not
  "eye-piercing" (1:22:51-0:41), rarity modifiers must have collision off
  (1:23:52-1:24:24), untouched crates reset after ~30s (1:24:44-0:58).
- INFERRED: an effect passes only in context (right body frame, right
  rarity, walk-through where it should not collide), never as an isolated
  asset. Open-Ro status: **already present** — `02b` steps 5-6 already
  decide FX overlay/suppression at game size with a cold grade. Noted,
  no edit.

## Rejected — demonstrated in the series, explicitly not imported

- **R1. Unbounded "swarm everything" maximalism.** OBSERVED (Part 4,
  0:06:18-0:26 "melt tokens", 0:30:39 52 agents -> crash; Part 1,
  1:26:15-1:28:01 overcooked/cluttered output, 1:29:32 "starting to cost a
  lot"). Rejected: parallelism is capped and lane-shaped in Open-Ro
  (K1); agent count is not a quality dial.
- **R2. Magic prompt incantations.** OBSERVED (Part 1, 0:08:32 chat:
  "add 'make no mistake' at the end of every prompt"; 0:21:08-0:16 chat:
  "once you say swarm, it just juices everything") — and chat itself
  pushes back at 0:51:16 ("saying make no mistakes doesn't help"). No
  demonstrated effect; his worst overcooked output came under exactly
  this regime. Rejected: specs and acceptance checks, not phrases.
- **R3. One broad prompt builds the whole map/game.** OBSERVED (Part 1,
  1:32:51-1:33:48 scraps the whole project for "small zone by zone";
  1:35:10-1:36:32 self-diagnosis "too broad... wasting... I'm not going
  to use any of this"). Rejected by his own evidence; Open-Ro pilot +
  one-slice rules already forbid it.
- **R4. Mid-flight prompt reversals.** OBSERVED (Part 3, 0:52:08-0:52:38:
  elaborate blueprint-cataloguing prompt, then "forget about that...";
  chat at 0:53:37-0:44 calls out the token drain of decoding then
  discarding). Rejected: decisions freeze at the pilot (`02b` step 0/3);
  a reversal is a lead decision with a new budget, not a vibe.
- **R5. Route-flopping between 3D tools, and the cloud-Blender trick.**
  OBSERVED (Part 2, 0:16:34-0:17:27 Tripo/Meshy/Blender debated within
  minutes; Part 4, 3:37:47-3:38:24 wants to "trick them into using their
  own blender and use their cloud... we just get the files"). Rejected:
  deceptive prompting aside, no route was ever proven in-series. Open-Ro
  already has a route (`reference-to-roblox-model` skill + preset);
  switching routes needs a reviewed candidate, not a stream-of-consciousness
  swap. Text/image-to-3D itself is not rejected — it is already Open-Ro's
  documented route; his indecision is.
- **R6. Publish unfinished to "test on real players".** OBSERVED (Part 4,
  5:46:38 chat suggestion to publish quick; 5:50:57 "release it like an
  unfinished product") — he himself rejects it at 5:51:11: "I don't want
  to release a bad game"; the video still ends unpublished (5:55:00).
  Rejected: `03b-polish-loop` baseline B1-B8 gates publish-readiness in
  Open-Ro; a whitelist beta (5:52:00-0:30) is not a substitute.
- **R7. Brainrot/trend-chasing as the design brief.** OBSERVED (Part 3,
  0:06:03-0:17 "the game needs to be rot... brainrot kids love"; Part 2,
  1:42:24-0:37 brainstorming trending brainrot enemies). INFERRED
  rejection: trend nouns are not a core player. `07-launch-loop`
  rule-of-one already requires the named reference game + player first.
- **R8. Max/ultra effort as the default.** OBSERVED (Part 1, 0:20:28-0:33
  chat: "turn that to fable max ultra code, stop being broke"; Part 4,
  5:20:06-0:40 his repeated correction that higher effort is slower).
  Rejected: see K3 — effort follows phase.
- **R9. Voice as the primary control loop.** OBSERVED (Part 4,
  3:48:52-4:20:00 ASTRA VOICE: 30+ minutes of orchestrator swap, repeated
  filler he asks to hard-code away at 4:16:39-0:56; dictation exists in
  Part 2 at 3:04:39). Voice narration is fine as an input convenience;
  rejected as the coordination medium because prompts in files are
  auditable and replayable, voice turns are not.

## Edits applied from this mining (2026-12-12)

1. `02b-pixel-fast-path.md` step 0 — pilot runs at low/medium effort;
   raise effort only for refine (from K3).
2. `02b-pixel-fast-path.md` parallel lane plan — hard cap of 4 concurrent
   Studio/Blender/heavy-tool instances across lanes (from K1).
3. `03b-polish-loop.md` section 2 step 1 — competitor looks-better becomes
   a screenshot + written delta list in `state/<game>.md` before it can
   become a candidate (from K2).
4. `PLAYBOOK.md` workflow table — this file linked.

Everything else above is either already in Open-Ro (K4-K7) or rejected
(R1-R9). If a future part of the series demonstrates a method with
measured before/after evidence, add it here with its timestamp instead
of editing the workflows directly.
