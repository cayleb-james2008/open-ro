# Safe and fair

**Open this when** you write anything a player can ask the server for, or anything players can write or trade.
**Done when** a player who sends nonsense, a thousand times, with bad intentions, gets nothing and breaks nothing.

## The one rule

**The player's device asks, the server decides.** Everything on a player's device can be changed by that player. So it may only say what it wants, never what happens.

| Never let the device say | Let it say |
| --- | --- |
| "I now have 500 coins" | "I picked up this lemon" |
| "I pay 10 for it" | "I want to buy the red hat" |
| "I hit Leo for 90" | "I swing my sword" |

## Before the server does it

`core` already checks the kind of each value, how often it comes and whether the save has loaded. Your part, in this order:

1. Does this thing exist?
2. Does it belong to this player, and is it unlocked?
3. Are they close enough? `core.near(session, position, reach)`
4. Have they waited long enough?
5. Can they pay? Take the price first, then give the thing, without waiting for anything in between.

`./ro check` finds the usual holes. It cannot see everything, so every rule also gets a test in `tests` that sends the wrong thing: nothing at all, a word instead of a number, -1, 0, 1.5, a number with twenty digits, somebody else's thing, something that is still locked, and the right request a hundred times at once. After each one:

- there is no error
- nobody has more than before, and nothing is below zero
- the save still loads

Chat commands and test buttons that only the maker may use look on the server who is asking, every time. A hidden button is not a lock.

## Saves

- A save that did not load is never written. `core` takes care of this: ask `session.canSave` before you give or sell something big.
- Nothing is ever deleted from a save to make it tidy. Add new names, and leave the old ones as they are.
- Save numbers and short names, not whole things. A list that grows for ever needs an end.
- Keep one save from before each big change in `tests` and load it with the new code.
- Before others play: play, earn something, leave, and come back on the real Roblox. Is everything there?

## What players write

Names of pets, signs, notes: everything others can read goes through Roblox's filter first. Wait until they are done writing, then, on the server: `TextService:FilterStringAsync(text, player.UserId)`, and `GetNonChatStringForBroadcastAsync()` on what comes back. If the filter does not answer, show nothing. Do it again when the text comes out of a save. The normal chat does this by itself.

A game that shows text without the filter is taken offline until it has one. Never make your own chat: Roblox took down many games for one in fall 2026. Never give a reward for joining a server or following somebody. Never ask for a real name, an age or an account somewhere else.

## Trading

- Both see the same offer and both press yes. Every change takes both yeses back.
- What is in the offer cannot be sold, used or offered to somebody else in the meantime.
- The server looks again if both still own it, then swaps in one step and saves both.
- Whoever leaves, ends the trade.
- Things bought with Robux may not be traded in every country. Roblox tells you per player: `IsPaidItemTradingAllowed`.

Try to make two out of one, as cheaters will: leave in the middle, sell the thing in the middle, open a second trade with it.

## Luck

The list of chances on the screen and the roll on the server read the same table, so they can never differ. More under [selling](../2-build/selling.md#things-bought-with-luck).

## What really gets taken down

| What | What happens |
| --- | --- |
| Blood in a picture | A few red splashes were enough in December 2026: picture removed, no uploads for about a day |
| A hit, a gun pointed at somebody or a crosshair in the icon or a wide picture | Since 11 December 2026 Roblox [puts another picture there](https://devforum.roblox.com/t/5027988). With only the automatic one left, the game is not recommended |
| A figure that looks undressed, also a monster | The account was closed for three days in December 2026 |
| Another website or a chat app in the game's text | The whole text can turn into `####`. The link has its own place: `./ro page set --discord LINK` |
| A map or models out of another game | Its makers report it, and the game is gone |
| A name and pictures close to a known game | Roblox marks it with **reduced exposure** and hardly shows it to anybody. In May 2026 one fell from 4,000 players at once to 200. A new name and pictures lifted it |
| A famous character or brand | Many big games have them and stay. In September 2026 one with 35 million visits was closed over two models that looked like a Nintendo figure. It was still closed on 22 December |
| Bare skin or anything sexual, also hidden in a free model | The game goes, and it is one of the most common reasons |
| Betting for Robux, dating, hate, drugs | Do not build it. The account is at risk, not only the game |

Famous characters are for the person to decide: tell them the risk once, then do what they choose. More cases: [what is really allowed](../help/rules.md). The rules in full: [Community Standards](https://about.roblox.com/community-standards), [how to stop cheaters](https://create.roblox.com/docs/scripting/security/security-tactics).