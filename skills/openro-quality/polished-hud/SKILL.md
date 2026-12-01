---
name: polished-hud
description: The quality bar and exact tool loop for a Roblox HUD in OpenRO. Use before any UI generation or gui_compile/gui_save. Enforces layered glass panels, clear hierarchy, responsive 1920x1080 and 844x390 layouts, keyboard/contrast accessibility, and fresh Studio verification instead of a bare-bones wireframe.
---

# Polished HUD

Read this before any UI work on a game.

## Non-negotiable bar

- A HUD is never bare text on a transparent background. Every panel has: a translucent glass plate, one-pixel hairline border, a title in the body face, a value/figure in a tabular face, and a subtle depth shadow.
- Layout: a top status cluster, a bottom action dock, a left icon rail (Store / Units / Items / Events / Play / Areas / Summon / Trade / Quests with small keyboard-shortcut letters) and a right context rail (Battlepass / Guide / Guilds / Profile / Wiki). Nothing overlaps; no negative-X anchors; no text overflow.
- **CoreGui PlayerList suppression & top-bar clearance:** Whenever a HUD places any stat card, currency pill, menu button, or panel in the top-right quadrant (`AnchorPoint` near `(1, 0)` or `X` near `1.0`, `Y < 120px`), you MUST disable Roblox's built-in leaderboard at client startup (`StarterGui:SetCoreGuiEnabled(Enum.CoreGuiType.PlayerList, false)`) and maintain `>= 56px` vertical clearance below Roblox's topbar controls so CoreGui never covers HUD buttons or counters.
- **Zero blank buttons or opaque black placeholder frames:** Every visible `GuiButton` (`>= 24x16`) MUST display either non-empty readable `.Text` (with `TextTransparency < 0.9`) or at least one visible child `TextLabel` (non-empty text) / icon `ImageLabel` at `ZIndex >=` any opaque background fill (never hide labels underneath a `ZIndex` backing frame). Never leave opaque `#000` (`BackgroundTransparency < 0.2`, near-black) empty `Frame`/`ScrollingFrame`/`CanvasGroup` boxes with zero visible children in live `PlayerGui`.
- Collection panels use a dense card grid where each card has a rarity-coloured frame (common green, epic purple, legendary gold, hero/crusader special), a level chip in the corner, a price/roll-cost chip, a lock overlay when unavailable, and a small NEW ribbon. The selected card opens a detail panel with a large unit render, level/progress bar, and a wide primary action button. This is the reference bar from top-tier anime games, not a bare list of text labels.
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

- No red text on bright backgrounds, no bare buttons, no nested duplicate card borders.
- No hand-editing Luau files outside OpenRO tools.
