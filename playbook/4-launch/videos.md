# Videos for TikTok, Shorts and Reels

**Open this when** the game is fun and hardly anybody knows it.
**Done when** three short videos are finished, and the first one is posted, with a link of its own.

A video costs nothing and shows what a picture cannot.

## Before the first one

- You make each video and prepare the post. **It only goes out after the person's yes.**
- **Under 13:** a parent posts. **13 to 15:** YouTube Shorts. TikTok does not recommend their videos to strangers, and Instagram keeps their account private until a parent changes it. **16 or older:** all three.
- Nothing private in the picture: no face, no real name, no school, no names of other players, no chat.
- Only what is in the game, and only numbers the game really showed.

## One idea in one sentence

"I planted a lemon tree at the top of the hill. Bad idea." If it does not fit in one sentence, it is two videos. Ten kinds, each with its first two seconds: [what to film](video-ideas.md). A told story with a voice: [short story videos](stories.md).

## Make it

**1. Record real play.** Three or four clips of ten seconds. Play well, or fail in a funny way.

```sh
./ro studio start
./ro studio video --seconds 10
```

It can also be a screen recording by the person, or Roblox's own recorder: the Roblox menu while playing, then **Captures**. Put the files in `my-games/<game>/media/`.

**2. Write the plan.** Save it next to the clips as `hill.json`:

```json
{
  "shots": [
    { "clip": "roll.mp4", "at": 6, "seconds": 2, "say": "I planted it on a hill" },
    { "clip": "plant.mp4", "at": 0, "seconds": 2.5, "say": "It looked so nice" },
    { "clip": "roll.mp4", "at": 8, "seconds": 5, "say": "Then it was ripe" }
  ]
}
```

- The best moment comes first, not last. People decide in the first two seconds. No name, no logo and no menu before it.
- Every shot shows something new, for one to three seconds. Only the big moment may last longer. Cut out the walking.
- Five words at a time. Most people watch without sound.
- 10 to 20 seconds together.
- A wide clip loses its left and right side. `"focus": 0` keeps the left, `1` the right, and `"fit": "whole"` shows all of it, smaller.
- For the whole video, next to `"shots"`: `"sound"` is a song under it, `"game_sound": false` turns the clips silent. `"end"` with `"picture"` adds a last card with the game's name on its wide picture.

**3. Put it together and look at it.**

```sh
./ro video hill.json
```

Open the picture it makes, with a frame of every second. Can you read every word? Are the words clear of the edges, where TikTok puts its buttons? Then show it to a fresh agent and ask what you do in this game. If it cannot say, change the first shot.

## Post it

```sh
./ro post hill.mp4 --text "I planted it on a hill. Lemon Hill on Roblox #roblox #lemonhill"
```

It fills in everything on TikTok, YouTube and Instagram, and takes a picture of each. Show them. After a yes, the same command with `--yes`. The first time, `./ro post --sign-in` opens a window where the person signs in. From 13 to 15 it uses YouTube only, unless you name another site with `--on`. Made for children: `--kids`.

- The text: one sentence and the exact name of the game, because people search for it on Roblox. Two or three hashtags.
- One link for each video shows later which one brought players: `./ro clicks share-links`. It goes in their profile. TikTok gives small accounts no place for it. Then use a [gift code](../2-build/systems/tasks.md) for each video, counted with `core.log("code", session, "HILL")`.
- TikTok wants to know that it is advertising for their own game. `./ro post` turns that switch on, or says that it could not. Without it TikTok can stop recommending the video. The label itself costs no views, TikTok says.
- Something an AI made that looks or sounds real needs the app's AI label. Clips from the game and Roblox characters do not look real. The rule does not say if the computer voice alone counts, so in doubt the person turns it on. `./ro post` cannot set TikTok's label. Before the yes, the person opens **Show more** in the browser window and switches on **AI-generated content**. The window stays as they leave it, and `--yes` posts it like that.
- A song has to be free for advertising, like the ones in the app's own list for that.
- Answer the first comments. A question there is the idea for the next video.

TikTok has taken game money for real money: one maker lost several videos as "frauds and scams", then the account. Next to big sums, write "game money".

## Then again

Two or three a week, always with one thing changed. Write in `notes.md` what each one was about, how many watched it and how many came to play.

When one takes off, stay with the game for two days. Play its first five minutes on a phone, and fix at once what stops people.

## The wide video for Roblox itself

Roblox plays one video of a game on its start page, and first on the game's own page. In Roblox's test in June 2026 two games got 30% and 41% more plays from the start page with one.

- 10 to 30 seconds of real play out of `./ro studio video`, wide as it is. The best thing in the first three seconds, then what you do most.
- No voice, no song with words, no advertising text, nothing prettier than the game.
- The person uploads it: on [their games](https://create.roblox.com/dashboard/creations) the game, **Configurations**, **Places**, the place, **Videos**. Three tries a month, and a refused one counts. In December 2026 it had to be mp4 or mov, 6 to 60 seconds and under 30 MB.