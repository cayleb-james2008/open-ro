# Handoff: VFX and model quality (Dec 8 2026)

Done:
- Skill `vfx-model-pipeline`: lighting/bloom preset, layered effects, image-to-3D budgets, asset contract.
- `vfx_flipbook_generate {source_image}` imports an image-generated sheet (black becomes alpha) instead of drawing one.
- Automatic reviewer: every flipbook returns `review.gaps`; imported sheets with gaps are refused.
- Blender bridge already exists (`blender_session_exec`, `blender_session_export`, `mesh_generate`); the skill now points to it.

Next, for the Swarm:
- Screenshot-based critic: trigger the effect in Studio play and compare 0.1/0.3/0.8s frames to the reference (the flipbook review is texture-only).
- Wire `review` into the done gate like the icon/UI auditors (PR #108).
- Evidence is thin: ForgeGUI/RoPilot pages don't describe VFX internals, so the method is inferred.
