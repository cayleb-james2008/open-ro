---
type: workflow
status: active
updated: 2026-12-12
---

# Pixel fast path: pin to in-game still, without the takeover detours

owner(2026-12-12): the attack effects from the takeover are "fine, as good as
we're going to get with the pixel animations" and "we almost invested too much
time" — refine the workflow to move faster. This is the short route. The full
rules stay in `02-art-pipeline.md`; this file only orders them so the expensive
mistakes happen in the first five minutes, not after a full pack.

How to read the numbers: measured items name their source lane. Anything
labelled *proposal* is a budget set by this doc, not a measurement. Lane wall
times are NEXT.json mtime minus the later of the lane brief mtime and its
lanes.json start; lanes ran in parallel on a loaded machine (P3 recorded
loadavg 20-28 during its benchmarks), so wall time includes waiting, not just
hands-on work.

## Run these first (cheap checks, before drawing or packing anything)

1. `python3 scripts/pixel_fast_check.py --project <game>` — frames exist,
   manifest hashes current, sheetSize/cell/scale consistent per kit, staged
   assets hash-equal repo files, no stale review receipts. Measured 1.36s on
   the real Anime Pixel X checkout (R1 run, 2026-12-12). Exit 1 with a plain
   list; fix that list before spending an hour anywhere else.
2. The game's render-geometry test on a 3-kit pilot (1 hero, 1 goon, 1 boss),
   not after the batch. K1's first pilot used one unified cell and failed
   `test_phone_layout` (Mahito titan box overlapped a hero); per-clip cells
   replaced it. Geometry is a pilot question, never a batch question.
3. Freeze the gate list at the pilot: frame floor, sprite crop, sprite
   quality (cut frames 0, exact key 0, fringe floor 5px/sheet, tint measured),
   clip-scale drift (8% floor, 3% target — K4), fast check clean. A new floor
   invented mid-batch reopens every kit (see costs below).

## Minimum steps

0. **Pilot geometry.** One canvas/pivot/foot row per size class, per-clip
   native cells, one common cell height per kit, scale aligned across
   idle/attack/hit. Prove it on 3 kits end to end (steps 1-7) before any
   batch. K1 pilot: 13.1 min to first pack, 42.0 min cumulative to the
   allow-scale + 46-packet round (K1, K1/NEXT2). Run the pilot at
   low/medium generation effort — higher effort is slower and burns limits
   faster; raise effort only for the refine round after the pilot freezes
   the gates (xQc series, Part 1 0:16:39, Part 4 5:20:06; see
   `14-vibe-coding-lessons.md` K3).
1. **Pin.** Save the real Pinterest image file and record pin URL + image
   hash. Attach the image itself to every generation call; a URL alone is
   not a reference (owner 2026-12-09, in 02-art-pipeline.md).
   **Reference discipline (owner, 2026-12-12): "only the character, the
   scene, and the goal".** For a generated frame/shot, attach exactly two
   images plus goal text, nothing else by default:
   - **Character ref** — style-congruent with the target output: the shipped
     game sprite when the output is game pixel art, an illustration/show ref
     when the output is illustrated. The step-1 pin stays the recorded
     likeness/provenance record (the master is approved beside it, step 2);
     it is not added as a second, off-style image to a pixel generation.
     An off-style anchor drags the output off-target; that clash is a wrong
     generation, not a creative choice.
   - **Scene ref** — the subject's own-world place (their actual landscape/
     realm from the fiction, or the game's own backdrop assets), as a real
     saved image/crop with its pin/source recorded. No decorative, stock or
     unrelated backgrounds — a mismatched backdrop ref is a wrong
     generation. For an isolated kit sheet on a key colour the scene slot
     stays empty and the goal text says so; never fill it with a backdrop.
   - **Goal text** — the action plus motion, camera and FX direction. All
     the special stuff lives in the prompt text, not in extra images.
   - **Audit every attempt:** record the exact attached-ref list (filenames
     + sha256 + pin/source) with the generation. Wrong refs (off-style
     anchor, wrong/unrelated scene, extra clutter images) make the whole
     attempt rejected: recorded, never shipped, regenerate clean — never
     patch around it.
2. **Sheet.** Owner's image tool draws the 4x4 kit sheet
   (`python3 scripts/pixel_keyframe.py layout` for the prompt);
   `scripts/pixel_frames.py keysheet` slices keys. Approve the master at
   full size beside the pin. Time for pin+sheet generation: *not measured in
   the takeover* — K0 found candidates already drawn (46/47 roster kits
   complete+pass, fire_fist missing), so no lane clock covers model drawing.
   **Sheet-first is the default generation shape** (owner, 2026-12-12):
   assets are generated as sheets — icon sheets, 4x3/4x4 frame/key-pose
   sheets, one-shot start+end sheets, plate/trim sheets — and sliced
   deterministically in post, with per-slice provenance recorded to the one
   sheet generation (sheet path/hash, slice/cell, pin). One theme pass per
   sheet keeps the whole set consistent. Solo single-image generation only
   for per-character card art / banner art and established exceptions —
   never for icon sets or multi-asset batches. On failure regenerate the
   sheet and re-slice; never patch a solo slice.
3. **Keys and animate.** `scripts/pixel_keyframe.py animate` from the kit's
   own keys + recipe: 8-12 drawn poses per action with holds at 24 fps,
   effects on their own layer in the character's colours, always inside the
   canvas. Run the cover check here: any bare-body cell is redrawn covered
   now, not discovered at inventory. fire_fist's bare hit torso was found at
   K0 inventory as a STOP kit and took until K6-ace to clear (measured single
   kit repair+render+pack+packet lane: 12.6 min, K6-ace). Cutscene/ultimate
   panels are not keyframe kits: use source-clip pixelate
   (`15-source-clip-pixelate.md`) for ultimates/X-pairs; generated frames
   are the fallback, start-frame-only for attacks/ultimates (pinned end
   frames only where a loop must close).
4. **Self-check (PNG only).** `pixel_frames.py check` + the PNG contact
   sheet, looked at frame by frame by the builder. Agents never open GIFs
   (models reject them, error 400102); the 24 fps GIF is for the owner.
5. **Pack (one writer).** The game's keyframe packer (game-side, e.g.
   Anime Pixel X `tools/pack_keyframe_kit.py`): per-clip cells fitting
   <=1024 sheets, common cell height, rest-matched scale, per-kit FX-overlay
   decision (suppress the separate FX sheet only when the strike reads clear
   at game size — K3 audit of 46 packed kits found 20 suppress/clear, 17
   keep/bare, 9 keep/weak). Record every changed atlas in the art manifest
   (`record-derived`, pin copied from the master). Batch pack measurement:
   K4 repacked all 46 kits (122 atlas files changed) in a 20.8 min lane.
6. **Cold grade (fresh lane, no builder verdict in the packet).** PNG packet
   at full size, pin left, idle/attack/hit at game display height; verdict
   recorded against the exact sha256 in `.openro/art-reviews/<sha>.json`.
   Measured 1.4-2.5 min per kit, read-only (D3-ace, D3-pirate, D3-saiba,
   D3-swamp, D3-ace2, D3-acefx). A fail fixes the cause in the builder lane;
   only the changed kit is re-graded, at its new hash.
7. **In-game still.** Build the place, stage *this* worktree's assets
   immediately before launch (Anime Pixel X: `tools/stage_studio_assets.py`,
   584 assets in G1/E4), re-run the fast check so staged hash == repo hash,
   then one serial Studio session captures a batch of stills (phone +
   desktop). Whole-game Studio lanes measured 61.1 min (E4) and 75.6 min
   (G1) wall including waits and captures — batch stills into one session,
   never one session per kit.

## What each step cost on the takeover (measured, sources named)

| Step | Measured | Source |
|---|---|---|
| Inventory + packer spec (no packer existed yet) | 5.8 min | K0 |
| Pilot packer, 3 kits, geometry revision | 13.1 min first round; 42.0 cumulative | K1, K1/NEXT2 |
| Clip-timing wiring (attack duration, hit clip) | 32.1 min; 48.7 cumulative | K2, K2/NEXT2 |
| FX-overlay suppression audit+code, 46 kits | 11.8 min | K3 |
| Clip-scale gate + fix + repack 46 kits (worst drift 12.10% -> 5.26%, 8% floor) | 20.8 min | K4 |
| Fragment strip rule + repack (pirate only changed) | 13.1 min | K5 |
| Single-kit cover repair + render + pack + packet (fire_fist) | 12.6 min | K6-ace |
| Single-kit recipe fix + repack (saibaman wisps) | 4.5 min | K6-saiba |
| Single-sheet cell-edge FX fix (fire_fist fx1 frames 9-15) | 5.8 min | K7 |
| Cold grade, read-only, per kit | 1.4-2.5 min | D3-* (6 lanes) |
| Old-route quality rebuilds: cut/key/fringe/tint layers, 49 kits / 245 atlases each round | B-line 161.0 min cumulative over 6 rounds; key-tint+clip-scale round alone 82.8 min | B/NEXT6 cumulative, B7 |
| Key-tint counts behind those rounds | exact-key 46,616px -> 0 (B3); fringe 35,024px/127 sheets -> 0 (B6); tint 1,683,485px/239 sheets -> 0 (B7); packed gate-kind tint still 28,954px/33 sheets report-only (M1, 10.0 min lane) | B3, B6, B7, M1 |
| Whole-game verify speed after P lanes | cold median 42.6s (P2) -> 17.992s fresh-agent run beating that floor (P3); warm cache median 0.629s (P) | P2, P3, P |
| Studio verification lanes (build, stage, captures, waits) | 127.3 / 61.1 / 75.6 min wall | E3, E4, G1 |

## Why it took long: rework causes, in the order to pre-empt them

1. **Packer geometry invented late.** K0 found no keyframe packer existed.
   K1's unified cell failed phone layout; oversize clips then needed an
   allow-scale search (K1b); K4 found per-clip cell heights alone made
   identical drawings read 12.10% apart and fixed common cell height +
   rest-match scaling. Frieza still sits at -5.26% (over the 3% target,
   under the 8% floor) because symmetric foot-centred width binds at
   <=1024px — a geometry decision for the pilot, not a polish item.
2. **Key hygiene arrived in layers, each costing a full repack.** Exact key
   (B3), then near-key fringe band (B6), then key tint (B7-1: band pixels
   leaning toward the key hue). Every layer changed sha256 on most sheets,
   so every layer also changed the manifest records and the review-packet
   list (245 entries B3, 63 B4, 135 B6, 235 B7). Run the fast check's
   hash-drift list before packing; measure fringe/tint on the pilot frames.
3. **FX layers fail cold after packing.** D3-ace failed OP-ACE-01 on a
   12.5-13.6% scale pop and fx1 tendrils truncated at the cell bottom.
   Saibaman's blue wisps and Swamp Demon's dust are drawn FX the packer
   correctly keeps, but cold grades fail them on palette grounds — until a
   lead decides accept-vs-regenerate, re-grading those packets fails again
   (K5 open item). Decide the FX-overlay/strip rules at pilot (step 0/5),
   per kit, in writing.
4. **STOP kits found at inventory, not at drawing.** fire_fist's uncovered
   hit cell blocked packing from K0 until K6-ace, then needed K7 (fx1 cell
   edge) and D3-acefx before it passed. Cover-check at step 3.
5. **Stale Studio staging/build.** Captures were taken on a build from
   before the fixes they were meant to verify (A/NEXT6 on E's captures);
   G1/E4 only became evidence after staging their own worktree (584 assets,
   staged sha256 == repo sha256). Stage, hash-check, capture — in that
   order, every session. The staged tree is shared: never restage while a
   sibling session is capturing (G1 recommendation).
6. **Gates that only existed at the end.** sprite_quality, fragment, fringe,
   tint and clip-scale gates were each added by the lane that needed them
   (B3/B4/B6/B7/K4/K5/M1), instantly redefining "done" for all 49 kits.
   Freeze the gate list at the pilot; a genuinely new floor is a lead
   decision and a new budget, not a builder surprise.
7. **Receipts are per-hash.** Every repack invalidates receipts for changed
   sheets, so `character_art` stayed red through the takeover awaiting
   fresh full-size reviews (75 entries after K4; 235 after B7). Budget the
   cold-grade lane (step 6) as part of packing, not as cleanup afterwards.
8. **Studio is serial and logins expire.** E4's supplementary captures were
   blocked by an expired Studio login (61.1 min lane, main session done);
   G2 did no Studio run because a sibling session held Studio. One Studio
   lane, batched captures, login checked at session start.

## Stop doing

- Solo-generating icons, characters or other multi-asset batches one image
  at a time (sheet-first rule, step 2). If a sheet fails, regenerate the
  sheet and re-slice; never patch one slice solo.
- Hand-polishing FX past a cold pass. The owner settled the takeover FX as
  good enough (2026-12-12, quote at top); B7's named one-pixel residuals
  (swamp ultfx f5, deku fx2 patch) are recorded, not redrawn.
- Per-frame redraws for anything the frozen gates pass. Fix causes in the
  builder/packer; never repaint a symptom per kit.
- Re-grading unchanged hashes. The fast check lists exactly which receipts
  are stale; grade those, nothing else.
- Sending GIF/WebP/video to any model (400102). PNG contact sheets for
  agents, GIF locally for the owner's eye.
- Google Flow for characters (owner rule, in 02-art-pipeline.md). Flow is
  for environment loops and cutscene clips only.
- Judging titan/boss size or clip scale from the cell. Measure drawn alpha
  bounds (02-art-pipeline.md takeover lessons; gen_titan_fit in the game).
- Adding a gate floor mid-batch, or restaging assets under a live sibling
  Studio session.

## Parallel lane plan (sizes are proposals unless a measurement is named)

- **L0 pilot/geometry (1 lane, first, serial):** 3 kits (hero+goon+boss)
  through all steps; freeze gates and FX rules here. K1 measured the pilot
  shape at 13.1-42.0 min including inventing the packer; with a packer
  already in the game this should be the cheapest lane, not the longest.
- **L1 builders (parallel, disjoint kits, own scratch candidate dirs):**
  pin -> sheet -> keys -> animate -> PNG self-check per kit. Proposal:
  4-6 kits per builder lane so a cold fail is a small rework, not a batch.
- **Instance cap (hard, all lanes):** at most 4 concurrent Studio/Blender/
  heavy-tool instances total; queue the rest. An uncapped swarm crashed
  the host at 52 agents and the fix was exactly this cap (xQc series,
  Part 4 0:30:39-0:31:57; see `14-vibe-coding-lessons.md` K1). Light
  text/code lanes do not count against the cap; L4 Studio below stays
  one serial lane inside it.
- **L2 packer (1 lane, serial after each builder batch):** owns all writes
  to sprite config, manifest and asset ids — two writers on those files
  flip-flop hashes. K4's 46-kit repack lane measured 20.8 min once the
  packer existed.
- **L3 cold graders (parallel, fresh context, one kit per lane):** packet
  in, verdict out, no builder verdict in the packet. Measured 1.4-2.5
  min/kit (D3-*), so a 46-kit batch is ~1-2 min of grader time per kit in
  parallel, not a serial queue.
- **L4 Studio (1 lane, serial, last):** build + stage own worktree + fast
  check + batched stills at phone and desktop sizes. Measured whole-game
  lanes 61-127 min wall (E3/E4/G1); kit stills ride along in that session.

## Time budget per kit

Measured slices (candidate already drawn): repair/render/pack/packet
4.5-12.6 min for one kit (K6-saiba, K6-ace); batch pack marginal ~0.5 min/kit
(K4: 20.8 min / 46 kits, code lane on existing candidates); cold grade
1.4-2.5 min (D3-*); pre-flight ~1.4s for a whole project (R1 measurement).

*Proposal:* budget **30 min of agent time per new kit**, excluding
image-model drawing/wait time (unmeasured in the takeover — see step 2),
plus one batched Studio session per game batch. Breakdown proposal:
pin+sheet+keys 10 min, animate+self-check 8 min, pack+manifest 4 min,
cold grade 2.5 min, stills amortized 2 min, buffer 3.5 min. A kit that
needs a second repair round (the fire_fist/saiba pattern: cover, wisps or
cell-edge fixes across K0/K6/K7/D3 lanes) stops and goes to the lead with
the packet — the third polish loop is exactly what the owner called out.