# Roblox ads

**Open this when** players stay and come back, and an adult is willing to pay for more of them.
**Done when** one small test has run to its end, and the person knows what it cost, how many came and how long they stayed.

## First: is it the right moment?

```sh
./ro ads ready
```

It says what is missing and who has to do it. Ads only bring people to the door. If they leave after a minute, you pay for people who leave, so go to [the numbers](../5-grow/numbers.md) first. Players from ads can help Roblox notice a game sooner. How long they play and what they buy does not count for how often it is recommended. [Videos](videos.md) cost nothing, so try those first.

Tell the person, in your own words, before they decide:

> An ad is a test, and you can lose all of the money. Do not count on earning it back. If you try it, choose an amount you would not miss.

A usual test is a week at 5 dollars a day, so 35 dollars. They have less? Three days for 15 dollars is the smallest test that makes sense: it shows if people click, but not which picture is best. Less than that is better kept.

## In this order, so nobody pays too early

1. **Connect. This is free.** `./ro connect roblox-ads` opens a page with every click, for the ads account and for the key. With that key you can plan, start, watch and stop ads. It cannot buy ad credit, and Open-Ro pays with nothing else.
2. **Plan.** `./ro ads plan`, or for a chosen amount `./ro ads plan --budget 15 --days 3`. It buys and changes nothing. Read the person what it says: for how long, the most it can cost, how many Robux that is right now, and Roblox's own guess how many will play. When twice the money brings hardly more players, take the smaller amount.
3. **A yes.** The plan has the line to ask with, for exactly this plan. An adult answers on their own page. One yes counts for the whole amount until its last day. You can never raise it yourself, and all campaigns together stay below it.
4. **Buy the credit, only after that yes.** `./ro clicks roblox-credit` has the clicks. They buy as much as the plan says and save no card. Roblox lets anybody of 13 or older turn Robux into ad credit, and that can never be turned back. Open-Ro asks for an adult's yes either way.
5. **Start.** `./ro ads start` takes exactly the last plan the person saw: that game, that amount, those days. A plan counts for 7 days and for one ad. For any other numbers, smaller ones too, show a new plan first. Roblox looks at every ad first, usually within a day. When the days are over or the credit is used up, the ads stop by themselves.

Good pictures decide more than anything else. Give it five or more different ones, made as in [the game's page](store-page.md).

## Every day

```sh
./ro ads check
```

It is part of `./ro today`. It looks at the real results and switches off a picture that is clearly worse than the others: after 2,000 views, one a day at most, and two always stay. It pauses everything when it cannot see what the ads cost, when the adult's yes no longer covers them, or when the game is not open any more. It never spends more because something goes well: that is for the person to decide.

Leave a new campaign alone for the first three days. Numbers that young are luck.

A break: `./ro ads pause`, and `./ro ads start` goes on with the same ad, for no more than was planned. If another plan was shown since, it starts nothing and says how to go on with the old ad or end it. For good: `./ro ads stop`. About three days after the end, the daily check gives back what was not used, so it can be spent again inside the same yes. Credit that is left stays in their ads account.

## What did it teach you?

`check` knows the cost, the views and the clicks. How many of them played and how long they stayed is on [Roblox's page for ads](https://create.roblox.com/advertise) under **Manage Ads**: ask the person to read it to you. `./ro stats` shows if players come back, all of them together.

| You see | It means | Do |
| --- | --- | --- |
| Many see it, few click | The pictures do not say what is fun | New pictures, other ideas |
| Many click, few play | The page promises something else, or takes too long | [The page](store-page.md) |
| They play and leave quickly | The first minute | [The first minute](../2-build/first-minute.md) |
| They play and come back | It works | Tell the person what one play cost, and ask if they want to go on |

Tell them the result in three sentences, with the real numbers, also when it did not work: what it cost, how many came, how long they stayed.

## An ad that helps to open the game for everybody

A new game usually opens for players under 16 after 100 very active players of 16 and over in 60 days ([go live](go-live.md)). Roblox has an ad goal only for finding those: **Roblox Kids and Select**. It stops by itself when the game has enough. An adult makes this one, on Roblox's page for ads, with a total, a last day and auto-reload off. `./ro` cannot. Many games get there without it, so wait some weeks first.
