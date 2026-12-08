# Handoff: VFX and model quality (Dec 8 2026)

Done: skill `vfx-model-pipeline` (image-generated effect textures with reference anchors, layered emitters, look-and-fix loop, 10k-triangle budget, PBR).
Not done (next, for the Swarm):
- `vfx_flipbook_generate` still draws shapes procedurally (`src/vfx_flipbook_driver.py`). Add an `image_gen` path that takes reference + prior sheets as anchors, slices the 4x4 sheet, and keeps procedural as fallback.
- A render-compare VFX critic (screenshots at 0.1/0.3/0.8s vs reference) wired into the done gate, like the icon/UI auditors (PR #108).
- Evidence is thin: ForgeGUI/Roblox Assistant docs don't describe VFX internals, so the method is inferred.
