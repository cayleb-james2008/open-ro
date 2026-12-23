# Go through a whole game

**Open this when** a first look did not show what is wrong, or before a big release.
**Done when** every question is marked, and the person knows the three that matter.

One group is one sitting. Do groups 1 and 2 before you read any code, or give them to a fresh agent. Studio is busy? Read code first, and let somebody who has not read the code judge the pictures.

A game that is only on Roblox: first [protect the real saves](existing-game.md#1-look-at-it). Then let the tools look. What they find is not asked again.

```sh
./ro play
./ro studio scripts
./ro check
./ro play --players 2
./ro stats
```

Mark each question in `notes.md` as good, bad, not tested or does not apply, with proof: a picture, a number or a line of code. "Code" means: search the game's scripts. "Dashboard" means [their games](https://create.roblox.com/dashboard/creations), where the person looks for you. Times and amounts are starting points.

## 1. The first visit

[The first minute](../2-build/first-minute.md) says what to count. Then:

1. How long from pressing Play until you can walk? The person times it on a phone. Good: about ten seconds.
2. What do you wait for in ten minutes? List every timer. Good: there is something to do meanwhile.
3. Is it fun alone? Start it with one player. Good: nothing waits for a second one.
4. What do the letter keys do? Press them all: `./ro studio press F`. Good: nothing left from testing, such as free coins.

## 2. Reading the screen

5. What is the next goal? Show a fresh agent every picture. Good: the right answer each time.
6. Is every word true? Cause each state, such as safe, full or locked. Good: signs, bars and timers say what really happens. Press every button that names a number and count: "open ten" opens ten. Every code in a posted video or in the game's own list still works and pays what it says.
7. Do menus work with nothing and with a billion coins? Try both. Good: empty ones say how to start, full ones still fit.
8. Is anything still shown that is over? Look for dates, seasons and "soon". Good: no old event, no door to nothing.
9. Can players read it in other languages? Dashboard: **Audience**, **Localization**. Good: the source language is the game's own, and no word is part of a picture.

## 3. Playing

10. Does playing well pay? Play one round with care and one just pressing. Good: care earns clearly more.
11. How long do you only watch? Time it in the tenth round. Good: a tenth at most, and you can skip it.
12. What comes after the last level, round or boss? Get there. Good: what you won and where to go next.
13. Do you know why you lost? Lose on purpose. Good: the reason, what would help, and another try within seconds. Then do what the game advises and try again: did it help?
14. Does a press wait for the server? Code: what each one runs first. Good: the device shows it at once, the server decides what you get.
15. Does cheat protection throw out honest players? Code: `Kick`. Then play with the fastest gear. Good: never.

## 4. Getting stronger

16. When did something new come? Note the minutes for half an hour. Good: close to [prices and rewards](../2-build/economy.md).
17. Does what you buy help? Do the same job before and after. Good: you can measure it.
18. What does somebody do who has everything? Give it to yourself. Good: there is more to reach.
19. Is starting over worth it? Do it. Good: it asks first, says what you keep, and you earn again within a minute.

## 5. Buying

First check each rule in [selling](../2-build/selling.md). Then:

20. Does everything arrive and stay? Buy products in Studio for free, then die. Code: returning buyers, and passes, which their maker already owns. Good: at once, always.
21. Does each thing for sale have this game's number? Compare the code with `./ro sell list`. Good: yes. Another game's number works in Studio, never for real players.
22. Does money win fights or races? Compare the numbers of bought and earned things. Good: playing gets you one as strong.

## 6. With others

23. Are there more players than places? Count gardens, bases or seats. `./ro page show` says how many fit. Good: one for everybody.
24. What if somebody comes in the middle of a round? Code: `PlayerAdded`. Good: they play, watch or practice within seconds.
25. What if somebody leaves in the middle? Code: `PlayerRemoving`. Good: nobody waits for them, and their place is free.
26. Can a strong player spoil it for a new one? Try hitting, stealing and blocking doors. Good: a safe start, and nobody loses everything.

## 7. Coming back

27. What did the game say about tomorrow? Look at your last picture. Good: something grows, waits or is half finished.
28. What do you see first the next day? Ask the person for a picture. Good: what happened meanwhile and your goal, no lesson.
29. How many come back the next day? `./ro stats`. Good: as many as in similar games.

## 8. Phones

30. Do two thumbs do everything? Code: `KeyCode`. Good: every key also has a button on the screen.
31. Does every menu fit the smallest phone in the house? The person opens them all. Good: nothing cut off or under Roblox's top buttons.
32. How smooth is the fullest moment on an old phone? The person switches on **Performance Stats** in Roblox's settings. Good: CPU and GPU under 33 ms, still after 15 minutes.
33. Does it close by itself? Dashboard: **Monitoring**, **Performance**, from 100 players a day. Good: no device far worse than others, no jump after an update.

## 9. Safety and saves

`./ro check` does not see these.

34. What does somebody get who flies and touches everything? Code: `Touched`, `Triggered`. Cheaters set both off from anywhere. Good: the server checks distance, order and a believable time.
35. How much can a cheater earn in an hour? Code: each reward times how often it is allowed. Good: every reward has a limit close to honest play.
36. What happens when a save does not load? Code. Good: nothing is written over it, and the player is told.
37. When does it save? Code. Good: every few minutes, after a purchase, on leaving, and in `BindToClose` when the server stops.
38. Can two servers hold one save? Code: how it loads. Good: the second waits for the first.
39. Can a thing exist twice? Code: trades and drops. Good: it is taken before it is given, and both saves are written at once.
40. Can players read secrets? Look for reward codes and coming things in `ReplicatedStorage`. Good: only in `ServerStorage` or `ServerScriptService`.
41. Who may use admin commands? Code. Good: a short list of user numbers, checked by the server.
42. Whose clock counts for daily rewards? Code: `os.time`. Good: the server's, with the last day in the save.

## 10. The page and the rules

The last six are what really gets games hidden or closed, as of December 2026.

43. Can you do on the first visit what [the pictures](../4-launch/store-page.md) show? Look for each thing. Good: all of it.
44. What do players complain about? Dashboard: **Audience**, **Feedback**. Good: the most frequent one is fixed.
45. Does Roblox show it less? A banner on the dashboard says so. Good: none. Usual reasons: it looks like another game, or its name promises Robux.
46. Are the answers about its content still true? Dashboard: **Publish settings**, **Content ratings**. Good: yes. A wrong one can shut out younger players.
47. Can players draw, or chat outside Roblox's own chat? Code: `TextBox`. Good: no. The first shuts out everybody under 16, the second has cost people their game.
48. What belongs to somebody else? List characters, logos and songs. Often nothing happens until its maker complains, then the game is gone. Good: nothing, or the person knows the risk.
49. Could a machine mistake a picture, pose or outfit for something sexual or bloody? Look at each by itself. Good: no. This closed several games, some by mistake.
50. Is something in it that Roblox deleted? `./ro studio log` names what does not load. Good: nothing. One such picture [closed a game for weeks](https://devforum.roblox.com/t/5028084), says its maker.

## From answers to three things

1. Write each bad one as a line: what a player notices, the proof, and who meets it. Same cause, same line.
2. What hurts most players comes first: what stops them from playing, then what can close the game, lose progress or purchases or let people cheat, then the first five minutes, then the rest.
3. Two hurt the same? The quick one goes first: one place, no save touched, tested today.
4. Show the person two good things and the top three, each with a picture and a sentence. The rest stays in `notes.md`. No score.
5. Looks, names, prices, rewards, how hard it is, taking things out and touching saves need their yes. Fix the three, one at a time.

Then repeat the groups they came from.
