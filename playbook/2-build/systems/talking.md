# Talking

**Open this when** somebody in the game has something to say: a shopkeeper, a guide, a story with choices.
**Done when** every line can be reached, each one fits on a phone, and walking away ends the talk.

## Look at

- **Bee Swarm Simulator:** every bear needs something, so every talk leads to something to do.
- **Lucy Says!:** one voice and one rule carry the whole game.
- **Piggy:** one chapter has a bad, a good and a true ending. What you do counts.

## The server makes sure

- It knows who is talking with whom, and at which line. The device sends two numbers: the line it answers, and the answer.
- An answer counts when it belongs to this line and was shown to this player.
- What an answer needs is checked again when it is given.
- Walking away, dying or leaving ends the talk.
- A present comes once.

**In the save:** what happened, such as `met = { baker = true }`. Where a talk stopped is not saved.

## Build it

The lines stay in `src/server/Game`, so nobody can read the end of the story first.

```lua
-- A line is what they say, and then the answers: the words, and the line that comes next.
local BAKER = {
	hello = { "Did you find my flour?", { "Here it is", "thanks", needs = "flour" }, { "Not yet", "bye" } },
	thanks = { "Wonderful! Take this bread.", gift = "bread" },
	bye = { "Come back soon." },
}

for name, line in BAKER do
	for index = 2, #line do
		local goal = line[index][2]
		assert(BAKER[goal], `the line "{name}" of the baker leads to "{goal}", and there is no such line`)
	end
end
```

A `ProximityPrompt` on the [character](../characters.md#somebody-to-talk-to) begins it. Measure with `core.near`, then send a line: `core.tell(session, "line", { turn = 1, who = "Baker", text = text, answers = answers })`. The device shows it in `ui.place("bottom")`, with a button for each answer. Twice a second, `tick` looks if they are still near.

## Numbers to start with

It begins within 10 studs and ends beyond 16. Two answers are good, four are the most a phone can show. One or two short sentences in a line.

## What goes wrong

- **A double tap answered the next question too.** Give every line that is sent a new number, `turn`. An answer to an old one does nothing.
- **A line leads nowhere, and the talk hangs.** The loop above finds that before a player does.
- **A wrong entry did nothing, and nobody noticed.** Somebody wrote a list where one word belongs. Check the whole table at the start and stop with a sentence.
- **The present comes every time.** Mark it in the save first.
- **Two players talk with the same baker** and get each other's lines. Keep the place in `session.temp`.

## Test it

- A small loop goes through every answer of every line.
- The same answer twice, one that was not shown, number 99, an answer before any talk: nothing.
- Begin from far away. Walk away in the middle.
- The present, then leave and come back: no second one.
