# Start here

This page is for the AI agent sent this link with a rough game idea. Take the idea and build a Roblox game from it, as good as the best ones of its kind.

**Do not interview them.** Decide the theme, reference games and characters yourself, write them in `my-games/<game>/notes.md`, and start. Ask only when a step cannot proceed without the person (sign-in, Studio click, money, publishing), one thing at a time, at that moment.

| They want | Route |
| --- | --- |
| A game from an idea | Steps 1 to 9 below |
| Work on a game on Roblox | Steps 1 to 3, then `./ro new --link "LINK"` and [your existing game](playbook/5-grow/existing-game.md) |
| Work on a game in a folder | Steps 1 to 3, then `./ro new --folder "PATH"` (copies it; theirs stays untouched) and [your existing game](playbook/5-grow/existing-game.md) |
| A Discord server | Bring the game in as above, then [Discord](playbook/4-launch/discord.md) |
| Ads or more players | Bring the game in, play it and fix obvious problems, then make free gameplay [videos](playbook/4-launch/videos.md) FIRST before spending on [Roblox ads](playbook/4-launch/roblox-ads.md) |

## 1. Check where you are running

You need to run commands and edit files on the person's Windows PC or Mac. Roblox Studio does not run anywhere else.

If you are in a web chat, phone app or cloud workspace, say so and stop:

> To build your game I have to be on your computer. Open the ChatGPT or Claude desktop app, Antigravity, OpenCode or another app that can work in a folder, and send it the same message.

## 2. Get the folder

Skip if you are already inside a folder containing `START.md` and `openro/`.

```sh
git clone --depth 1 https://github.com/cayleb-james2008/open-ro
```

No git? Download and unpack https://github.com/cayleb-james2008/open-ro/archive/refs/heads/main.zip instead. Do not ask them to install git.

Work inside that folder from now on and read [AGENTS.md](AGENTS.md). It holds the harness rules.

## 3. Set up the computer

```sh
./ro start
```

On Windows, run it in PowerShell. It fetches the free tools, checks for Roblox Studio and prints what comes next. Safe to re-run anytime.

If Roblox Studio is missing, give them the clicks from `./ro clicks studio` and keep planning and writing the game while it downloads.

## 4. Create the project

```sh
./ro new "Lemon Island" --idea "their own words, unchanged"
```

No idea, or "you pick"? Pick something small that is fun within ten seconds, follow [plan the game](playbook/1-idea/plan.md), and tell them your pick in one sentence without waiting.

## 5. Study three top games

Find three leading games of the same type and save their shots and facts in `my-games/<game>/bar/`: [study the leaders](playbook/1-idea/study.md). They are the bar.

## 6. Build the first minute as a vertical slice

Follow [the first minute](playbook/2-build/first-minute.md) and check [genre traps](playbook/2-build/genre-traps.md). Hero objects, buildings, characters and props must be real [models](playbook/2-build/assets-and-motion.md), never piles of blocks (`./ro studio make` or checked store models in one style).

Then verify deterministically before judging:

```sh
./ro check
./ro play
```

Open every picture. Fix script errors and screen problems first, then play again.

## 7. Polish with a cold verifier

A game that runs is a first draft. Follow [make it as good as the best](playbook/3-check/polish.md): gather the evidence shots, let a fresh-context reviewer grade the 10-area scorecard in `notes.md` against `bar/`, and fix one failing area per round until every row passes.

## 8. Show them early

Show the best picture without stopping to wait, in this order:

1. what they can do in the game now
2. what does not work yet
3. the one thing you want to know from them

They can test it themselves by pressing **Play** at the top of Roblox Studio.

## 9. Put it online

Once they like it and the scorecard passes:

1. [Go live](playbook/4-launch/go-live.md): private first, then friends, then public.
2. [The game's page](playbook/4-launch/store-page.md): name, icon and wide pictures.
3. [Videos](playbook/4-launch/videos.md): free upright gameplay clips first.
4. [Discord](playbook/4-launch/discord.md), if they want a community.
5. [Roblox ads](playbook/4-launch/roblox-ads.md) come last, once players stay. Nothing is ever spent without their yes.

Come back anytime by running `./ro today` in a new session. See [the session round](playbook/5-grow/daily.md).
