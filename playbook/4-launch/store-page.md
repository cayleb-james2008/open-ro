# The game's page

**Open this when** the game goes public, or when many people see it and few play it.
**Done when** a stranger who sees the picture and the name for two seconds can say what you do in the game.

```sh
./ro page show
```

It lists what is missing, most important first. The numbers below were measured on 22 December 2026 in the 300 most played games.

## The wide pictures

People see them on Roblox's start page and in the search. A game with only an automatic picture does not get recommended at all.

- **One moment of doing the thing, close up:** chopping, throwing, falling. One or two figures fill most of the picture, in nearly all of the 80 we saw.
- **Small next to giant** is the idea used most: a small avatar in front of a huge egg, vegetable or monster.
- **A plain Roblox avatar** that could be anybody, with a big feeling on its face. Or the player's own two hands on a tool or a steering wheel (9 of 80).
- **The light says what kind of game it is.** Building and growing: bright blue sky, plain green ground, one colorful thing. Scary: dark, with one light.
- **Words:** none (33 of 80), or one to three that say what happens (17 of 80), such as `GROWS OFFLINE`, `+$8,500` or `BEFORE / AFTER`. The name goes in a corner, and helps only once people know it. Letters under a tenth of the picture's height are lost on a phone.
- **A plain background.** Shrunk to the size of a phone, 53 of 100 pictures with a plain one were understood at once, and 14 of 100 with a busy one (368 pictures, 23 December 2026).
- **Scary things and weapons** are normal when the game is like that. Show the weapon big and from the side, or the moment after the shot: the monster holds your arrow between two fingers.
- **Never a hit, a gun pointed at somebody or at the viewer, or a crosshair.** That is [Roblox's rule](https://create.roblox.com/docs/production/publishing/thumbnails#content-guidelines) for wide pictures and icons, and since 11 December 2026 it [takes such pictures off](https://devforum.roblox.com/t/5027988), also old ones that passed its check. The same goes for blood and bare skin: in December 2026 a few red splashes were enough.
- **Only what is really in the game.** Whoever feels tricked leaves at once, and then Roblox shows the game to fewer people.

Set up the scene in Studio with the game's own things, close by and a little from below:

```sh
./ro studio view computer
./ro studio shot --camera 6 3 10 --look 0 5 0
```

Change the camera, the character and the light, and take ten HUD-free shots with `./ro studio shot --clean --camera X Y Z --look X Y Z`. If your app can make pictures, the best shot is the example it stays true to. Then run [would somebody pick it](#would-somebody-pick-it). The person chooses.

| Picture | Size | How many |
| --- | --- | --- |
| Wide | 1920 by 1080, under 3 MB | Three to five different ideas |
| Icon | 512 by 512 | One |

```sh
./ro page picture thumbnail big-lemon.png falling-lemon.png island.png
./ro page picture icon lemon-face.png
```

Roblox can show different people different wide pictures and find out which works best. The command above does that too, from two pictures on, and keeps the newest five active. `./ro page show` says how many are. A picture bigger than 1920 by 1080, or of 3 MB and more, only goes on the game's own page: save it smaller, as a JPG, and run the command again. When each was seen about 1,000 times, replace the weakest with a new idea.

## Would somebody pick it?

`./ro study` saved the pictures of three leading games. Put your wide picture, your icon and each name next to theirs, all shrunk to the same small size, in a row with no hint which is yours. Ask five fresh agents, with the order changed each time: "Which one do you click, and what do you do in it?" It passes when yours is picked at least twice of the five, and each of those says what you really do. Not passed: make a new idea, not a small change. This is only a first guess; the real answer comes from players, below.

## The icon

One face or one thing, so close that it touches the edges. 42 of 60 do not carry the name. In December 25 of 60 wore a Santa hat or snow: dress yours for the season, and take it off when the season is over.

## The name

- **A new game says what you do:** "Chop a Tree", "Build an AI", "Raise a Baby". 48 of the 126 youngest games start like that.
- **Short.** 15 letters in the middle, and on a phone only about 20 fit.
- **What is new goes in brackets,** in front or behind: `[UPDATE]`, `[🎄 XMAS]`, `[BETA]`, `[HORROR]`. 176 of the 300 have such a tag. Change the tag and never the name, so people find it again.
- One picture sign is fine, every second game has one. No "FREE" and no "Robux": none of the 300 has it.
- Not close to a known game's name and pictures, or Roblox [holds yours back](../5-grow/numbers.md#why-does-roblox-show-it-to-nobody).

## The text

About 90 words in short lines. Three out of four games write it as a list with a sign in front of each line.

```text
Grow lemons on your own island and roll them down the hill to the market!

🌳 PLANT ten kinds of trees
💨 WATCH the wind: lemons roll where they want
🧺 HELP your friends pick
💰 SELL them and buy the next island

🆕 The second island is open!
🎁 Code SUNNY: 100 coins
👍 Like the game for more islands
💬 Join our community server
```

What you do comes first, in about ten words. Then four to eight things you can do, then what is new. Every third game asks for a like, and some promise a code for everybody at a certain number of likes. Promise only what you will keep.

Save it as a text file, then `./ro page set --description-file FILE`. No links in it. Write "community server" and not the name of the chat app: Roblox has turned whole texts with that name into `####`. The invite has its own place: `./ro page set --discord LINK`.

## Is it working?

Look after a week with `./ro stats`. Many people see it and few click: new wide pictures. Many click and leave at once: fix [the first minute](../2-build/first-minute.md).