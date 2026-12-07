---
name: ui-critic-rubric
description: A weighted 0-10 scoring rubric and critic instructions for judging Roblox game UI and icon screenshots (icons, hierarchy, depth/gloss, colour harmony, typography, density, motion cues, mobile readability). Use whenever a vision critic or reviewer scores a HUD, shop, inventory or icon set, and to decide accept vs targeted rework.
---

# UI critic rubric

Principles distilled from top Roblox simulator/anime UI (chunky, glossy, high-contrast, icon-led, readable on a phone). Compare to the category's craft, never copy a game's assets.

## Critic instructions (follow exactly)

1. Look at the screenshot at full size AND downscaled to phone size (844x390 equivalent; icons at 32-64px).
2. Compare against 2-3 reference images from `.openro/visual_refs/ui/` (or named category exemplars: pet-collecting sims, anime tower defence, fruit/RPG hubs). State which reference you compared to and the specific gap.
3. Score each criterion 0-10 using the anchors below; do not give half marks for "good intent". Be harsh: a first build is normally 3-5.
4. Cite EXACT defects: element name or location, measured/estimated value, what to change (e.g. "bottom-left currency icon 22px, text 11px, gold on cream contrast ~2:1 -> enlarge icon to 40px, text 18px bold with 3px dark outline"). Vague notes ("looks flat") are invalid.
5. Output JSON: `{scores:{criterion:n}, weighted:n, hard_fails:[...], defects:[{where, issue, fix, severity}], verdict: accept|rework|reject}`.
6. Verdict: accept needs weighted >= 8.0, no criterion < 6, no hard fail. Rework otherwise; reject when weighted < 4.

## Hard fails (verdict cannot be accept)

Placeholder/procedural fallback icons; text-only buttons where icons are expected; clipped or overlapping elements; text under 12px at phone size; contrast < 4.5:1 on key text; two different icons that look the same; an icon set with inconsistent light or outline; empty opaque boxes.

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
- 3: everything the same size/weight; eye wanders.
- 5: header and CTA distinguishable but competing accents.
- 8: single focal element, CTA largest saturated shape, secondary info clearly subordinate.
- 10: scan path obvious in 1 second; rarity/price/action ordering matches player intent.

**Depth / gloss**
- 3: flat rectangles, 1px borders. 5: gradient fill plus drop shadow only.
- 8: layered plate: outer dark stroke, inner highlight rim, top gloss band, soft shadow, pressed state offset.
- 10: consistent material system (glass/candy/metal) across every component, with ambient glow on key items.

**Colour harmony**
- 3: more than 5 unrelated hues, muddy greys. 5: coherent but dull or washed out.
- 8: 1 dominant + 1 accent + neutrals, saturated but not clashing, rarity colours consistent everywhere.
- 10: palette carries mood and state (affordable, locked, new) without labels.

**Typography**
- 3: default font, thin, no outline, mixed sizes. 5: bold but uneven sizes/outline.
- 8: one chunky display face, 2-3 sizes in a clear scale, dark outline/shadow, tabular numbers, no overflow.
- 10: lettering feels designed (gradient fill, outline, tilt on headers) yet 100% legible at phone size.

**Density**
- 3: sparse empty panels or crammed overlap. 5: even grid, bland.
- 8: full cards (icon, name, price, rarity, state), 8-16px consistent gutters.
- 10: rich yet scannable, with deliberate rhythm and breathing room around the focal element.

**Motion cues**
- 3: no visible affordance. 5: hover/press states exist. 8: idle shine/bob on CTA, pulsing "new" badges, distinct pressed/disabled states. 10: motion timing consistent and communicates state (reward ready, locked, success).

**Mobile readability**
- 3: touch targets < 32px, text < 12px. 5: usable with squinting.
- 8: targets >= 44px, body text >= 14px, key numbers >= 18px, no element hides the play area.
- 10: every critical read passes a half-second glance on a 6-inch screen.
