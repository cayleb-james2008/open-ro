# Voxel rig library (game-agnostic, reusable)

Owner, 2026-12-17: rig and mocap-accelerate every voxel character; base rigs of different proportions first, models
built on them with a few blocks and mostly textures; expect 100-150 rigs, roughly one per character, reused by the
next games. This folder is that library: rig specs, the generic action library, the retarget tool and the batch
seam test. Contract: docs/VOXEL-RIG.md in the creature-heist repo (copy: voxel-renders/RIG-CONTRACT.md).

## Layout
- rigs/baserigs.json + rigs/rig.json - 5 template rigs (small, average, tall-lean, broad, giant) and per-character hints. One spec per character lands here as rigs/<id>.json; manifest.json lists them.
- rigs/rig-average.json - voxel lane proof spec (average template, atlas slots).
- actions/Actions.luau - 6 generic actions (idle, reveal, attack, hurt, defeat, victory); canonical evaluator copy at tools/luau-moves/Actions.luau.
- tools/vox_batch_seam.py - batch seam + rest test over every spec: one command, one table.
- tools/vox_retarget.py - retarget one mocap track to any rig spec by limb-length normalisation.
- tools/vox_seam.py, vox_rig.py, voxlib.py, voxkit.py, vox_mannequin.py, vox_pose_eval.luau - evaluator chain (real Pose solver via lune); tools/luau-moves/ holds Pose/Library/Actions.

## Commands
  python3 tools/vox_batch_seam.py                            # 5 templates + rig.json ids
  python3 tools/vox_batch_seam.py --spec-dir rigs            # every spec in a folder
  python3 tools/vox_batch_seam.py <rig.json> --actions retargeted.luau
  python3 tools/vox_retarget.py TRACK.json --to average --out action.luau   # or --to <id|type|spec.json>
  python3 tools/vox_retarget.py --demo --to giant --out demo.luau

Batch PASS = geometry-clean (no SEAM/CLIP/SINK/TEXTURE-SEAM/REST) across test poses + generic actions;
joint-limit hits are their own column (ankle hits the defeat kneel by design). Single-spec vox_seam.py is strict.

## Mocap clip plan
One generic set on 1 average reference mannequin by default (add tall + small only if the seam test shows
retarget error): 6 actions x 1-3 references, about 18 clips worst case. Every clip is always 10 s - ask for
2-3 repetitions inside and cut the cleanest cycle. Per-character clips only for Legendary+ signatures, cap 30.
Retargeting: directions copy unit-for-unit; root/foot offsets normalise by source leg scale and Pose
re-multiplies by the target spec's scale. That is the whole method - one clip serves every rig spec.