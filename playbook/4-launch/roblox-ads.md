# Roblox ads

**Open this when** players stay and come back, and the person wants to pay for more of them.
**Done when** one small test has run to its end, and the person knows what it cost, how many came and how long they stayed.

## First: is it the right moment?

```sh
./ro ads ready
```

It says what is missing and who has to do it. Ads only bring people to the door. If they leave after a minute, you pay for people who leave, so go to [the numbers](../5-grow/numbers.md) first. Players from ads can help Roblox notice a game sooner, because it only recommends games that [a few people have played](https://create.roblox.com/docs/discovery-faq). How long they play and what they buy does not count for how often it is recommended. We followed eight games that makers had advertised in 2026: five were empty again after the ads, three were picked up by Roblox's start page. [Videos](videos.md) cost nothing, so try those first.

Tell the person, in your own words, before they decide:

> An ad is a test, and you can lose all of the money. Do not count on earning it back. If you try it, choose an amount you would not miss.

A usual test is a week at 5 dollars a day, so 35 dollars of ads. They have less? Three days for 15 dollars of ads shows if people click, but not which picture is best. Both figures are our rule of thumb from the example in Roblox's guide. The least Roblox takes for this game can differ, and `./ro ads plan` says it once the account is connected. Less than that is better kept.

## They have money, not ad credit

Say this before they spend anything. **20 dollars in cash does not become 20 dollars of ads this way.**

- **Ad credit** is prepaid ad money bought with Robux (1 ad credit = 1 dollar of ads, and it never renews by itself).
- **Spending limit** is the cap Open-Ro enforces across all campaigns after the person says yes.

1. Open-Ro pays only with **ad credit**, and ad credit is bought with Robux. So the cash has to become Robux first, bought on roblox.com. Roblox [gives up to 25% more Robux on the website](https://en.help.roblox.com/hc/en-us/articles/203313200-Ways-to-Get-Robux) than in the phone app.
2. Then Robux become ad credit on [Roblox's page for ads](https://create.roblox.com/advertise) (see also [Roblox's ads guide](https://create.roblox.com/docs/production/promotion/ads-manager)). One ad credit pays for one dollar of ads. This can never be undone.
3. In December 2026 [Roblox's price list](https://www.roblox.com/upgrades/robux) showed 2,000 Robux for 19.99 US dollars, and Roblox had [announced 263 Robux for one ad credit](https://devforum.roblox.com/t/ads-for-creators-rdc-recap-and-what%E2%80%99s-next/3929106). That makes about **7 dollars of ads for 20 dollars of cash**: too little for the test above. Prices differ by country and change, so believe what Roblox shows before anybody presses Buy.

They can instead pay Roblox by card and run the ad themselves on [create.roblox.com/advertise](https://create.roblox.com/advertise) (turn auto-reload off). Then Open-Ro's spending limit and daily checks do not cover it, and Open-Ro never pays by card. With 20 dollars the honest advice is usually to keep it and do the free things first: [videos](videos.md) and [the page](store-page.md).

## In this order, so nobody pays too early

1. **Connect. This is free.** `./ro connect roblox-ads` opens a page with every click, for the ads account and for the key. With that key you can plan, start, watch and stop ads. It cannot buy ad credit, and Open-Ro pays with nothing else.
2. **Plan.** `./ro ads plan`, or for a chosen amount `./ro ads plan --budget 15 --days 3`. It buys and changes nothing. Read the person what it says: for how long, the most it can cost, how many Robux that is right now, and Roblox's own guess how many will play. When twice the money brings hardly more players, take the smaller amount.
3. **A yes.** The plan has the line to ask with, for exactly this plan. The person answers on their own page. One yes counts for the whole amount until its last day. You can never raise it yourself, and all campaigns together stay below it.
4. **Buy the credit, only after that yes.** `./ro clicks roblox-credit` has the clicks. They buy as much as the plan says and save no card. Roblox lets anybody of 13 or older turn Robux into ad credit, and that can never be turned back. Open-Ro asks for their yes on the allow page either way.
5. **Start.** `./ro ads start` takes exactly the last plan the person saw: that game, that amount, those days. A plan counts for 7 days and for one ad. For any other numbers, smaller ones too, show a new plan first. Roblox looks at every ad first, usually within a day. When the days are over or the credit is used up, the ads stop by themselves.

## The pictures

They decide more than anything else. The ads show the wide pictures of [the game's page](store-page.md), so make them as it says there.

- **About five, each with its own idea and its own words.** One maker tried [eleven pictures of the same idea](https://www.youtube.com/watch?v=ELfBgkxS_C8), and all did about the same. With 15 dollars of ads or less, take four (our rule of thumb).
- **What the player really does.** In [one maker's numbers](https://devforum.roblox.com/t/5000206) the cheapest players came from a picture that was only the real task on the real screen.
- **No red arrow and no big "!" for decoration.** The same maker's picture was clicked by 8.2 of 100 people without them and by 7.4 with them.
- **Nothing the game does not have.** Roblox [refuses](https://create.roblox.com/docs/cloud/guides/advertising) such a picture as click bait.

## Every day

```sh
./ro ads check
```

It is part of `./ro today`. It looks at the real results and switches off a picture that is clearly worse than the others: after 2,000 views, one a day at most, and two always stay. It pauses everything when it cannot see what the ads cost, when their yes no longer covers them, or when the game is not open any more. It never spends more because something goes well: that is for the person to decide.

Leave a new campaign alone for the first three days. Numbers that young are luck. In the first hours hardly anybody may see it at all: Roblox [is still learning](https://create.roblox.com/docs/production/promotion/ads-manager) who to show it to, for about a day. Clicks show at once, plays up to two days later.

A break makes Roblox [learn for a day or two again](https://devforum.roblox.com/t/4909790), so take one only when it is needed: `./ro ads pause`, and `./ro ads start` goes on with the same ad, for no more than was planned. If another plan was shown since, it starts nothing and says how to go on with the old ad or end it. For good: `./ro ads stop`. About three days after the end, the daily check gives back what was not used, so it can be spent again inside the same yes. Credit that is left stays in their ads account.

## What did it teach you?

`check` knows the cost, the views and the clicks. How many of them played and how long they stayed is on [Roblox's page for ads](https://create.roblox.com/advertise) under **Manage Ads**, for every picture: ask the person to read it to you, two days after the last day. `./ro stats` shows if players come back, all of them together.

| You see | It means | Do |
| --- | --- | --- |
| Many see it, few click | The pictures do not say what is fun | New pictures, other ideas |
| Many click, few play | The page promises something else, or takes too long | [The page](store-page.md) |
| They play and leave quickly | The first minute | [The first minute](../2-build/first-minute.md) |
| They play and come back | It works | Tell the person what one play cost, and ask if they want to go on |

**The best picture is the one whose plays cost least,** not the one with the most clicks. In [one test](https://www.youtube.com/watch?v=KoGT6LokHBE) a hero's face got the most clicks, and a play cost 28 cents. A giant dark shape got fewer clicks, and a play cost 6. Keep the best one in the next set and give it new rivals.

What is normal? We added up 84 campaigns that makers showed or wrote about from July to December 2026. People do that when they are proud or angry, so it is a rough guess:

| | Game only open from 16 | Open to everybody, or not said |
| --- | --- | --- |
| Clicks from 100 views, normal and good | 2.0 and 2.5 | 3.4 and 5.4 |
| Clicks that became plays, normal | 42 of 100 | 53 of 100 |
| Cost of one play, normal and good | 5 cents and 3 cents | 1.3 cents and half a cent |

Tell them the result in three sentences, with the real numbers, also when it did not work: what it cost, how many came, how long they stayed.

## An ad that helps to open the game for everybody

A new game usually opens for players under 16 after 100 very active players of 16 and over in 60 days ([go live](go-live.md)). Roblox has an ad goal only for finding those: **Roblox Kids and Select**. It stops by itself when the game has enough. The person makes this one, on Roblox's page for ads, with a total, a last day and auto-reload off. `./ro` cannot. Many games get there without it, so wait some weeks first.
