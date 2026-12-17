---
type: adr
status: accepted
updated: 2026-12-17
---

# ADR-0002: Headless Studio Seat Discipline & Two-Pass Player Panel Bar

- **Status:** Accepted (2026-12-14)
- **Door:** Two-Way (Operational invariant protecting live sign-ins and release quality)
- **Primary Sources:** [`scripts/studio_seat.py`](../../scripts/studio_seat.py), [`conftest.py`](../../conftest.py), [`playbook/workflows/24-player-panel.md`](../../playbook/workflows/24-player-panel.md), [`playbook/rules/standing-rules.md`](../../playbook/rules/standing-rules.md)

## Context

Empirical incidents on live Roblox Studio sessions exposed four recurring failure modes:
1. Killing Studio (`flatpak kill` or `timeout`) within `~35 s` of a login token refresh loses the refreshed token before `wineserver` flushes to disk, revoking the session on next launch.
2. Launching Studio on the same Roblox account in two instances simultaneously revokes the first instance's token, and launching headed Studio hijacks the owner's active desktop.
3. On 2026-12-15, a pytest run sent a real window-close event to `:99` and killed a running player panel.
4. Early player-panel runs captured frames before UI settle time and used free vision models that tapped `6–14 px` below `38 px` phone buttons (`claude-agent/sonnet` measured `0–1 px`), producing false dead-button reports.

## Decision

1. **All Studio Jobs Flow Through `scripts/studio_seat.py`:**
   - Never run raw `flatpak kill`, `timeout`, or headed Studio against the owner's desktop session.
   - Use Seat 1 or the isolated Seat 2 sandbox (separate Wine prefix, X display, network/MCP, `/tmp`, and distinct Roblox account).
   - Enforce `TOKEN_SAVE_SEC = 35` before teardown, prioritize `--publish` jobs in the queue, and surface structured exits (`75` seat busy, `76` signed out).
2. **Hard Test Isolation (`conftest.py`):**
   - Pytest sessions unconditionally block real Xlib `Display` connections, shim `flatpak` on `PATH`, and redirect `GAME_RUN_HOME` to a temp directory so unit tests can never touch a live Studio window or release log.
3. **Release Proof Bar (Dual-Viewport + Two-Pass Player Panel):**
   - Every shippable game build clears offline gates, headless Studio captures at both desktop (`1920x1080`) and phone (`844x390`) verified by [`scripts/verify_captures.py`](../../scripts/verify_captures.py), and at least **two** blind Player Panel passes via [`scripts/player_panel.py`](../../scripts/player_panel.py) (`--models claude-agent/sonnet`: play -> fix -> rebuild -> replay) with zero blockers or majors before publishing or owner handoff.
   - Confirm any player-panel "dead button" claim with deterministic [`scripts/studio_drive.py`](../../scripts/studio_drive.py) captures before patching game code.

## Consequences

- Studio sign-ins survive back-to-back CI, capture, and publish runs without manual owner re-login.
- Unit tests remain safe to run concurrently while live headless playtests are active.
- Release authority (owner 2026-12-14) stays backed by reproducible visual and behavioral evidence rather than code-only guesses.
