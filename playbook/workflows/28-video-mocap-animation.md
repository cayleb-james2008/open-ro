---
type: workflow
status: active
updated: 2026-12-15
---
# Video mocap animation: reference video to R15 clip in a game

Skills: `video-to-r6`. This workflow is the end-to-end method behind [the video-to-r6 skill](../../skills/openro-quality/video-to-r6/SKILL.md); the skill owns the tracking details, this file owns the order, the checks, the game landing and the licences. Read both.

owner(2026-12-14): "for those games, we did hit a major breakthrough with the mocap and actually generating videos of people moving and then using mocap to turn that into animations, and it's perfect. That should be saved as a workflow."

The games this was proven on are the 3D R15 games, Seal an Anime and Fly Anime into Space. R6 games use the same capture with the R6 output (step 3, no `--rig r15`).

## 0. Not for how players move

owner(2026-12-14): "I think the movement from the mocap came out too realistic to the point where roblox players would prefer there own basic running animation for the running, idle, etc... ... large part of making the game feel good, is the running animation and movement feel being the same as those reference games."

Do not mocap run, walk, idle, jump, fall or climb. Players keep their own avatar animations, and units use the set the genre's top games use (identify it from their footage on an R15 or R6 dummy, matching their avatar type). Use capture for signature moves only, and judge those against the same games.

## 1. List the moves from the game, not from taste

1. Take the clip names the game actually plays: the bank in `assets/r15_anims/R15AnimBank.luau` (the `CLIPS` list in `scripts/r15_anim_forge.py` is the source of truth for name, loop flag and priority) and every clip name referenced in the game's `game/src`.
2. One move, one row: bank name, loop or one-shot, source route (step 2), capture file, extras (step 5). A move nobody calls does not get captured; a called move with no capture is a bug to name, not to skip silently.

## 2. Make or pick the reference video

### Source-first character motion (current default)

owner(2026-12-17): "don't use the Mannequin Captures for any of it" and "for signature strikes, for pack reveals and for ... victories and defeats, you want to have probably custom custom animations per character".

For named character work, the rule here supersedes the older generated-reference presets below. Don't use generated mannequin captures for any animation. Study the original character first. For a signature move, reveal, victory, or defeat, choose a character-specific action or pose from original footage, find a continuous usable shot, isolate the lead performer, and capture that motion before stylizing it for Roblox. A reveal can adapt the character's entrance, landing, or posture to the game's reveal rather than copying a literal event from the show. Keep idles restrained: a hand-authored or shared loop is fine when it fits; don't require a custom idle for every character. The same economy applies to ordinary utility reactions if the character doesn't need its own.

Record source, exact selected window, full-body visibility, tracking quality and correspondence to the rig. Reject misleading full-body tracks (cropped framing, cuts, swaps, missing feet, or hidden joints). When good full-body footage is not readily available, use the visible parts of the original shot as a partial track, or study the original character's movement and hand-author the action. Build hidden steps, turns, and recovery poses by hand. Mark which parts are video-tracked and which are authored; never fill gaps with mannequin captures or claim inferred motion was captured. Only polish a verified motion afterward. Use raw footage for private reference, not as a game asset.

### Historical and optional routes

The following routes describe previously used methods. Use them only where compatible with the current source-first rule above. Do not substitute generated mannequin motion for a named character.

**a) AI-generated reference (default for signature moves).** Nobody can act out flying, floating or a power-up, and a generated performer can be directed limb by limb from any angle. Drive Google Flow with `scripts/flow_omni_video.py`, `--mode ingredients`, 16:9, 5 seconds, with a per-clip credit ceiling (`--max-clip-credits 15`):

```bash
python3 scripts/flow_omni_video.py "<camera angle>, the athlete <motion, limb by limb>. <base>" -o ref.mp4 --mode ingredients --aspect 16:9 --seconds 5 --max-clip-credits 15
```

`<base>` (proven, copy it): "The person is a slim adult athlete in a plain fitted dark tracksuit and white sneakers, alone, on a plain light grey studio floor against a plain light wall. The camera is completely still and never moves, no zoom, no cuts. The whole body from head to feet stays in frame with empty space around it the entire time. Realistic footage, sharp, even light, no music, no text."

Direct the motion explicitly: side view for runs and dashes, three-quarter front for poses, punches and throws; "in place as if on an invisible treadmill, without travelling across the frame" for locomotion; name arms, legs, torso lean and timing in the prompt. Do not name a tripod (it gets drawn into the shot). If a run times out, check the Flow project for the finished clip before generating again; generating again spends credits twice.

**b) A real clip found online.** One person, whole body in frame, camera still, motion readable from side or front, 1 to 4 seconds. Crop to the one person first if there are two (a tracker follows whoever it finds). Full-body anime shots with a steady camera can track; close-ups, cuts and flat cartoon sprites do not (a close-up Gojo shot tracked under 20% of frames and was rejected).

**c) A ready-made Kimodo preset (default for everyday moves).** For run, walk, jump, roll, kick, hit-react and death, the NVIDIA Kimodo presets in `Bingeljell/image-to-3dlab` (`image_to_3dlab/motions/*.npz`, 30 presets) are smoother and already at game speed: the video run needed a 2.2x speed-up, the Kimodo run loop is 0.6s in real time. Convert, do not capture (step 3b). Keep AI video for moves with a particular style: ninja sprint, power-up, flying, floating, throws, punches.

The reference video is only studied, never shipped or uploaded (see Licences).

**d) Voxel / Roblox Rig Screenshot -> Omni 1.2 Flash -> Local Mocap (best for custom bosses & stylized characters).** owner(2026-12-15): *"you can take a screenshot of the voxel model you have in Roblox, put it into Omni 1.2 Flash, and then stage it like it's going to be doing a mocap video. It'll act out whatever animation we're looking for, and you can essentially use our local open-source mocap tools, whatever the best ones are"*:

1. Capture a clean full-body Studio or Blender still of the rigged voxel character/boss centered on a plain light studio floor (zero cutoffs from head/horns to feet/tail).
2. Animate it via `flow_omni_video.py` in `frames` mode with `--start-image`:
   ```bash
   python3 scripts/flow_omni_video.py \
     "Side-angle or three-quarter view, the voxel boss performs <exact roar/slam/charge/slash motion, limb by limb>. Plain light grey studio floor, static camera, no zoom, no cuts, full body head-to-feet inside frame." \
     -o boss_ref.mp4 --mode frames --start-image boss_front.png --aspect 16:9 --seconds 5 --max-clip-credits 15
   ```
3. Route the output clip to the matching tracker in step 3: biped rigs (`R6`, `R15`, or R15-joint `Motor6D` biped bosses like `MossGolem`, `VoidOni`, `FrostTitan`, `StormSeraph`, `SolarArchon`) go to `video_to_r6.py` + `openrig-studio` polish; non-human multi-limbed creatures (dragons, wyrms, leviathans) go to `MocapAnything` on forced CPU (`3c`).

## 3. Run the capture

**3a. From video — bipeds (`R6`, `R15`, and biped `Motor6D` bosses)** (MediaPipe Pose Landmarker Apache-2.0 + `retarget_r15.js` MIT in headless Chromium; benchmarked `11.93s` for `60/60` frames on a `2.0s` clip on this machine):

```bash
python3 scripts/video_to_r6.py ref.mp4 --start 0.5 --end 2.5 --name Sprint --rig r15 --out ~/Work/scratch/anim/sprint --frames 8 < /dev/null
python3 scripts/video_to_r6.py ref.mp4 --start 0 --end 4 --name Walk --rig r15 --loop --out ~/Work/scratch/anim/walk < /dev/null
```

Pass `< /dev/null` when running from backgrounded shells so `ffmpeg` inside `cut()` never blocks on `SIGTTIN`. `--rig r15` writes `<name>.luau`, `<name>.json` and a film strip `<name>.png`; add `--loop` for walk, run and idle so the cycle is trimmed seamless. The printed `found/total` is the first quality gate: proven proof runs tracked every frame (for example 60/60 on a 2s Flow sprint clip, 2026-12-14). Under 20% found is an error in the tracker; treat anything well under total as a wrong clip or wrong angle, not as a clip to ship. Cut the segment tightly: 0.2 to 30 seconds, trimmed to the action, no lead-in standing around.

**3b. From a Kimodo preset (everyday biped moves):**

```bash
CUDA_VISIBLE_DEVICES="" HIP_VISIBLE_DEVICES="" python3 scripts/kimodo_clip.py run_b.npz R15_Run --loop --arm-max 72
```

This retargets the preset's 77-joint SOMA quaternions through the same R15 retarget and writes `assets/r15_anims/mocap/R15_Run.json` directly (CPU inference for new Kimodo generations runs ~`35s` per `2.5s` clip; preset JSON conversion is instant). Commit only the converted JSON, never the raw `.npz` presets.

**3c. Non-human / dragon / quadruped creatures (`MocapAnything` MIT) & R6/R15 `.rbxmx` rig toolkit (`openrig-studio` MIT):**

| Tool & Licence | Fits | Local Linux (Strix Halo `gfx1151`) Status | Notes & Guardrails |
|---|---|---|---|
| `scripts/video_to_r6.py` + `retarget_r15.js` (Apache-2.0 / MIT) | Biped R6, R15, biped `Motor6D` bosses | Fast (`11.93s` / 60 frames with `< /dev/null`) | Best default for humanoid & biped boss moves; weak on 4-legged/winged dragons |
| NVIDIA Kimodo-SOMA-RP-v1.1 + `kimodo_clip.py` (NVIDIA Open Model) | Everyday R15 biped presets | Safe on CPU (`~35s` / 2.5s); ROCm segfaults on GPU | Always set `CUDA_VISIBLE_DEVICES="" HIP_VISIBLE_DEVICES=""` |
| `hildlabs/openrig-studio` (MIT, Node `v26.14.0`) | R6 & R15 IK, foot locking, grounding, `.rbxmx` / Luau export | Runs natively (`57/57` tests in `497ms`) | Exact `Part0 * C0 * T * C1^-1` solver + Studio MCP bridge (`RegisterKeyframeSequence`); **R6/R15 only** (no quadruped/dragon IK) |
| `phongdaot/MocapAnything` (`MoCapAnythingV2`, MIT code & `video2pos2rot_epoch60.pt` 464 MB weights + Apache-2.0 DINOv2) | Winged dragons, wyrms, quadrupeds, arbitrary skeletons (`BVH`) | Instantiates on CPU (`38.5M` params in `5.93s`) with forced CPU (`CUDA_VISIBLE_DEVICES="" HIP_VISIBLE_DEVICES=""`) | Needs a matching reference `.bvh`/FBX skeleton (`ref_seq`) and CPU `float32` (`DinoPipe(device, dtype=torch.float32)`). **Commercial warning:** disable/replace `briaai/RMBG-1.4` (Non-Commercial) with Apache-2.0/MIT masking (`rembg` or clean studio backdrop), and keep Truebones Zoo reference terms out of shipped assets |
| `patch-gg/anymove` (Apache-2.0) | Multi-view custom creature/dragon videos | **Cannot run locally** | Requires 12–24 GB NVIDIA CUDA GPU + `fal.ai` key to train per-creature DINOv2 reader; optional cloud/NVIDIA fallback only |

When retargeting articulated custom boss rigs in Roblox (`Motor6D` biped bosses using `HumanoidRootPart -> LowerTorso -> UpperTorso -> Head / Arms / Legs` or dragon trees `BodyTorso -> NeckHead / LeftWing / RightWing / Tail1..3`), drive named `Motor6D.C0` joints cleanly via `KeyframeRigPlayer.luau` or export `.rbxmx` `KeyframeSequence` assets (`openrig-studio`'s `toRbxmx` / `toLuauBuilder` XML/Pose structure applies cleanly to any named `Motor6D` hierarchy).

## 4. Check the clip on a rig, before it touches a game

1. **Offline strip first.** Open the `.png` strip from step 3. Every frame of the rig must read as the reference frame above it. Wrong or frozen limbs: pick another clip or another camera angle and re-capture; do not patch pose data by hand to save a bad capture.
2. **Filmstrip check** on the reference and on any Studio capture: `scripts/anim_filmstrip_check.py` (valid/non-blank frames, motion delta, labelled strip). Put the Studio result beside the reference with `scripts/bar_check.py` before calling a move done.
3. **Run the tests that guard the known failure modes:** `python3 -m pytest -q tests/test_video_r15.py tests/test_r15_mocap_override.py tests/test_anim_filmstrip_check.py`. These cover the defects a cold review found on 2026-12-14 and that are fixed in `retarget_r15.js`: sideways foot yaw (fall back to the hips' forward direction, clamp yaw), elbows/knees bending backwards after a loop blend (clamp the hinge sign), the standing knee-bend depth bias, and over-swung upper arms (see `arm_max`, step 5). If a test fails, the retarget is wrong; fix the retarget, not the test.
4. **Known weak spots** (choose a different reference rather than fighting them): motion straight toward the camera, hidden legs, spins, fast hands.

Plain tracking alone reads flat. The touch-up pass from the skill still applies where a move reads flat in Studio: wind-up before the hit (0.1 to 0.2s), faster strike, 2 to 3 frame hold on impact, overshoot and settle. Record any such edit as a retune in step 5, not as a silent pose edit.

## 5. Retune with the per-clip extras, then forge the bank

Copy the capture JSON to `assets/r15_anims/mocap/<bank clip name>.json` and set extras in that file (the forge reads them; a scratch builder that did this once is `~/Work/scratch/anim/mocap_build.py`, but the JSON keys are the method, not that script):

- `speed`: playback multiplier. AI-video locomotion filmed in place runs slow, so runs get sped up (AnimeSprint 3.0, M1 punch 2.2, Throw 1.8, Dash 1.8, VictoryFlex 1.6, WeightCurl 1.5 in the current bank).
- `legs`: hip-swing gain for runs filmed in place (AnimeSprint 1.3).
- `lift`: studs added to the root to keep a hover (IdleFloatAura 1.05, FlightHero 0.25).
- `pitch`: extra forward lean in degrees (FlightHero 15).
- `arm_max`: degrees an upper arm may pitch (72 in the current bank; the games' specs hold locomotion to 75). No arm clean-up is applied to mocap arms in `mocap_clip` in `scripts/r15_anim_forge.py`, because the video's arms are the point.

Current bank sources (2026-12-14), for comparison when retuning a new set: Kimodo for `R15_Run` and `R15_WalkSwagger`; Google Flow reference video for the other twelve, including the mocap-only `R15_Throw` (there is no hand-made version to fall back to, so the forge skips it only when its mocap JSON is absent).

Forge and format:

```bash
python3 scripts/r15_anim_forge.py
stylua assets/r15_anims/R15AnimBank.luau
```

The forge prefers a mocap JSON over the older IK-solved JSONs, caps each clip at about 30 keys (never above 15 fps; the player blends between keys), and writes `assets/r15_anims/R15AnimBank.luau` plus `ugc_bundles.json`. Re-running it on the committed inputs reproduces the committed bank byte for byte after `stylua` (proven 2026-12-14); if your re-run differs, an input changed, so check `git diff` before believing the new bank.

## 6. Prove it on a real R15 rig in Studio

The offline strip is not the proof. Pose a real R15 character with the forged bank and photograph it:

1. Queue a Studio seat with `scripts/studio_seat.py` and run through the existing headless harness (`~/Work/scratch/anim/studio/run.py` with a job file is the proven example): build a rig, convert its joints to Motor6D, apply each bank clip's frames to `Motor6D.C0`, screenshot several moments per clip, and build one contact sheet of all clips.
2. **Mandatory Live Looping `.gif` Proof for Animation Reports:** Whenever presenting live boss/character animation to the owner, capture a real Roblox Studio viewport video (`x11grab`) paired with a runtime bone-displacement audit (`>= 0.4` studs) AND convert it with two-pass `ffmpeg` into a looping `.gif` (`fps=16,scale=720:-1:flags=lanczos` + `palettegen=max_colors=256:stats_mode=diff` + `paletteuse=dither=bayer:bayer_scale=3`) alongside the 4-frame contact sheet. Never rely on static Blender turntables alone.
3. Judge the screenshots and `.gif` frame by frame against the reference: lean, arm line, leg swing, feet flat or pointed on purpose, no backwards elbows, no sideways feet, clean cutout wings without `Highlight` box artifacts. A clip that reads in the offline strip but not on the rig (scale, C0 offsets, root height) is not done.
4. **Studio safety, learned the hard way on 2026-12-14:** never wrap a Studio run in `timeout` (it skips teardown and can leave Studio open) and never kill Studio with `flatpak kill`; use the harness's safe teardown (close the window, wait for sign-in to reach disk). One seat at a time unless the seat pool says otherwise; publishing jobs go first in the queue.

Proven 2026-12-14: all 14 bank clips posed on a real R15 rig in Studio and photographed (`~/Work/scratch/anim/studio/out/`, log ending "R15_Throw posed 24"), after the cold-review fixes in step 4.

## 7. Put it in a game and verify it there

1. Copy `assets/r15_anims/R15AnimBank.luau` and `assets/r15_anims/KeyframeRigPlayer.luau` to the game's `game/src/Shared/Anims/`.
2. Wire what the game actually calls: confirm every clip name the game plays exists in the copied bank with the loop flag the caller expects (a one-shot lunge stored as a loop, or a missing `R15_Throw`, reads as a bug in play, not on paper). Rename nothing in the game to match the bank; the bank names are the contract.
3. Run the game's own build and spec suite from its repo root and read the result (Fly's core spec passed 4450/0 with the mocap bank on 2026-12-14, reported in the thread that made the clips; re-run it in the game repo, do not trust this line as a substitute). Follow that game's normal branch, merge and publish authority in [03-qa-and-playtest](03-qa-and-playtest.md); this workflow does not grant publish or merge authority.
4. Play it: fresh-session playtest or the [player panel](24-player-panel.md) with captures from real Studio play, camera on the character, for locomotion and for each action move. Report with pictures beside the reference video frames.
5. Update the game state note and the vault project note (Now/Status/Next) with what landed, which clips, and what is still pending. A workflow existing does not count as the move being in a game.

## Licences: what may ship, and what must never

Check the exact model card or licence file of the exact variant you used before shipping a new source. On 2026-12-14 the settled position was:

| Part | Licence | May ship? |
|---|---|---|
| MediaPipe Pose Landmarker models (lite/full/heavy, downloaded per run) | Apache-2.0 | Yes |
| RoAnime tracking and R6 maths copied into `skills/openro-quality/video-to-r6/web/` | MIT (see `web/LICENSE` and `web/UPSTREAM.md`) | Yes |
| `retarget_r15.js` and the capture scripts in this repo | This repo | Yes |
| `hildlabs/openrig-studio` (R6/R15 `.rbxmx`, IK & Studio bridge) | MIT | Yes |
| `phongdaot/MocapAnything` V2 code & `MoCapAnythingV2-weights` (`facebook/dinov2-large` Apache-2.0) | MIT / Apache-2.0 | Yes **only if `briaai/RMBG-1.4` (Non-Commercial) is replaced/disabled** and Truebones Zoo demo meshes/data are never shipped |
| `patch-gg/anymove` (multi-view creature FK solver) | Apache-2.0 | Yes for code, **cannot train locally** (needs 12–24 GB NVIDIA CUDA + `fal.ai`) |
| NVIDIA Kimodo-SOMA-RP-v1.1 presets (`Bingeljell/image-to-3dlab` `motions/`) | NVIDIA Open Model License: model card states "ready for commercial use", models are commercially usable, NVIDIA claims no ownership of outputs. Commit the converted mocap JSON only, never the raw presets | Yes, for this exact variant; recheck if the variant or training source changes (other Kimodo weight licences exist, including R&D terms that would not allow commercial use) |
| Google Flow reference videos; found real-person or YouTube clips | Reference only | **Never ship or upload the video.** Only the retargeted motion JSON/Luau ships |
| GVHMR, WHAM and other SMPL-based capture (and tools built on them, e.g. prompt2rig) | Non-commercial (SMPL terms) | **No. Cannot ship in a commercial game.** prompt2rig was also rejected 2026-12-14 for needing a paid API key and Windows/NVIDIA hardware this machine does not have |

Rule of thumb: a capture model whose licence says non-commercial cannot ship, however good the clip looks. When in doubt, stop and name the source and licence to the owner before using it in a game.

## Proven, and what is not yet settled (2026-12-14)

Proven by running it, not by reading about it:

- Flow reference video to R15 capture tracked every frame (60/60 on a 2s sprint proof re-run in a clean worktree, 2026-12-14); the Chika dance tracked 119/120 in the original run.
- Kimodo preset conversion (`run_b` to a 90-pose R15 JSON), the forge reproducing the 14-clip bank byte-identically (after `stylua`), and the mocap tests in step 4 passing.
- All 14 clips posed and photographed on a real R15 rig in Studio.
- No workflow covered this end to end before this file: the skill covered capture, and this workflow adds source selection, retune extras, the Studio proof and the game landing.

Not yet settled, check before relying on it:

- **Landing in the games is partial.** At the time of writing, Fly's mocap bank sits on its `video-moves` branch, not its `main`, and Seal's copied bank still has 12 clips (no `R15_Throw`) and a different hash from the open-ro bank. Step 7 is not done for either game until both run the same 14-clip bank on their main branches with a green spec run from those repos.
- **Owner-facing proof is pending:** simulated-player play in both games and clips for the owner were still queued in the thread that made the clips (`da90a1c9`, last entry 2026-12-14T21:28Z); the vault ledger row for this work still says DOING/not-yet-in-game, which is now stale in the other direction. Re-read both game state notes before claiming a clip is live.
- **Touch-up beyond retuning** (wind-up/hold/overshoot per move) has not been done systematically for every clip; speed, lift, legs, pitch and `arm_max` were retuned, bespoke timing edits were not.
- **Kimodo licence** was verified against the v1.1 Hugging Face model card in the originating thread, not re-verified here; recheck the card for the exact preset variant before shipping a new preset batch.
- The originating Claude project was stopped on 2026-12-14; landing the 14-clip bank on both games' main branches is now the coordinator's job.

## Promote the owner's approved pass into the default

owner(2026-12-17): "if I grade something a pass, a really good, that becomes the default workflow for completing whatever it is."

- After each review, capture what actually passed, the exact variant or reference, and what still needs work. Update the reusable workflow and the project status together. A pass is scoped: a material pass does not approve motion, and a preview pass does not approve publishing or claim Studio verification.
- Keep the approved look fixed while iterating motion. Start from traceable capture, compare a clean take and the revision with matched framing, and get the movement to read without effects. After that, layer a short camera kick, local impact flash and grounded dust only on the hit; compare the exact same animation on both sides. Favor game-readable effects that don't cover the character or target.
- Check each contact separately. Don't hard-lock both feet through a turning move: when the front foot anchors, let the rear toe remain in contact while the heel and hips turn, then let the shoulders and cape follow. Check actual foot contact, visual weight transfer, room at the elbows and armor, and the silhouette at gameplay size. This is the next candidate check, not an approval of a specific render.
- Snipe For Packs reference pass: Parade Uniform B is the approved material treatment for the likeness study. The owner liked the stronger wind-up/snap pass and localized impact effects; the fixed-foot version still needs more twist. Keep the approved assets and comparisons; only replace the candidate after visual review. No source footage from the show ships with the game.


### Pack reveals: three deliberate inputs and two reveal routes

owner(2026-12-17): "three taps so that the slashes can feel impactful" and "it should be a custom movement or action based on the character".

- In Snipe For Packs, one deliberate tap, click, key press or accepted swipe gets one foil slash; do not queue an automatic flurry after a press or after silence. Slash three opens the pack. Keep an explicit skip/cancel path and reduced-motion behavior distinct from ordinary inputs. A swipe followed by the button's synthetic activation is one gesture, not two. Give each slash an original graphic impact; the third is the strongest tear.
- Standard pulls share the pack pop and then run the character's existing idle; don't author a per-character reveal clip. Only the highest eligible rarity gets bespoke reveals, restricted further to approved, named character assets. Use the character's recognizable move from the original source, not the same flight or emote for every top-tier unit. Retarget what is visible and clearly label any hand-authored portions. Never ship the source footage.
- Proof: on desktop and phone, one and two presses do not open the pack even after a pause; press three opens once. Run separate swipe, batch, skip, and reduced-motion checks. A showcase using a lower-rarity character is an art reference, not permission to change its rank or unlock a bespoke game reveal.
