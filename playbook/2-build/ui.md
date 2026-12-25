# UI, menus and world signs

**Open this when** you add or redesign any HUD element, menu, button, `BillboardGui`, `SurfaceGui`, or `ProximityPrompt`.
**Done when** every screen reads cleanly in two seconds on phone (`667x375`, `844x390`) and computer, passes `./ro studio screen`, and has zero clutter or Roblox layout bugs.

Design for **phone first** — computer is the easy case.

## 1. Layout and hierarchy

| Zone | Use |
| --- | --- |
| Top | Key numbers (max 3 currencies) + menu buttons (max 5). On phone, max one thin bar below Roblox's topbar via `ui.place("top")`. Hide empty labels (`Visible = false`). |
| Center | Clear — that is the game world. |
| Bottom-left / right | Clear — thumbs walk and jump there. |
| Side edges | 1–2 big action buttons via `ui.place`. |

Use `core.ui` first (handles scaling, corners, thumb sizes, controller focus, sounds). One **main** colored button per menu; keep secondary buttons neutral. Shorten numbers (`ui.short(1250000)` -> `"1.25M"`). Keep in-play copy under 8 words, verb + price on buttons (`"Buy, 50"`), and leave ~33% extra width for translation.

Show every card state clearly (never color alone): **affordable**, **too expensive** (show amount missing), **owned**, **locked** (how to unlock), **empty** (what to do first).

## 2. Anti-slop identity

Pick a palette and corner/icon style matching the world (`GameConfig.theme`). Remove generic AI defaults:
- Purple neon glow or glowing strokes around every panel.
- Glassmorphism translucency and nested boxes inside boxes.
- Emoji used in place of real icons, or tiny all-caps labels.
- Rainbow rows with a different color per item.

## 3. Custom screens: sizes & non-obvious Roblox traps

For bespoke screens outside `core.ui`, sketch phone (`844x390`) and desktop (`1920x1080`) layouts first.

- **Phone minimums:** Text >=11px (14px for key info); buttons >=44x44 with 8px gap; close `X` >=44x44 top-right; contrast >=4.5:1 (3:1 large); 1–2px dark stroke on world text. Remember global `UIScale` multiplies font sizes.
- **Trap: `UIScale` anchors.** Scaling from a corner shifts the button off the thumb during press. Set `AnchorPoint` to center, or push the face downward instead.
- **Trap: `UIGradient` on `TextButton`.** It tints the text too. Put the base color in `BackgroundColor3` and run the gradient white -> light gray.
- **Trap: `UIListLayout` + `AutomaticSize`.** Full-width decorative children blow out row widths. Wrap real row items in their own frame.
- **Trap: Modal backdrops.** Set `Active = true` on the dimmed overlay so taps do not leak into the world.
- **Trap: Topbar height.** Always read `GuiService.TopbarInset` at runtime — never hardcode `36` or `58`.
- **Trap: `ViewportFrame`.** Stays blank until `CurrentCamera` is assigned. Anchor parts and place the camera ~1.5x the longest side away.
- **Trap: Top popups vs prompts.** Delay non-urgent banners while a `ProximityPrompt` is visible, and show action feedback **while the menu is still open**.

## 4. Signs and prompts in the world

Audit every `SurfaceGui`, `BillboardGui` and `ProximityPrompt`: delete any text that does not change player behavior (a giant lemon needs no `"LEMON SHOP"` sign). Keep unclaimed plots quiet.

- **Signs:** Physical frame, 2 studs letter height (~14px at 40 studs on phone), `SurfaceGui` on **both sides**, `CanCollide = true` (camera clips inside non-solid signs), `LightInfluence = 0` so night/sunset won't wash out text, >=6 studs clearance over paths (12 where jumping).
- **Nameplates (`BillboardGui`):** Size in **scale** (studs), never offset pixels; always set `MaxDistance` (e.g. `80`); offset with `StudsOffset`/`SizeOffset`.
- **Prompts (`ProximityPrompt`):** Place on an invisible part above/beside the sign; remember `RequiresLineOfSight` defaults to `true` (frames hide prompts silently). Keep prompts more than `2 * MaxActivationDistance` apart so keys don't collide.

## 5. Check every screen

```sh
./ro studio view phone
./ro studio start
./ro studio click LocalPlayer.PlayerGui.Hud.Buttons.Shop
./ro studio shot
./ro studio screen
```

Test empty, middle-progress, and max-wealth saves. Fix every cutoff, overlap, and tiny target, then verify with a fresh reviewer.
