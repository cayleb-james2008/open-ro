---
type: workflow
status: active
updated: 2026-12-13
---

# TwinPlayz Claude + Blender 3D Model Workflow (MIT)

Unified across **ALL 3D scales (`accessory`, `prop`, `building`, `map`)** and **100% Voxel-Only Maps** via `skills/openro-quality/roblox-voxel-forge/SKILL.md` and `scripts/voxel_forge_blender.py`.

owner(2026-12-12): "This guys getting clean agent + blender built models: https://youtu.be/F8FTva2CKEw?si=fozVIzSsJa09H2mg"

Distilled from the MIT-licensed community skill `twinplayz-yt/roblox-model` (`plugins/roblox-model/skills/roblox-model/SKILL.md`), fetched 2026-12-12:

---

## 1. Two-View Reference Sheet Prompt
Before modeling in Blender, generate or supply a clean two-view turnaround image (`#C5EBD0` solid pale mint-green or plain solid backdrop, orthographic camera):
- **Left view (`front`)**: straight front view (sets exact widths and silhouette).
- **Right view (`side`)**: 3/4 side view (sets torso length, limb thickness, tail/wing sweep, accessories).
- Same character/object design, proportions, palette, and glossy/matte voxel finish across both views; ignore title text, `"front"`/`"side"` labels, and badge overlays when extracting geometry.

---

## 2. Step-by-Step Analysis Before Geometry
Read the reference image explicitly before writing Blender Python (`bpy`):
1. **Pick ONE style from the image:** `VOXEL` (staircase right-angles, flat rectangular faces, pixel textures, block eyes) OR `ROUNDED` (faceted low-poly Decimate masses, cones/tubes). Never mix styles unless the reference clearly mixes them.
2. **Measure proportions in head-lengths** (`W x H x D`, leg/torso/accessory ratios).
3. **Build a Part Map** grouped under parent empties: `Head_Grp`, `Torso_Grp`, `Legs_Grp`, `Tail_Grp`, `Wings_Grp`, `Extras_Grp`, tagged symmetric vs one-sided.
4. **Pick exact hex colors, glow zones, and outline spec** directly from the image.

---

## 3. Blender Modeling & Material Rules
- **Headless / single-script reproducible build:** Keep one re-runnable `bpy` script (`blender -b -P build.py`) so every visual fix is just updating parameters and re-running.
- **No Subdivision Surface**; keep **Shade Flat** on every part.
- **Bevel modifier**: tiny width (`1–2` segments) for clean catching highlights on toy-like/voxel shapes without losing silhouette; `Decimate (Collapse 0.3–0.5)` only for faceted `ROUNDED` masses.
- **Stepped Voxel construction:** Layered boxes (`2–3` shades per fur/mana/armor tier); surface patches protrude `<= 5%` of torso width so they read as flush texture rather than plate armor.
- **Inverted-hull anime/cartoon outline (when reference has outlines):** `Solidify` modifier with thickness `~1%` of height, `Offset = +1`, `Flip Normals = ON`, `Rim = OFF`, pointing to a near-black `Backface Culling = ON` material slot (skip tiny eye highlights/teeth).
- **Color management:** `View Transform = "Standard"` so baked/rendered hex values match the reference without tone-curve washing; pixel textures use `Closest` interpolation.

---

## 4. Mandatory Render -> Compare -> Fix Loop (2–4 Passes)
1. Set a studio floor with grey backdrop, soft overhead key, cool rim, fill light, and camera matched to the reference angle.
2. Build in order (`Torso -> Head -> Legs/Feet -> Tail/Wings -> Extras`) and render from reference angle + side + back 3/4.
3. Compare render side-by-side against the reference and fix the top 3 differences in strict order: **proportions -> silhouette/pose -> colors/details**. Repeat at least 2x until clean.

---

## 5. Roblox Export Rules (`<= 20,000` Tris)
- Merge colored mesh into one material for Roblox (`Smart UV Project` + `Cycles` `Diffuse Color` bake to `1024x1024` PNG); keep outlines as a separate single-sided black mesh (never enable `DoubleSided`).
- **Scale & Pivot:** `1 stud = 0.28 m` (`Unit System = None`, sized in studs), ground pivot centered between feet; `FBX` forward `+Z`, up `+Y`, `Path Mode = Copy` + `Embed Textures`, `Leaf Bones OFF`, Studio import `Scale Unit = Studs`.
- **Runtime `EditableMesh` Note (Roblox Studio):** When hydrating generated geometry dynamically via `AssetService:CreateEditableMesh()`, convert to compact read-only `{ FixedSize = true }` via `CreateEditableMeshAsync(Content.fromObject(unfixed), { FixedSize = true })`, immediately `unfixed:Destroy()`, create `MeshPart` from `fixed`, and keep `fixed` cached per template (never destroy `fixed` while `MeshPart`s reference it).
