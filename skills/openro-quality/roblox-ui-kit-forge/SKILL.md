---
name: roblox-ui-kit-forge
description: Replace generic default Roblox UICorner/UIStroke UI rectangles with a cohesive 8-piece bespoke Pixel or Stepped-Voxel UI Kit across every modal, banner, card, button, HUD pill, progress bar, icon tile, close button, and dice socket (`scripts/ui_kit_forge.py`). Enforces the 9-Slice vs Fixed-Aspect Fit sizing matrix so corners never crush or stretch across phone, tablet, and desktop.
---

# Roblox UI Kit Forge (Snipe-Stud, Pixel & Voxel UI Systems)

owner(2026-12-13): "you're using a lot of very generic UI items ... I'd like to have a lot of those UI elements regenerated with a specific style." + 4 Snipe for Animals UI references (screenshots kept in the local checkout, not published): smooth rounded corners, thick pure-black `#0A0C12` outlines, dark translucent slate panels, classic square-stud `stud_tile.png` (`ScaleType.Tile`) + faint diagonal light sheen (`ui_diagonal_sheen.png`) on headers and CTAs, dark translucent Left Rail tiles (with rainbow featured border `kit_rail_tile_rainbow.png`), Featured Hero Shop banner + 4-card grid, `My Units` right drawer, and 2-column zone-grouped `Anime Index` with black silhouettes and sticky inspector.

Read alongside `../polished-hud/SKILL.md` and `../../../playbook/workflows/18-forgegui-ropilot-methods.md`. Backed by `scripts/ui_kit_forge.py`.

UI pieces drawn by an image model go on solid magenta and are cut with `scripts/sheet_cut.py`, never requested as transparent; see [Art generation rules](../../../playbook/workflows/02-art-pipeline.md#art-generation-rules).

## Why One Modal Frame Cannot Fit Everything (The 9-Slice vs Fit Sizing Rule)

Applying one large `944x440` ornate modal plate (with `80-132px` corner trim) onto a `54x54` `[X]` button or `180x44` HUD pill **crushes the corners** (0px middle stretch left) and warps borders. Instead, every game UI uses an **8-Piece Styled UI Kit** split into stretchable **aspect-matched 9-slice plates** (`ScaleType.Slice`) and **fixed `1:1` square tiles** (`ScaleType.Fit`):

| UI Class | Asset Size (`<= 1024px`) | Roblox `ScaleType` | `SliceScale` / Notes | Tintable (`ImageColor3`) |
|---|---|---|---|---|
| `modal_frame` | `944x440` | `Slice` | `0.65` (`SliceCenter` ~88–132px corners) | No (themed per game) |
| `header_banner` | `640x104` | `Slice` | `0.65` (`SliceCenter` 42px X / 20px Y) | Yes |
| `card_frame` | `320x420` | `Slice` | `0.65` (solid dark center + light stepped rim) | Yes (rarity tiers!) |
| `action_btn` | `360x108` | `Slice` | `0.65` (neutral light bevel + dark stepped lip) | Yes (Green/Gold/Red/Blue/Slate) |
| `hud_pill` | `400x92` | `Slice` | `0.65` (solid dark-tintable face + stepped edge) | Yes |
| `bar_track` + `bar_fill` | `480x60` / `360x44` | `Slice` | `0.65` (trough + tintable inner fill) | Track No / Fill Yes |
| `rail_tile` | `256x256` | **`Fit` (NEVER Slice)** | Keeps square `1:1` chamfer + voxel corner studs crisp | Yes (per-tab colors) |
| `close_btn` | `192x192` | **`Fit` (NEVER Slice)** | Stepped crimson `[X]` baked cleanly on plate | No |
| `dice_chip` | `192x192` | **`Fit` (NEVER Slice)** | Square recessed socket for Gold vs Grey dice | Yes |

## Style Modes (`--style snipe-stud` [Default], `pixel`, `voxel`)

1. **Snipe-Stud UI Kit (`--style snipe-stud`, Default):** Anti-aliased smooth rounded rectangles with thick pure-black `#0A0C12` outer outlines, dark translucent slate interiors, classic square-stud `stud_tile.png` (`ScaleType.Tile`) + `ui_diagonal_sheen.png` overlays on headers and primary CTAs, `kit_rail_tile_rainbow.png` for the featured rail CTA, and `ui_sunburst_rays.png` behind featured shop deals and index rewards (zero ugly horizontal white gloss bars!).
2. **Pixel UI Kit (`--style pixel`):** Generate stepped pixel-art chamfered plates and set `ResamplerMode = Enum.ResamplerMode.Pixelated` + exact integer/0.5 `SliceScale` on every `ImageLabel` so pixel edges never blur on retina/desktop screens.
3. **Voxel UI Kit (`--style voxel`):** Generate 3D stepped-voxel beveled plates (`light top bevel`, `recessed dark interior`, `stepped 3D bottom shadow lip`, `bold dark outer step`) paired with our game's voxel world.
4. **Zero Double Borders:** Any parent `Frame` / `TextButton` holding a UI plate MUST set `BackgroundTransparency = 1`, `BorderSizePixel = 0`, and remove outer `UIStroke` / `UICorner` (no border-on-border stacking).
5. **Neutral Master + `ImageColor3` Tinting:** Author `header_banner`, `action_btn`, `rail_tile`, `card_frame`, `hud_pill`, `bar_fill`, and `dice_chip` in neutral white/silver light tones (so `TextLabel`s stay crisp white `#FFFFFF` on colored states while `ImageColor3` switches Purple/Gold/SkyBlue/LimeGreen/CoralRed/DarkSlate across dynamic states in Lua!).
6. **Logo vs UI Plate Split (`ForgeGUI` Free Tier Discipline):** Game logos stay on our ChatGPT pipeline (better typography & silhouette); local deterministic `ui_kit_forge.py` builds crisp zero-credit UI plates in ~0.3s, while `--backend forgegui` (strictly `count=1` + automated `audit_nine_slice_plate()` symmetry/corner-ratio/center-uniformity check) may only be kept when a generated piece is strictly symmetrical, untextured in the middle, and passes the corner-ratio cap (`<= 45%` width).

## Commands

```bash
# Build complete Snipe-Stud UI Kit + rainbow rail + sheen/sunburst overlays + UiKitSlices.luau (0 credits)
python3 /home/cayleb/Work/projects/open-ro/scripts/ui_kit_forge.py build \
  --out-dir art/ui --theme seal --style snipe-stud \
  --asset-prefix "rbxasset://seal/ui/" \
  --luau-out game/src/Client/UiKitSlices.luau

# Audit any external / ForgeGUI plate before adopting it
python3 /home/cayleb/Work/projects/open-ro/scripts/ui_kit_forge.py audit-png art/ui/forgegui/panel_seal_frame.png --scale-type Slice
```
