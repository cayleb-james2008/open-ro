---
type: workflow
status: active
updated: 2026-12-14
---

# Art slots (Claude writes the slot, a second agent fills it)

Adds a split of labour for character art and likeness on cards. It changes nothing else in the playbook.

## Claude agent: leave a slot
Wherever a Claude workflow would produce character art or likeness for a card, leave a labelled slot instead (`ART_SLOT_014`, numbered in order) and record it in the game's `art/ART-SLOTS.md`:

`slot ID | rarity | element | ability | stats | pose / scene needed | status`

Slots hold game role only. Claude agents do not name, describe or generate a real character in a slot, and never fill or edit `cast-map.md`.

## Fill agent (Antigravity, OpenCode or any non-Claude agent): fill placeholders
1. Read `art/ART-SLOTS.md` and `playbook/cast-map.md`.
2. For each slot with a cast-map row, produce the art for that character and the recorded role and pose, following `workflows/02-art-pipeline.md`.
3. Replace the slot with the art and set its status to `filled`. Slots with no cast-map row stay untouched.
