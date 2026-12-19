---
type: reference
status: active
updated: 2026-12-18
---

# Glossy Capsule Breakout Progress Bar References

2 owner-submitted screenshots (`2026-12-18`, session `8e99a661-19b7-406f-8e0d-ba1e2c8b3cf0`): *"also i really like the look for these kinda bars if we could copy/templatize a couple different layout versions"*.

| # | File | State / Details |
|---|---|---|
| 1 | [`01_xp_bar_mid_fill.jpg`](./01_xp_bar_mid_fill.jpg) | **Mid-fill (`Level 3133`, `1.68Sp/3.1Sp`, `+5`):** thick black outline, dark recessed diagonal-striped track well (`bar_track_stripes.png`), vibrant blue glossy fill with quilted diamond texture (`bar_fill_diamond.png`), bright leading-edge white specular flare, oversized rotated-diamond `XP` left breakout badge with specular highlight pill, split black-outlined white text, optional right-side `+5 [Icon]` reward. |
| 2 | [`02_xp_bar_full_levelup_glow.jpg`](./02_xp_bar_full_levelup_glow.jpg) | **Full / Level-Up Glow (`Level 3131`, `3.05Sp/3.05Sp`):** fill ramps at `>= 98%` into a full cyan-white luminous level-up sheen while keeping outlined `Level` & ratio text razor-legible. |

## Templatized Layout Variants (`TemplateKit.progressBar`)
- `capsule_breakout` — full capsule pill, thick black outline, oversized rotated-diamond left breakout badge, split left/right text, optional right reward breakout (`T4_ArcadeCelTag`).
- `beveled_ribbon` — chamfered/soft-radius horizontal bar, docked left crest plaque, diagonal-striped recessed well, inner highlight bevel + diamond glossy fill, centered outlined label (`T1_TacticalSniperCrest`, `T2_ImperialForgeCrest`).
- `segmented_milestone` — pill bar with crisp vertical milestone notch ticks (`segments`), diamond glossy fill + glowing leading edge, centered or split text, docked left badge + right reward (`T5_ArcaneRelicBanner`).
- `compact_rail` — sleek low-profile rail (`h <= 24px`) for HUD/battle/cards with diagonal-striped dark well, diamond glossy fill, bright leading edge flare, optional tiny docked tag & compact ratio (`T3_CyberHoloBracket`).
