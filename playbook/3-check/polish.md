# Make it as good as the best

**Open this when** the game runs, before you call it finished or put it online, and whenever somebody asks "what now?".
**Done when** every line of the score table is a pass, and a fresh agent that built none of it agrees.

A game that runs is a first draft. This page is the work between that and a game people choose over the best ones of its kind. Do it by yourself, round after round, without asking the person anything technical.

## First the base

Before you make anything prettier, go through [is it ready?](ready.md). A no there is the next thing you do. Also write down everything you know is wrong. "Nothing" only counts when you looked for it.

## Score it against the best

[Find three top games](../1-idea/study.md) of the same type first. Then give a fresh agent your pictures and theirs, and fill this table in `notes.md`. Each line is **pass** (as good as the weakest of the three or better, with proof) or **not yet**. "Cannot tell" is not yet.

| Area | Compare | It passes when |
| --- | --- | --- |
| [Main action](../1-idea/core-loop.md) | What you do over and over | It has two of skill, choice, risk, surprise, growth or other people, and the twentieth time still answers well |
| [First minute](../2-build/first-minute.md) | Seconds to the first reward and the first purchase | Yours are no later than theirs |
| [Coming back](../1-idea/core-loop.md#coming-back) | What waits the next day | A save from yesterday shows something grown, new or half finished on the first screen |
| [Together](../1-idea/core-loop.md#together) | What two players do with each other | With two players there is something better than alone, and inviting a friend is one press |
| [Look](look.md) | The same three moments side by side | A fresh agent cannot name a big difference that is not a matter of taste |
| [Sound](../2-build/effects.md#is-the-sound-there) | Which actions make a sound | Every action and big moment has its own, and the person listened once |
| [Feel](feel.md) | One press of the main action, on video | It answers within a tenth of a second, and big moments are bigger than small ones |
| [Phones](phones.md) | Both small screen sizes | Nothing cut off or covered, and the weight is under the limits |
| [Shop](../2-build/selling.md) | What they sell and when they show it | Three fair things, nothing in the first minute, the game is whole without paying |
| [Icon and pictures](../4-launch/store-page.md#would-somebody-pick-it) | Yours between theirs, small | It passes the [would somebody pick it](../4-launch/store-page.md#would-somebody-pick-it) test |

Then work on the lines that say not yet, one change at a time, as below. Start with the main action and the first minute: nothing else saves a dull one. After each round, fill the table again with a **new** fresh agent, and keep the old table so you can see movement.

## Before asking a fresh judge

Gather this evidence first so every row can be graded honestly instead of "cannot tell":

- **Screens and saves:** `./ro play --view small-phone --view phone --view computer --save middle --save late --save yesterday` (confirm returning-player growth or the Welcome Back banner stays visible after the 6s settle).
- **Main action and feel:** `./ro studio video --seconds 5` while performing the main action via `walk`/`press`/`click` (if Studio video returns no file, take a rapid 3–5 shot action sequence showing particles, floating reward text, and state change), plus measured `first reward (s)` and `first purchase (s)` in `notes.md` beside the three `bar/` games.
- **Together:** `./ro play --players 2` verifying per-player plots or roles, a 1-tap Invite Friend button, and a visible multiplayer bonus on the HUD.
- **Store pictures:** `./ro studio shot --clean` for a HUD-free wide thumbnail and clean icon composition, placed small beside `bar/look.png`.
- **Shop (pre-publish):** 3 fair items in `GameConfig.shop`, passing offline shop tests, zero popups in the first minute, and the whole game playable without paying (live prices load once `ProductIds` are created on Roblox).

A line still not yet after three rounds: change the approach, not the details. If it truly cannot pass, for example because nobody can listen to it, write why and tell the person in plain words. Never mark it pass.

Tell the person what is better and show pictures. Nobody can promise how many players will come, so do not.

## Collect ideas

Write them in `notes.md`. They come from the [questions about feel](feel.md), from [pretend players](players.md), from the [numbers](../5-grow/numbers.md), from what the person said, and from [your references](../1-idea/study.md).

An idea says what you can see. "Their shop has a picture of each thing, ours has only words" is one. "Make the shop cooler" is not.

## Choose one

Give each idea four marks from 1 to 5:

| | 1 | 5 |
| --- | --- | --- |
| Players: how many meet it? | A few, late | Everybody, in the first minute |
| Gain: how much better is it then? | Hardly anybody notices | They stay instead of leaving |
| Work | Small | Days |
| Danger: what can break? | Nothing | Saves or payments |

And one for how you know it: 1 when real players showed it, 0.8 when you saw it in the game yourself, 0.6 when a pretend player said it, 0.4 when it is a guess.

A broken promise comes first, without marks: what a video, a button or a sign said has to be true.

For the rest: **players x gain x how you know it, divided by work + danger.** The highest is next.

- "On a phone the goal is hidden": 5 x 5 x 0.8 / (1 + 1) = 10
- "A golden pet": 2 x 3 x 0.4 / (3 + 1) = 0.6

This only sorts the list. If the result surprises you, look at the marks again.

## Make one change

1. Write down your guess first: "If the goal is at the top, new players buy the first tree 20 seconds sooner."
2. Change only that.
3. Look at it exactly as before: the same pictures, the same steps, the same seconds.
4. Better? Keep it. Not better? Take it out again and write down that it did not help. Then nobody tries it a second time.
5. Two rounds and still not close? Do not make a third in the same way. Choose another way, or the next idea.

Then sort the list again.

## After every three changes

Let a fresh agent look, one that built none of it. It gets the game, the list and the pictures, and not your summary. It goes through [is it ready?](ready.md) again and answers:

- Which change made a check pass, but no player will ever notice it?
- What was put off, such as "look at it on a phone later"? That comes first now.
- Was a test changed to fit the game, when the game should have been fixed?
- What got worse in the meantime?

## When to stop

Stop when all of this is true for the last version:

- every line of the score table is a pass, or you told the person why not
- every line of [is it ready?](ready.md) is a yes
- nothing is open that stops people from playing or loses their progress
- nothing was put off
- the best idea on the list is not worth its work

Then tell the person: "It is ready. These three things I would do later." From here on, ten real players teach you more than another week of work: [go live](../4-launch/go-live.md).
