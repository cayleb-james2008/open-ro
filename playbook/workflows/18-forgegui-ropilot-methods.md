---
type: workflow
status: active
updated: 2026-12-12
---

# ForgeGUI + RoPilot Methods & Credit Discipline

owner(2026-12-12): "see what you can takeaway from this video aswell, beside including honestly using forgegui, but being careful and using the free 10000 credits i got to there best ... both are on the free plans, use whatever you can get out of it, the quality of there workflows are perfect for 3d, and ui. If you can reverse engineer the forgegui, or ropilot methods directly thatd be great to."

Reference sources studied on 2026-12-12:
- ForgeGUI public plugin workflow & references (`elwinhe/forgegui-plugins`, branch `release/claude-mcp-v1`): `gui-art.md`, `3d-assets.md`, `style-identity.md`, `fidelity-pass.md`, and `luau/GuiArt.luau`.
- RoPilot public documentation (`ropilot.ai`) + Hisuii 3-games Claude + ForgeGUI MCP breakdown (`youtu.be/lo84SFYr_MI`).
- Credentials stay strictly outside repos and vault files (`~/.config/forgegui/api_key` and `~/.config/ropilot/api_key`, `chmod 600`).

---

## 1. Free-Plan Credit Discipline (ForgeGUI & RoPilot)
- **ForgeGUI free tier** (~10,000 credits): 2D assets cost roughly ~10–15 credits/image (`generation_image`, `generation_gui`), whereas **3D models, SFX, and music require a paid plan** and free-tier generations may appear in the public catalog.
- **RoPilot free tier**: pairs a desktop companion + Studio MCP plugin; credit/action allowance is small on free tier.
- **Rule of thumb — zero waste:**
  1. **Keep 100% of 3D geometry & textures local (`0` credits):** Use our headless Blender 5.3 manifold stepped-voxel pipeline (`VOX` grid -> diagonal contact fix -> baked color/AO atlas -> `EditableMesh` `CreateMeshPartAsync` + immediate `editable:Destroy()`) for every weapon, seal, weight, booster, character accessory, and world prop. Never spend paid credits on 3D generation when local voxel modeling matches our target style directly.
  2. **Spend free ForgeGUI 2D credits strictly on 9-slice UI panels/plates & icon sheets:**
     - Reusable 9-slice UI modal/button plates (`generation_gui`, `type = "gui_panel"`, `count = 1`, empty solid dark center across ~80% of the frame, corner-only trim).
     - Packed transparent icon sheets (one call -> split locally by transparent gaps into 6–8 icons via Pillow).
     - **Keep game title logos on our own ChatGPT image-gen method** — `owner(2026-12-12)`: `"those logos are worse then our own method"`.
  3. **Keep playtesting & verification local (`0` credits):** Use `tools/studio/studio.py` on `:99`, Rojo builds, `lune`, `selene`, `stylua`, and headless Studio screenshot captures instead of remote agent loop credits.

---

## 2. Core UI Pipeline Takeaways (From `forgegui-plugins/references/gui-art.md`)
1. **Never stack two borders/backgrounds:** When an `ImageLabel` uses a generated 9-slice panel or button plate, set its parent Roblox `Frame` to `BackgroundTransparency = 1` and remove duplicate outer `UIStroke`/`UICorner`. Inset child headers/content (~14–18 px) cleanly inside the frame's trim corners.
2. **Tight bbox trim + Roblox `<= 1024px` cap BEFORE measuring `SliceCenter`:**
   - Trim transparent outer padding (`im.getbbox()`).
   - Clean 1-px green/chroma edge fringe with Pillow alpha despill on cutouts (`type = "mixed"`).
   - Downscale so `max(width, height) <= 1024` *before* measuring the inner solid dark rectangle for `Rect.new(left, top, right, bottom)`. Roblox downscales uploaded images larger than `1024px` on the long side and applies `SliceCenter` in stored pixel coordinates — measuring before scaling causes blurry/misaligned 9-slice corners.
3. **Never put heavy dark-tinted `UIGradient` on a `TextButton`:** `UIGradient` multiplies `TextColor3` too! Drive button hue via `BackgroundColor3` + a neutral white `ColorSequence(#FFFFFF -> #D0D8E8)` `UIGradient` so white label text stays crisp on dark/red/grey buttons.
4. **Match `ScaleType` cleanly:** `ScaleType.Fit` + `UIAspectRatioConstraint` (or matching aspect container) for logos/icons; `ScaleType.Slice` + measured `SliceCenter` + tuned `SliceScale` for resizable panels.

---

## 3. Core 3D & Studio Verification Loop Takeaways (ForgeGUI + RoPilot + Video `lo84SFYr_MI`)
1. **No primitive part objects in final ships:** Blockouts with `Part`/Cylinder/Ball primitives are only temporary layout placeholders; final ships replace every prop, seal, weight, and landmark with coherent voxel meshes.
2. **`ViewportFrame` rule for scripted `MeshPart`s:** Do NOT wrap static `MeshPart`s inside an unanchored `WorldModel` or `Weld` hierarchy inside `ViewportFrame` — parent the `Model` directly to `ViewportFrame` with `Anchored = true` on all parts and compute camera distance dynamically from `model:GetExtentsSize()`.
3. **`EditableMesh` memory cap rule:** Never retain an `EditableMesh` cache! Build 1 `EditableMesh` -> `AssetService:CreateMeshPartAsync(Content.fromObject(editable))` -> immediately `editable:Destroy()` -> cache and clone the template `MeshPart` (`inFlight` mutex per key so peak live `EditableMesh` is always `<= 1`).
4. **Dopamine & Playtest Loop (`Cosmic Egg Toss` / `lo84SFYr_MI` + `fidelity-pass.md`):**
   - Letter-by-letter partner reveal + progressive size pop (`Normal -> Big -> Massive -> Colossal`).
   - Equipped anime partner visibly accompanying the player in hub + co-op vertical flight.
   - Studio-only (`RunService:IsStudio()`) `[DEV]` playtest drawer (closed by default, zero UI overlap) to test endgame zones, high-tier seals/boosters, and rare reveals in 1 click without slow grinding.
   - Closed-loop Studio verification: capture desktop + phone + core gameplay + reveal states on `:99`, audit `overlaps=0 clipped=0`, inspect every screenshot directly, and run a targeted fix pass on what looks generic or broken compared to the reference.
