# Look and fix

**Open this when** something is built and works, before you show it to anybody.
**Done when** three rounds are behind you, the last one found nothing big, and the picture could stand on the game's page.

The first version of anything looks rough. What makes a game look good is looking at it again.

The person said it looks bad? Show them your newest picture and ask: "What bothers you most?" That is the first of the three things below.

## One round

1. `./ro play` and open every picture. Also see the middle and the end of the game: write `project/saves/middle.json` and `late.json` (what a player has by then, such as `{"coins": 5000}`), then `./ro play --save middle --save late`. Take more where they matter: `./ro studio shot --camera X Y Z --look X Y Z`. Write the numbers down, so the next picture is from the same spot.
2. [Find a good example](../1-idea/study.md) and put the two next to each other. Where does yours look worse? Be honest and exact: "the ground is one flat green", not "could be nicer".
3. Write down the three worst things. Fix those three and leave the rest.
4. Take the same pictures again and compare. Better? Next round. Not better? Undo it.

Look at it the way a player does: at the size of a phone, from where they stand.

## What to look for

| You see | Do this |
| --- | --- |
| One big flat color | Break it up: a path, patches, grass, small stones |
| Everything is equally colorful | Calm the background, keep the bright color for things you can use |
| It looks flat | Lower the sun a little, let things cast shadows, make near things darker and far things lighter |
| Too dark, or a gray fog | Start with `core.look.set("sunny")` |
| Things look like they were dropped anywhere | Groups of three to five, turned a little, different in size |
| Boxes that look like boxes, people made of blocks | Replace them with made [models](../2-build/models.md). More parts do not help. `./ro play` counts this |
| Two styles in one picture | Choose one and change the other |
| Something floats or flickers | Put it on the ground. Move surfaces a quarter of a stud apart |
| Text you have to search for | Bigger, with a dark edge, and less of it. See [signs](../2-build/signs.md) |
| Empty | Something that moves: water, birds, a flag, a creature |
| The screen is full | Take things off until only what matters is left |

## Moving things

Record five seconds of the most important moment: `./ro studio video --seconds 5`. Things should start fast and end softly. Nothing stops dead, nothing jumps to its place, and feet do not slide.

## Learn what this person likes

Keep two folders, `my-games/<game>/media/yes` and `my-games/<game>/media/no`. When they say something about a picture, put it in one of them, with their words as its name: `too-dark.png`. Compare everything new with both before you show it. Then they never have to say the same thing twice.

Not sure what they want? Show two or three pictures and ask "Which one?" That is easier to answer than "Do you like it?"

## Let fresh eyes judge

You stop seeing the mistakes in your own work, and a test that passed never says that something looks good. Give a fresh agent the two folders and the new pictures:

> You did not make these. For each new picture say in one line: pass or fail, which yes or no it is closest to, and the one change that would help most. Do not praise.

Before that, take one picture out of the no folder and mix it in with the new ones. Do not say so. If that one passes, the whole answer is worth nothing.

## The words on the screen

Read each one aloud. Would a ten-year-old know what to do? Shorten it once more.

## When you are stuck

After two rounds without getting better, the idea is the problem and not the details. Build that one thing new in a different way, for example smaller, with fewer parts.

**Next:** let somebody else judge: [pretend players](players.md), and [does it feel good?](feel.md)
