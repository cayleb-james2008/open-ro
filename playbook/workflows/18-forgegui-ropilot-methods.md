---
type: workflow
status: active
updated: 2026-12-13
---

# ForgeGUI + RoPilot Methods & Credit Discipline

owner(2026-12-12): "see what you can takeaway from this video aswell, beside including honestly using forgegui, but being careful and using the free 10000 credits i got to there best ... both are on the free plans, use whatever you can get out of it, the quality of there workflows are perfect for 3d, and ui. If you can reverse engineer the forgegui, or ropilot methods directly thatd be great to."

Reference sources studied on 2026-12-12:
- ForgeGUI public plugin workflow & references (`elwinhe/forgegui-plugins`, branch `release/claude-mcp-v1`): `gui-art.md`, `3d-assets.md`, `style-identity.md`, `fidelity-pass.md`, and `luau/GuiArt.luau`.
- RoPilot public documentation (`ropilot.ai`) + Hisuii 3-games Claude + ForgeGUI MCP breakdown (`youtu.be/lo84SFYr_MI`).
- Credentials stay strictly outside repos and vault files (`~/.config/forgegui/api_key` and `~/.config/ropilot/api_key`, `chmod 600`).

---

## 1. Free-Plan Credit Discipline (ForgeGUI & RoPilot)
- **ForgeGUI free tier** (`10,000` credits/month): empirically verified `2026-12-13` that each `generation_gui` (`count=1`) call costs **`1,600` credits** (~6 UI generations per month, refill monthly), whereas **3D models, SFX, and music require a paid plan** and free-tier generations may appear in the public catalog. Do NOT burn monthly credits on repeating rectangular bars, buttons, cards, or pills — generate at most 1–2 signature hero frames/tiles if desired and run `scripts/ui_kit_forge.py build --style voxel --out-dir <dir>` (`0` credits; its two colour themes are still the parked games') for the full 8-piece Pixel/Voxel UI kit.
- **RoPilot free tier**: pairs a desktop companion + Studio MCP plugin; credit/action allowance is small on free tier.
- **Rule of thumb — zero waste:**
  1. **Keep 100% of 3D geometry & textures local (`0` credits):** Use our headless Blender 5.3 manifold stepped-voxel pipeline (`skills/openro-quality/roblox-voxel-forge/SKILL.md` + `scripts/voxel_forge_blender.py`) for every weapon, seal, weight, booster, character accessory, and 100% voxel-only map. Never spend paid credits on 3D generation when local voxel modeling matches our target style directly.
  2. **Use our 8-Piece Bespoke Pixel/Voxel UI Kit (`skills/openro-quality/roblox-ui-kit-forge/SKILL.md` + `scripts/ui_kit_forge.py`) across EVERY UI element:**
     - Large modal frames (`modal_frame`, `944x440`), banners (`header_banner`), cards (`card_frame`), CTAs (`action_btn`), pills (`hud_pill`), and gauge tracks/fills (`bar_track`/`bar_fill`) use **aspect-matched `ScaleType.Slice`** plates with pre-1024px measured `SliceCenter` and neutral white/silver faces tinted via `ImageColor3`.
     - Square `1:1` buttons (`rail_tile`, `close_btn`, `dice_chip`) ALWAYS use **`ScaleType.Fit`** (never 9-sliced!) so corner trim and bottom 3D lips never crush.
     - Test any ForgeGUI 2D `generation_gui` (`count = 1`) output with `scripts/ui_kit_forge.py audit-png` (symmetry + `<= 45%` corner ratio + uniform center fill) before keeping; use `ui_kit_forge.py build --style voxel` or `--style pixel` (`0` credits) for crisp Pixel (`ResamplerMode.Pixelated`) & Voxel plates when exact stepped pixel corners are needed.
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
5. **`UIListLayout` + `AutomaticSize` X trap:** It sums full-width bevel children and runs the row off screen. Lay out an inner row instead, and check real Studio play for elements wider than the viewport (mockups miss it).

---

## 3. Core 3D & Studio Verification Loop Takeaways (ForgeGUI + RoPilot + Video `lo84SFYr_MI`)
1. **No primitive part objects in final ships:** Blockouts with `Part`/Cylinder/Ball primitives are only temporary layout placeholders; final ships replace every prop, seal, weight, and landmark with coherent voxel meshes.
2. **`ViewportFrame` rule for scripted `MeshPart`s:** Do NOT wrap static `MeshPart`s inside an unanchored `WorldModel` or `Weld` hierarchy inside `ViewportFrame` — parent the `Model` directly to `ViewportFrame` with `Anchored = true` on all parts and compute camera distance dynamically from `model:GetExtentsSize()`.
3. **`EditableMesh` memory cap rule (`FixedSize = true` persistence):** Do NOT immediately destroy the baked `EditableMesh` while `MeshPart`s reference it (destroying it collapses `MeshPart` geometry into a default tiled box!). Build inside temporary `unfixed = AssetService:CreateEditableMesh()`, bake compact read-only `fixed = AssetService:CreateEditableMeshAsync(Content.fromObject(unfixed), { FixedSize = true })`, immediately `unfixed:Destroy()`, create `MeshPart` from `fixed`, and cache `fixed` inside `templateCache[id]` (`editableBusy` serialized so `0` memory warnings occur).
4. **Dopamine & Playtest Loop (`Cosmic Egg Toss` / `lo84SFYr_MI` + `fidelity-pass.md`):**
   - Letter-by-letter partner reveal + progressive size pop (`Normal -> Big -> Massive -> Colossal`).
   - Equipped anime partner visibly accompanying the player in hub + co-op vertical flight.
   - Studio-only (`RunService:IsStudio()`) `[DEV]` playtest drawer (closed by default, zero UI overlap) to test endgame zones, high-tier seals/boosters, and rare reveals in 1 click without slow grinding.
   - Closed-loop Studio verification: capture desktop + phone + core gameplay + reveal states on `:99`, audit `overlaps=0 clipped=0`, inspect every screenshot directly, and run a targeted fix pass on what looks generic or broken compared to the reference.
