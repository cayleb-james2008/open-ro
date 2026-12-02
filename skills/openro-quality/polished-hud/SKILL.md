---
name: polished-hud
description: The quality bar and exact tool loop for a Roblox HUD in OpenRO. Use before any UI generation or gui_compile/gui_save. Enforces layered glass panels, clear hierarchy, responsive 1920x1080 and 844x390 layouts, keyboard/contrast accessibility, and fresh Studio verification instead of a bare-bones wireframe.
---

# Polished HUD

Read this before any UI work on a game.

## Non-negotiable bar

- A HUD is never bare text on a transparent background. Every panel has: a translucent glass plate, chamfered bevel or hairline border, crisp `#05070B` `2.5-3px` comic ink `UIStroke`, a title with vertical `UIGradient`, tabular numerals, and subtle depth shadow.
- **Anime Crusaders X HUD Bar (`anime-crusader-cel`):** Use deep midnight royal-indigo/dark-violet glass (`#0D1022`/`#141933`) accented with royal blue (`#2563EB`), electric cyan (`#38BDF8`), amethyst (`#A855F7`), mythic gold (`#FACC15`), and glossy crimson `[X]` close buttons (`#F43F5E`). Compose the live HUD with compact square glossy colored left-rail icon tiles, frameless floating currency pills with overlapping icons, chunky square rarity-framed bottom ability cards with large centered icons, and filled glossy gradient HP/Charge bars with centered tabular numbers (live current/max stats, never fake `HP 0/100`). Every HUD rail and bottom hotbar slot MUST include crisp icon art (`ImageLabel` from `cartoon_icons_sheet` / `icons_sheet`, zero `#FF00FF`/`#00FF00` chroma-key leak pixels) + rarity/accent bevel frame + keybind pill + bold `UIStroke` + vertical `UIGradient` typography. ZERO plain text-only monochrome rectangle buttons, ZERO muddy lime-green wireframe borders, ZERO giant empty dark HUD boxes or thin hollow meter bars, and ZERO wide button bars overlapping the mobile `844x390` center viewport.
- Layout: a top status cluster, a bottom rarity-framed hotbar/action dock, a left icon rail (Store / Units / Items / Events / Play / Areas / Summon / Trade / Quests with icon art + keyboard-shortcut letters) and a right context rail (Battlepass / Guide / Guilds / Profile / Wiki). Nothing overlaps; no negative-X anchors; no text overflow.
- **CoreGui PlayerList suppression & top-bar clearance:** Whenever a HUD places any stat card, currency pill, menu button, or panel in the top-right quadrant (`AnchorPoint` near `(1, 0)` or `X` near `1.0`, `Y < 120px`), you MUST disable Roblox's built-in leaderboard at client startup (`StarterGui:SetCoreGuiEnabled(Enum.CoreGuiType.PlayerList, false)`) and maintain `>= 56px` vertical clearance below Roblox's topbar controls so CoreGui never covers HUD buttons or counters.
- **Zero blank buttons or opaque black placeholder frames:** Every visible `GuiButton` (`>= 24x16`) MUST display either non-empty readable `.Text` (with `TextTransparency < 0.9`) or at least one visible child `TextLabel` (non-empty text) / icon `ImageLabel` at `ZIndex >=` any opaque background fill (never hide labels underneath a `ZIndex` backing frame). Never leave opaque `#000` (`BackgroundTransparency < 0.2`, near-black) empty `Frame`/`ScrollingFrame`/`CanvasGroup` boxes with zero visible children in live `PlayerGui`.
- Collection and Shop panels use a dense card grid where each card has a rarity-coloured frame (common green, epic purple, legendary gold, hero/crusader special), **crisp icon art (`ImageLabel`) OR a live 3D `ViewportFrame` preview** (NEVER text-only Shop cards lacking visual art!), a level chip in the corner, a price/roll-cost chip, a lock overlay when unavailable, and a small NEW ribbon. Active filter/category tabs (`ALL`, `WEAPONS`, `SKINS`) on bright gold/cyan fills MUST carry a dark `#05070B` `UIStroke` (or dark foreground text) so active tabs NEVER render washed-out low-contrast white text on gold! The selected card opens a detail panel with a large unit render, level/progress bar, and a wide primary action button. This is the reference bar from top-tier anime games, not a bare list of text labels.
- Depth: thick dark outline, gold hairline trim, embossed title, gradient primary action, drop-shadow dividers. Never semi-transparent slate for the main panel; use a solid dark canvas with a 4px corner and 3.5px outer stroke.
- Responsive: the same ScreenDoc must be checked at 1920x1080 and 844x390 with `studio_verify_device`; phone profile reserves a 44px safe area.
- Theme follows the project's own Theme.luau (Settings-only Light/Dark). Never add a second theme switch. Plain wording: no internal jargon in player-facing text.
- Accessibility: minimum 14px body / 12px smallest label, ≥4.5:1 contrast, visible focus state, target size ≥44px on touch.

## Tool loop

1. `skills_read {"name":"polished-hud"}` (this file).
2. Inspect the current tree with `project_scene_get` / `project_read_file` / `project_inspect_image`. List every PlayerGui node with its AbsoluteSize.
3. Build or revise the ScreenDoc with `gui_compile` / `gui_save`; use the project's existing UI kit and asset slices, not new bare frames.
4. Run `studio_verify_ui_craft` then `studio_verify_device` for both profiles. Require `offline_fallback=false`, zero offscreen bounds, zero text overflow, zero safe-area violations.
5. Only mark a UI/device contract item passed after the full five-part verifier sweep: taste/audit, verify-ui-craft, verify-device, verify-audio, publish-guard.
6. If a check fails, fix the layout or copy and re-run. Never relax a threshold or crop a wrong-size screenshot into a pass.

## Anti-goals

- No red text on bright backgrounds, no bare text-only rectangle buttons without icons, no muddy lime-green wireframe borders, no nested duplicate card borders.
- No hand-editing Luau files outside OpenRO tools.
