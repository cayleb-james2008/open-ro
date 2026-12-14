# Job: build one visual effect

You build ONE effect (slash, impact, aura, summon burst, projectile) as Roblox Luau. You cannot run Roblox; the coordinator will, and sends you back what it looked like.

## Output

Write `effect.luau`: a ModuleScript returning `function(FlipbookVfx, cframe: CFrame, color: Color3, sheets)` that plays the effect. `sheets` holds `slash`, `burst`, `ring`, `puff`, each `{glow=, rim=, body=, core=}` flipbook ids; `FlipbookVfx.play(sheets.slash, cframe, color, {size=, life=, flat=})` plays one layered sheet. You may add Parts, Beams, Trails, PointLight and TweenService.

## What reads as professional

1. Timing is the effect: a short wind-up (0.1 to 0.2 s), one bright hit frame, then a slower fade with leftovers. Never everything at once, never a linear fade.
2. Four to eight layers: white core flash, coloured body, ring on the ground, sparks that fly and fall, a light pulse, small debris.
3. Asymmetric shapes, thick head and thin tail, following the direction of the motion.
4. Under 150 live particles; destroy everything you create (`Debris`).
5. No blood or gore.
