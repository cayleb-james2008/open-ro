# Short story videos

**Open this when** the person wants a story for TikTok, Shorts or Reels.
**Done when** a story of 30 to 60 seconds is finished, somebody who never saw the game understands it, and the person watched it to the end.

A fast voice tells about a place with one strange rule. Roblox characters act it out, and the last seconds are the real game. Look at [these](https://youtube.com/shorts/NrnMMKJuis4) [three](https://youtube.com/shorts/erl_V_OMVUs) [videos](https://youtube.com/shorts/A_x9mHo0kfE) first: 6 to 8 million views each in December 2026. You write it, film it and cut it. The person says yes to the story and to the video. All of it is free.

## 1. The story

The place, the creature and the thing everybody wants are really in the game.

| When | What happens | For example |
| --- | --- | --- |
| First 3 seconds | The place and its rule | "On this hill you never pick the last lemon." |
| Until 10% | Who tells it, and what breaking the rule costs | "The hill kept my uncle's boots." |
| Until 30% | Ordinary days with the rule | "We count them at breakfast." |
| Until 70% | Somebody does not believe it, and it gets worse step by step | "She left three. Then two." |
| 75% | Quiet, then one picture that changes everything | "The lemon opened its eye." |
| Until 95% | It comes for the one who tells it | "It followed me home." |
| The end | The first sentence, with a new meaning. Kind is stronger than cruel | "Never pick the last one. It is an egg." |

- Every sentence is one shot, 4 to 12 words. 100 words take about 25 seconds.
- Scary is fine, blood and killing are not.
- Three ideas first, one sentence each. The person picks one and reads the finished text before you film.

## 2. The plan

Save it as `media/last-lemon.json` in the game's folder:

```json
{
  "voice": "young-man", "speed": 1.2,
  "cast": {
    "sam": { "hair": "messy brown", "shirt": "plaid" },
    "mia": { "skin": "brown", "hair": "puffs", "shirt": "yellow", "pants": "navy" }
  },
  "shots": [
    { "say": "On this hill you never pick the *last* lemon.",
      "scene": { "in": "field", "light": "sunset",
        "who": [{ "is": "sam", "at": [3, 2], "does": "point", "faces": "tree" }],
        "things": [{ "is": "tree-round", "name": "tree", "at": [-3, 6], "high": 11 }],
        "camera": { "shot": "full", "on": ["sam", "tree"] } } },
    { "say": "Mia loves lemonade.",
      "scene": { "in": "field", "light": "sunset",
        "who": [{ "is": "mia", "does": "cheer", "face": "happy" }],
        "camera": { "shot": "half" } } },
    { "clip": "play.mp4", "at": 3, "seconds": 4 }
  ],
  "end": "Lemon Hill", "picture": "wide.png"
}
```

A shot is as long as its sentence. Add `"style"` (`"storybook-knit"`, `"vinyl-toy"`, or `"comic-block"`) to render 3D blocky-character shorts directly in Blender without opening Studio; omitting `"style"` keeps the default `"studio"` stage. Setting a Blender `"style"` automatically enables `"captions": "story"`:

- `*word*` makes a word **ALL CAPS lime green** stacked underneath the beat (2-4 words at a time, centered at `Y ~ 1320`).
- `!word!` makes a word **ALL CAPS danger red**.
- `?word?` makes a word **ALL CAPS warm gold**.

Paired tags are stripped before the voice reads the line so normal sentence punctuation stays natural. Override a plan's style at any time with `./ro video story.json --style comic-block`.

`"seconds": 0.6` without words is a pause.

### Three blocky 3D styles (Blender EEVEE)

| Style | Look |
| --- | --- |
| `storybook-knit` | Soft beveled R6 (`0.08`), procedural knit/corduroy/wood bump, warm pastel daylight GI, subtle subsurface skin, 3D rounded nose, dreamy indigo night lanterns |
| `vinyl-toy` | Crisper R6 bevels (`0.03`), glossy-satin ABS plastic with clearcoat, punchy saturated colors, stronger 3-point studio key and cool/warm rim |
| `comic-block` | Classic R6 bevels (`0.04`), 3-band cel shading with warm contrast, crisp dark ink outlines around characters and hero props |

## 3. What a scene can have

Places are `[to the right, away from the camera]` in studs. A person is 5.5 high.

| | |
| --- | --- |
| `in` | `street`, `field`, `room`, `spotlight`, or a model from the game's `assets` folder. The game's own place is best |
| `light` | `sunny`, `sunset`, `night`, `spooky`, `winter`, `candy`, `underwater`, `space` |
| `weather` | `snow`, `rain`, `leaves`, `fireflies` |
| `cast` | `skin`, `hair`, `shirt`, `pants`, `hat`, `wears` (`scarf`, `gem`, `cape`), `eyes`, `glow`, `high` |
| `does` | `walk`, `run` and `carry` with `to`, `point`, `hold`, `wave`, `cheer`, `jump`, `dance`, `sneak`, `fall`, `lie`, `sit`, `shake` |
| `face` | `smile`, `happy`, `sad`, `cry`, `scared`, `shock`, `angry`, `determined`, `evil`, `asleep`. `"talks": true` moves the mouth |
| `things` | `chest`, `crate`, `crystal`, `gate`, `sign`, `bench`, `bush`, `fence`, `flowers`, `rocks`, `small-house`, `street-lamp`, `tree-pine`, `tree-round`, a model from the game's `assets` folder, or `"image"` with the number of a picture. `high` is its size. `does`: `drop`, `float`, `grow`, `open`, `shake`, `spin`. `"held": "sam"` puts it in Sam's hand, or in both arms when Sam does `carry` |
| `effects` | `sparkles`, `rays`, `bang`, `smoke`, each `on` somebody |
| `camera` | `shot`: `wide`, `full`, `half`, `close`. `height`: `eye`, `low`, `high`, `top`. `moves`: `in`, `out`, `up`, `around`, `slide`, `shake`, `still`. `from`: degrees to the side |

A wrong name costs nothing: the command says which ones there are.

Film it like a cartoon: one thing in each picture. Far, near, far again. A face when somebody feels something. From below when something is big. The same clothes in every shot, so that everybody is known at once.

## 4. Look first, then film

```sh
./ro video last-lemon.json --look
```

This makes one picture with the beginning, middle and end of every shot. Open it. Is a head cut off? Does somebody stand inside a wall? Could you follow the story without the words? Change the plan until it is right.

```sh
./ro video last-lemon.json
```

This films it. One second of video takes about 20 seconds, so start it in the background. If it stops, run it again: it goes on where it was. After a change only the changed shots are filmed again. Leave Studio's window open.

## 5. The real game

The story brings people in, and the game has to be what they saw. So the last 8 seconds before the card are real play: two or three clips of the very thing the story was about, without words. Never act out a game that does not exist. How to record: [videos](videos.md).

## 6. Sound

A step, a knock, a bang makes a scene real: `"hear": [{ "file": "door.ogg", "from": 0.4 }]` in the shot. `"sound": "bells.mp3"` next to `"shots"` is a quiet song under everything. Take only files that are free for everything (CC0), for example the sound packs on [kenney.nl](https://kenney.nl/assets/category:Audio) or CC0 music on [opengameart.org](https://opengameart.org). Write in `notes.md` where each one is from.

## 7. Before the person sees it

Open `last-lemon-look.png`, a frame of every second. Put it next to the frames of a video that worked and compare one thing at a time: how dark the sky is, whether the light comes from lamps and windows, whether faces are warm and big, and whether any word covers a face. Then give it to a fresh agent: "What happens here? What looks wrong?" Fix what it finds. Usual mistakes: a word over a face, two shots that look the same, a joke nobody gets without knowing the game.

[Post it](videos.md) when the person says yes.
