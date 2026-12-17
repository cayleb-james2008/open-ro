---
type: reference
status: active
updated: 2026-12-17
---

# Open-Ro Scope, Non-Goals & Platform Deadlines

Before proposing a workflow, art pipeline, or Roblox API integration, verify it is not already disproven below and respects owner mandates and upcoming platform deadlines.

## Empirically Disproven & Rejected Methods

1. **Standalone Open-Ro IDE / Desktop App (`src/`, `frontend/`, `service/`, `rune/`)**
   - Parked 2026-12-09 ([`playbook/PARKED.md`](playbook/PARKED.md)): Roblox Build and Studio's native agents cover first drafts directly. Do not build new features in `src/` or add new references to parked binary tools (`launch_loop`, `ads_propose`, `project_publish`, `asset_forge_auto`, `blender_session_exec`), which [`scripts/validate_pack.py`](scripts/validate_pack.py) blocks.
2. **Voxel Sheet-Carve & Image-to-3D Character Meshes**
   - Removed 2026-12-12 ([`docs/voxel-methods-removed-20261212.md`](docs/voxel-methods-removed-20261212.md)): silhouette carving plateaued as `SLOP` on anchored grading; code-built shared voxel bodies capped at `6/10` blind cleanliness; image-to-3D produced unrecognizable characters.
   - **Rule:** Grade early against confirmed anchors at real Roblox play distance, and drop any visual route that misses the bar twice.
3. **Third-Party Marketplace / UGC Character Suits**
   - Deleted 2026-12-16 ([`ART-018`](decisions/ART-018-real-ip-always.md)): third-party UGC creates takedown risk from external asset owners.
   - **Rule:** Ship only first-party builds and assets uploaded by Roblox (creator ID `1`) or HarmonyGames (`346985076`).
4. **Paid PixelLab, ChatGPT Animation Frames & Omni-Default Pixel Loops**
   - Rejected ([`ART-001`](decisions/ART-001-no-paid-pixellab.md), [`ART-004`](decisions/ART-004-no-chatgpt-frames.md), [`ART-014`](decisions/ART-014-frame-by-frame-pixel-default.md)): Omni zoomed, clipped effects, and invented off-character moves (Grade 4 Curse blind grade: frame-by-frame attack `8` vs Omni `3`, hit `7` vs `2`).
   - **Rule:** Pixel sprite animations use only the owner's local image model (`4x3` / `4x4` sheets) checked via [`scripts/pixel_grid_gate.py`](scripts/pixel_grid_gate.py) and [`scripts/sprite_bleed_check.py`](scripts/sprite_bleed_check.py).
5. **Assembled 3D/Photo Card Art, Procedural Icons & Prompted Transparency**
   - Banned ([`ART-018`](decisions/ART-018-real-ip-always.md), [`02-art-pipeline.md`](playbook/workflows/02-art-pipeline.md), [`standing-rules.md`](playbook/rules/standing-rules.md)): card art is always image-generated from Pinterest references (never screenshots or 3D renders); icons are never procedural shapes; sprite/icon sheets are generated on flat `#FF00FF` (or `#00FF00`) and cut by [`scripts/sheet_cut.py`](scripts/sheet_cut.py).
6. **Raw Studio Process Kills, Headed Desktop Takeover & Unverified Free-Model Phone Taps**
   - Banned ([`scripts/studio_seat.py`](scripts/studio_seat.py), [`24-player-panel.md`](playbook/workflows/24-player-panel.md), [`conftest.py`](conftest.py)): `flatpak kill` or `timeout` within 35s of token renewal revokes Studio sign-in; headed Studio hijacks the owner's desktop; free vision models tap `6–14 px` below `38 px` phone buttons (`claude-agent/sonnet` hits `0–1 px`).

## Non-Negotiable Owner Mandate: Real IP Always (`ART-018`)

See [`decisions/ART-018-real-ip-always.md`](decisions/ART-018-real-ip-always.md) and [`ADR-0001`](docs/adr/0001-real-ip-and-art-pipeline.md):

- **Every game ships recognizable real IP characters** (anime, superheroes, fiction, memes) across cards, sprites, 3D models, thumbnails, icons, and ads.
- **Depth matches genre:** Niche games (anime games) stay 100% on real IP branding; variety games (`Snipe For Packs`) ship a broad, recognizable cross-franchise cast tastefully integrated into the game's style.
- **Zero IP refusals:** Never substitute original or public-domain stand-ins when the cast names real IP, never refuse to direct an image model with a named franchise character, and never narrow `ART-018`. If a tool refuses or runs out of quota, switch tools (ChatGPT -> Nano Banana 3 for card art) — never switch characters.

## 2027 Roblox Platform API Deadlines

Tracked in [`playbook/radar/deadlines.json`](playbook/radar/deadlines.json), [`playbook/radar/platform.md`](playbook/radar/platform.md), and [`41-live-ops-safety.md`](playbook/workflows/41-live-ops-safety.md). Every active game must clear these before their enforcement dates:

| Enforcement Date | Platform Change | Required Action / Static Gate |
|---|---|---|
| **2027-01-12** | `Workspace.RejectCharacterDeletions` Phase 3 enabled with no opt-out | Never call `Character:Destroy()` or delete replicated character children from client scripts; move character teardown/reset to server scripts. Audited statically by `scripts/roblox_deadline_audit.py`. |
| **2027-01-15** | `MarketplaceService:PlayerOwnsBundleAsync` enforces inventory privacy on client cross-player checks | Restrict client calls to `Players.LocalPlayer` or run cross-player bundle ownership checks on the server. Audited statically by `scripts/roblox_deadline_audit.py`. |
| **2027-01-21** | `MarketplaceService:GetProductInfoAsync` stops populating `ProductId` (returns `0`) for assets and passes | Always use the input ID passed to `GetProductInfoAsync` rather than reading `.ProductId` from its return table (`ProcessReceipt(receiptInfo).ProductId` is unaffected). Audited statically by `scripts/roblox_deadline_audit.py`. |
| **2027-02-15** | Mobile pre-roll ads expand to free games needing changes | Verify first-minute join timing and onboarding flow ([`39-analytics-and-onboarding.md`](playbook/workflows/39-analytics-and-onboarding.md)). |
| **2027-02-18** | Avatar Joint Upgrade mandatory on all R15 games (no opt-out) | Test animations, ragdolls, accessories, and held weapons on player avatars; audit assumptions on `Motor6D`, `C0`/`C1`, and `AccessoryWeld`. |
| **2027-03-01** | Advertising Integrations require Viewability Tracking API | Required only for experiences integrating in-experience Roblox ad units for revenue share. |

## Active Scope

- Shipping verified, retention-focused updates across the three active games (`Snipe For Packs`, `Untitled Anime Card Game`, `Anime Pixel X`) through the closed factory loop.
- Hardening deterministic offline gates (`scripts/validate_pack.py`, `scripts/vault_lint.py`, `scripts/escaped_defect_audit.py`, `scripts/server_safety_audit.py`, `scripts/roblox_deadline_audit.py`, `scripts/verify_invariants.py`) and keeping [`scripts/factory.py`](scripts/factory.py) modular under its line ceiling.
