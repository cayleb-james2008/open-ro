---
name: ui-style-recipes
description: Pick and build a Roblox UI style from the player's references. Covers the identity plus depth formula, a native chunky-button recipe, shop layout order, scaling basics, motion recipes (hover, press, panel slide) and where text should live. Use before gui_compile or any button, shop, or HUD work.
---

# UI style recipes

Read with `polished-hud`. That skill owns the bar (contrast, safe areas, verification). This one owns how a style is chosen and built.

## Pick a style from references, not habit

1. Look at the references in `.openro/visual_refs/ui/`. If there are none, ask for two screenshots of games the player likes before designing.
2. Pull design tokens from them and reuse the same values everywhere: 3 to 5 colors, corner radius, stroke width and color, font, shadow offset.
3. Two styles cover most games: **glass** (dark translucent panels, hairline rims, see `polished-hud`) and **chunky** (saturated gradients, thick dark outline, a visible lip under each button). Simulators, obbies and pet games usually want chunky. Card and gacha games usually want glass. The references decide.

## Every element needs identity and depth

- **Identity** is color, shape, type and texture. Same family on every element.
- **Depth** makes it feel pressable. Without it a button reads as a flat sticker.

## Chunky button, built natively

Build it from instances so it scales cleanly. Bake a PNG only for what instances cannot draw (detailed icons, illustrated art).

1. Face: `TextButton`, `UICorner` (scale radius about 0.25), `UIGradient` (brightest color at the top, saturated, rotation 90).
2. Lip: a darker copy of the face, same size, shifted down about 8% of its height, ZIndex below the face. This is the depth trick. Apply it to text too (a darker duplicate label under the main one, or a thicker `UIStroke`).
3. Outline: `UIStroke` on the face, dark, `ApplyStrokeMode = Border`, thickness proportional to the button.
4. Shine: a white `Frame` strip near the top with a transparency gradient (0.7 to 1), clipped by the face (`ClipsDescendants = true`). Add small star or sparkle images the same way.
5. Edge highlight: a thin lighter inner stroke on the top edge.
6. Text: `FredokaOne` or the project font, white, with stroke, `TextScaled` plus `UITextSizeConstraint`.

The generated `game_gui` skill already does corner, gradient, scaling, text fitting and hover/press. Extend it, do not rebuild it.

## Shop and menu layout

- Open from a clear button in a top bar.
- Panel background: white with detail, or semi-transparent black. Either leaves the accent colors free.
- The featured item is larger and comes first. The rest are smaller and plainer.
- Each item card has: name, one-line description if it bundles things, a large image, a **green price button** with the currency icon (Robux or coins) so it is obvious what is spent.

## Scaling basics

- Size and position in scale, never offset. Offset is only for tiny fixed gaps.
- `AnchorPoint` 0.5, 0.5 with `Position` 0.5, 0.5 to center. Anchor to a corner when pinning to an edge.
- `UIAspectRatioConstraint` on anything that must keep its shape. `UIListLayout`/`UIGridLayout` for rows and grids.
- Icons sit above their label (ZIndex). Images use `ScaleType.Fit`.
- Check 1920x1080 and 844x390 (see `polished-hud`).

## Motion recipes

Animate relative to the element's own size so it holds on any screen.

- Hover: `UIScale` to 1.08 to 1.15. Press: dip to about 0.94. Release: elastic back to hover scale.
- A second image for the hover state, set by script, or the button's built-in hover image.
- Panels open with a fade plus short slide (about 5% of screen height, ease out) in, the reverse out. A zoom from 0.9 to 1 is the alternative. One style per game.
- Let a button name the panel it opens through an attribute so one script drives every panel.
- Clean up connections and tweens when a panel closes.

## Where text lives

- Static and decorative (logo word, title with depth effects): bake into the image.
- Dynamic, large, interactive, or many variants (balances, timers, names, prices): real `TextLabel`.
- Simple styled text (a Roblox font with a stroke): real `TextLabel`.
