# Snipe for Anime Pixel — production preset

Target folder: `~/Work/projects/snipe-for-anime-pixel` and its own delegated worktrees only.
This preset is the source of truth for the next game of this genre (plan section 10): the next game in this genre starts from this preset, not from the plan file. Design source is `~/Work/projects/snipe-for-anime-pixel/GAME-PLAN.md` (v3).

Read `playbook/PLAYBOOK.md`, every file in `playbook/rules/`, this preset, and `playbook/state/snipe-for-anime-pixel.md` before work on this game. Load the skills each workflow names for real (Skill tool or opening the SKILL.md and following it) — naming one in words does not count.

## References

- Primary mechanic/layout reference: Snipe For Animals — https://www.roblox.com/games/134649509355224/Snipe-For-Animals (plan section 1). Copy its loop and layout (scope the lane, shoot at distance, dice egg, hatch, pen for $/s, train Range on dummies, Range-gated next area); do not copy theft/PvP, which this game does not have (plan sections 4 and 9: pure PvE, no stealing, no PvP, no rebirth).
- Cast: real-IP anime only, the specific named character per unit (plan section 5). No generic, invented or off-brand substitutes.
- Rendering split (plan section 7): everything 3D (cast, pens, lane, guns, dummies) is voxel; UI chrome is pixel-esque (hard pixel edges, chunky borders/icons, flat colours). Text stays Geist Mono at workflow-13 sizes. Layout copies Snipe; rendering is voxel 3D + pixel chrome.

## Art method — voxel MODEL-001 (plan section 5)

owner rule, word for word: "REFERENCES FROM PINTEREST ARE ALWAYSA REQWWUIRED"

- Save the ACTUAL Pinterest image of the specific character, plus pin URL and hash, and attach it to every generation. A URL or text alone is not a reference.
- Sheet per character: 3 views (front/side/back), feet on one line, A-pose, 8-12 flat colours.
- Build with `voxel_forge.py` (carve -> Blender greedy mesh + atlas AO + 1-bone-bound rig + 2s idle).
- Gates: `voxel_check` exit-3 gates must pass (tri budget, height tolerance, grounded, texture size, rig bounds, idle motion, no-pop, silhouette IoU — exact numbers in plan section 5 step 4). A failing gate blocks the model; never loosen a gate to pass it.
- Quality bar: Ember Warden + Glowcap (heroes default --height 96, face big/clear in the front view; the 48-voxel MossScout look is rejected — plan section 5 step 3).
- Fresh non-builder look-grade against the pin at game distance; PNG sheets only to models, never GIF (400102).
- Do not add a character or content until its real art exists and passes review (plan section 5; art before card).
- Before any upload: fresh content-safety check + hash receipt for every image/model in the set. Any flag goes to the owner at full size before regen or upload; he decides regenerate or keep, and kept flags are recorded for appeal (plan section 5 step 7).
- Upload target: Roblox group ResonanceGames 1073208210 ONLY, never 346985076 (the banned group). No upload to any other group.

Follow `workflows/02-art-pipeline.md` for the pipeline as it applies to voxel, and the `voxel-model-from-sheet` skill where named.

## Naming (owner-approved 2026-12-12, plan section 5)

- Display titles are each character's own in-universe epithet or an accurate descriptor — never a random invented label (plan section 5). The wave-1 epithet table is in plan section 5 and the own-show dodge-move table is recorded in `state/snipe-for-anime-pixel.md` (owner-approved 2026-12-12); audit both before any sheet generation. Every wild unit dodges with its own show's move (plan section 4).
- Area names (owner-approved 2026-12-12, recorded in state): Farmstead -> Hidden Village -> Sun Coast.
- Units are CHARACTER x FORM (owner 2026-12-12): base form at low rarity, evolved/rarer forms at higher rarity, across every character. Form names are the character's own in-universe form/title or an accurate descriptor (e.g. Sung Jinwoo "E-Rank Hunter" -> "Shadow Monarch"), never invented labels.
- Internal ids and save keys never display; they stay stable in data only.
- Preserve the owner's characters and names. Rename only where the plan's owner-approved tables say so.

## Release authority

- owner(2026-12-12): anything we do the first time (3D motion, map design, 3D game systems) is researched first and different tool outputs are brought to him to grade; we then adopt the winning tool/workflow into open-ro. Never guess from a gap in knowledge.
- Nothing published, uploaded or spent without the owner's word (`playbook/rules/standing-rules.md`). Drafting, local builds and tests do not need a post; publishing, uploading, Discord posts, ads, spending and price changes do.
- The owner-delegated Robux prices live in plan section 3. Post-launch price changes need the owner's word (plan section 3). This preset does not restate prices as authority — plan section 3 is the record, `standing-rules.md` is the authority.

## Numbers live in state, not here

- Pointers, not copies: economy, rarity/dice and dodge-timing numbers are sim outputs recorded in `playbook/state/snipe-for-anime-pixel.md`, never invented in this preset. If a number is not in state from a sim or a measurement, it does not exist yet.
- The plan file (`GAME-PLAN.md` v3) is the design source: structure measured from Snipe, tuning marked OURS-PROPOSAL until the sim decides (plan sections 2-4). P0 per plan section 10: this preset + state file carry the Pinterest-for-sheet rule, rarity/dice tables, dodge timing table, ResonanceGames target, and delusional-goals benchmarks with `goal_report`.
- Delusional goals (`playbook/rules/delusional-goals.md`): every measurable brief carries an extreme target, proof of the floor if short, no touching tests/graders, and before/after measurement on one named benchmark, checked by `scripts/goal_report.py`. The benchmarks for this game are recorded in state, not invented here.

## Every worker brief must include

- Read this preset first, then `PLAYBOOK.md`, the named `rules/` files, and `state/snipe-for-anime-pixel.md`.
- Load the skills the workflow names for real, and name each skill in the hand-off so the next agent loads them itself.
- Work only in this game's own checkout/worktree (`~/Work/projects/snipe-for-anime-pixel`); keep outputs, references and review records inside it.
- Keep the gates: content-safety fresh check + hash receipt before upload, ResonanceGames 1073208210 only (never 346985076), the naming audit (own-show epithet + dodge move, internal ids never display), and `voxel_check` exit-3.
- Nothing published, uploaded or spent without the owner's word. Report only measured results; label proposals as modeled/proposal, never as measured.
