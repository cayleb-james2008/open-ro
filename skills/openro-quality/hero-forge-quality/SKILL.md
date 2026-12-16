---
name: hero-forge-quality
description: The quality bar and tool loop for a hero 3D asset in Open-Ro. Use before building or approving a focal model: pet, egg, weapon, armor, boss, landmark or character accessory.
---

# Hero Forge Quality

owner(2026-12-14): "by far the best models ive seen and it doesnt need a image to 3d model generator, just pure code/llm workflow". Code-built models (block lists, recipe scripts) pass when they match the reference.

## The bar
- A hero asset has at least four detail layers: a base form with surface relief; a readable feature on the front (eyes with pupils and highlights, brows, mouth); layered ornament (core, rim, inset, studs); a finished base of a different material.
- Front, side and back are genuinely different views.
- At least three contrasting finishes (matte shell, glossy accent, metal trim). No single flat colour.
- Chunky clean stylized proportions and bold colour blocks. No raw neon `Part` boxes, grimdark statues or noisy micro-detail.
- An egg is not done until character features are part of it.
- Accessories on R15 rigs: when the mesh origin is at its bottom, keep `SpecialMesh.Offset = Vector3.zero`; a negative offset sinks hair and crowns into the head.

## Loop
1. Save the real reference image (the character or object, from its show for anime games).
2. Build with the route that fits: `roblox-voxel-forge`, `object-modeling`, `reference-to-roblox-model` or `forma-modeling`. Characters are built by us, never from third-party marketplace items (owner, 16 Dec) ([02 Art pipeline](../../../playbook/workflows/02-art-pipeline.md)).
3. Render front, side and back beside the reference; a fresh reviewer who did not build it names what it is and what is wrong.
4. Fix the design, never the check. After three tries below the bar, stop and report the miss with the pictures.
5. Put it in the game, capture it at 1920x1080 and 844x390, and run `python3 scripts/factory.py gate <game> --full`, `scripts/verify_captures.py check` and `scripts/player_panel.py run <game>`.

No upload or spend outside [standing rules](../../../playbook/rules/standing-rules.md).
