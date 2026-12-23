# Start here

This page is for the AI agent that was sent this link with a rough game idea. Take the idea and build a Roblox game from it, as good as the best ones of its kind.

**Do not interview them.** Decide the theme, the games to measure against and the characters yourself (made-up ones, unless they asked for others), write it in the game's `notes.md` and start. Ask only when a step cannot go on without them: a sign-in, a click in Studio, money, publishing. Ask at that moment, one thing at a time.

| They want | Route |
| --- | --- |
| A game from an idea | All the steps below |
| Work on a game that is on Roblox | Steps 1 to 3, then `./ro new --link "LINK"` and [your existing game](playbook/5-grow/existing-game.md) |
| Work on a game in a folder on this computer | Steps 1 to 3, then `./ro new --folder "PATH"` (a copy; theirs stays as it is) and [your existing game](playbook/5-grow/existing-game.md) |
| A Discord server | Bring the game in as above, then [Discord](playbook/4-launch/discord.md) |
| Ads or more players | Bring the game in as above, then [Roblox ads](playbook/4-launch/roblox-ads.md). Read its part about money before you promise anything |

## 1. Check that you can do this from where you are

You need to run commands and change files on the person's own Windows PC or Mac. Roblox Studio does not run anywhere else.

If you are a web chat, a phone app or a cloud workspace, say so and stop here. Do not pretend. Tell them:

> To build your game I have to be on your computer. Get the ChatGPT or Claude app for computers, Antigravity, OpenCode or another app that can work in a folder, and send it the same message.

## 2. Get the folder

Skip this if you are already in a folder with `START.md` and `openro` in it.

Put it somewhere they can find again, such as `Documents/open-ro`:

```sh
git clone --depth 1 https://github.com/cayleb-james2008/open-ro
```

No git on this computer? Download and unpack https://github.com/cayleb-james2008/open-ro/archive/refs/heads/main.zip instead. Do not ask them to install git.

Work inside that folder from now on and read [AGENTS.md](AGENTS.md). It holds the rules.

## 3. Get the computer ready

```sh
./ro start
```

On Windows run it in PowerShell. It fetches the free tools, checks for Roblox Studio and prints what comes next. It is safe to run again at any time.

If Roblox Studio is missing, only the person can install it. Give them the steps from `./ro clicks studio`, then go on. You can plan and write the game while it downloads.

## 4. Take the idea and start

```sh
./ro new "Lemon Island" --idea "their own words, unchanged"
```

No idea, or "you pick"? Choose something small that is fun within ten seconds. Then follow [from idea to game](playbook/1-idea/idea.md) and tell them your pick in one sentence, without waiting for an answer.

## 5. Study the top games

Find three of the best games of the same type and write down what they do in their first minute, what brings players back and how they look: [study the leaders](playbook/1-idea/study.md). They are the bar.

## 6. Build the first minute

Follow [the first minute](playbook/2-build/first-minute.md). Every hero thing, building, character and prop is a made [model](playbook/2-build/models.md), not a pile of parts: make them with `./ro studio make` or take checked ones from the store, in one style. See it the way a player does:

```sh
./ro play
```

It plays the game on a phone screen and on a computer screen and brings back pictures, script errors and screen problems. Open every picture. Fix what is wrong and play again.

## 7. Make it as good as the best

A game that runs is a first draft. Follow [the quality loop](playbook/3-check/polish.md): compare with the three top games, change one thing, compare again, until every line passes.

## 8. Show them

Show them early and often, without stopping work to wait. Show the best picture and say, in this order:

1. what they can do in the game now
2. what does not work yet
3. the one thing you want to know from them

They can try it themselves: in Roblox Studio, press **Play** at the top.

## 9. Put it online

Do this when they like it and [the score table](playbook/3-check/polish.md#score-it-against-the-best) passes. Each step is short, and the guide tells you what to say.

1. [Go live](playbook/4-launch/go-live.md): private first, then friends, then everyone.
2. [The game's page](playbook/4-launch/store-page.md): name, icon and pictures.
3. [Discord](playbook/4-launch/discord.md), if they want it.
4. [Ads](playbook/4-launch/roblox-ads.md) come last, once players stay. Nothing is ever spent without their yes.

## 10. Come back by yourself

After the first time they play it, ask:

> Shall I look after the game every day, also when you are not here? Your computer has to be on, it uses some of your AI plan, and I may put small tested changes online by myself.

A yes means `./ro schedule`. From then on every round starts with `./ro today`. See [the daily round](playbook/5-grow/daily.md).