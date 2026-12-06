---
name: placeholder-art-slots
description: When a character, pet, icon or poster cannot be made as final art yet, ship a plain placeholder tagged with the real subject it will become, in data and in art/PLACEHOLDERS.md, so it can be swapped later without touching code.
---

# Placeholder art slots

Use for any roster, collection, gacha or card game whose final art is not available yet (for example real anime characters the person will supply or generate later).

## Rules

1. **Plain placeholder, never an invented character.** Use a neutral silhouette or flat colour tile with the rarity colour and a slot number. Do not invent new original characters to fill a gap.
2. **Every placeholder has a slot record in data.** In the game's config module (`Shared/Config/Roster`), each entry carries `id`, `displayName` (neutral, e.g. `"Slot 014"`), `rarity`, `placeholder = true`, `intendedSlot = "<series>: <character>"`, and `assetId` (nil until the real image is uploaded). Code reads `assetId` only; swapping art means filling `assetId` and setting `placeholder = false`.
3. **Mirror the data in `art/PLACEHOLDERS.md`.** One table: `id | rarity | intended <series>: <character> | file or asset slot | status`. Keep it in sync with the config in the same change.
4. **UI shows the placeholder honestly.** The tile renders the placeholder art plus the rarity frame; it never shows a fake final name. Studio-only debug text may show `intendedSlot`.
5. **Verifier check.** Every roster entry with `placeholder = true` must have a non-empty `intendedSlot` and a row in `art/PLACEHOLDERS.md`; otherwise the task fails.
