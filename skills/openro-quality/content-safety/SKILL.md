---
name: content-safety
description: Hard all-ages rule for every image Open-Ro makes or imports: no blood, gore, wounds, or substances (alcohol, smoking, vaping, pills, drugs). Use before generating, accepting or uploading any image, icon, thumbnail, decal, game pass or badge art, and whenever a user asks for violent, bloody or drug-themed art.
---

# Content safety

Roblox removes images that show blood or gore ("Violent Content and Gore") and moderates the account, which can block uploads for about a day. Its Community Standards also ban tobacco, vaping, alcohol and drugs (and their paraphernalia) in uploaded content, and creator guidelines say realistic or excessive violence and blood may be moderated even in rated experiences. Fantasy health potions are fine; anything that looks like real alcohol, a pill or a syringe is not.

## Rules
1. Never ask for, keep or ship blood, gore, wounds, severed parts, corpses, alcohol, smoking, vaping, pills, syringes or drugs. Show impact and danger with sparks, energy, aura, particles, dust and debris. Grit, dirt, grime, scuffs, soot, mud and a rough battle-worn look are fine and should stay; only blood, gore and substances are targeted, so never flag or "clean up" plain roughness.
2. Every image prompt is scrubbed and gets the negative constraints automatically (`content_safety::guard_prompt`). If a user asks for gory art, make the clean version and say so in one plain line; do not argue.
3. Every image that goes to Roblox (images, decals, icons, thumbnails, game pass and product icons, ad creatives) is reviewed automatically at upload time by a vision model (the AI chosen in Settings if it can look at pictures, or a Gemini or OpenAI key saved in Settings; never an AI nobody chose), edited (signed-in ChatGPT in the browser, or the key's image model) and re-reviewed up to three times if flagged, and the clean edit replaces the file (the original is kept in the data folder). You do not need to do anything, but you can pre-check with `content_safety {path}`. If no AI at all can look at images the upload stays blocked; a reviewer who can really see the image can record `content_safety` `{path, verdict:"clean"|"flagged", categories:["blood"|"gore"|"violence"|"substance"], notes}` (note: `project_inspect_image` only reports sizes and colours, it is not a look at the picture). Look at the whole image: red splatter on weapons, skin, clothes or the ground counts as blood; red drinks, cigarettes, pills and smoke clouds from a pipe count as substances. Fire, red cloth, glow and gems are fine.
4. Uploads are blocked without a clean verdict. A verdict belongs to the exact file bytes, so any edit needs a new review. `content_safety {path}` with no verdict shows the status and the blood-red tripwire (a large red share means a clean verdict must say what the red is).
   3D models (.glb, .gltf, binary .fbx) and videos (.mp4, .mov) are checked too: every embedded texture, and frames sampled through the whole video. These are never auto-edited. If one is flagged or cannot be read, fix the picture or footage and export again.
5. When flagged, do not regenerate and do not restyle. Run a minimal edit on the original using the returned `fix` text: remove only the blood or substance, keep everything else identical (grit, grime and toughness included), never soften, simplify or de-stylise the art, fill the gap with particles and sparks, and turn the character's aura and effects up so it looks cooler than before. Inspect the edited file and review it again. Repeat until clean.

## Names are titles
Public text (asset names, descriptions, Game Pass, product and badge names, in-game text in scripts, map names) never uses real anime character or franchise place names. Use titles instead, e.g. Itadori Yuji becomes "Cursed Vessel". The art itself may follow the intended look. `content_safety {text}` lists names found and a title to use; uploads and product syncs are blocked while a real name is present, and `publish_guard` fails on real names inside string literals in scripts. Badges are made in Creator Hub, so check their wording with `{text}` first.

## Verified vs assumed
- Verified: Roblox Community Standards (Violent Content and Gore; Illegal and Regulated Goods and Activities) and the Creator Hub experience guidelines, read 2026-12-07; a real removal notice cited "excessive use of blood in images".
- Assumed: the blood-red pixel tripwire is a weak signal (the real removed card scored about 0.5% blood-toned pixels), so the vision review is the actual gate.
