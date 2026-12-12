# Hunyuan to voxel route (PARKED, 2026-12-12)

Owner direction that day: stop using Hunyuan for this game and refine our own methods. This is kept only for a more detailed one-off (a titan, for example) if it is ever revisited.

What it is: a driver plus voxelize, touch-up, hand-box and decimate steps, the ComfyUI workflows and the route look config. It turns a three-view sheet into a shape with the local Hunyuan3D model (ComfyUI checkpoint `hunyuan3d-dit-v2-mv.safetensors`, port 18818), voxelizes that into the `model.vox.json` format `voxel_forge` uses, and builds with the existing forge.

Proof and numbers: `~/Work/scratch/hunyuan-nami/REPORT.md` (9,500-triangle model, both checks pass, blind judge 8/10 against 5/10 for the sheet carve). The lane stopped before writing its own README; this note is the whole documentation.
