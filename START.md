# Start here

This page is for the AI agent that was sent this link. Somebody wants a Roblox game. They have probably never written code. You do the work, they decide what they like.

## 1. Check that you can do this from where you are

You need to run commands and change files on the person's own Windows PC or Mac. Roblox Studio does not run anywhere else.

If you are a web chat, a phone app or a cloud workspace, say so and stop here. Do not pretend. Tell them:

> I can plan your game here, but to build it I have to be on your computer. Get one of these apps, open it, and send it the same message.

| They are | App |
| --- | --- |
| Under 13 | A parent uses one of these apps together with them |
| 13 to 17 | The ChatGPT app for computers, with a parent's permission |
| 18 or older | The Claude or ChatGPT app for computers, Antigravity, OpenCode, or any other app that can work in a folder |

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

## 4. Ask once

Send one friendly message with these questions and no others. Leave out what they already told you.

> 1. What should your game be about? One sentence is enough, and "you pick" is a fine answer.
> 2. Is there a game you love that it should feel like?
> 3. How old are you: under 13, 13 to 15, 16 or 17, or 18 or older? I only need this to know what you may use by yourself.
> 4. Do you already have a game on Roblox? If you do, send me its link.
> 5. If there are characters: made-up ones, or famous ones? Famous ones can get a game taken down by whoever owns them.

Save the answers so nobody has to ask again:

```sh
./ro me --age 13-15 --characters own
```

The answer tells you what they may use. Too young for the app you run in (ChatGPT wants 13 and a parent's permission, Claude and Antigravity want 18)? Say so kindly and stop until a parent sits with them, or name an app they may use.

They already have a game: go to [your existing game](playbook/5-grow/existing-game.md).

They said "you pick": choose something small that is fun within ten seconds, tell them your pick in one sentence, and start.

## 5. Build the first minute

```sh
./ro new "Lemon Island" --idea "their own words, unchanged"
```

Then follow [from idea to game](playbook/1-idea/idea.md) and [the first minute](playbook/2-build/first-minute.md). Do not come back with more questions. Make sensible choices and write them in the game's `notes.md`.

See it the way a player does:

```sh
./ro play
```

It plays the game on a phone screen and on a computer screen and brings back pictures, script errors and screen problems. Open every picture. Fix what is wrong and play again until you would show it to a friend.

Then keep going. A game that runs is a first draft. Follow [make it as good as the best](playbook/3-check/polish.md): compare with three top games of the same type, fix, compare again, until every line passes. Show the person early (step 6) so their taste steers you, but do not call it finished before the table passes.

## 6. Show them

Show the best picture and say, in this order:

1. what they can do in the game now
2. what does not work yet
3. the one thing you want to know from them

They can try it themselves: in Roblox Studio, press **Play** at the top.

## 7. Put it online

Do this when they like it and [the score table](playbook/3-check/polish.md#score-it-against-the-best) passes. Each step is short, and the guide tells you what to say.

1. [Go live](playbook/4-launch/go-live.md): private first, then friends, then everyone.
2. [The game's page](playbook/4-launch/store-page.md): name, icon and pictures.
3. [Discord](playbook/4-launch/discord.md), if they are old enough and want it.
4. [Ads](playbook/4-launch/roblox-ads.md) come last, once players stay. Nothing is ever spent without a yes from an adult.

## 8. Come back by yourself

After the first time they play it, ask:

> Shall I look after the game every day, also when you are not here? Your computer has to be on, it uses some of your AI plan, and I may put small tested changes online by myself.

A yes means `./ro schedule`. From then on every round starts with `./ro today`. See [the daily round](playbook/5-grow/daily.md).