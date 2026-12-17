---
type: workflow
status: active
updated: 2026-12-16
---

# 49 - Safe set: a hot-swappable look-alike cast for a licensed-character game

Use when a game's cards or characters are built on real IP and the owner wants to launch (or be able to relaunch) with
original look-alikes in the same style, without touching effects or the economy. Built first in Snipe For Packs
(`games/creature-heist`, `docs/SAFE-SET.md`).

## Owner quotes (2026-12-16)

- "I essentially want to have a hot-swappable set of all the characters that are copyrighted and all of the card art that's copyrighted that's just going to be similar characters with similar likeness, but not the same. That way, we can keep all the stylization. We don't have to change any of the effects or anything in game, but we can have the character art changed and all the characters changed so that we don't get all the revenue from the game snatched."
- "If we ever get sent a message saying we have to take our game down, we'll take it down, we'll hot-swap it, relaunch the game with the hot-swapped characters, zero problem."
- "id like the current stylization weve been tuning the game too to stay, just replacing the real IP characters, with close lookalikes, kinda like anime vangaurds."
- "Anime vangaurds does a really good job at transforming the original IP, but not too much, we gotta copy that."
- "they've got by far the highest quality models for anime characters on roblox, and are a very popular AND MONETIZED game on roblox."
- "let's low-key just start the game with all of the models being the slightly off-brand versions of the original ip."
- "okay fine, i get to make those card pictures/choose which ones are best, and those will be from untitled anime card game."

## The method

1. **Study the model leader once.** Read how Anime Vanguards finishes its units (layered clothes over the stock rig, painted
   textures, sculpted hair, trims, aura glows) and how far it moves each unit from its source (name, hair, outfit, props,
   markings, palette). Write the finish bar and a 15-unit transformation table with a keep, change, by-how-much recipe
   (`art/safe-set/AV-MODEL-BAR.md`). Where they change less than your floor, the floor wins.
2. **Design a twin for every real-IP card**, rarest first, in chunks of 20, committing each chunk (`art/safe-set/twins.json`
   plus the generated `src/shared/SafeTwins.luau`). Same id, rarity, evolvesFrom. Each twin is bound to its original:
   `keep` (role, archetype, silhouette class, palette, hair class, outfit type, pose and mood, aura palette) and `change`
   (hair colour and shape, props and symbols, face markings, outfit pattern, name), then a brief and an image prompt that
   describe only the new design. Evolved forms are real next levels of their twin; festive cards are the twin in its own
   festive look. New set names; no franchise word anywhere.
3. **One switch.** `CharacterSet.active = "safe" | "licensed"`, applied where unit display data is built; ids never
   change so saves survive; effects and auras stay keyed by id. `tools/swap_characters.py` flips it and runs the gates;
   `tools/verify.sh` runs the suite under both.
4. **Pictures arrive one by one.** A twin without a picture is held out of every pool (packs, raid, evolution, event
   packs); an evolved twin also waits for its base. A slot board and a drop folder let the owner's own method fill them.
5. **Gates.** Twin completeness; no franchise term (term list derived from the character columns) in any display string,
   set name, asset name, brief or prompt; a safe build that leaves the licensed picture module out, replaces licensed names
   in the shipped source and renames franchise-named internal keys; and an owner-controlled allowlist for any asset id that
   matches a picture of the real-IP cards: the test lists it, the owner approves it.
6. **Reference sheets and pictures.** Per twin a turnaround sheet from the design words and the body guide (original design
   art, no real-IP picture as input), three at a time, one shared generation-slot limit across lanes. Card pictures are the
   owner's (`art/safe-set/HANDOFF.md`); the likeness review is an optional, report-only side-by-side.

## Lessons

- Keep names under the game's name-length limit (the cast spec caps at 17 characters) and rename festive cards fully: a
  festive prefix shared with the licensed name counts as a shared word.
- Plain words ("halo", "pain") do not belong in a term list; camelCase move ids do (split them before matching).
- A doc comment on the same line pattern as the constant breaks a regex that flips it: anchor to the code line.
- Any spec that loads modules through its own tiny loader needs the new switch module stubbed.
