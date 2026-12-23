# Words in the world

**Open this when** you put up a sign, a board, a name over something or a prompt to press, or when the world looks cluttered.
**Done when** every word in the world helps a player do something, and you can read it on a phone from the path.

## Take words away first

Too much text all over the map is a sure sign that nobody looked. Let `./ro studio luau` list the text of every `SurfaceGui`, `BillboardGui` and `ProximityPrompt` in Workspace. Then ask about each one: does a player do something different because of it? If not, it goes. Usually that is the name of the place on the gate, posters and slogans.

- Shapes and colors say it better. A giant lemon over a stall needs no "LEMON SHOP".
- What nobody owns yet stays quiet. An empty garden keeps its fence and its post, and gets its signs and prompts when somebody takes it.
- Do not say one thing three times. If the goal is on the screen and an arrow is on the floor, the prompt is enough.

## Build a sign

A sign is a thing in the world. Build it from parts in the wood, stone or metal of this place: a board, a frame that stands out a little, two posts that reach the ground. Then white words with a dark edge, right on the board.

- On a phone, letters 2 studs high are about 14 pixels from 40 studs away. Smaller than 11 pixels cannot be read.
- People also come from behind. Without a second `SurfaceGui` on the back they see an empty wall.
- Make it solid. Roblox's camera only stays out of things with `CanCollide` on. It goes into any other board next to the path, and the board fills half the picture (seen in Studio in December 2026).
- Hang it high enough. Under a board over a path there are at least 6 studs of air, and 12 where people jump.
- Look at it in every light. A sunset turns white words orange, and at night they vanish. `LightInfluence = 0` keeps them as they are.

## A name over something

A `BillboardGui` always turns to the player.

- A `Size` in scale is measured in studs, so it gets smaller with distance. In pixels it stays the same, and from far away it covers the thing it belongs to.
- Set `MaxDistance`, for example to 80. It has no limit by itself, so all the names of the whole map show at once.
- It draws nothing outside its own box. Move it with `SizeOffset` or `StudsOffset`, not by moving what is inside.

## A prompt to press

A `ProximityPrompt` keeps its size on the screen, while the sign behind it shrinks. On a phone it often covers the words it belongs to, although it looks fine on a computer.

- Put it on an invisible part a little above the sign or next to it, never in the floor.
- It disappears as soon as something is between the camera and that part ([`RequiresLineOfSight`](https://create.roblox.com/docs/ui/proximity-prompts) is on by itself). A new frame around a sign is enough, and no error tells you. After every change to a sign, take a picture of its prompt.
- When two prompts are in reach, only one of them shows, because they share a key. Keep them more than twice their `MaxActivationDistance` apart.
- `ActionText` is the verb and `ObjectText` the thing: "Buy", "Fast tree, 50 coins".
- Holding is only for what cannot be undone.

## Check it

```sh
./ro studio view phone
./ro studio start
./ro studio walk Workspace.Shop
./ro studio shot
```

Do this for every sign, once as `phone` and once as `computer`, from where a player stands, 15 to 20 studs away. Can you read it at once? Does the prompt cover it? Then look from behind.

**Next:** [look and fix](../3-check/look.md)
