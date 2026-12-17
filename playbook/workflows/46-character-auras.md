---
type: workflow
status: active
updated: 2026-12-16
---

# Character auras from words (any character, any game)

owner(2026-12-16): *"each character should have a custom aura"*, *"A characters aura should also look and feel like there aura from there show, not just slop emojis realted to them"*, *"you can also have the characters aura just match the card if thats easier, using the card as the reference aswell as the anime would be best"*, *"youu gotta make sure you building out rules/methods and ways to make vfx for any character from just words then"*.

Tools: [`AuraWords.luau`](../../skills/openro-quality/vfx-model-pipeline/aura/AuraWords.luau) (sentence to recipe), [`AuraKit.luau`](../../skills/openro-quality/vfx-model-pipeline/aura/AuraKit.luau) (recipe to particles, beams and trails), [`aura_textures.py`](../../scripts/aura_textures.py) (the textures, drawn by code). Skill: [vfx-model-pipeline](../../skills/openro-quality/vfx-model-pipeline/SKILL.md).

## Rules

1. **A shape of power, never an icon.** Flames that lick up, arcs that hug the body, spheres that circle, ribbons that flow, ghost wraps. No floating hearts, notes, paws or skulls.
2. **Match the source.** Colour, shape, motion and timing from the show and the card art. A voxel original gets an aura that fits what it is.
3. **Layer it** (from the [aura method video](https://www.youtube.com/watch?v=u2o-wHKDlpw)): specks round the body, one steady glow, a flat ring on the floor, beams that wrap, a glint, one accent that says who it is. Every particle fades in and out, few alive per emitter (rate x life about 5 to 10), all emitters start together. Check it in bright light, not only in the dark.
4. **Stay in your own spot.** Back layers sit behind the figure but in front of its card or wall. Floor rings, cracks and swirls lie flat (facing the camera they stand up as hoops), and no particle is wider than the stand spacing.
   No stock sparkle stars or sunburst rays unless the source has them: they read as icons.
5. **Cap it.** Phones: about 6 auras at once, about 55% of the particle budget for all of them; a heavy one wears half the particles (`AuraKit.thin`).
6. **Never copy frames.** Reference frames and clips stay in a scratch folder, out of every repo; textures are drawn, not cut from the show.

## Steps

1. **Look.** The card art first. Then one short clip when it is easy to get: `yt-dlp "ytsearch6:<character> aura scene"`, `-f "bv*[height<=360]"`, and ten frames in a strip with `ffmpeg -vf "fps=10/<seconds>,scale=192:-2,tile=10x1"`. No clip: the card is enough.
2. **Write one sentence.** Colour(s), shape(s), how they move, calm or fierce, and where (hands, feet, behind, eyes). Say what you see, not the character's name.
3. **Build and read back.** `local recipe = AuraWords.compose(sentence, level)` and check `recipe.heard`: each shape it understood with its colour. A wrong reading is fixed in the sentence first, then in the word lists (add a synonym), and only then by hand-tuning the recipe's layers.
4. **Capture in the engine.** The figure on its stand, against a mid-dark wall and once against the game's own sky; 4 to 5 seconds of video (motion is half the likeness) and a still.
5. **Judge (required).** A fresh-context reviewer gets only the sentence, the card and clip frames, and your captures side by side. Score 1 to 5: **shape**, **colour**, **motion**, **timing**, and **reads as them** (would you know the power without the name?). Pass: every score 4 or more and nothing reads as generic. Otherwise list the gap per row with one concrete change each, fix, capture again. After three failed rounds, hand it up with the sheet.
6. **Ship it.** A new card is one line (`"words: <sentence>"` in the game's aura table) or the recipe frozen as data. A test checks every card has an aura and the textures exist.

## Vocabulary

A sentence is split at punctuation, `with`, `while`, `as` and `and`. A colour with no shape waits for the next clause; `rim`, `edge`, `core`, `heart` or `tips` colour an accent on the shape before; a shape with no colour takes its natural one (rocks grey, fire orange), else the sentence's first.

**Colours**: red, crimson, scarlet, orange, amber, gold, golden, yellow, lime, green, emerald, jade, teal, cyan, aqua, blue, azure, navy, indigo, purple, violet, lavender, magenta, pink, rose, white, silver, grey, black, brown, tan, bronze. Modifiers: `dark`, `deep`, `pale`, `soft`, `bright`, `blazing`, `neon`. Hyphenated colours mix (`blue-violet`).

**Shapes**

| Say | Built as |
|---|---|
| flame, fire, blaze, ember | tongues of flame licking up, embers |
| aura, ki, chakra, power, energy | the spiky fighting-anime shell, rising streaks |
| lightning, electric, thunder, arcs, bolts | arcs over the body and zaps to the floor |
| water, wave, stream, ribbon, flow | flowing ribbons, splashes, ripples |
| sand, dust, dunes | swirling grains and sand streams |
| rocks, stones, rubble, debris | rock chunks lifting, circling when told to |
| wind, gust, tornado, air | fast wisps and swirl |
| shadow, darkness, cursed, void | black fire and smoke wraps |
| ghost, spirit, soul, wisps, phantom | pale fire and ghost ribbons |
| smoke, steam, mist, fog, cloud | billowing puffs |
| orbs, spheres, balls | spinning spheres circling (at the hands: one held) |
| rings, ripples, shockwave, pulse, distortion | rings spreading |
| slashes, blades, swords, claws | crescent cuts and steel glints |
| cleave, cuts, razor | straight cuts flashing across |
| tails, tentacles, tendrils, kagune | waving tails from the back (`nine` or `many`: nine) |
| ribs, ribcage, skeleton, susanoo | a ribcage of light |
| threads, strings, webs | threads strung to the floor |
| light, holy, divine, radiant, halo, psychic | glow and rising motes; ribbons when it coils (`rays` and `halo` add them) |
| stars, cosmic, galaxy, space, nebula | star glints, nebula, small spheres |
| ice, frost, snow, crystals, shards, cold | mist, snowfall, circling shards |
| petals, blossoms, leaves, feathers, crows, bats | swarms (circling when told to) |
| bubbles; goo, slime, venom; runes, seal, magic; pixels, digital, glitch | as named |
| sparkles, glitter, stardust, shimmer | small drifting points of light |
| eyes | eyes that shine |
| explosion, blast | bursts at the hands, black smoke, sparks |

**Motion**: rise, lick, lift; fall, rain; orbit, circle, swirl, spin; spiral, coil, wrap, twist; crackle, snap; drift, float; pulse, ripple.
**Tempo**: calm, slow, gentle, serene, quiet (slower, longer); fierce, violent, fast, wild, raging, intense, furious, roaring (faster, more).
**Size**: huge, towering, giant, massive, tall, big; small, faint, subtle, thin, tiny.
**Place**: hands or fists; feet, ground, floor, legs; behind; above, overhead, head; eyes.

## Examples

| Sentence | Heard |
|---|---|
| "A green telekinetic glow coils around her, broken rocks orbit her and rings pulse out from her hands." | light (green), debris (grey-brown, circling), rings (green, at the hands) |
| "A violent violet-blue flame aura roars up around him, crackling with white lightning while rocks lift off the ground." | power shell (violet-blue, fierce), lightning (white), debris |
| "A calm silver flame with a violet rim, stardust drifting up." | flame (silver, slow), violet accent, glints |
| "Dark red tentacles writhe behind him, one red eye glowing." | tails (dark red), eyes (red) |

## Proof: a new character from one sentence (16 Dec)

The sentence "A green telekinetic glow coils around her, broken rocks orbit her and rings pulse out from her hands.", nothing else, on a stand-in figure with no aura of its own. Heard: light (green), debris (grey-brown), rings (green); 29 live particles. In Roblox Studio:

![The aura built from the sentence](../references/aura-from-words.png)

## Card pictures and the flat card aura

A character that stands as its card picture (no model yet) passes `{ card = true }` to `Kit.build`: everything sits behind and around the picture. No eye glows; lightning arcs out from its sides; spheres hang beside it and merges happen low and small; flames rise past its top; circling shapes stand in a ring behind it. Effects built for a body and left on a card were failed by the judge for burying the art. The same motif drawn flat round a card (a pull or evolve screen) has to reach past the card: fire stands behind its lower corners and rises above it, rings and glows are wider than the card, spheres are lit orbs rather than flat discs. A shape the card's size sits hidden behind it.

## What the judge rounds taught

A fresh judge compared each aura with the card and a show frame. What failed:

- flat ring billboards that looked like crescents and spilled onto neighbours;
- stock sparkle stars, sunburst rays and teardrop sprites (they read as emoji);
- several small effects instead of one large signature shape;
- a thin single beam arched or looped round a figure (it reads as a wire hoop): use a thick band, two ribbons, or a chain of puffs;
- smoke wide enough to drift onto the next stand, and floor rings wider than the pedestal;
- an eye glow placed from the bounding box, which floats above the head on tall hair: put it on the `Head`;
- smoke made of round puffs or discs read as black balls or bubbles, and thin swirls read as wind: use ragged wisps stretched upward, black over a bright edge, climbing past the head;
- a flame shell thinned by the particle budget blinked out: keep a floor on its rate (and on circling orbs);
- water as a smooth ribbon read as a sword slash: add curled foam and spray.

Give each one big shape that says who it is (a flame shell, tentacles, a merging sphere, a cloud band), then quiet layers around it. A second definition of the same motif silently replaces the first: have the spec fail on it.

Judge stills miss anything that flashes for a fraction of a second; send the judge consecutive frames for those.

## Wiring

```lua
Kit.textures = { flame = { body = id, glow = id }, mote = id, ... }  -- your uploads
Kit.rate = if phone then 0.6 else 1
local rig = Kit.build(AuraWords.compose(sentence, 4), figureCFrame, figureSize)
RunService.Heartbeat:Connect(function() rig.frame(os.clock()) end)
```

Test the parser after editing the word lists: `lune run skills/openro-quality/vfx-model-pipeline/aura/test_aura_words.luau`.
