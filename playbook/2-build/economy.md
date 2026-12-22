# Prices and rewards

**Open this when** you set a price, or when the game gets boring or unfair after ten minutes.
**Done when** you know, in minutes, when a normal player can buy each thing.

## Start from time, then make the prices

Decide how long each thing should take. The price follows from what a player earns by then.

| Thing | Reached after about |
| --- | --- |
| First | half a minute |
| Second | two minutes |
| Third | four minutes |
| Each one after that | half as long again as the step before |
| The first big moment (new area, starting again stronger) | one visit |
| The last thing you have built so far | several days |

These are starting points. Real players will tell you the right numbers.

## Work it out before you build

Write a short loop that plays the game with its real prices: earn for a second, buy the next thing as soon as it can, count the seconds. Let it play as a normal person, 20 minutes a day, and as a keen one, 3 hours a day. With luck in the game, run it 200 times and take the middle one.

Next to every price, write what each of them has after 5 minutes, 30 minutes, one day and three days. You see at once what is too cheap and what nobody ever reaches. Keep the loop in the game's `tests` folder, so a changed price that breaks the pace is noticed. It is a plan and not a result: say so when you show it.

## In and out

For every coin, list what gives it and what takes it.

- If more comes in than there is to buy, prices stop meaning anything. Add something worth buying.
- If more goes out than comes in, it feels like work. Lower a price before you raise a reward.
- Nobody can ever get stuck: with nothing left, there is always a way to earn again.

## The first purchase

- The first sale pays for what the first lesson tells you to buy. It says "buy the basket, 100 coins" and the first sale brings 90? Then people think the game is broken.
- The first time the shop opens, one thing in it can be bought.
- A price inside a sentence comes from `GameConfig`. Typed by hand, it is wrong after the next change.
- When something can be bought for the first time, say so once. Otherwise people sit on a fortune and keep the first tool.

## Make it feel good

- Show the next thing and how far it is, with a bar.
- What you buy changes something you can see.
- Rewards for coming back grow a little each day. Missing a day never takes something away.
- Give something for the time they were away, with a limit, for example eight hours.

## Luck

A small surprise now and then is fun when it is honest.

- The chance on the screen comes from the same table that decides.
- Test it with at least 200 random tries. We once showed "5 out of 5 wins" after trying the same five. In 200 random tries it was about 60 in 100.
- Bad luck ends: after so many tries without one, the next is sure.

Can it be paid for with Robux? Then there are [more rules](selling.md#things-bought-with-luck).

## Rewards the server can trust

Between two rewards the server waits as long as the fastest honest player needs. In one game it waited 0.65 seconds, and a script could earn 3.6 times as much as a player. Ask for the reward again and again for 30 seconds and count. Then play as well as anybody can, with every upgrade: a real win is never refused, and a refused request still gets an answer.

## Be careful with

- **Multipliers on top of multipliers.** Two times two times two is eight. Work out the highest total anybody can reach.
- **Things sold for Robux.** They may save time. They may not be the only way forward. What everybody has after the first day anyway, nobody buys. See [selling](selling.md).
- **Changing a price later.** Cheaper is always fine. More expensive makes people angry.

After a few days, compare your plan with what players really did: [read the numbers](../5-grow/numbers.md).
