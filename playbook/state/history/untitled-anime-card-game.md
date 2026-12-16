---
type: state
status: superseded
updated: 2026-12-16
---
# Untitled Anime Card Game: history

Moved from [the state note](../untitled-anime-card-game.md).

- Shipped (date, what): **v79 LIVE 2026-12-16** (verified identical to a933081): AUTO keeps fighting when SKIP is on (live before: AUTO showed ON but stopped after one fight). v78 the same night: levelled sounds, retried analytics, pass free trials never saved, a pending purchase confirmed before it is granted, small-phone layout fixes. Before that, **v62 PUBLISHED LIVE 2026-12-10T18:10:06Z** (`versionNumber: 64`, commit `deffd53`, 2,887,044 B, 719/719 assets, 9/9 `verify.sh` PASS — First-Roll Welcome Spotlight & gold ring for `totalRolls == 0`, Live Rebirth Momentum Tracker W1→W3 Boss + Next Rebirth multiplier chips, glanceable Stage Drop/First-Clear/Boss Loot chips, 4 TikTok attribution codes `HARMONY62`/`VEILDROP`/`TIKTOK62`/`CARDHYPE`, `UpdateLog v62`); prior **v61 published 2026-12-10** (`CardGame-v61`, commit `fabfa6f`, 2,870,813 B, 719/719 assets — added top-bar `UPD v61` Update Log modal with `Latest | All Updates | Codes` tabs + 1-click redeem + `Show once per update` toggle); prior **v60 published 2026-12-10** (`CardGame-v60`, commit `a989a34`, 2,845,184 B, 719/719 assets, 56 cards, place `112916648108736`) — AFK rejoin fixes (`TeleportService:GetLocalPlayerTeleportData`, 8640000 cap, solo-server `Enum.TeleportResult.GameEnded` reserved-server fallback, RollStage profile-load wait), auto-equip open squad slots on roll (skipping expedition-busy cards), 56 canonical character titles restored (Deku -> Ninth Successor, Jin-Woo -> Shadow Monarch, Gojo -> The Honored One, etc.), mobile Upgrades overlap fix, `build_release.py` character-art gate, and all 41 audio assets granted `Use` permission in Creator Hub.
- Numbers (2026-12-10 Creator Hub + Ads Manager, pre-v60 baseline): 94 visits, `Ages 16+` (Kids & Select: **1 / 100** highly engaged players; refundable fee paid), 63-player onboarding funnel (`joined 63 -> first_roll 49 [22.2% churn] -> squad_filled 32 [34.7% churn] -> first_battle_started 29 -> first_win 29 [100%] -> w1_boss 19 -> first_rebirth 7 [63.2% churn] -> second_session 6 [85.7% return]`), 5-min retention **23.33%**, avg session 13.5m / avg playtime 21.8m; Ads Manager `UACG_Launch_Plays_Dec9`: 19,735 impr / 440 clicks (2.2% CTR) / 25 Sponsored plays / 2.59 Ad Credit.
- Open items / next update (2026-12-14):
  - Run 2026-12-14: versions 66 and 67 live (dates instead of version numbers, phone battle row, gentler World 2, ~20 bug fixes; commit `a0ad0a8`). Workflows used: 23, 03, 04, polish-loop checklist. Added: QA rules 42 and 43, update-button rule in 04.
  - Version 67 changed screens not yet checked in Studio captures (battle on desktop and phone, cards, summon, daily). Do that first.
  - Queued from the bug hunt: tutorial card over the phone summon screen, skill-guidance dead end, phone guide chip text, Shop/Upgrades in phone primary nav, index/shop/merchant claim buttons clipped, pity line wording, fights achievement counter, battle mastery pace, tower banner overlap, 24px phone rebirth pill.
  - Needs his yes: Starter Pack gem price.
