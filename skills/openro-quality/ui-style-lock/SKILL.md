---
name: ui-style-lock
description: How a game keeps one UI look. Attach the game's style references to every generated UI asset (icons, game passes, shop tiles, buttons, badges, panels), plus the UI patterns that worked in the anime card game and the faults to fix before copying them. Use before generating or reviewing any UI art or screen.
---

# UI style lock

## The rule
Every generated UI asset carries the game's style references. Icons, game passes, shop tiles, buttons, badges, panels, borders. Not only the first icon sheet. An asset made from text alone drifts off style (the card game's game-pass art did exactly that).

How it works in Open-Ro:
- The references live in `.openro/visual_refs/ui/` (2-4 images: screenshots of the games the player likes, or the game's own best icons). The first UI generation that passes references also writes `.openro/style_lock.json`.
- `art_generate` and `ui_kit_generate` attach those references to any UI-class kind automatically, and add the "style only, copy nothing" instruction.
- A UI asset with no style reference at all is refused. `finish_run` also fails when any generated UI asset's metadata shows no references.
- Fix by saving references, then regenerating. Never hand-draw or hand-edit the result.

## Patterns that worked (card game, ACX-style)
- One neutral matte surface family (obsidian) with one accent per tab. Saturated CTAs only where an action is.
- Icons generated 9 per sheet from the same 2 style references, keyed from a flat green background, sliced, alpha-bled. The set reads as one hand.
- Left rail: icon tile, label, hotkey badge, unread badge. A wide gold Shop button above it. Top bar: currencies left, event pill centre, 3-5 square utility buttons right, and a "Next: ..." goal chip.
- Full-bleed hero art as the stage behind the main action, cards or items in front, one big green primary button.
- Rarity reveals scale with rarity. Borders are separate transparent PNGs; shine and glow are native UI strokes, not baked.
- Same screen captured at 1920x1080 and 844x390 in real Studio, with a text-fit audit.

## Faults to fix before copying
- Game-pass and shop tiles built from recycled HUD glyphs (one crown on every price button). Each pass gets its own style-locked art.
- Empty states: a one-card collection leaves 80% of the screen blank; battle zones sit empty. Show ghost slots, hints, or fill the space.
- Screens that skip the backdrop art the home screen has (battle looks like a different game).
- Skill trees with four identical icons per branch and grey-on-black labels. Vary the icon per node, lift label contrast.
- Decorative 3D props crossing HUD pills.
- Screenshots that predate a restyle. Recapture every screen after any style change; stale captures hide old-style screens.
- Slice leftovers: stray pixels at an icon's edge. Trim and check each icon alone.
