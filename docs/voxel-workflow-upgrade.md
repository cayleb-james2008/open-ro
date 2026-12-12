# Voxel workflow upgrade: fix the failures in the method

Date: 2026-12-12. Status: plan, no code written. Owner decisions: R6-like heads, face gets about twice the voxels; sheets may be regenerated; whole cast re-forged once the method is proven on one model and seen by the owner.

## Facts measured 2026-12-12 (sources read in full; cast measured by script)
- docs/voxel-audit.md and refs/characters/nami/sheet-r6big.png did not exist yet at read time; numbers below are measured from snipe-for-anime-pixel/art/3d/*/model.vox.json.
- scripts/voxel_batch.py (478 lines) already exists: sheet pre-check, parallel jobs, reuse-skip by fingerprint, contact sheet. Build on it; never rewrite it.
- Head split broken on big-head sheets: find_parts searches for the neck only from 45% height, so 5 cast models pin neck=43 at H=96 (labelled head 55%). Auto-split heads measure 0.26 (nami) to 0.38 (jinwoo, ichigo).
- Hair over face: Jinwoo head-front 57-63% one black tone, Ichigo-voxel 47%. Legs fused: left/right legs share 100% of side-face colours in all 14 models; leg depth/width 1.27-1.57 at H=96. Torso depth = full side row (carve intersects front x side; only arms squared).
- Palette dupes survive _palette(merge=22): Zoro min pair distance 3, 8 pairs <22; most cast models 11-21 pairs <35. Causes: centroid drift after fold, glow appends, edit-added colours.
- Current gates (voxel_check.py): tris, height, ground, texture, rig, idle, front IoU >=0.85. No proportion/depth/face/hand/palette gate. Forge run: cut -> carve -> edit -> build -> check -> render -> sheet.

## Contract (frozen first; every feature starts failing)
{"goal": "look passes+gates fail the known classes pre-build; proof model passes all", "verify_cmd": "python3 scripts/voxel_look.py check PROOF/model.vox.json && blender -b --factory-startup -P scripts/voxel_check.py -- PROOF.fbx --front views-r6/front.png --studs 5", "features": [
{"id": "F1", "desc": "R6 head 0.28-0.38 of height; sheet warped if outside band", "check": "voxel_look/voxel_check head_fraction", "passes": false},
{"id": "F2", "desc": "face window clear of hair; templated eyes/brows/mouth, skin buffers", "check": "voxel_look face_* gates", "passes": false},
{"id": "F3", "desc": "hands are solid Roblox-style blocks, no fingers or grooves (owner 2026-12-12)", "check": "voxel_look hands_blocked", "passes": false},
{"id": "F4", "desc": "per-part depth caps; legs separable in profile; front IoU unchanged", "check": "voxel_look+voxel_check depth gates", "passes": false},
{"id": "F5", "desc": "palette dedup (<38 merged); speckle/banding flattened per part", "check": "voxel_look palette_*/speckle/banding", "passes": false},
{"id": "F6", "desc": "cast re-forged in order after one-model proof + owner sign-off", "check": "batch contact sheet + owner grade", "passes": false}]}

## 1. Proportions: R6 head (~1/3 height) from any sheet
New step `normalize` in scripts/voxel_look.py, on cut views before carve (one shared row map for all views).
- Head detector: narrowest centre-run row inside the band where a 0.28-0.38 head puts the neck (z 0.62H-0.72H), tie-break nearest the band centre; the waist must never be picked (today find_parts pins neck=43 on 5 cast models, so the Head bone holds 55% of the height and the Torso bone 10%). Neck hidden by long hair: per-character look.head_from override, recorded exception. look.json exports head_from so the forge's part split uses the same answer.
- Band 0.28-0.38: no warp, sheet byte-identical (big-head sheet already right). Outside: nearest-row resample, head rows x target/old, body rows x (H-target)/(H-old), target 0.33H; hip rescales with body factor; widths untouched. Gain vs 0.26 heads: 1.27x linear height, >=1.9x face area vs smallest current faces (nami auto).
- Labelled-0.55 heads shrink to 0.33 the same way; warp precedes find_parts so splits land on the real neck. Rig needs no change (build derives bones from part voxels).
- Silhouette: warp writes views-r6/; forge run passes warped front.png to voxel_check --front. Unwarped IoU reported in look.json, never gated. Widths unchanged, IoU moves <2pts.

## 2. Face: automatic window, template features, sheet colours
On model.vox.json after carve (front face index ny), before edits. Window: x = centre +/-0.32*headW, z = neck+0.15*headH .. neck+0.78*headH (headW = widest head row).
- Colours from palette already in window: skin = dominant in lower-middle band; hair = dominant in top 15% head-front rows; eye = darkest eye-band cluster >=40 luminance below skin and >=9 cells or 0.5% of window, else hair x0.55.
- Hair removal: window front faces within RGB 35 of hair -> skin (recolour only: groove of skin where fringe was; silhouette/IoU unchanged; hair outside window keeps shape). Front layer only, window x-range.
- Eyes: solid blocks, sheet eye colour. W=clamp(round(faceW*0.17),3,5), H=clamp(round(headH*0.16),3,6), centres centre+/-faceW*0.28, centre z=neck+0.60*headH. H=96 R6: 3x5. W cap faceW/4 structural (never dots/slabs).
- Brows: 1 row (2 at H>=144), W=eyeW+1, sheet brow cluster above eyes else hair x0.8; >=1 skin row brow-to-eye and brow-to-hairline (brow row forced skin first).
- Mouth: W=clamp(round(faceW*0.30),3,6), H=1 (2 at H>=144), centre z=neck+0.32*headH; darkest mouth-band cluster within 60 of skin-dark else skin x0.55; band pre-repainted skin so buffers >=1 row both sides. Glow-list eye colour sets voxel glow slot.
- Still edits-file only: closed eyes, heterochromia, blush, scars, masks/veils, custom mouths. look.json records derived colours/boxes. No skin cluster -> face skipped (creatures); gate fails only bipeds unless config opts out.

## 3. Hands: solid Roblox blocks (owner 2026-12-12: "eww no fingers like that on models, gotta keep the roblox hands")
Hand = arm voxels in lowest 15% of arm z-range plus below hip row. Per arm: fill the hand's bounding box solid with the hand's dominant colour (skin or glove as on the sheet), so the hand is one clean box in front, side and back views. No fingers, no grooves, no prongs, whatever the sheet shows. Bounds and rig unchanged. handW<6: recorded warn only.

## 4. Depth caps + leg separation (front shape untouched)
Per part per row: cap depth at ratio x row part-width, centred on part depth centroid, excess trimmed from deeper side, faces recoloured from front. Head 0.90, Torso 0.95, Legs 1.00, Arms 1.00 (existing square rule). Exempt: accessories; Torso below arms_from (robe hem is clothing).
Legs in profile: far leg side faces px/nx darkened x0.88 (far leg follows --side-faces); front/back untouched. Slab torso (Jinwoo) NOT reshaped: taper gate (shoulder/waist width <1.10 -> torso_slab, fix = sheet redraw or edits). Front IoU unaffected by construction (trim is y-only); side evidence in compare_views.png.

## 5. Banding, speckle, palette dupes (order: dedup -> flatten -> face -> hands -> depth)
- Dedup: merge palette pairs <38 RGB (usage-weighted centroid, remap, drop empties). Protect glow colours + derived face colours. 38 not 22: flat 8-12-colour sheets have no legit <38 pair; cast damage measured at 3-35. Forge _palette merge also 22->32 (Lane B); dedup catches glow/edit additions.
- Per-part flatten: colour <3% of a part's faces snaps to nearest >=3% colour within 55. Kills stray skin patches/tone islands.
- Anti-banding: median-of-3 along z per part front-face grid (cell takes agreeing neighbours' colour), one pass; same along z on side faces. Stripes are single-row flips; this removes exactly those.

## 6. Gates (fail a build, each with its measure)
Plain check (voxel_look.py check, seconds, pre-build; JSON {pass, problems, measures} like voxel_check):
- head_fraction in 0.28-0.38. Fails nami auto (0.26) and neck=43 models (0.55) today.
- face_hair_coverage <=5% of window front cells within 35 of hair. eyes: both present, >=3x3, area <=(faceW/4)*6, centres symmetric <=1 voxel, solid colour. brow_eye_buffer >=1 skin row; eye-to-mouth >=2 rows; mouth present 3-6 wide at H=96, buffers >=1.
- depth_ratio per part-row bbox <= section 4 caps. Fails today's legs (1.27-1.57).
- leg_separation: far-leg side-face mean luminance >=8% below near leg. Fails 14/14 today.
- palette_dupes: zero non-protected pairs <38. speckle: zero same-colour front components <max(4, 0.5% of part) touching a dominant colour. banding: zero A-B-A single-row flips >3 cells. hands_blocked: each hand is a solid single-colour box with no interior gaps or grooves (warn if handW<6).
Blender check (voxel_check.py, FBX rest-pose vertex groups only): head_fraction_fbx 0.28-0.38 (export must not lose the vox proof; catches mislabelled bones); part_depth_fbx <= Head/Torso 0.95, Legs 1.05, Arms 1.15.
Face/hands/palette stay plain-side on purpose: FBX atlas has baked AO shading, so colour gates there would measure shading; voxel_check proves the file, look check proves the look. run.json records both; batch pass requires both.

## 7. Efficiency beyond voxel_batch.py (pre-check/parallel/skip already exist)
- Fail cheap: look check pre-build turns a bad face/palette from a Blender cycle into seconds. Largest saving.
- Iteration cost is Cycles render, not carve: forge run --no-render (build+check only) + --render-samples in the loop; one full grade render at the end. Batch job keys mirror both.
- Look config joins batch inputs hash (Lane D) so unchanged look settings still skip rebuilds.
- Deterministic defaults shrink edits files to recorded exceptions (where agent minutes go). Intra-job steps stay sequential (dependent); parallelism stays across jobs.

## 8. Sheet spec (SKILL.md step 1; in-flight R6 Nami sheet is the test)
Append to existing prompt: "Roblox R6 proportions: head about one third of total height, wide and blocky. Face fully clear of hair: hair behind shoulders and above brows, no fringe over eyes, no hair in front of cheeks. Big simple solid-colour eyes, visible brows on bare skin, one small clear mouth. Hands are simple solid Roblox-style blocks like the R6 base: no fingers, no grooves. Flat colours only, 8 to 12, no shading or gradient. Legs apart with a clear gap, feet pointing forward. Arms a little away from body so hands clear torso in front and side views. Clothing tapered at waist and shoulders, not a slab. Side view: hair and capes hang behind the back line, not wider than the body."
Keep: 3 views, same height, shared baseline (batch pre-check enforces). Normalize reports head fraction + face clearance from cut views before carve, so a bad sheet fails in seconds with the number.

## 9. Migration + one-model proof
Proof: Nami on new R6 sheet (worst depth/face failures). Bar: look+voxel_check pass incl. new gates, IoU >=0.85 vs warped views, clean contact-sheet row, cold grade by fresh agent from compare_views.png, owner visual sign-off. No cast work before that.
Order after proof: Jinwoo (slab+hair, 9-colour palette = cleanest second proof), Zoro (worst dupes), Sanji, Ichigo (broken torso split), Chopper (hat edge case), remaining wave-1 base forms, then 9 evolved forms; 21 total (owner 2026-12-12). Per model: section-8 sheet -> batch job (minimal parts) -> gates -> build -> owner grade. Out to art/3d/NAME-r6/; old folders untouched until owner accepts. Names/internal ids unchanged.

## Ownership (disjoint; contract above frozen first)
- Lane A look core: NEW scripts/voxel_look.py (normalize, dedup/flatten, face, hands, depth, tint, check+apply CLI) + NEW scripts/test_voxel_look.py. Owns all thresholds in sections 1-6.
- Lane B forge wiring: scripts/voxel_forge.py only (--merge default 32; run sequence carve -> look apply -> edits -> look check -> build -> check warped -> render -> sheet; --no-look/--no-render/--render-samples; run.json look measures). No look algorithms. Owns test_voxel_forge.py.
- Lane C FBX gates: scripts/voxel_check.py only (head_fraction_fbx, part_depth_fbx). No vox logic.
- Lane D batch+skill: scripts/voxel_batch.py (look/render keys in settings+hash) + skills/openro-quality/voxel-model-from-sheet/SKILL.md (section 8 prompt, look step, limits).
- Lane E proof/migration (after A-D): snipe-for-anime-pixel/art/3d/nami-r6/ then cast in section 9 order. No shared code.

## Ordered plan + verification bar
1. Freeze contract (this doc). 2. Lane A + synthetic tests; gates fail on today's cast vox. 3. Lane C; fail on current FBX, pass ember-warden. 4. Lanes B+D parallel. 5. Lane E Nami proof, cold grade, owner sign-off; then cast via batch.
FAIL today: voxel_look check on art/3d/nami/model.vox.json (head 0.26, dupes, leg sep 0%) and sung-jinwoo-voxel (57% hair front, depth); voxel_check new gates on current FBX. PASS: same commands exit 0 on reforged Nami; test_voxel_forge.py green; ember-warden/glowcap examples pass (glowcap face-skipped).
Re-plan if: sheet-r6big head outside 0.28-0.38 even after warp; audit lands with a class outside sections 1-6; batch CLI changes under Lane D; examples fail gates with no config opt-out.
Assumptions: flat-sheet skin/hair/eye colours separable at stated RGB distances; "twice the voxels" measured vs smallest current faces. Unverified: sheet-r6big contents and audit numbers (neither on disk at read time).