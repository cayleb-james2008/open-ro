# Characters, pets and enemies

**Open this when** the game needs somebody besides the players.
**Done when** they stand on the ground, move naturally and look like they belong in this world.

## Leave the player alone

Players keep their own Roblox character and the way it walks, runs and jumps. They chose it and are used to it. Only take over for a special move, and give control back right after.

## Somebody to talk to

Make a normal Roblox character on the server and dress it:

```lua
local look = Instance.new("HumanoidDescription")
look.Shirt, look.Pants = 0, 0 -- ids of free clothes from Roblox
local keeper = Players:CreateHumanoidModelFromDescriptionAsync(look, Enum.HumanoidRigType.R15)
```

Dress it with things Roblox itself made, or with a hat and an apron you build from parts. An item by another maker can be taken back by that maker.

Anchor only its `HumanoidRootPart`: that holds all of it, and the arms can still move. Turn it towards the path, and give it a name over its head and a prompt to press. A helper who only stands there should still breathe: play Roblox's own animations.

| Doing | Animation number |
| --- | --- |
| standing | 507766388 |
| walking | 913402848 |
| running | 913376220 |
| jumping | 507765000 |

An old man, a zombie or a mage walks differently. Roblox has a whole set of moves for each: [the numbers](https://create.roblox.com/docs/animation/using#catalog-animations). For a move that nobody has made yet: [make it move](animation.md).

Code on a player's device waits for the parts of a character with `WaitForChild` before it touches them. They arrive a moment after the character itself, and without waiting it sometimes stands frozen.

## Animals, pets and monsters

People and creatures a player looks at come from `./ro studio make` (name the pieces that move with `--moving`) or from a checked store model. A simple round shape that moves well beats a detailed one that moves badly. Give it one thing people remember: huge ears, one eye, a tail that glows. Two eyes and a small bounce already make it alive.

- **A family.** Creatures that belong together share the same body, and one big thing is different on each. Would you know every one of them as a black shape?
- **Covered.** Give a creature fur, armor or a piece of cloth. One that looks undressed can cost the account some days: seen in December 2026.

How pets follow and enemies chase, with rules the server checks: [pets](systems/pets.md) and [enemies](systems/enemies.md). For looks, see [models](models.md).

## What makes them good

- **You can tell what it will do.** An enemy winds up before it hits, long enough to step away. For a blow six studs wide that is about 0.8 seconds: half of it to notice, half of it to walk.
- **It reacts.** It looks at you, jumps when you feed it, shakes when it is hit.
- **You can see who is who.** Friends and enemies differ in shape, not only in color.
- **It is the right size.** A player is about five studs tall. Compare them in one picture.
- **It is never quite still.** It breathes, blinks or moves an ear, and each one at its own time. Ten creatures in step look like a machine.
- **There are not too many.** Twenty walking creatures are a lot for a phone.

## A glow around somebody

A boss, a rare pet or a player who won may have a glow. It works when it says who this is:

1. **One big shape first:** flames behind the back, stones that circle, a ring of water. Small hearts and stars look like stickers from far away.
2. **Then at most two quiet layers:** a soft light, a few specks. Five to ten bits of each at a time are enough (`Rate` times `Lifetime`).
3. **Everything fades in and out.** A ring lies flat on the ground and is not wider than the place it stands on.
4. **Look at it in bright light**, from 40 studs away, and in two pictures a second apart.
5. **On a phone about six of them at once.** The rest get half of the bits, or only the light.

## No Motor6D in a player

In new games the joints of a player's character are `AnimationConstraint`s already, and from 18 February 2027 in every game. Code that looks for `Motor6D` there finds nothing. Move characters through an `Animator` and you are fine ([notice](https://devforum.roblox.com/t/5011479)).