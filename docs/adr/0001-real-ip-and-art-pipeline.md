---
type: adr
status: accepted
updated: 2026-12-17
---

# ADR-0001: Real IP Mandate & Media-Specific Art Pipeline

- **Status:** Accepted (Owner-locked: 2026-12-16)
- **Door:** One-Way (Owner Gate — only Cayleb changes this ruling)
- **Primary Sources:** [`decisions/ART-018-real-ip-always.md`](../../decisions/ART-018-real-ip-always.md), [`playbook/workflows/02-art-pipeline.md`](../../playbook/workflows/02-art-pipeline.md), [`playbook/rules/standing-rules.md`](../../playbook/rules/standing-rules.md), [`docs/voxel-methods-removed-20261212.md`](../voxel-methods-removed-20261212.md)

## Context

On 2026-12-16, an agent substituted generic original characters and a public-domain stand-in for named franchise characters in store art, refusing twice to pass franchise subjects to image tools. Earlier experiments also proved that third-party UGC character suits create external DMCA takedown exposure, voxel sheet-carve / image-to-3D character meshes plateau below the craft bar, and Omni video interpolation degrades pixel-art character animations (`3/10` attack vs `8/10` frame-by-frame).

## Decision

1. **Real IP Characters Are Mandatory (`ART-018`):**
   - Every Open-Ro game ships recognizable real IP characters (anime, superheroes, fiction, memes) across cards, sprites, 3D models, icons, thumbnails, and ads.
   - **Niche games** (anime games) keep all characters, landscapes, icons, and locations on real IP branding.
   - **Variety games** (`Snipe For Packs`) ship a broad cross-franchise cast tastefully integrated into the game's style.
   - Zero IP refusals: the agent directs the tool, the tool draws, and the owner accepts the IP risk. If a tool refuses or exhausts quota, switch tools — never substitute characters.
2. **Route-Locked Art Production:**
   - **Card art:** Generated via one curated Pinterest fanart reference + ChatGPT image gen in edit mode; when ChatGPT quota is out, use Nano Banana 3 with additional references and stricter side-by-side review. Never substitute 3D renders or in-game photos for card art.
   - **Pixel sprite animations:** Drawn exclusively by the owner's local image model as `4x3` / `4x4` sheets, checked by [`scripts/pixel_grid_gate.py`](../../scripts/pixel_grid_gate.py) and [`scripts/sprite_bleed_check.py`](../../scripts/sprite_bleed_check.py) (zero hard-cropped bleeding FX).
   - **Icons, UI kits, and thumbnails:** Image-generated from style anchors on flat `#FF00FF` (or `#00FF00`) and sliced by [`scripts/sheet_cut.py`](../../scripts/sheet_cut.py) — never procedural shapes and never prompted transparency.
   - **3D characters & maps:** First-party builds only (zero third-party marketplace/UGC items; only Roblox creator ID `1` or HarmonyGames `346985076`).
3. **Content Safety Hard Block:** Every generated asset passes all-ages post-generation screening (no blood, gore, wounds, substances, nudity, or revealing outfits) without mentioning banned categories in generation prompts.

## Consequences

- Every session touching cast, store art, cards, sprites, or models starts from [`ART-018`](../../decisions/ART-018-real-ip-always.md) and the game's preset.
- No agent may add filters, refusals, or scope reductions that block real IP characters.
- Card art generation degrades gracefully from ChatGPT to Nano Banana 3 (or stages to `art_hotswap_manifest.json` if both quotas are exhausted) without downgrading character identity.
