# Videos for TikTok, Shorts and Reels

**Open this when** the game is fun and needs free players.
**Done when** three short upright videos are finished and the first is posted with its own share link or code.

**Real in-game gameplay clips come FIRST.** They are free, prove the game is real, and never trigger disappointment when players join. Add optional 3D blocky-story hooks (`./ro video story.json --style comic-block`) after you have real clips.

## 1. Before posting

- **Always get the person's yes before posting.**
- **Privacy:** Hide the Roblox chat box before recording. No faces, real names, schools, or other players' handles.
- **Honesty:** Show only what is really in the game. Write `"game money"` next to large in-game sums (TikTok has mistakenly flagged big numbers as scams).

## 2. Real gameplay clip (10–20 seconds, upright)

Record 3–4 short clips with `./ro studio video --seconds 10`, Windows **Win+Alt+R**, or Roblox **Captures**. Put `.mp4` files in `my-games/<game>/media/`.

Write `hill.json`:
```json
{
  "shots": [
    { "clip": "roll.mp4", "at": 6, "seconds": 2, "say": "I planted it on a hill" },
    { "clip": "plant.mp4", "at": 0, "seconds": 2.5, "say": "It looked so nice" },
    { "clip": "roll.mp4", "at": 8, "seconds": 5, "say": "Then it was ripe" }
  ]
}
```

- **Best moment in the first 2 seconds.** No logo, no intro, no menu.
- Cut walking. 1–3s per shot, <=5 words on screen at once (most watch muted).
- Options: `"focus": 0` (left) / `1` (right), `"fit": "whole"`, `"sound": "song.mp3"`, `"game_sound": false`, `"end"` + `"picture"`.

```sh
./ro video hill.json
```

Inspect the generated frame strip: readable text, clear of TikTok side/bottom UI. Ask a fresh reviewer what the player does in the game — if it cannot tell, replace shot 1.

## 3. Five repeatable video ideas

| Idea | Opening 2 seconds |
| --- | --- |
| **Bad idea / funny fail** | `"I put all my lemons on the steep cliff."` |
| **Before / after** | Minute 1 starter vs max upgraded base |
| **Challenge** | `"Can I win using only the worst tool?"` |
| **Secret / rare moment** | `"1 in 50 drop happened on camera."` |
| **Player comment reply** | Answer a real question from comments |

## 4. Optional: 3D blocky-story hook (Blender EEVEE)

For a told story (30–60s) that ends with 8 seconds of real gameplay, add `"style"` to your JSON plan (`storybook-knit`, `vinyl-toy`, or `comic-block`) or override via:

```sh
./ro video story.json --look
./ro video story.json --style comic-block
```

Setting a Blender `"style"` enables `"captions": "story"` (`*word*` lime green, `!word!` danger red, `?word?` warm gold — tags stripped before TTS). Always end the story with real `.mp4` gameplay clips matching what the story promised. Preview the storyboard with `--look` first.

## 5. Posting & disclosures

```sh
./ro post hill.mp4 --text "I planted it on a hill. Lemon Hill on Roblox #roblox #lemonhill"
```

First run `./ro post --sign-in` so the person signs in once. `--on` targets specific platforms; `--kids` marks child-directed content. Review preview screenshots, then re-run with `--yes` after approval.

- **Track which video brought players:** Create a share link per video (`./ro clicks share-links`) or a unique gift code (`core.log("code", session, "HILL")`).
- **TikTok commercial-content disclosure:** Promoting your own game counts as advertising. `./ro post` enables **Disclose commercial content -> Your brand** (or tells you if it could not).
- **AI disclosure:** Realistic AI voices/visuals need the platform's AI label. In doubt, have the person switch on **AI-generated content** under **Show more** in the browser before `--yes`.
- **Music:** Use only platform-cleared commercial audio or CC0 tracks (e.g. `kenney.nl`, `opengameart.org`).

## 6. Wide video for the Roblox game page itself

10–30s of unedited wide real gameplay (`.mp4`/`.mov`, 6–60s, <30 MB). No voiceover, no lyrics, no promo text. Upload via Creator Hub -> **Configurations -> Places -> Videos** (3 tries/month, rejections count).
