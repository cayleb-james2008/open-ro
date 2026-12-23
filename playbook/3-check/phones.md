# Fast on phones

**Open this when** you add a lot to the world, or somebody says it lags.
**Done when** the fullest place in the game stays under the numbers below after ten minutes too, and every window fits a small screen.

Most players have a phone, and often an old one: about two of three are on Android, most of them with [4 GB of memory or less](https://create.roblox.com/docs/performance-optimization/test-on-hardware). A game that stutters or closes by itself is left at once.

## The numbers

`./ro play` prints them for the first picture. For any other place, walk there and run `./ro studio weight`.

| In one picture | Aim for | Too much |
| --- | --- | --- |
| Triangles | under 500,000 | over 1,000,000 |
| Draw calls, which is how many separate things are drawn | under 500 | over 1,000 |

Roblox names the right side as the limit of a weaker device in [its own example](https://create.roblox.com/docs/performance-optimization/design).

Measure at the fullest place and the busiest moment: every plot built, every pet out. Write the spot and the numbers in `notes.md`, and measure there again after every big change.

## Every window on a small screen

Look at every window, shop and message at 667 x 375 and at 844 x 390: nothing cut off, nothing covered. Start with `./ro play --view small-phone --view phone --view computer`; `./ro play` measures the first screen only, so open the others yourself: [screens](../2-build/screens.md).

## On a real phone

Studio runs on a strong computer, so "it is smooth here" proves nothing. Ask the person to try it once on the oldest phone in the house:

1. Open the game on the phone, then the Roblox menu, **Settings**, and turn on **Performance Stats**.
2. Go to the fullest place and play for five minutes. A phone gets slower when it gets warm.
3. Tell you the number called FPS, at the start and at the end.

30 or more is fine. No old phone? Say that this was not tested.

## Too heavy? In this order

1. **Use the same thing again.** Fifty copies of one tree are drawn together. Fifty different trees are drawn fifty times.
2. **Swap the heaviest models** for lighter ones, or make them again with fewer triangles.
3. **Fewer see-through things.** Leaves, glass and smoke in front of each other cost the most. Fully visible or fully invisible is cheap.
4. **Fewer lights with shadows.** One sun is enough. Lamps glow without a shadow.
5. **Small things without shadow and without collision:** `CastShadow = false`, `CanCollide = false`.
6. **Fewer effects at once,** and none far away. Make each one once and use it again, instead of a new one for every coin.
7. **Smaller pictures.** 512 by 512 is enough for almost everything, and 256 for an icon.

Change one thing at a time and measure again from the same spot.

Everything that does not move is anchored. Streaming stays on, so far places are only loaded when somebody comes near. That means code on the player's side has to wait for a thing with `WaitForChild`.

## Slow after a while?

Then something is made and never cleaned up. Usual suspects: parts that are never destroyed, a connection that is made again each round, a closed window that goes on drawing a 3D picture, a list that keeps players who left. Roblox does [not clean up after them](https://create.roblox.com/docs/performance-optimization/improve#script-memory-usage): do it in the game's `left`. Play for ten minutes and compare `./ro studio weight` at the start and at the end.

## Slow for everybody at once?

Then the server is busy. Do not look at every player and every creature sixty times a second: ten times is plenty. Move many creatures on the players' devices and let the server decide only what counts. Send only what changed, never the whole list in every frame.

## Slow to start?

What a player does not need at the door comes later: other islands, big models. Keep them in `ServerStorage`. Everything in `ReplicatedStorage` is loaded [before anybody can move](https://create.roblox.com/docs/performance-optimization/improve#load-times).
