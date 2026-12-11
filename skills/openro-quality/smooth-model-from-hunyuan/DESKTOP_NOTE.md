# Desktop note: Hunyuan3D raw model for the smooth-model route (paste to the coordinator)

Cayleb said yes (2026-12-11) to downloading the free Hunyuan3D-2mv model, about 5 GB, into the ComfyUI already on this machine. Nothing else gets installed: no new Python packages, no custom node packs, no Hunyuan paint model.

Goal: one raw Hunyuan3D shape of the test character Bramble Courier, pushed back to the branch, so the cloud can clean it up. The raw shape is a starting point only; don't fix it here.

1. Pull `open-ro` branch `claude/hunyuan-smooth-model`.
2. Get the Hunyuan3D-2mv shape checkpoint into ComfyUI's `models/checkpoints/` as `hunyuan3d-dit-v2-mv.safetensors`. ComfyUI's own "Hunyuan3D 2.0 MV" template (Workflow, Browse Templates, 3D) names the file and its download link; it is Tencent's `hunyuan3d-dit-v2-mv` fp16 file. Use the existing ComfyUI and its usual start flags (`--bf16-vae --disable-mmap --use-split-cross-attention`, see `workflows/comfy/README.md`).
3. From the repo root, with ComfyUI running:
   `python3 scripts/smooth_forge.py generate skills/openro-quality/smooth-model-from-hunyuan/example/bramble-courier/views --out skills/openro-quality/smooth-model-from-hunyuan/example/bramble-courier/raw.glb`
   If ComfyUI refuses a node or input name in `workflows/comfy/hunyuan3d2_mv_shape.api.json`, open that built-in template, export it in API format, put the same `{{...}}` placeholders in (FRONT_IMAGE, LEFT_IMAGE, BACK_IMAGE, CKPT, SEED, STEPS, OCTREE) and save it over the file. The template is the source of truth for node names.
4. Commit `raw.glb`, `raw.json` (the run's seconds and settings) and any workflow fix to the same branch and push. Add one line to the commit message: the GPU memory it used and anything odd (crash, warnings).

Not needed here: cleanup, texture, Studio. If it fails, push nothing and send back the error text.
