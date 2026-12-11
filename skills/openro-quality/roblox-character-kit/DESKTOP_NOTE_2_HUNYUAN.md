# Desktop note 2: two Hunyuan runs for Brannoc Vell (paste to the coordinator, only after Cayleb okays the sheets)

Goal: two raw Hunyuan3D shapes of the original test character Brannoc Vell, one bare (body) and one dressed (clothed), pushed back to the branch so the cloud can clean, split, rig and dress them. The raw shapes are a starting point only; don't fix them here.

The cloud has already cut the sheets into views:
`skills/openro-quality/roblox-character-kit/example/brannoc-vell/views_body/` and `.../views_clothed/` (front.png, left.png, back.png each).

1. Pull `open-ro` branch `claude/hunyuan-smooth-model`.
2. Start ComfyUI with its usual flags (`workflows/comfy/README.md`). The Hunyuan3D-2mv checkpoint is already there from the Bramble run.
3. From the repo root, one after the other (about 5 minutes each):
   `python3 scripts/smooth_forge.py generate skills/openro-quality/roblox-character-kit/example/brannoc-vell/views_body --out skills/openro-quality/roblox-character-kit/example/brannoc-vell/raw_body.glb`
   `python3 scripts/smooth_forge.py generate skills/openro-quality/roblox-character-kit/example/brannoc-vell/views_clothed --out skills/openro-quality/roblox-character-kit/example/brannoc-vell/raw_clothed.glb`
4. Commit the two `.glb` files and their `.json` files to the same branch and push. One line in the commit message: GPU memory used and anything odd.

Not needed here: cleanup, rigging, Studio. If a run fails, push nothing and send back the error text.
