---
type: rule
status: active
updated: 2026-12-17
---

# Game taste: depth, presentation and how to build

owner(2026-12-16): "alot of these tastes that im having now can be turned into long running open-ro gamefactory rules about game depth/what im looking for in our games."

His words came while building Snipe For Packs. **Every game** lines are the default; **Snipe For Packs** lines are that game's own numbers and picks. That split is proposed(claude, 2026-12-16); the quotes are his. Newer words from him win over anything here.

Depth, presentation, and 11-pillar engineering rubric: see [game quality rubric](game-quality-rubric.md) (`scripts/game_quality_audit.py`).

## Depth at launch (every game)

- **Ship a full base game, not a first slice.** owner(2026-12-16): "gonna need like fucking WAYYY more packs + certain characters you can unlock per zone + ... WAYYY more characters ... weve got like half the required content".
- **If an update is what makes it feel complete, it goes in the launch.** owner(2026-12-16): "have \"update 2\" be part of the launch, bro the game needs it". This replaces the same day's earlier "this is only for the second update and added content".
- **Every area has its own things to unlock**, and gear climbs to something spectacular. owner(2026-12-16): "certain characters you can unlock per zone"; guns: "cooler, more advanced, sifi, anime esc ... scaling to something ridiculously awsome".
- **Progression has more than one source.** Evolutions or forms, with materials from a raid or a second mode. owner(2026-12-16): "materials to craft evolutions should drop from raids/add another new gamemode/minigame peice".
- **Make the world long enough and alive.** owner(2026-12-16): "make the map longer too and put raids in the main lobby, distance + the packs moving is what makes it a bit difficult".
- **Reveal features when they matter**, not as one more sidebar button. owner(2026-12-16): "turning it into a building and deleting it from the sidebar, or ... progressively disclosed somewhere else".

- **Add chase systems on top of the luck system.** Mutations, sizes and rarity-ranked multipliers so players grind for the one crazy card. owner(2026-12-16): "add mutations that are possible for people to achieve on each character, as well as sizing, so their card could be heavier, more dense, or larger. This is just to add some additional flair to the luck system and make the luck limit really dirt. These people should be grinding to get that one super crazy cool card". A mutation (gold, toxic, and so on) is ranked and multiplies earnings, and it must look different: "apply a different type of aura or shine to the card art as well as the character model, and it would have to do something visually essentially".
- **Evolved forms are whole second forms**, the next level up of the character, never the same model twice and never oversized. owner(2026-12-16): "the evo versions of the cards will have to be whole second forms ... It can't just be the same character outputted twice".
- **Evolution and crafting need a specific item per card, on top of generic materials.** owner(2026-12-16): "one specific item for each card that's needed to evolve". The generic basic custom item per card was called "very basic". Every material and item gets a generated picture ("icons also generated"), not a vector gem. Items "can be unlocked from whatever game mode", so every mode feeds progression.
- **Add skill to the core action where it fits.** owner(2026-12-16): "add a skill check that if you time your shot also when the gauge hits the top/in a certain zone ... giving a luck bonus based on how precise you are".

Snipe For Packs: owner(2026-12-16): "i wanna start with 75 characters so scale the content to roughly double/add a different gamemode". The later full-game scale is 8 zones, 16 packs, about 200 cards and 12 guns ([content contract](#sources)). Packs rotate across the screen and each zone has set packs.

Snipe For Packs multiplier: poker cards instead of dice. owner(2026-12-16): "we can make it cards and then that would change the multiplier's top value from 1 to 13 being king. And then you can make them stylized cards, like poker cards"; higher-rarity cards give higher multipliers "instead of the dice just scaling forever", capped at six, "as you get better weapons, they can become silver, gold, diamond, or whatever rarities".

## Launch framing, events and money

Every game:

- **Launch as a big update, not a release.** owner(2026-12-16): "instead of marketing the game as RELEASE, well makret mostly the christmas even, almost treating our game like its something thats already doing well in the niche". Countdowns, numbers and odds stay true ([32 Events](../workflows/32-events.md)).
- **An event is a full drop**: its own map and shooting or play area, its own packs, gear, currency and a favourite slice of the base cast themed for it. owner(2026-12-16): "a seperate map and specific shooting area with custom packs".
- **Events carry a rarity above the current top one.** owner(2026-12-16): "the christmas event and future events will have this rarity thats above whatever the current top rarety is".
- **Be generous to new players, then top off.** owner(2026-12-16): "not too much, we wanna be super generous with this even, carrying new players through maybe 30% of the current game immediately, but kinda topping off there".
- **Offer a few clear deals**: a permanent multiplier and a one-time super boost. owner(2026-12-16): "2x deal gamepasses like what throw an egg into space has where you can permanently multiply your training rate, or buy a one time SUPER lucky snipe". Prices still need his yes ([standing rules](standing-rules.md)).
- **Paid exclusives stay useful**: a skin that goes on later gear. owner(2026-12-16): "do a gun skin, instead of an actual gun that way the user can use it into the future".
- **Themed looks vary per character** and are fitted so nothing clips. owner(2026-12-16): "go for different types of christmas accessories for each christmas character/most so theyre not all just the basic santa hat"; "custom configure where the accessories are on the characters".
- **The event button sits apart from the other buttons.** owner(2026-12-16): "put the xmas button above or below, not next to the other buttons, it makes no sense visually."

Snipe For Packs: Christmas at launch with a `Celestial` rarity, 12 themed cards and Christmas guns (owner: "the guns for sure tho"). No armor (owner: "armor was an accident scrap that completely").

## Opening and reveal moments (every game)

- **The player sees the hit that opens the reward.** owner(2026-12-16): "slash is a better way to describe the animation then swipe for the pack opening"; "make it multiple slashes per pack, and they get to satisfyingly see it slash the pack". These replace the card flip and single swipe.
- **Card art first, then the 3D character breaks out** in a short cutscene. owner(2026-12-16): "integrate the 3d character model maybe a cutscene animation after you draw the card".
- **Rarer pulls get bigger animations**, getting cooler as the rarity climbs. owner(2026-12-16): "If someone gets a normal type of pull, it's a regular animation. If it's a rare pull, they get a more rare animation, super-duper rare, and so on".
- **The full video cutscene is only for the very top.** owner(2026-12-16): "only the MOST RARE CARDS GET THIS" and "only for the truly top raritie models ... whatever rarities after secret". The scene comes from the show, recreated with Roblox-style characters through Omni 1.2 Flash with the Roblox version attached.
- **Animate from the source footage.** owner(2026-12-16): "dont rely on my description of the animation, you need to analyze it every couple frames". Signature moves come from the character's own show, made snappy for Roblox.
- **Match the feel of the reference games**: fonts, sizing, custom art and UI textures. owner(2026-12-16): "just needs to feel the same as the reference games".

## Auras, effects, maps and gates (every game)

- **Every character has its own aura, built from a clip of the source.** owner(2026-12-16): "build the vfx from an original clip of the attack or character when theyve got aura/what aura there known to give off from youtube"; "look and feel like there aura from there show, not just slop emojis realted to them".
- **Effects are real effects** (particles, beams, trails), not accessories shaped like them. owner(2026-12-16): "remove the cheap fake vfx accessories ... each character should have a custom aura".
- **Gates are effects, cracks in the air**, not blocked-out frames. owner(2026-12-16): "instead of trying to 3d block out a portal, you can make it 10x bett by just using vfx to create it. also were more looking for gates/cracks in the air". This replaces the same day's earlier cave and portal shapes.

## UI, signs and zone names (every game)

- **Text on the world is a UI panel, not letters on a block.** owner(2026-12-16): "the signs used in game need to be removed/rethought for just floating text like the other games do it, or they just need to be stylized/formated better. they are ugly and hard to read right now"; "turn them into menus of sorts/ui ontop of the sign instead of using text directly on the sign"; later "yess the ui overlay for the signs was the perfect fix". Dense data (odds) sits behind a button, not on a wall of text.
- **HUD action buttons are icons, not words in a full button.** owner(2026-12-16): "instead of it saying 'shoot', you can just make it a crosshair. That would look a lot cleaner. And then same for the guns button, instead of having it be the word 'guns' in a full button, you can just make it an icon."
- **No sniper or gun-silhouette badge pictures on buttons.** owner(2026-12-16): "that sniper icon is still horrible ... That looks like slop."
- **Icons and buttons are generated pictures in the reference games' style**: bright, glossy, chunky cartoon, thick dark outline, clean highlight, saturated. Never drawn with code or vectors, never dark painterly RPG art. owner(2026-12-17), on the relic set: "This set isn't even really aligned with the art style that the reference games follow." owner(2026-12-17), on the shoot, guns and button redo: "all the game icons need to be generated using original reference images of the icons from the game we're trying to reference. But now we already have our own icon set built out that you can use for reference images instead, so just use that. There's no reason we should have this bland, basic-ass icons or buttons." Method: Nano Banana with 3 to 4 pictures of our own existing icon set as style references, three candidates, a cold grader at real HUD size next to the existing icons, and one mock screen shown to him before any rollout.
- **A small button family, not one reused button — and buttons built differently per game.** owner(2026-12-16): "you're reusing the same button way too much of the game. And the button you're reusing isn't terrible, but it's kind of mid." owner(2026-12-17): "I don't want those styles to stay the same for every single thing we do... have different top-left graphics generated for different games, and maybe buttons are made differently. Things should feel different for different UIs, but still have the same principles that Anime Reborn had with all of its UI... Words — the words are the most important part." Give each game its own image-generated top-left plaque + close ornament and distinct button silhouette/construction while keeping Anime Reborn's UI & word hierarchy principles documented in [13 UI taste and presets](../workflows/13-ui-taste-and-presets.md) and [the Anime Reborn 29-screen bar](../references/ui-bar-anime-reborn/INDEX.md).
- **Flush edge-to-edge connected polygonal skill trees with a unique image-generated icon on every node.** owner(2026-12-17): "change the skill trees and how they're formatted, and change the template to making each one a hexagon that's connected to the other one... They don't have to be hexagons, they could be like pentagons or whatever, you know, five, six-sided thing... however many sides are needed for that skill tree... having a custom icon generated for each skill tree button is important and an added piece of quality across the board... I was thinking they are connected like buttons, so don't have them with any spacing in between. Have all of the geometrical shapes connect to each other, however many sides or whatever. Just have them all connect to each other." Build every skill tree from tight-cropped image-generated polygonal button sockets (pentagon/hexagon/octagon matched to the tree's branches) **interlocked edge-to-edge with zero spacing gaps** where **every skill button carries its own unique generated icon** (zero duplicate icons and flush edge contact enforced; template in [the Open-Ro UI system](../templates/ui-systems/README.md) and rules in [13 UI taste and presets](../workflows/13-ui-taste-and-presets.md)).
- **Overlap is a defect.** owner(2026-12-16): "There's also overlap in a lot of the UI ... it's definitely not finished yet." Before calling UI done, run a programmatic rectangle-overlap test on phone, tablet and desktop sizes ([40 Mobile UI](../workflows/40-mobile-ui-and-performance.md)) and fix every hit.
- **Clean up readouts.** owner(2026-12-16): "when the persons scoped in clean up the sliding bar for range, it looks a bit sloppy + the fire button too, remove it or stylize it better"; range and map indicators "needs to be just the text".
- **Each zone has a title of its own** with lettering that matches its theme, generated as an image, and a short entry animation that shows the name when the player walks in. owner(2026-12-16): "different zones have different titles that had different fonts matching the theme/full chatgpt image gen there titles ... a little animation when you walk into the zone, it shows you the name". Gate text follows the same lettering.

## Characters (every game)

Real IP rules are in [ART-018](../../decisions/ART-018-real-ip-always.md) and are unchanged.

- **The 3D model matches the card art.** owner(2026-12-16): "get as close as possible to matching the 3d character model to the card source."
- **A complete kit and the character's own face.** owner(2026-12-16): "each character should have an available face hair, all the things they need"; "delete the generic faces from being allowed at all".
- **Heads match bodies**, checked close up, front and side. owner(2026-12-16): "orange mentors head doesnt match its body, same for grown hunter, double check the rest/add that as a visual gate".
- **Make our own 3D models; use no marketplace UGC.** owner(2026-12-16): "completely delete our ugc method ... creators of the ugc to take your game down ... make everything ourselves ... unless these are all free to use." Marketplace items are not free to use (creators keep copyright), so they are out of shipped models. This replaces "marketplace suits build the 3D in-game model" in [ART-018](../../decisions/ART-018-real-ip-always.md) and the Snipe For Packs preset; card art stays generated either way.
- **Method for own models:** find the top models for quality and let him pick; work out how they were made; then image-to-3D (Hunyuan or the best open one) through Blender, "one body part or accesory per generation ... keeping everything blocky/built on the roblox character". owner(2026-12-16): "the way they generate their characters or have them be rendered is with the base model and then they add clones on top" (clothes on a base body); the arms stay. Hand-built accessories are for image-to-3D too. Add the female torso as an option for female characters (owner: "you should add the girl torso as an option for girl characters").
- **Bar models:** the quality bar is Star Archivist (owner(2026-12-16): "*star archivist, the model you were already working with"; "I like the 3D clothes that we have shown in the original one in the Star Activist image") plus bar models 1, 2, A and B (owner(2026-12-16): "Bar models are 1, 2, A, B, and C are strong"; then "actually scratch c"). Sheets: scratch `iter-1216/models/`.
- **No Christmas (or other theme) by sticking 3D bits on card art.** owner(2026-12-16): "trying to make it Christmas-themed by slapping 3D stuff on it is not going to work. It looks real bad. Instead ... we'll have image regens done". Theme variants are regenerated art, a different look per character.
- **No plain Roblox avatars in the roster.** owner(2026-12-16): "remove any bland/regular ass roblox characters and replace them with voxel creatures/characters".

## Store art

The standard is **2+2+2** in [05 Ads](../workflows/05-ads.md): 2 movie-poster, 2 in the reference game's style, 2 fresh. owner(2026-12-16): "you gotta use my 2/2/2 thumbnail art strat". Nothing stretched, and borrow a reference's feel, not its layout.

- **Generated art goes through Nano Banana 3, never a local model.** owner(2026-12-17): "Those are terrible. Use Nano Banana 3. Why are you using local client model?" Use the Ultra one-command route (`gemini-image-gen`, `nb.sh`, with the shared cap). Never start local image models unless he asks for them in that session. This is newer than the ChatGPT-first line in [02 Art pipeline](../workflows/02-art-pipeline.md) and [05 Ads](../workflows/05-ads.md) and wins while he says so; keep more references and a stricter review, as there.
- **How close a lookalike gets is his call.** owner(2026-12-17): "you're not telling me where you draw the line, I'm telling you where I draw the line." The line is set at the Anime Vanguards remodel level; ask for his pick on a picture, never decide it yourself.
- **Redo means from scratch.** owner(2026-12-16): "That came out worse because i was looking for you to regen it without the original iteration image/regen it from scratch". When he asks for a redo, never attach or edit the previous version.
- **Icons are generated whole, text included, not overlaid afterwards.** owner(2026-12-16): "just have it generated all togethor". Test icon and thumbnail styles instead of guessing: owner(2026-12-16): "We should setup a method for auto-rotating them or trying them all and figuring out which icon style/format works best" ([47 Art testing](../workflows/47-art-testing.md)).
- **When ChatGPT is available, use its lettering.** owner(2026-12-16): "i like chatgpts text font choices over geminis". The Google fallback is in [02 Art pipeline](../workflows/02-art-pipeline.md).
- **No ads until the game is final, and no ad clips from unfinished footage.** owner(2026-12-16): "stop ads until the game is actually done, because its gonna have to redo all the clips it recorded from in game." Never record or build ad clips from in-game footage before the game is final; footage recorded earlier is redone.
- **Video ads use characters from our game**, including its creatures, not stand-ins. owner(2026-12-16): "the characters used are at least characters from our game ... have the monster be a creature from the game". Set the story in the game's universe but not on its map, and keep game UI out of it. owner(2026-12-16): "it shouldn't take place in our actual game. Also, the UI from in the game gets kind of meshed in with the story, which looks weird". This narrows the earlier "taking place in our games world" ([05 Ads](../workflows/05-ads.md)).

Snipe For Packs: the icon shows the sniper as well as the pack. owner(2026-12-16): "I like option 4, we gotta make sure the sniper part is shown, in option 1 and 2 its just the pack." Thumbnails with a blocky character use the blockier model (owner: "make sure the bacon is the blockier type of model, not the other roblox character model").

Snipe For Packs: what the scope aims at is a foil pack, never an animal (owner: "its gotta be the actual game which is you sniping packs"). Packs look like puffy pouches with a bubbly border (owner: "come with a similar bubbliness or aesthetic").

## Build habits (every game)

- **Work in parallel, inside what the machine holds.** owner(2026-12-16): "be careful with my pc resources ... keep it up, just dont crash my desktop". What worked after a GPU out-of-memory crash (claude, 2026-12-16, a measurement, not his words): 6 builders at a time, one Studio, a memory watcher running, no local image model beside them.

## Sources

Vault `projects/snipe-for-packs.md` (dated quotes); `games/creature-heist/docs/CONTENT-CONTRACT.md` and `CHRISTMAS-EVENT.md` in the Open-Ro folder.
