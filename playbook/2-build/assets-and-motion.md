# Assets, characters and motion

**Open this when** the game needs a tree, building, prop, character, pet, enemy, or custom move.
**Done when** hero assets are real models in one style (zero graybox), characters breathe and animate cleanly without `Motor6D` assumptions, and key moves pass an 8-frame strip check.

## 1. Real models, never block piles

Every hero object, building, character and prop is a made model. Plain parts are only for ground, paths, fences, collision walls and hidden triggers. `./ro play` flags `NOT READY` when more than 7 of 10 objects in view are plain parts.

| Source | Best for | Command |
| --- | --- | --- |
| Roblox generator | Hero objects, buildings, creatures (try first) | `./ro studio make Cart "wooden lemon cart, cartoon style" --at 8 0 -20 --size 8 7 6` |
| Roblox store | Ordinary trees, lamps, benches (inspect every shot) | `./ro find model palm tree` -> `./ro studio insert ID Name --at X Y Z --high H` |
| Blender | Custom pieces neither gets right | Export FBX, import in Studio |

Keep one style sentence in `notes.md` (e.g., *"cartoon style, chunky round shapes, warm colors"*) and end every prompt with it. Always run `./ro studio keep Workspace.Cart` — it strips every script out of free models and archives it so hidden malicious code never enters `src/`.

## 2. Modeling & optimization rules

- **Thick, few, deep:** Rails/frames 2–3x thicker than real life; half as many planks/bars, bigger; recessed windows (0.5 stud deep); simple slab roofs; one oversized landmark piece.
- **Silhouette first:** Upgrade tiers need a new outline and feature, not just a recolor.
- **Triangle budgets:** Small prop <5k; house 3–6k; hero landmark <=10k (>20k is too heavy). Reuse one model in `assets/ServerStorage` rather than ten unique copies.
- **Non-colliding decor:** Turn off `CanCollide`, `CanTouch`, `CanQuery`, `CastShadow` on small decor.
- **Texture traps:** White part color behind decals/textures (Roblox multiplies them); `SurfaceAppearance` with `AlphaMode = Transparency` for cutouts; `SurfaceGui` + `TextLabel` for text on signs so it stays sharp and translates.

## 3. Characters, pets and enemies

- **Keep player avatars.** Let players keep their walk/run/jump unless a special move temporarily blends in.
- **NPCs:** Build R15 rigs with `Players:CreateHumanoidModelFromDescriptionAsync(look, Enum.HumanoidRigType.R15)`. Anchor only `HumanoidRootPart` so arms move. Use Roblox catalog idle/walk/run/jump animations (IDs: stand `507766388`, walk `913402848`, run `913376220`, jump `507765000`). Client code uses `WaitForChild` on character parts.
- **Creatures:** Modest silhouette differences so friends and enemies read differently even as black shapes. Always cover creatures with fur/armor/clothes (bare/undressed figures trigger automated moderation).
- **Auras/glows:** One bold shape + at most 2 quiet layers (5–10 particles active at once). Cap around 6 full auras visible on phones.

> **2027 Joint Upgrade (`AnimationConstraint`):** New games use `AnimationConstraint` instead of `Motor6D` on player characters, and all games switch on **18 February 2027**. Move characters through an `Animator`, or look up joints with `FindFirstChildWhichIsA("AnimationConstraint")` (falling back to `Motor6D` only for legacy NPC rigs). `./ro check` flags unsafe client `Character:Destroy()` calls (`RejectCharacterDeletions`, Jan 12, 2027).

## 4. Custom motion (5 poses + timings)

Design five poses first: start, anticipation (pullback), contact, follow-through/stop, return.

| Move | Pullback | Action | Stop | Return |
| --- | --- | --- | --- | --- |
| Quick hit | 0.05–0.08s | 0.03s | 0.05s | 0.2s |
| Heavy hit | 0.4s (hold) | 0.07s | 0.1s | 0.8s |

- **Turn the chest 25–30 degrees** in a hit so it reads clearly from behind the avatar.
- **Hips lead**, then chest, arm, hand, head (0.02s stagger). Overshoot ~10%, then settle softly.
- **Two hits <0.25s apart** merge visually unless each has its own flash/sound.
- **Procedural short moves (no upload needed):** In `RunService.PreSimulation`, blend `joint.Transform = joint.Transform:Lerp(pose, share)` on each client. Server only broadcasts the trigger.
- **Long animations:** Avatar tab -> Clip Editor -> Publish to Roblox. Use easing `CubicV2` (`Cubic` runs reversed in-game). Never tween `HumanoidRootPart` to travel (use physics/velocity).

Verify key moves with `./ro studio video --seconds 3` and extract an 8-frame strip with `ffmpeg -ss 0.4 -t 0.8 -i swing.mp4 -vf "fps=10,scale=320:-2,tile=8x1" -frames:v 1 strip.png`.
