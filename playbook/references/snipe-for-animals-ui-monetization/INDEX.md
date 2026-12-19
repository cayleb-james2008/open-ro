---
type: reference
status: active
updated: 2026-12-18
---

# Snipe For Animals — UI, Training & Value-Translated Monetization Pack

8 owner-submitted screenshots (`2026-12-18`, session `8e99a661-19b7-406f-8e0d-ba1e2c8b3cf0`) establishing Open-Ro's defaults for scope/hover typography, training UX, coin-upgrade toasts, offline rewards, and non-annoying value-translated monetization. Companion button anatomy reference: [`../button-stud-bevel-bar.jpg`](../button-stud-bevel-bar.jpg) (`rbxassetid://93340976804262`).

| # | File | Pattern Dissected |
|---|---|---|
| 1 | [`01_scope_hud_and_max_range.jpg`](./01_scope_hud_and_max_range.jpg) | **Scope HUD & World Cutoff:** bold `FredokaOne` white `SHOOT AN ANIMAL!` + thick black stroke, left vertical red `W/S` zoom slider, borderless bottom-left red crosshair + `60.2K` readout, world-space red crosshair + warm red-orange outlined `MAX RANGE` label. |
| 2 | [`02_new_dummy_unlocked_toast.jpg`](./02_new_dummy_unlocked_toast.jpg) | **Coin-Upgrade Unlock Toast:** diagonal-striped purple header (`NEW DUMMY UNLOCKED!`) + red stud-bevel `X`, dark body w/ rounded icon tile, `YOU CAN NOW BUY` / tier name / green coin price, green stud-bevel 1-tap `BUY` button, bottom orange auto-dismiss countdown bar. Fire once per newly affordable tier; zero nagging after dismiss. |
| 3 | [`03_training_range_header.jpg`](./03_training_range_header.jpg) | **Borderless Training Stat Header:** top-center `[Crosshair] RANGE: 63K` (`STAT:` pure white, value vibrant accent, thick pure-black outline, zero dark box backing). |
| 4 | [`04_training_popups_and_leave_button.jpg`](./04_training_popups_and_leave_button.jpg) | **Per-Shot Popups & Stud-Bevel `LEAVE`:** rising borderless `[Icon] +150` floating popups on every shot/stride (exact server-computed delta incl. multipliers) + chunky red 6-layer stud-bevel `LEAVE` button. |
| 5 | [`05_hover_spawn_gradient_text.png`](./05_hover_spawn_gradient_text.png) | **Hover & Rare-Spawn Typography:** chunky rounded `FredokaOne`, thick pure-black stroke, vibrant vertical hue gradients (rarity cyan, zone mint), zero dark container box. |
| 6 | [`06_contextual_next_zone_2x_pill.png`](./06_contextual_next_zone_2x_pill.png) | **Contextual Next-Zone `2x` Pill:** tucked outside center aim (`SWAMP 2X FASTER`), red diagonal-striped gold-rimmed pill with starburst `x2` icon, gold `x2 RANGE`, dark compact `[R$] 135` button. Hides when owned or all zones unlocked; never blocks shots. |
| 7 | [`07_welcome_back_offline_rewards.jpg`](./07_welcome_back_offline_rewards.jpg) | **F2P-First `WELCOME BACK!` Modal:** sky-blue stud-textured card w/ thick black outline, breaking-top white `WELCOME BACK!`, cash icon + green `+$22.7Sp`, `Away for 23h 1m`, prominent chunky green stud-bevel free `Claim` button, plus optional rainbow stud-textured `CLAIM x3!` card (`[R$] 36` + `BEST VALUE!`, hidden cleanly when `id == 0`). |
| 8 | [`08_value_translated_boost_cards.jpg`](./08_value_translated_boost_cards.jpg) | **Value-Translated Golden Boost Cards:** golden stud-textured starburst cards, escalating silhouette art (flex -> sack -> barrel -> truck), tier pills (`Good Value` / `Great Value` / `Most Value`), dark badge pairing raw stat gain directly next to the **unlocked Zone/tier milestone**, chunky green stud-bevel `[R$]` button. |

## Standards Codified
- `playbook/workflows/13-ui-taste-and-presets.md`
- `playbook/workflows/51-trend-ready-rubric.md`
