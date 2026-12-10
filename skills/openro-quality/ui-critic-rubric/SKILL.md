---
name: ui-critic-rubric
description: A weighted 0-10 scoring rubric and critic instructions for judging Roblox game UI and icon screenshots (icons, hierarchy, depth/gloss, colour harmony, typography, density, motion cues, mobile readability). Use whenever a vision critic or reviewer scores a HUD, shop, inventory or icon set, and to decide accept vs targeted rework.
---

# UI critic rubric

Principles distilled from top Roblox simulator/anime UI (icon-led, crisp contrast, readable on a phone — honoring the active UI preset, whether **Dark ACX Obsidian** matte obsidian with `1.5px` `#2D3240` hairline strokes and `lipPx = 0`, or explicit chunky/glossy style references in `.openro/visual_refs/ui/`). Compare against the owner's chosen references and active game preset.

## Critic instructions (follow exactly)

1. Look at the screenshot at full size AND downscaled to phone size (844x390 equivalent; icons at 32-64px). Design mobile-first (least space); also check the top bar (Roblox reports 36px, devforum comment says 58px: verify) and device safe area.
2. Check every capture is from the current build, not before the last restyle. Compare against 2-3 reference images from `.openro/visual_refs/ui/` (or named category exemplars: pet-collecting sims, anime tower defence, fruit/RPG hubs). State which reference you compared to and the specific gap.
3. Score each criterion 0-10 using the anchors below; do not give half marks for "good intent". Be harsh: a first build is normally 3-5.
4. Cite EXACT defects: element name or location, measured/estimated value, what to change (e.g. "bottom-left currency icon 22px, text 11px, gold on cream contrast ~2:1 -> enlarge icon to 40px, text 18px bold with 3px dark outline"). Vague notes ("looks flat") are invalid.
5. Output JSON: `{scores:{criterion:n}, weighted:n, hard_fails:[...], defects:[{where, issue, fix, severity}], verdict: accept|rework|reject}`.
6. Verdict: accept needs weighted >= 8.0, no criterion < 6, no hard fail. Rework otherwise; reject when weighted < 4.

## Hard fails (verdict cannot be accept)

Placeholder/procedural fallback icons; text-only buttons where icons are expected; clipped or overlapping elements; crammed multi-job screens on `844x390` that fail Progressive Disclosure (keeping >2 resting secondary action bars, always-open filter/preset bars, rate boxes, option rows, material strips, or weather card lists expanded instead of behind 1-tap popovers/drawers/toggles, or allowing HUD rail collisions / duplicated compact-viewport widgets); text under 12px at phone size (incl. phone HP bars `< 12px`); contrast < 4.5:1 on key text (WCAG AA, own check, not stated by Roblox) or < 5.25:1 on Dark ACX Obsidian; interactive target < 48px at phone size; icons `< 1.5x` adjacent text height or spaced `> 6px` away; wasted 58px topbar gap shrinking mobile battles instead of reclaiming `X >= 166px`; truncated `> 14 char` fighter/card labels on `844x390`; clipped `AutomaticSize.X` + `UIPadding` pills not measured via `GetTextBoundsAsync`; generic spinning `fx_speedlines` overlays instead of Sakuga Impact Frames; two different icons that look the same; an icon set with inconsistent light or outline; empty opaque boxes; a generated UI asset (icon, game pass, shop tile, button, badge) made without the game's style references (see ui-style-lock); the same icon reused on several different items or price buttons; a screen that is mostly empty because it has no empty state.

## Criteria and weights

| Criterion | Weight |
|---|---|
| Icons (craft, fill, silhouette, set cohesion) | 25% |
| Hierarchy (one focal point, primary CTA obvious) | 15% |
| Depth / gloss (bevel, inner highlight, shadow, layering) | 15% |
| Colour harmony and rarity language | 12% |
| Typography (outlined chunky display, number legibility) | 10% |
| Density and spacing (rich but ordered, consistent grid) | 8% |
| Motion cues (hover/press/idle affordances visible in states) | 5% |
| Mobile readability (touch size, glanceability) | 10% |

Weighted = sum(score x weight). Any criterion under 5 caps the weighted total at 6.9.

## Score anchors

**Icons**
- 3: small in frame (<65% fill), flat single-tone, thin outline, several look alike.
- 5: legible and consistent but 2 tones only, weak glint, set hue-swapped.
- 8: 3+ value steps, hue-shifted 6-10px outline, 80-90% fill, unique silhouettes, readable at 32px.
- 10: all 8 plus rarity glow language, secondary detail rewards zoom, set reads as one art direction.

**Hierarchy**
- 3: everything the same size/weight; eye wanders (Roblox: larger, padded, bolder = more important; headers larger and bolder than body).
- 5: header and CTA distinguishable but competing accents.
- 8: single focal element, primary button is the largest interactive element and the only bright one, only contextually relevant controls shown, secondary info clearly subordinate.
- 10: scan path obvious in 1 second; rarity/price/action ordering matches player intent.

**Depth / surface craft (ACX matte OR chunky/glossy per active preset)**
- 3: flat unstyled rectangles, 1px muddy borders, un-tuned overlaps. 5: flat card with weak drop shadow or accidental white bubble caps clashing with ACX obsidian.
- 8: consistent surface system matching the preset — either Dark ACX Obsidian matte layers (`#07080C -> #0B0C11 -> #12151D -> #181C26`), `10px` radius, `1.5px` `#2D3240` hairline stroke, `lipPx = 0`, soft depth shadow, and subtle semantic neon rims/glows; OR, for explicit chunky-gloss refs, layered bevels with outer stroke, inner highlight rim, top gloss band, and pressed offset. Never penalize Dark ACX Obsidian for omitting glossy white bubble caps.
- 10: unmistakable material discipline across every HUD tile, modal header ribbon, rarity border, and pressed/hover spring state, with ambient glow reserved for focal CTAs and rare cards.

**Colour harmony**
- 3: more than 5 unrelated hues, muddy greys. 5: coherent but dull or washed out.
- 8: 1 dominant + 1 accent + neutrals, saturated but not clashing, rarity colours consistent everywhere; state conventions fixed (grey = unusable, lock = unearned, red = cannot afford, close = red square white X) and never colour-only.
- 10: palette carries mood and state (affordable, locked, new) without labels.

**Typography**
- 3: default font, thin, no outline, mixed sizes. 5: bold but uneven sizes/outline.
- 8: one bold legible face (no thin/decorative), stylised text only for titles/alerts, 2-3 sizes in a clear scale, dark outline/shadow, tabular numbers, no overflow.
- 10: lettering feels designed (gradient fill, outline, tilt on headers) yet 100% legible at phone size.

**Density**
- 3: sparse empty panels or crammed overlap (every widget/filter/ledger dumped on one screen). 5: even grid, bland.
- 8: Progressive Disclosure & Anti-Cramming applied (1 primary job per screen, 1–2 resting primary actions + essential status, secondary filters/rates/options/materials/weather disclosed on 1 tap), full cards (icon, name, price, rarity, state), 8-16px consistent gutters.
- 10: rich yet scannable, with deliberate rhythm and generous breathing room around the focal element.

**Motion cues**
- 3: no visible affordance. 5: hover/press states exist. 8: idle shine/jiggle on CTA, pulsing "new" badges, distinct hover/pressed/released/disabled states, eased (non-linear) and staggered panel opens. 10: motion timing consistent and communicates state (reward ready, locked, success).

**Mobile readability**
- 3: touch targets < 44px, text < 12px. 5: usable with squinting.
- 8: targets >= 48px with >= 8px spacing (Google 48dp/8dp; Apple 44pt as floor), body text >= 14px, key numbers >= 18px, nothing overlaps the Roblox top bar/safe area or default mobile thumbstick/jump zones, no element hides the play area.
- 10: every critical read passes a half-second glance on a 6-inch screen.

## Layout notes for generators (Roblox docs)
Prefer Scale sizing with UIAspectRatioConstraint and UICorner scale (~0.2); use Offset only for small icons needing pixel precision. UIStroke is offset-only, so pick one stroke width that works on all screens. Use ScreenInsets; leave room for chat, leaderboard and mobile controls; collapse secondary buttons into a menu on small screens.

## Sources
- Roblox UI and UX design (hierarchy of information, size/padding = importance, headers larger/bolder, button states, grey/lock/red conventions, avoid overwhelming small screens): https://create.roblox.com/docs/production/game-design/ui-ux-design
- Roblox adaptive design (all inputs, collapse menus, test smallest device, avoid thin fonts, high contrast): https://create.roblox.com/docs/production/publishing/adaptive-design
- Roblox position and size UI (scale vs offset, aspect ratio, UIStroke offset-only, top bar, ScreenInsets, mobile first): https://create.roblox.com/docs/ui/cross-platform-design
- Roblox art-style tutorial (limited palette, primary button largest, consistent text system, not colour-only): https://create.roblox.com/docs/en-us/tutorials/curriculums/user-interface-design/choose-an-art-style
- Google touch target size (48x48dp, 8dp spacing): https://support.google.com/accessibility/android/answer/7101858
- Devforum, polished UI (consistent corner rounding, gradient shine on major buttons, idle jiggle, staggered non-linear open, coin-spread hover): https://devforum.roblox.com/t/what-makes-a-ui-have-that-polished-and-crisp-look-and-how-do-i-get-that/703624
- Icon rules: see icon-craft-bar Sources.

## Verified vs assumed
- Verified: hierarchy/size rules; button states; grey/lock/red/close conventions; scale-vs-offset layout; 48dp/8dp targets (Google); mobile-first; avoid thin fonts; consistent corner radius; gradient shine; idle jiggle; staggered eased motion.
- Not stated by Roblox (no numbers in its docs): touch minimum, text px sizes, contrast ratio. The 12/14/18px text sizes, 4.5:1 and 844x390 phone frame are own heuristics (4.5:1 is WCAG AA). Criterion weights, score anchors, 8.0 accept bar, "chunky outlined display face with tabular numbers" and all claims about Pet Sim 99 / Blox Fruits / Anime Defenders / Bee Swarm style are assumed: no analysis of those games was found; validate against `.openro/visual_refs/ui/`.
