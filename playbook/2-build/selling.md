# Selling

**Open this when** the person wants to earn Robux.
**Done when** players can buy something they are happy with, get it every time, and the game is just as fun for everybody who pays nothing.

First make it fun. Nobody buys anything in a game they leave after a minute, and a shop does not fix that.

## What to sell

| Sells well | Why it is fair |
| --- | --- |
| Looks: a trail, a color, a pet that follows you | Changes nothing for others |
| Comfort: a faster walk, a bigger bag, a second garden | Saves time, does not win the game |
| Coins | You could have earned them by playing |
| A helper for everybody on the server | The others thank you |

A **pass** is bought once and stays for ever. A **product** can be bought again and again, like a bag of coins.

## How many, and what they cost

Measured on 22 December 2026 in the 300 most played games: 265 sell passes, 7 of them in the middle. The cheapest costs 89 Robux in the middle, the dearest 499. Three out of four prices end in 9.

| Pass | In how many of the 265 | Price in the middle | Half of the games |
| --- | --- | --- | --- |
| Twice as much of something | 144 | 199 | 99 to 299 |
| VIP: a few small things together | 139 | 299 | 199 to 445 |
| More room | 70 | 149 | 99 to 299 |
| Starter pack | 33 | 49 | 35 to 79 |
| Something done automatically | 25 | 149 | 79 to 199 |

These are big games, so take it as a start and not as a law. For a first game: three things, for example 49, 99 and 199, and more when players ask for them. The person decides about prices. Suggest them and ask once.

## Add one

The game has to be on Roblox first ([go live](../4-launch/go-live.md), as private is fine).

```sh
./ro sell add pass --name "Fast Shoes" --price 99 --description "You walk 30% faster, for ever." --icon shoes.png
./ro sell add product --name "500 Coins" --price 49 --description "500 coins, right away."
./ro sell list
```

The icon shows the thing itself, very close, without words. The command prints a short name such as `fastShoes`. Give the player what they paid for in `src/server/Game`:

```lua
products = { coins500 = function(session) session.save.coins += 500 end },
passes = { "fastShoes" }, -- session.passes.fastShoes is true for its owner
```

The game's core already does the hard part: nobody pays twice for one thing, and nobody loses what they paid for when a server stops. Then `./ro play`, open the shop and look at it.

**Never save what a pass gives.** Ask `session.passes` every time. A pass can be tried for free for one visit, or be paid back, and then it is false again. Coins and pets that stay belong in a product. The person can switch the free try on: on [their games](https://create.roblox.com/dashboard/creations), **Monetization**, **Shop**, **Free Trials**.

## When to show it

- After the first fun, never before it. No offer in the first minute.
- In the shop, and at the moment it helps: your bag is full, so here is the bigger bag.
- Once. Somebody who closes an offer has said no.
- The price on the screen comes from Roblox, because it is different in some countries. `ui.shop` does this. Never write a price into a text or a picture.

## Things bought with luck

Many games sell luck: eggs, wheels, chests, or more luck for 249 Robux in the middle. Whoever pays has to know what they pay for, so this part has no shortcut:

- Every possible result with its exact chance, before paying, adding up to 100%. A long list may sit behind a button that says "Details". A small (i) is not enough.
- The list on the screen and the roll on the server read the same table. When luck is doubled for a while, the list shows the doubled chances.
- It counts as paid when players buy coins with Robux and spend those on eggs.
- In some countries it is not allowed. `session.noLuck` is true for those players: hide it, or sell them the pet itself ([rules](https://create.roblox.com/docs/production/monetization/paid-random-items)).

The better way for young players: earn eggs by playing, and sell the pet itself.

## Never

- A countdown that starts again, "last chance" that is not true, a friend who is sad because you did not buy.
- A wall that only money opens.
- Hiding what something does or costs.
- Taking away something that was paid for, also after starting over.

## Then watch

After a week: `./ro sell list` and `./ro stats`. Is something never bought? Change what it does before you make it cheaper. What the person earns can be turned into money later, from 13 years and with [Roblox's own rules](https://create.roblox.com/docs/production/monetization/developer-exchange).