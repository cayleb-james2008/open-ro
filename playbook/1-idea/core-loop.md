# What the player does

**Open this when** you plan a game, or when somebody says it is boring.
**Done when** the three loops are in `notes.md` and the short one is fun by itself.

## Three loops

| Loop | Answer in one line each |
| --- | --- |
| Thirty seconds | What you do. What can go wrong or what takes skill. What you get. What you see and hear |
| One visit | What you can reach today. The good moment a visit ends with. What you can already see waiting after that |
| One day | Why you come back: something kept growing, something is new, something was half finished |

Build the thirty-second loop first and nothing else. Play it ten times. If you are bored by the fifth, change it now. A shop, pets or a second map will not save it.

## What makes doing the same thing fun

A good loop has at least two of these:

- **Skill.** You can do it well or badly: timing, aiming, jumping, remembering.
- **Choice.** Two good options, and picking one means giving up the other.
- **Risk.** Go further for more, and you may lose what you carry.
- **Surprise.** You do not know exactly what you will get.
- **Growth you can see.** Your tool, your house or your trail is visibly bigger than ten minutes ago.
- **Other people.** You help, race, show off or trade.

"Click and a number goes up" has none of them. Add one before you add anything else.

Two changes that nearly always help:

- **Two steps of skill instead of one press.** First aim, then hit the right moment. You can see how well you did: a good throw flies twice as far as a bad one.
- **A rhythm.** Two normal ones, then a special one: two small monsters and a big one. The same thing at the same strength gets dull.

## Always three things to want

One for the next minute, one for this visit and one for the coming days. The nearest one is always on the screen, with a bar and with what you get for it. When it is reached, the next one takes its place at once.

## Coming back

Pick at least two, and build the first before the game goes online:

| Reason | Smallest version | Pass test |
| --- | --- | --- |
| Something kept growing | Pay for the time away, with a limit | A [save from yesterday](../3-check/players.md#a-save-to-test-with) shows it on the first screen |
| A gift that grows | One button, bigger each day in a row, never taken away | It says what tomorrow's gift is |
| Small tasks | Three new ones each day ([tasks](../2-build/systems/tasks.md)) | One can be done in the first five minutes |
| Something half finished | The next goal, partly filled, saved | The bar is where you left it |

Then do as the top games do: ask of each of your three references why somebody opens it tomorrow, and check that your answer is no weaker.

## Together

Roblox counts days played with friends. The game must still be fun alone. Add at least one:

- **Help.** Two do it faster, or one thing needs two.
- **Show off.** What you earned is seen by others: a house, a pet, a trail, a [top list](../2-build/systems/top-lists.md).
- **Compete.** A race or a round where the loser still gets something.

And make inviting one press: a button that calls `SocialService:PromptGameInvite(player)` on the player's side, after asking `CanSendGameInviteAsync`, both inside `pcall` ([invite prompts](https://create.roblox.com/docs/production/promotion/invite-prompts)). Never give power for inviting that others cannot earn.

It passes when `./ro play --players 2` shows both seeing each other's progress and doing the shared thing, and nobody can spoil it for the other.

## Where people stop

Look at the gaps between two steps. Somebody got something new, does not know what to do with it, and leaves. So:

- What you get starts to work by itself: the first tool is in your hand, the first pet walks next to you.
- Every reward says what it is good for.
- What you do not have yet is there to see, dark, with one line on how to get it.
- A new player starts with almost nothing. Whoever gets the best things on the first day has nothing left to want.

## Coins need a way in and a way out

Start with one kind. List where it comes from and what it is spent on, then set the numbers with [prices and rewards](../2-build/economy.md).

## The long game

Add these after the short loop is fun, one at a time.

| Idea | What keeps it good |
| --- | --- |
| Start again, stronger | Say what you lose and what you keep. Things somebody paid for always stay. One tool is always left to earn with. The first time comes within a visit or two |
| Collection | Show what is still missing as dark shapes. Getting one twice is worth something |
| With friends | Something is better together. Others can see what you have |
| Events | At a fixed time, for everybody, with something you can only get then |

Roblox recommends games whose players come back on other days and play with friends, so these also help people find the game ([how Roblox picks games](https://create.roblox.com/docs/discovery)).

## Check it

- After one minute of playing, a new player can say in two sentences what the game is.
- From any screen it is clear what to try next.
- Losing tells you why, and what to do about it.

Show a fresh agent the pictures from [does it feel good?](../3-check/feel.md) and let a [pretend player](../3-check/players.md) answer these. You built it, so you cannot.
