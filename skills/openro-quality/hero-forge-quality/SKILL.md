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
- Anime reference bar (front-page Roblox UGC / Pet Simulator 99 cel-arcade quality): ALL focal 3D assets — pets, eggs, incubators, shrines, trees, portals, altars, kiosks, chests, weapons, hair, armor, and bosses — MUST be produced via **`asset_forge_autoproduce`** (`builder:"pixal3d_rocm"`, optional `quality:"roblox"` for fast chunky `--res 512 --tex-res 1024` silhouettes: ChatGPT 3:1 turnaround -> Pixal3D-1024 ROCm -> Blender polish -> Roblox `.mesh` v2.00 + 1024px albedo `.png` -> unmodified `asset_forge_parity.py`) or verified high-craft `.mesh` assets. FORBID scripted Blender UV-sphere/cone/cube primitive meshes (`primitive_cube_add`/`primitive_cylinder_add`/`primitive_uv_sphere_add`, `sim_*`, `anime_hero_samurai`, `mesh_generate` primitives), raw neon `Part` landmark boxes, AND hyper-realistic Diablo/Unreal grimdark statues or gritty micro-scales! Enforce chunky clean mid-poly Roblox UGC proportions, bold beveled color blocks, smooth hand-painted matte-satin shading, thick simplified gold/crystal trim, spiky hair chunks, expressive eyes with pupils and highlights, and classic `585x559` painted `Shirt` & `Pants` PNGs (`art/ui/clothes/` / `art/clothes/` / `assets/clothes/`). Wire Roblox **`Highlight`** anime cel-outlines (`OutlineColor = Color3.fromRGB(10, 12, 22)`, `OutlineTransparency = 0.15`, `FillTransparency = 1`) plus stylized anime `Beam`/`Trail`/`ParticleEmitter` slash arcs & trait/charge auras. An egg is not finished until anime features are merged into it: face, crest/hair, aura fins and a base, not a plain oval.
- **Bottom-Anchored R15 Accessory Offset & Staging Law:** When mounting sculpted head/hand/back `.mesh` accessories onto `Players:CreateHumanoidModelFromDescription` R15 rigs whose mesh origin is bottom-anchored (`bounds.min.Y == 0`), ALWAYS keep **`SpecialMesh.Offset = Vector3.zero`** (NEVER `-part.Size.Y * 0.5`, which sinks hair & crowns inside the head!). Stage all exported `.mesh`, `assets/vfx/*.png`, and `art/ui/clothes/*.png` / `art/clothes/*.png` / `assets/clothes/*.png` textures via `studio_stage_content` before live Studio inspection, and preview under sunlit `ClockTime = 14.5` lighting (zero runtime `MaterialVariant` map writes inside `pcall`) + `sandbox_playtest` (`spatial_audit: 0`, `interactive_audit: 100%`).
- Prefer the strongest available local multiview backend (TRELLIS.2 class) over a single-view sculpt when both are available; keep whichever path the unmodified parity gate actually prefers in measurement.
- Detail is only acceptable if the unmodified `validate_sheet` and `asset_forge_parity.py` still pass. Never edit either gate.

## Tool loop (a low-intelligence model can follow this literally)

1. `skills_read {"name":"hero-forge-quality"}` (this file).
2. Generate the ART FIRST with `art_generate` (ChatGPT image engine, original design, no named IP). Ask for an ultra-wide 3:1 orthographic FRONT|SIDE|BACK turnaround of the finished hero asset with eye-level camera, flat neutral grey background, no labels, no borders, and the full silhouette with margin. Keep the byte-exact original PNG; if the engine returns a character-art pending review, do not proceed until independent vision and lead pixel review both PASS on that exact SHA-256.
3. Reframe the original art into the frozen sheet spec with `src/bin/asset_forge_sheet_from_art.py`: BiRefNet-matte each panel, scale to at most 62% of a 512px cell, paste on flat #808080, compose 1536x512. This is the ONLY acceptable way to make a ChatGPT sheet pass the unmodified validator; the original art is never overwritten. Run `sheet_validate` and require `passed=true`.
4. Call `asset_forge_autoproduce` with `{"asset": "<key>", "mode":"character|prop", "subject":"<original design>", "builder":"pixal3d_rocm", "seed":42}` so the validated sheet goes through the strongest local sheet-to-3D backend (Pixal3D ROCm first, `trellis2_multiview` fallback, `hunyuan3d2_rocm` last resort). Never upload, and never accept a mesh whose unmodified parity failed.
5. If `ok=false`, read `errors`. Fix the DESIGN (subject wording, seed, or compare `builder:"trellis2_multiview"` / `"hunyuan3d2_rocm"`), not the gate. Never set `uploaded=true` and never approve a failed mesh.
6. Open the returned `sheetPath` and `parity.comparePath` with `project_inspect_image`, run `studio_stage_content`, and verify bottom-anchored R15 accessories use `SpecialMesh.Offset = Vector3.zero`.
7. Check the bar: anime feature readable in front view? four detail layers present? three finishes? distinct side/back? If any answer is no, run autoproduce again with a richer `subject` and a different seed. Maximum three honest iterations; if still below bar, report FAIL with the exact reason.
8. Only a verdict with `parityPassed=true` AND the visual bar met may be described as "verified". Otherwise say "honest FAIL" with the measured front/side/colour/axis numbers.

## Anti-goals

- No scripted Blender UV-sphere/cone/cube primitive meshes or raw neon `Part` landmark boxes posing as focal 3D assets.
- No sunken head/crown accessories (`SpecialMesh.Offset = -part.Size.Y * 0.5`) or undressed R15 mannequins lacking `585x559` painted `Shirt`/`Pants` PNGs.
- No named real-world IP or meme copied into a design.
- No external upload, no cloud publish, no spend.
- No claim of a device pass from a screenshot at the wrong viewport.
