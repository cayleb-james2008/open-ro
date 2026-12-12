# Voxel 3D methods removed (2026-12-12)

Owner, 2026-12-12, on the game that used them: "please wipe everything weve done in terms of work, save that our current 3d methods are not finished and are underperforming" and, on Open-Ro, "Remove them".

## What was removed

- `scripts/voxel_forge.py`, `voxel_check.py`, `voxel_look.py`, `voxel_batch.py`, `voxel_grade.py`, `voxel_testsheet.py` and their tests
- `tools/voxel-viewer/` (three.js preview) and `tools/hunyuan-voxel/` (image-to-3D bridge, parked)
- `skills/openro-quality/voxel-model-from-sheet/`, `decisions/MODEL-001-voxel-from-sheet.md`, `docs/voxel-workflow-upgrade.md`
- the preset and state of the game they were built for

Nothing is lost: the git tag `archive/voxel-methods-20261212` holds all of it.

## Why

- The sheet-carve pipeline (front silhouette times side silhouette, then automated look passes) plateaued: an anchored automatic grader scored every model it produced as SLOP, and the owner called the best of them "better but still super sloppy".
- The code-built voxel route and the shared base-body kit were recognizable but crude (6/10 blind cleanliness at best).
- The image-to-3D route produced a model the owner called unrecognizable.
- Each route took many rounds to move a little, and none reached the look of the Roblox games he compares with.

## What to do differently next time

- Grade early and automatically, against anchors the owner has confirmed, and drop a route the moment it scores below the bar twice. Three rounds were spent on a route that never got near it.
- Check the result in the real target (Roblox, at play distance) every round. Renders and mocks hid how the models read in game.
- Start from a method someone has already proven, and write it up as a prompt plus the code that runs it. That is what Open-Ro is for.
