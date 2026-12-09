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

## Patterns that worked (UACG v2 / ACX-style)
- One neutral matte surface family (`#07080C..#181C26` Dark ACX Obsidian, `10px` radius, `1.5px` `#2D3240` stroke, `lipPx = 0`) with one accent per tab and Light/Dark switching living strictly inside Settings (#67). Saturated CTAs only where an action is.
- Icons generated **4 per turn in spaced `2x2` / `2x1` pure `#000000` black sheets** from the game's ONE `.acx` style-lock reference (`build_style_locked_icon_sheet_prompt`), extracted with ink-safe slicing (`cutout_flat_background` + 8-pass RGB alpha-bleed so edges never halo), paired with crisp `#141824`-outlined `#F4F7FB` Day twins, AND reused seamlessly for `gp_*` Shop icons + `512x512` ACX-obsidian Store GamePass badges (`compose_acx_store_badge`, archiving superseded icons first).
- **Reclaimed Topbar + Progressive Disclosure on `844x390`:** Create the HUD `ScreenGui` with `IgnoreGuiInset = true` + `ScreenInsets.None` and dock HUD/Battle headers cleanly in the reclaimed topbar lane at `X >= 166px` (leaving `0..160x54` Roblox CoreGui clear) so battle arenas and summon banners stay large and unobstructed on phones; make icons `>= 1.5x` text (`28–36px`) with a tight `4–5px` gap; keep combat card names short (`<= 14 char`) and `>= 12px` even on phone HP bars; give each screen **1 primary job** with generous breathing room (only **1–2 primary actions & essential status at rest**, disclosing secondary filters, rate sheets, option rows, material ledgers, weather breakdowns, and detail panels on **1 tap** via popovers/drawers/toggles with **zero HUD rail collisions** and **zero duplicated compact-viewport info**); collapse secondary nav into a phone `More` grid; show two-column modal lists only on wide phones (`>= 740px`); fit phone 10-pulls cleanly above `Continue`; keep `Sort` visible beside `Fuse All` and protect same-rarity/different-trait locks during mass fuse.
- **Exact Measurement & Live Play Proofs:** Measure variable-width pill labels with `TextService:GetTextBoundsAsync` instead of unguarded `AutomaticSize.X` + `UIPadding`, compute `ScrollingFrame.CanvasSize` from actual layout bounds under HUD `UIScale`, keep combat lunges non-overlapping with staggered hit popups, gate drawn text sizes (`>= 12px`), UTF-8 safe clipping, broken-art capture, real-fight win-chance previews, and honest pack odds in headless/Studio verification.
- Full-bleed hero art as the stage behind the main action, cards or items in front, one big green primary button.
- Rarity reveals scale with rarity (with 4–6 frame Anime Sakuga Impact Frames instead of generic spinning speedlines). Borders are separate transparent PNGs; shine and glow are native UI strokes, not baked.
- Same screen captured at 1920x1080 and 844x390 in real Studio, with a drawn text-fit and broken-art audit.

## Faults to fix before copying
- Game-pass and shop tiles built from recycled HUD glyphs (one crown on every price button). Each pass gets its own style-locked art.
- Empty states: a one-card collection leaves 80% of the screen blank; battle zones sit empty. Show ghost slots, hints, or fill the space.
- Screens that skip the backdrop art the home screen has (battle looks like a different game).
- Skill trees with four identical icons per branch and grey-on-black labels. Vary the icon per node, lift label contrast.
- Decorative 3D props crossing HUD pills.
- Screenshots that predate a restyle. Recapture every screen after any style change; stale captures hide old-style screens.
- Slice leftovers: stray pixels at an icon's edge. Trim and check each icon alone.
