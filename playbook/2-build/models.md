# Models

**Open this when** the game needs a thing: a tree, a house, a sword, a pet, a sign.
**Done when** it has the right size, stands on the ground, fits the style of the world and is in the game's files.

## Look at the real thing first

Find two or three pictures of it, from the front and from the side. Write down three to six features that make it this thing. A lighthouse: tall, narrow at the top, red and white rings, a light. Then write its size in studs. A player is five studs high. Leave out everything that is not on the list.

## Real art is not optional

Everything a player looks at is a made model: every hero thing, building, character and prop. Plain parts are only for the ground, paths, fences, walls you stand against and hidden collision. A game built from blocks looks like a test, and `./ro play` says NOT READY when more than 7 of 10 things in view are plain parts.

Make the models before you write the code that places them. List them first: the thing the player works at, each upgrade step, the people, the buildings around, trees and props.

| From | Good for | How |
| --- | --- | --- |
| Roblox's generator | Hero things, buildings, characters. Try this first | `./ro studio make` |
| Roblox's store | Ordinary things such as trees, lamps and benches. Check each one in a picture | `./ro find model palm tree` |
| Blender | A thing neither of the two gets right, if Blender is on this computer. Export FBX and import it in Studio | your own tools |

```sh
./ro find model palm tree
./ro studio insert 1234567 PalmTree --at 20 0 -30 --high 18
./ro studio make Cart "a small wooden cart full of lemons, cartoon style, round shapes" --at 8 0 -20 --size 8 7 6
./ro studio make Chest "a round treasure chest" --at 0 0 -20 --size 5 4 4 --moving "lid, box"
./ro studio shot --camera 8 8 0 --look 8 3 -20
./ro studio keep Workspace.Cart
```

- `--at` is where it stands, `--size` how wide, high and deep it may be, `--moving` the pieces that move by themselves.
- Ask for one thing at a time, in simple words. Write one style sentence in `notes.md` (for example "cartoon style, chunky round shapes, bright warm colors") and end every request with it. Store models that do not fit that style stay out.
- For the square toy look, say "low poly, faceted, blocky". "Voxel" gives you hundreds of tiny cubes.
- Not good? Delete it and try better words, then the store. Do not fall back to a pile of parts.

## Shapes that look made by hand

For the structure you do build from parts, and when you ask for a model:

- **Thick.** Rails, window frames and roof edges are two to three times as thick as real ones. Thin ones vanish from a distance.
- **Few.** Half as many planks, bars and tiles as the real thing, each one bigger.
- **Deep.** A window lies half a stud inside its frame. Painted on the wall it looks flat.
- **A little crooked.** Lean the whole thing by a fiftieth of its height and make walls slightly wider at the bottom.
- **A simple roof.** One slab on each side, a few loose plates on top, two or three big caps along the ridge. Never tile by tile.
- **One piece too big.** The sign or lantern that says what this place is, about a quarter too large.

In a row of upgrades every step gets a new outline and one more feature. A new color is not enough.

## Compare, in this order

Put a picture of yours next to the one you found, from the same side.

1. **Proportions.** How wide, how high, how big is the roof?
2. **The outline.** Would you know it as a black shape?
3. **Colors and small details.**

Fix the three biggest differences and take the picture again, two to four times. Then look at it from where players will stand. A thing that is fine up close can be mush from 40 studs away.

## Before you keep it

- It uses the colors and shapes of this world. A realistic rock in a cartoon garden is a mistake, and so is mixing flat pastel blobs with textured detailed meshes — keep one consistent material and saturation style across every model.
- Late-game upgrades look dramatically richer than minute 1: giant or glowing mutated crops, upgraded buildings or towers, and visible particles so late saves read as real progress at a glance.
- World `BillboardGui`s sit cleanly above model canopies so labels and timers are never sliced by trees, roofs, or top HUD bars.
- It stands still on the ground.
- Small things nobody bumps into have `CanCollide`, `CanTouch`, `CanQuery` and `CastShadow` off.
- Triangles: under 5,000 for something small, 3,000 to 6,000 for a house, up to 10,000 for the one big thing everybody remembers. More than 20,000 is too heavy for anything.
- Used often? Keep it once under `assets/ServerStorage` and copy it with code. Ten copies of one model are much easier for a phone than ten different models.

`keep` takes every script out of it. Free models sometimes hide code that sells something or lets a stranger control the game. Code only ever lives in `src`.

## Traps

| You see | Do this |
| --- | --- |
| A picture on a part is too dark | Roblox multiplies it with the part's color. Make the part white |
| A see-through picture turns black | Put a `SurfaceAppearance` on the mesh, with `AlphaMode` on `Transparency` |
| A model from the store is suddenly gone | It was taken down, and `./ro studio log` says so. Take another one |

Text on a sign is a `SurfaceGui` with a `TextLabel`: it stays sharp and gets translated. Only use a picture for something that is not text.

## Whose is it?

- Never use models or pictures out of somebody else's game, even when a website offers them.
- Real brands, logos and famous characters belong to a company. Tell the person once [what can happen](../1-idea/idea.md#names-and-characters), then do what they decide.

*The shape rules come from [Arthur Pedro's modeling guide](https://github.com/arthur-pedro/blender-object-bundle).*