# Art slots and the fill step
Skills: `placeholder-art-slots`, `anime-art-forge`, `content-safety`.

Some agents can't make a character's art or likeness (Claude agents, for example). This workflow lets them build everything else in a card, roster or gacha game and leave each piece of character art as a labelled slot. Cayleb says which character goes in each slot, and a separate art agent fills the slots. It adds a hand-off; it changes no other workflow, rule, prompt or character in this playbook.

## Who does what
| Step | Who | Writes |
|---|---|---|
| A. Leave slots | The agent that can't make the art | Slot specs and placeholder data in the game |
| B. Cast the slots | Cayleb | His private cast map |
| C. Fill the slots | His art agent (not a Claude agent) | The art, the uploads and the wiring |

## A. Leave slots (agent that can't make the art)
1. Build the card, unit or poster as usual: stats, rarity, ability, data, UI, balance. Where its art would go, leave a slot instead of making art.
2. Give each slot the next free ID: `ART_SLOT_001`, `ART_SLOT_002`, ... IDs never change or get reused.
3. Follow `skills/openro-quality/placeholder-art-slots/SKILL.md` for the placeholder tile and data. In the roster entry set `intendedSlot = "ART_SLOT_014"` (the slot ID) and add `artSlot = "ART_SLOT_014"`. Leave `assetId` nil and `placeholder = true`.
4. Write the slot's spec in the game's `art/SLOT-SPECS.md`, one block per slot, with only the game role:
   ```
   ## ART_SLOT_014
   - Kind: card art | unit sprite | poster | thumbnail | icon
   - Card id / file: <id in config> / <path the art goes to>
   - Rarity / element / role: Mythic / Shadow / DPS
   - Ability: <name and what it does in game>
   - Stats: <ATK, HP, speed or whatever the game uses>
   - Pose or scene: <what the art shows, e.g. mid-slash, low three-quarter camera>
   - Size and format: <e.g. 1024x1536 PNG, transparent>
   - Style anchors: <accepted earlier assets of the set to attach>
   - Status: open
   ```
5. Add the slot's row to the game's `art/PLACEHOLDERS.md` (the existing skill's table), with `ART_SLOT_014` in the intended column.
6. Add the slot ID to Cayleb's cast map (see B) with the character columns empty. The agent never names, describes or picks the character, never fills those columns and never writes an in-game name for one.
7. In the report, list the new slot IDs and say they wait on the cast map and the fill step.

## B. Cast the slots (Cayleb)
- Start from `playbook/cast-map.template.md`. Keep the filled copy private: `playbook/private/<game>-cast-map.md` (git ignores that folder), or the game's own private repo or folder. The open-ro repo is public, and the standing rules keep any title-to-source mapping private.
- For each slot, fill the character, the in-game name and the reference images. Leave a slot's row empty to skip it this round.

## C. Fill the slots (art agent)
Paste `playbook/prompts/fill-placeholders.md` into the art agent with the game name and paths filled in. It:
1. Reads `art/SLOT-SPECS.md`, `art/PLACEHOLDERS.md` and the private cast map.
2. Takes every slot whose spec says `open` and whose cast row is filled.
3. Makes the art with the art pipeline (`workflows/02-art-pipeline.md` and its skills), to the slot's spec and style anchors.
4. Runs the content-safety check (`checks/README.md`) on every image.
5. Uploads each image, sets the roster entry's `assetId`, `displayName` (the in-game name from the cast map) and `placeholder = false`, and marks the slot `filled` in both files.
6. Runs the game's tests and a Studio check, then reports the filled slot IDs and any it skipped, with why.

## Rules for the hand-off
- Slot IDs are the only link between the game and the cast map. Nothing public names a source character.
- A filled slot can be redone: set its status back to `open` in `art/SLOT-SPECS.md`.
- The agent in A never edits a filled slot's art, `assetId` or in-game name.
