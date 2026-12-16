---
name: asset-jobs
description: Coordinator playbook for making game art: split an asset list into one job per asset (model, map piece, VFX, icon, UI screen, thumbnail), run each in its own fast worker session, check each against the reference, keep the winners. Use before producing any game asset, and especially more than one.
---

# Asset jobs: one fresh session per asset

owner(2026-12-14): "you can give it to a session an open code session on DeepSeek v4.1 Flash on the new reasoning on Open Code Go ... build out one full model individually"
owner(2026-12-14): "you could do that for VFX, for every single piece of design work ... making workflows that you can send to individual sessions and have delegated as like a skill"
owner(2026-12-14): "by far the best models ive seen and it doesnt need a image to 3d model generator, just pure code/llm workflow"

## Coordinator

1. **List** what the game needs, one line per asset. One asset is one job; a map is split into pieces (ground, cliff, tree, booth), never "the map". Plan and gray-box the map first: [map build](../../../playbook/workflows/25-map-build.md).
2. **Reference per job:** a crop of the closest real frame (`refs/` of the game). No reference, no job: find one first.
3. **Write `batch.json`** next to the crops:
   `{"jobs": [{"id": "stall", "type": "model", "ask": "what it is, size, the parts that matter", "refs": ["refs/stall.jpg"]}]}`
4. **Run** `python3 scripts/asset_fanout.py batch.json --out ~/Work/scratch/<batch>` (DeepSeek V4.1 Flash on OpenCode Go, three rounds, up to six at once). Each worker sees only its job sheet, ask and references.
5. **Look yourself.** Scores in `results.json` come from a second session and are a filter, not a verdict. Open every render beside its reference.
6. **Redo** a weak one as a new job whose ask names the gaps; two tries, then do it by hand or change method.
7. **Merge:** blocks go to the game through `roblox-voxel-forge/StudBlocks.luau`; check the winners in Studio (`scripts/studio_seat.py`) beside the reference before shipping.
8. **Record** what the batch taught in the job sheet it used, so the next worker starts from it.

## Job sheets (`jobs/`)

| type | worker writes | how it is drawn |
|---|---|---|
| `model`, `map` | `build.py` (stud block list) | Blender, automatically; fixes itself from the render |
| `icon`, `thumbnail` | `prompt.txt` | image tool on the owner's ChatGPT, automatically |
| animation | nothing: `scripts/video_to_r6.py` turns a clip into R6 ([video-to-r6](../video-to-r6/SKILL.md)) | film strip of clip over rig |
| `sprite` | `character.json` (shapes on a shared body) | code, with shared idle, attack, hit and death clips ([code-sprites](../code-sprites/SKILL.md)) |
| `vfx`, `screen` | Luau | Studio only: the coordinator runs it there, captures it, and sends gaps back as a new job |

Characters are made by us, never third-party marketplace items (owner, 16 Dec; `playbook/workflows/02-art-pipeline.md`).

## One job per prop, or one for the set
Judged 14 Dec 2026 on six props against their references: give each detailed prop (shop, statue, tree) its own job, which came out closer on three; keep terrain and simple pieces together, where one job did better on two and was the only one to finish the sixth. Neither matched the reference closely, so look at every render beside its reference.
