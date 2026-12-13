---
name: roblox-ui-kit-forge
description: Replace generic default Roblox UICorner/UIStroke UI rectangles with a cohesive 8-piece bespoke Pixel or Stepped-Voxel UI Kit across every modal, banner, card, button, HUD pill, progress bar, icon tile, close button, and dice socket (`scripts/ui_kit_forge.py`). Enforces the 9-Slice vs Fixed-Aspect Fit sizing matrix so corners never crush or stretch across phone, tablet, and desktop.
---

# Roblox UI Kit Forge (Bespoke Pixel & Voxel UI Systems)

owner(2026-12-13): "you're using a lot of very generic UI items ... I'd like to have a lot of those UI elements regenerated with a specific style. We can go with the pixel style or the voxel style. Additional to the layout you did with the Forge UI generated UI panel, now I'd like you to apply that same level of thought to all the panels, buttons, and everything else, and see if it's applicable there as well, or if that will not be possible because of sizing issues or something like that."

Read alongside `../polished-hud/SKILL.md` and `../../../playbook/workflows/18-forgegui-ropilot-methods.md`. Backed by `scripts/ui_kit_forge.py`.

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

## Pixel vs Voxel Kit Rules

1. **Pixel UI Kit (`--style pixel`):** Generate stepped pixel-art chamfered plates and set `ResamplerMode = Enum.ResamplerMode.Pixelated` + exact integer/0.5 `SliceScale` on every `ImageLabel` so pixel edges never blur on retina/desktop screens.
2. **Voxel UI Kit (`--style voxel`):** Generate 3D stepped-voxel beveled plates (`light top bevel`, `recessed dark interior`, `stepped 3D bottom shadow lip`, `bold dark outer step`) paired with our game's voxel world.
3. **Zero Double Borders:** Any parent `Frame` / `TextButton` holding a UI plate MUST set `BackgroundTransparency = 1`, `BorderSizePixel = 0`, and remove outer `UIStroke` / `UICorner` (no border-on-border stacking).
4. **Neutral Master + `ImageColor3` Tinting:** Author `action_btn`, `rail_tile`, `card_frame`, `hud_pill`, `bar_fill`, and `dice_chip` in neutral white/silver light tones (so `TextLabel`s stay crisp white `#FFFFFF` on colored states while `ImageColor3` switches Green / Gold / Red / Blue / Purple / Dark Navy across dynamic states in Lua!).
5. **Logo vs UI Plate Split (`ForgeGUI` Free Tier Discipline):** Game logos stay on our ChatGPT pipeline (better typography & silhouette); local deterministic `ui_kit_forge.py --backend voxel-render` builds crisp zero-credit Pixel/Voxel plates in ~0.3s, while `--backend forgegui` (strictly `count=1` + automated `audit_nine_slice_plate()` symmetry/corner-ratio/center-uniformity check) may only be kept when a generated piece is strictly symmetrical, untextured in the middle, and passes the corner-ratio cap (`<= 45%` width).

## Commands

```bash
# Build complete 10-asset Pixel or Voxel UI Kit + UiKitSlices.luau (0 credits)
python3 /home/cayleb/Work/projects/open-ro/scripts/ui_kit_forge.py build \
  --out-dir art/ui --theme seal --style voxel \
  --asset-prefix "rbxasset://seal/ui/" \
  --luau-out game/src/Client/UiKitSlices.luau

# Audit any external / ForgeGUI plate before adopting it
python3 /home/cayleb/Work/projects/open-ro/scripts/ui_kit_forge.py audit-png art/ui/forgegui/panel_seal_frame.png --scale-type Slice
```
