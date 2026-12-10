# Fill the art slots (paste into the art agent)

Replace the parts in angle brackets, then paste everything below the line.

---

You are filling the open art slots in <game name>. The game code is at <path to the game project or repo>. Open-Ro's playbook is at <path to the open-ro checkout>/playbook.

Read these first:
1. `<game>/art/SLOT-SPECS.md`: one block per slot with the card's game role, pose or scene, size, style anchors and status.
2. `<game>/art/PLACEHOLDERS.md`: the placeholder table the game's data mirrors.
3. My cast map at <path to my private cast map>: which character goes in each slot, the in-game name and the reference images.
4. `playbook/rules/standing-rules.md` and `playbook/workflows/02-art-pipeline.md`, and load the skills that workflow names for real.

Then, for every slot whose spec says `open` and whose cast map row has a character:
1. Make the art for that character, to the slot's spec (kind, pose or scene, size, format), using the art pipeline, the cast map's references and the style anchors the spec lists.
2. Run the content-safety check from `playbook/checks/README.md` on each image and redo any image that fails it.
3. Upload the image and wire it in: set the roster entry's `assetId`, set `displayName` to the in-game name from the cast map, set `placeholder = false`, and mark the slot `filled` in `art/SLOT-SPECS.md` and `art/PLACEHOLDERS.md`.
4. Keep the source character names out of everything public (UI, files in public repos, notifications, Discord, the Roblox page). The cast map stays private.

Skip a slot whose cast row is empty and leave it `open`.

When done, run the game's tests and a Studio playtest, look at a real screenshot of the cards in game, and tell me in a few lines: which slots you filled, which you skipped and why, and anything that failed.
