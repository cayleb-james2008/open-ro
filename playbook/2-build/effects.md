# Effects and sound

**Open this when** the game feels flat, or you add anything a player does more than once.
**Done when** every action has an answer you can see and hear, and big moments feel bigger than small ones.

## Everything answers

A player should see and hear an answer within a tenth of a second. Match its size to the moment, so the big ones stay special.

| Moment | What happens |
| --- | --- |
| Press a button | It moves down a little and clicks |
| Pick something up | Pop, a few bright bits, a number floats up, a short sound |
| Buy, level up | A bigger burst, a rising sound, the counter counts up |
| Win, find something rare | A tenth of a second of stillness, then light, a big burst, a banner and a fanfare |
| Lose, too expensive | A low, soft sound and a word that says why. Never a harsh buzz |

```lua
core.onTell("picked", function(data)
	core.effects.pop(data.lemon)
	core.effects.burst(data.lemon, { color = "gold", count = 12 })
	core.effects.floatUp(data.lemon, "+5", { color = "gold" })
	core.sounds.play("coins", { at = data.lemon, speed = 0.95 + math.random() * 0.1 })
end)
```

Changing the speed a little each time keeps a sound from getting annoying. In a streak, let it rise a bit with every hit.

## How long it takes

No number, bar or window jumps to its new state. For movement of your own, start with these:

| What | How |
| --- | --- |
| A number goes up | It grows to 1.16 times its size and back, all in 0.2 seconds |
| A bar fills | 0.2 seconds, fast at first and soft at the end |
| Health goes down | The bar drops at once. A pale one behind it follows in 0.35 seconds, so you see how much it was |
| A heavy hit | Everything stands still for 0.05 seconds, then the shake |

## Find sounds and music

```sh
./ro find sound wooden door open
./ro find music calm --shortest 60
```

These come from Roblox and its licensed partners, so any Roblox game may use them. Put the number in `GameConfig.sounds`. You cannot hear them: choose by name and length, then ask the person to listen once.

- Different actions sound different. One click for everything is as good as silence.
- Music is quieter than everything else and has a pause between songs. A place has its own background: birds, waves, wind.
- A player can always turn music and sounds down in the settings.
- They want a known song? Roblox checks every upload for songs it knows. One that gets through can go silent later, and the account can get a warning. Say so once, then it is their choice.
- A sound from another account or a group is silent until its owner [allows this game to use it](https://create.roblox.com/docs/projects/assets/privacy).

## Is the sound there?

1. Write a list in `notes.md`: every action and every big moment, and the sound it makes. Add music and the background of each place.
2. No empty line, and no two different moments with the same sound.
3. Watch a video of one top game of the type and add any moment they sound out that you leave silent.
4. Ask the person to play two minutes with sound on: "Is anything missing, annoying or too loud?" That is the pass test, because you cannot hear.

## Light and mood

`core.look.set("sunset", 5)` changes the light and the sky in five seconds. Use it when something changes in the game: night falls, a boss comes, somebody wins. Bright and sunny is the best start for most games.

## Hold back

- Nothing covers the screen for longer than a second while somebody is playing.
- A long show can be skipped, and plays only for something rare.
- Never flash more than three times a second: it can make people ill. `core.effects` respects the reduced motion setting, and yours has to as well.
- Phones: a few effects at once, not thirty. See [fast on phones](../3-check/craft-and-feel.md#3-phone-performance-budgets).

## When you write your own

- `Emit` on a `ParticleEmitter` made a moment ago often shows nothing (seen in Studio in December 2026). Make a few at the start and move them around, as `core.effects.burst` does.
- Move things on the player's device. The same movement from the server [stutters](https://create.roblox.com/docs/performance-optimization/improve#networking-and-replication).
- A `Highlight` shines through walls unless its `DepthMode` is `Occluded`. Only [255 at once](https://create.roblox.com/docs/reference/engine/classes/Highlight) are shown, and switched off ones count too.
- Stop the old movement before the next one starts on the same thing, and go back to its first size. Otherwise it grows with every press.

## Check it

A still picture cannot show feel. Record the moment in the game with `./ro studio video --seconds 5` or take three pictures quickly after each other. Could a stranger tell what just happened? More in [does it feel good?](../3-check/craft-and-feel.md#2-feel-check-one-press-two-pictures)
