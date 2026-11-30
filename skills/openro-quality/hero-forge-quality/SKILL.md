---
name: hero-forge-quality
description: The quality bar and exact tool loop for a hero 3D asset in OpenRO. Use before any asset_forge_autoproduce, sheet generation, or mesh approval. Enforces original detailed design, readable anime features, layered geometry, unmodified parity, and cold visual re-check at hy4-flash tier.
---

# Hero Forge Quality

Read this before calling `asset_forge_autoproduce` or approving any mesh.

## Non-negotiable bar

- The sheet is a genuine 1536x512 local Blender orthographic render: FRONT | SIDE | BACK, neutral #808080, no panel border. Never draw placeholder pixels.
- A hero asset is **not** a primitive. It must have at least four distinct detail layers:
  1. base form with surface relief (not a plain sphere/box),
  2. a readable anime feature (eyes with iris/pupil/catchlight, brows, cheek blush, mouth) on the front view,
  3. layered ornament (outer blade + inner core + gold rim, or engraved tier + inset + studs),
  4. a finished base/plinth with a different material.
- Front, side and back must be genuinely different views; a near-symmetric asset must still show distinct tiers/ornament.
- Materials: at least three contrasting finishes (matte shell, glossy accent, metallic trim). No single flat colour.
- Detail is only acceptable if the unmodified `validate_sheet` and `asset_forge_parity.py` still pass. Never edit either gate.

## Tool loop (a low-intelligence model can follow this literally)

1. `skills_read {"name":"hero-forge-quality"}` (this file).
2. Call `asset_forge_autoproduce` with `{"asset": "<key>", "mode":"character|prop", "subject":"<original design>", "seed":42}`.
3. If `ok=false`, read `errors`. Fix the DESIGN (subject wording, seed, choose `builder:"hunyuan3d2_rocm"` to compare a sculpt against a blockout), not the gate. Never set `uploaded=true` and never approve a failed mesh.
4. Open the returned `sheetPath` and `parity.comparePath` with `project_inspect_image`.
5. Check the bar: anime feature readable in front view? four detail layers present? three finishes? distinct side/back? If any answer is no, run autoproduce again with a richer `subject` and a different seed. Maximum three honest iterations; if still below bar, report FAIL with the exact reason.
6. Only a verdict with `parityPassed=true` AND the visual bar met may be described as "verified". Otherwise say "honest FAIL" with the measured front/side/colour/axis numbers.

## Anti-goals

- No named real-world IP or meme copied into a design.
- No external upload, no cloud publish, no spend.
- No claim of a device pass from a screenshot at the wrong viewport.
