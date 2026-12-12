---
type: template
status: active
updated: 2026-12-10
---

# Game feature map (user-POV template)

Copy this file to `features/README.md` or `docs/feature-map.md` in your Roblox game repository and replace the bracketed placeholders with the live game's real UI labels, scripts, and capture paths.

This map is written from the **player's point of view**, not the internal folder tree. Keep it honest:
- **Doc drift** (a button moved or renamed): update this map.
- **Harness gap** (Studio/Sober capture or click driver broke): fix the driver.
- **Product bug** (the feature fails for a real player): fix the game — never weaken the map to paper over a broken feature.

## Pre-flight checks

```sh
python3 <open-ro>/scripts/luau_slop_audit.py .
python3 <open-ro>/scripts/verify_captures.py check <png> --viewport desktop|mobile
```

| Feature | Primary screen / entry | Owner proof bar |
| --- | --- | --- |
| [Core Summon / Roll](#1-core-summon--roll) | Summon / Roll portal | Desktop + mobile captures, real click summon, inventory persistence |
| [Battle / Tower](#2-battle--tower) | Battlefield / Tower HUD | Desktop + mobile captures, MANUAL / AUTO FIGHT / AUTO ULT verified |
| [AFK Rejoin](#3-afk-rejoin) | AFK toggle & live rejoin | Non-Studio teleport path proven, profile-load gate, save intact |
| [Update Log / Codes](#4-update-log--codes) | Update Log modal | Real mouse click-through on `Latest`, `All Updates`, `Codes`, update cards |
| [Shop / Progression](#5-shop--progression) | Shop / Upgrades / Collection | Locked unowned units, Robux confirmation prompt, currency spend persists |

## UI auto-HIGH escalation triggers

Any of these observed at `1920x1080` or `844x390` blocks ship until fixed:
- Unlabeled button or icon-only control with no clear text/tooltip cue
- Clipping, off-screen truncation, or overlapping panels at `844x390` (or `1920x1080`)
- Dead-end error state with no player recovery action
- Color-only state (locked/unlocked, active/off, rarity) with no icon, badge, or text distinction
- Unconfirmed Robux purchase or destructive action (delete/salvage/reset)

---

## 1. Core Summon / Roll

### Sub-features
- Starter new-save grant (1 starter unit + currency for first summon; never a pre-unlocked endgame roster)
- Single and multi-summon / roll triggers, pity/odds disclosure, skip/reveal animation
- Duplicate handling, auto-sell/lock rules, and immediate roster/inventory update

### How players reach it
- Launch into a fresh save (or lobby), locate the primary `[Summon / Roll]` HUD trigger, open the summon view, and trigger a x1 / multi roll.

### Driving it in Studio/Sober
- Start Play Solo (Studio) or local Sober client on a clean/reset profile.
- Click the real HUD summon button via mouse/input; verify server currency deduction, reward grant, and reveal state via live GUI tree (not a standalone `require()` in `execute_luau`).
- Rejoin or reload profile and confirm the summoned unit and remaining currency persisted.

### Proof artifacts (desktop 1920x1080 + mobile 844x390 + live click-through)
- `verify/captures/summon-desktop.png` (`1920x1080`, `verify_captures.py` PASS)
- `verify/captures/summon-mobile.png` (`844x390`, `verify_captures.py` PASS)
- Live click-through evidence: pre-summon currency -> button click -> reveal -> post-summon inventory entry + server log line.

### Gotchas
- Never add a hero/card to summon pools before its final art exists and passes asset parity (`scripts/release_parity.py`).
- Check that summon buttons stay clear of mobile thumb/topbar insets on `844x390`.

---

## 2. Battle / Tower

### Sub-features
- Stage/wave progression, boss encounters, win/loss flow, and inter-battle / inter-floor timers
- Honest combat toggles: `MANUAL` visibly pauses or hands control to the player; `AUTO FIGHT` and `AUTO ULT` stay separate and change live behavior
- Auto-restart through transient waits and real server-to-UI countdown sync (`<1s` delta)

### How players reach it
- From the main battlefield or `[Modes / Tower]` panel, start a wave/floor, toggle `MANUAL` / `AUTO FIGHT` / `AUTO ULT`, complete a win, and experience a defeat/retry.

### Driving it in Studio/Sober
- Drive actual HUD buttons for start, mode toggles, ultimate cast, and retry; record server timestamps alongside displayed countdown numbers.
- Reset modal/picker state between sequential captures so stale UI state never leaks into the next screenshot.

### Proof artifacts (desktop 1920x1080 + mobile 844x390 + live click-through)
- `verify/captures/battle-desktop.png` (`1920x1080`, `verify_captures.py` PASS)
- `verify/captures/battle-mobile.png` (`844x390`, `verify_captures.py` PASS)
- Live click-through log proving `MANUAL` stops auto-fight, `AUTO ULT` toggles cleanly, win/loss transitions work, and countdown matches server delay within `1s`.

### Gotchas
- `RemoteEvent` vs `RemoteFunction` race: piggyback final kill/wave state on the `InvokeServer` report and validate on the server so throttles do not drop the final kill.
- Verify `FightStartBtn` and ultimate hand cards are never clipped or overlapped at `844x390`.

---

## 3. AFK Rejoin

### Sub-features
- Wall-clock idle timer (starts at client boot; toggling AFK on later does not reset it to zero)
- Rejoin trigger before server idle kick with retry/fallback on teleport failure
- Resumed session restoration (save intact, no duplicate reward, auto-roll/auto-climb gated until profile loads)

### How players reach it
- Enable the HUD `[AFK]` toggle, leave the client idle (foreground and backgrounded/throttled), and observe automatic rejoin back into the game.

### Driving it in Studio/Sober
- Run `python3 scripts/luau_slop_audit.py .` first and list every `RunService:IsStudio()` branch — Studio mocks never prove teleport reliability.
- Prove live-server teleport behavior on a published test server or with a harness executing the real server/client modules and faking only Roblox edge APIs (`TeleportService`, `Players.Idled`, clock).
- Exercise `TeleportInitFailed` / solo-server `GameEnded` fallback (`TeleportOptions.ShouldReserveServer = true`) and verify elapsed AFK counters clamp at the packet validator limit.

### Proof artifacts (desktop 1920x1080 + mobile 844x390 + live click-through)
- `verify/captures/afk-desktop.png` (`1920x1080`, `verify_captures.py` PASS)
- `verify/captures/afk-mobile.png` (`844x390`, `verify_captures.py` PASS)
- Live click-through & harness log proving: `TeleportService:GetLocalPlayerTeleportData()` read-back, `GameEnded` retry -> reserved-server fallback, timeout UI (no infinite hang), and profile-load gate before resuming automation.

### Gotchas
- Never rely on server-only `LocalPlayer:GetJoinData()` for client resume state; use `TeleportService:GetLocalPlayerTeleportData()`.
- Test past the packet validator's max AFK counter so long sessions saturate cleanly instead of getting rejected.

---

## 4. Update Log / Codes

### Sub-features
- Multi-tab modal: `Latest`, `All Updates`, `Codes`
- Expandable/clickable individual update cards showing patch details
- Code redemption input, success feedback, duplicate/invalid-code error messaging with clear recovery

### How players reach it
- Click the HUD `[Updates / Codes]` button, switch across `Latest` -> `All Updates` -> `Codes`, open an individual update card, and submit both an invalid code and a valid code.

### Driving it in Studio/Sober
- Click every tab and at least one update card with real Studio mouse input (never rely on static Lune mount tests alone).
- Confirm visible tab content switches cleanly with zero overlapping scroll frames, then close and reopen the modal to verify state hygiene.

### Proof artifacts (desktop 1920x1080 + mobile 844x390 + live click-through)
- `verify/captures/updatelog-desktop.png` (`1920x1080`, `verify_captures.py` PASS)
- `verify/captures/updatelog-mobile.png` (`844x390`, `verify_captures.py` PASS)
- Live click-through captures/log proving `Latest`, `All Updates`, `Codes`, individual update card selection, and code redemption error/success states without clipping or overlap.

### Gotchas
- Confirm invalid/already-redeemed codes show a clear, recoverable message (never a dead-end stuck input or silent no-op).
- Check close (`X`) button hit target and scroll clipping at `844x390`.

---

## 5. Shop / Progression

### Sub-features
- Currency upgrades, boosts/gamepasses/dev products, and collection/index screens
- Unowned collection units visibly locked/dimmed with an explicit unlock badge (not color-only)
- Explicit confirmation prompt before Robux spend or destructive inventory actions

### How players reach it
- Open `[Shop]`, `[Upgrades]`, and `[Collection / Index]` from the main HUD rail; inspect an unowned unit, buy an in-game currency upgrade, and inspect a Robux offer's confirmation flow.

### Driving it in Studio/Sober
- Click into each screen on desktop and mobile; verify prices, affordability states (disabled + text/icon cue, never color-only), and post-purchase state persistence.
- Confirm any Robux offer routes through Roblox's native MarketplaceService prompt with explicit price display, and any destructive action (salvage/delete/rebirth reset) requires explicit confirmation.

### Proof artifacts (desktop 1920x1080 + mobile 844x390 + live click-through)
- `verify/captures/shop-collection-desktop.png` (`1920x1080`, `verify_captures.py` PASS)
- `verify/captures/shop-collection-mobile.png` (`844x390`, `verify_captures.py` PASS)
- Live click-through log proving locked unowned cards show badge/dim state, affordable upgrade deducts currency and updates stats, and destructive/Robux actions cannot trigger without confirmation.

### Gotchas
- Never change live Robux prices or publish monetization changes without explicit owner approval (`rules/standing-rules.md`).
- Check that long item names and price badges do not clip or overlap on `844x390`.