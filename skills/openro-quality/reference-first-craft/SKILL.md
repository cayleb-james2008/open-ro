---
name: reference-first-craft
description: Build models, animations, effects, maps and UI from a reference, then compare and fix until they match. Use before any asset, animation, VFX, map or HUD task, and when a Studio connection or upload fails. Holds the setup checklist, the method per asset type, and the compare-and-fix loop.
---

# Reference first

A vague "make it good" produces average work. A reference plus a compare loop produces matching work.

## Rules

1. **No reference, no build.** Get an image (or a short video for motion) before building. If the player has none, generate one first, then build from it. Never ask for "perfect" without one.
2. **Do not describe what the reference already shows.** Name only what the picture cannot say (style, mood, what must move).
3. **Compare, fix, repeat.** After each build, put the result next to the reference, list the gaps, fix them, and look again. Stop when the gaps are small, not after one pass.
4. **Keep the player informed.** Short status line per stage: what was built, what is next, what looks off.
5. **Fix while it runs.** If the player adds a correction mid-build, apply it before finishing.
6. **Test in play, not just in the editor.** Walk the map, click the buttons, trigger the effect.
7. **Footage becomes a checklist.** When the reference is a game video or several clips, do not just "make it like that". Watch it, write a numbered list of what happens (move, aim, shoot, reward, upgrade), and give each item a proof: a test, a screenshot or a short play recording. The game is not done until every item has its proof.

## Setup checklist (when a connection or upload fails)

- Publish the place to Roblox once first, so work is saved and settings are available.
- Game settings, Security: allow HTTP requests, and enable Studio access to API services. Without these, uploads and imports must be done by hand.
- Studio's MCP server switched on in the assistant settings. Restart the assistant after connecting a new tool, then ask it to reconnect.
- Blender open (it only needs to be running) with its MCP add-on connected.
- Open Cloud key: create it with only the permissions the task needs, keep it in a folder the assistant reads, rotate it after the session. Never paste it into chat or commit it.
- Third-party skill packs: read their scripts before installing and note what hosts they contact.

## Method per asset

| Asset | Method |
|---|---|
| Small blocky props, pets | `mesh_generate` with `forma` (see `forma-modeling`): checked watertight, GLB + preview in seconds. Studio parts also work for the very simplest shapes. |
| Many models, consistent look | Reference image, script that builds it in Blender, render and compare to the reference, fix, bake, export, import. Batch with one reference per model. |
| Hero models | Spend longer: more references, more passes, rig it. |
| Animation | Reference video if there is one. Split it into key poses, sketch the poses on the rig, match them, then play on a test dummy with a hit reaction. Make a variant per held item (for example sword). |
| Effects | Reference image. Everything must move: check motion in play, not a still. Test the toggle and the cleanup. |
| Maps | Pick the style tier (simple, semi-real, real). Build, then walk it. Check props are textured, lights are set, sound is present. |
| UI | Screenshots of reference games, take tokens from them, build, compare screen by screen, test clicks and the phone layout. See `ui-style-recipes`. |

## Keep a reference library

Store the references and tokens in the project (`.openro/visual_refs/`) so later passes and other agents start from the same look.
