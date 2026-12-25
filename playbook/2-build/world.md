# The world

**Open this when** you build or change the place people walk around in.
**Done when** you can see from the spawn where to go, nothing takes longer than ten seconds to reach, and a picture from there looks like somebody made it on purpose.

## 1. Decide before you build

Write five lines in `notes.md`:

1. what this place is, in one sentence
2. three main colors, and one bright color that is only used for things you can use
3. one kind of shape: round and soft, or square and bold
4. the light: one of the moods in `core.look`
5. the one big thing everybody will remember, such as a giant lemon tree or a crashed ship

Make one sentence of lines 2 and 3 and put it at the end of everything you ask a generator for. Then the pieces fit together.

## 2. Draw it from above

List every place with its middle and its size in studs, and whether you planned that number or measured it. Then check the distances:

| Thing | Studs |
| --- | --- |
| A player | 5 high, walks 16 a second, jumps 7 high |
| A path | 12 wide or more |
| A door | 6 wide, 9 high |
| Between two places people go to often | 40 to 100 |
| From the spawn to the first thing to do | under 60 |

Give every building one job, and let its front face the path.

Is there something to step aside for, such as a hole or a car? Players have to see it at least 14 studs before they reach it, and 28 when they move twice as fast.

## 3. Gray blocks first

Build all of it from plain gray blocks and walk through it:

```sh
./ro play
./ro studio start
./ro studio walk Workspace.Shop
./ro studio shot
```

Move things until every walk is short and there is always something to walk towards.

## 4. Finish one corner

Make the area around the spawn completely finished: ground, light, plants, details. Look at it, fix it, look again. Show the person this corner and ask if they like the style. It sets the look for everything else, so this is the cheap moment to change your mind.

## 5. Then the rest

Trees, houses, people and props are made models, never stacks of parts: [models](assets-and-motion.md). Words, boards and prompts: [signs](ui.md#4-signs-and-prompts-in-the-world). Land, hills and water: Roblox's own generator makes a whole piece of landscape from one sentence.

```sh
./ro studio make Bay "a sunny bay with low cliffs and a sandy beach, round friendly shapes, empty in the middle" --scene --at 0 0 -120 --size 200 60 160
./ro studio shot --camera 0 60 40 --look 0 0 -120
./ro studio keep Workspace.Bay
```

`keep` puts it in the game's files. Without it, the next build is made without it. If something else has that name already, the new one gets a number, and `keep` says what it is called from now on.

- Every area has its own colors and its own big thing you can see from far away. From a picture alone you know where you are.
- Put details in groups of three to five that tell you what the place is for: a cart, two baskets and spilled lemons.
- Two equal houses never stand next to each other.
- Leave the way through free.
- The last area gets the same care as the first.
- Hide the edge of the world: hills, sea, fog, far islands. Whoever falls off is back within two seconds.

## 6. Check it

Write five camera spots in `notes.md` and take the same five pictures after every change: `./ro studio shot --camera X Y Z --look X Y Z`. Only the same picture shows if it got better.

- **From the spawn, in all four directions.** Is there something nice to see? Is there anything ugly?
- **Every place, at the height of a player.** A model that looks good close up can be a gray lump from ten steps away. Nothing floats, nothing is stuck in something else, nothing flickers. Flickering means two surfaces in the same spot: move one up by a quarter of a stud.
- **Every floor.** Let `./ro studio luau` drop a ray every 4 studs along each way and list where nothing is below.
- **Every wall and gap.** You cannot get stuck or get out.
- **A phone.** `./ro play` says how heavy the picture is. See [fast on phones](../3-check/craft-and-feel.md#3-phone-performance-budgets).

Then go on with [look and fix](../3-check/craft-and-feel.md).

*The order of this page, gray first and one finished corner before the rest, comes from [YorusDevs](https://youtu.be/uwIY2SN4zoI) and the [Roblox Asset Toolkit](https://github.com/djafar1/Roblox-Asset-Toolkit) by djafar1. Both are worth a look.*
