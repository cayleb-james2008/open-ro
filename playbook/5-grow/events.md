# Events and big updates

**Open this when** something big is coming: a new island, a party every Saturday, Christmas.
**Done when** players knew about it before, something happened in their first five seconds, and nobody lost anything when it was over.

On 22 December 2026, 266 of the 300 most played games had made events. One lasts 7 days in the middle. 44% start on a Saturday and 31% on a Friday, half of them between 11:00 and 16:00 in New York. Games that do it often start one every 7 to 15 days.

## Two kinds

| | A show | A season |
| --- | --- | --- |
| How long | 15 to 45 minutes | About a week |
| What | The whole server at once: it rains lemons, everybody is a giant, a boss comes | A new place, things to collect, another look |
| When | Every week at the same time | Once, from a Friday or Saturday on |
| With | The few lines below | A version of the game that knows its first and last day |

Begin with a show. It is a day of work, and it comes back every week by itself.

## Before

| How long before | What |
| --- | --- |
| Two weeks | One sentence: what can players do then that they cannot do now? Needs more than three weeks of work? Make it smaller |
| One week | The event on Roblox. The person opens [their games](https://create.roblox.com/dashboard/creations), the game, **Engagement**, **Events & Updates**, **Create Event or Update**. A picture of its own, start, end, and a short title with the new thing in it, such as `LEMON RAIN`. Players press **Notify Me**, and Roblox calls them when it begins |
| Two days | Play all of it once, from the start to after the end, with its time set two minutes ahead |
| One day | The version goes out with the event waiting in it, so that old servers are gone by then. One post in [Discord](../4-launch/discord.md). For something big, [the hourglass](updates-and-numbers.md#3-announce-what-shipped) |
| Ten minutes | The game says it by itself. When it begins, one more post. No other reminders |

## While it is on

```lua
local WEEK, LONG = 7 * 86400, 20 * 60
local FIRST = 1798304400 -- Saturday, 17:00 world time: noon in New York
local raining = false

local function look() -- once a second, from tick
	local since = core.time() - FIRST
	local week, now = since // WEEK, since % WEEK < LONG
	if now ~= raining then
		raining = now
		if raining then startRain() else stopRain() end
	end
	core.each(function(session)
		if raining and session.save.rain ~= week then
			session.save.rain = week -- once for each player
			session.save.coins += 100
			core.changed(session)
		end
	end)
end
```

Every server reads the same clock: all begin in the same second, and whoever comes late is in at once.

- **Something happens to everybody in the first five seconds.** No speech before it.
- **Something new every few minutes,** and in the last minute every ten to fifteen seconds.
- **On the screen:** what is doubled, how long it still lasts, and an arrow to where it happens.
- **The prize is for being there.** Better something to wear or show than power: whoever was at school should not be weaker for ever.
- **The clock is real.** It counts to one moment and never starts again.
- **Luck in an event works on free things.** For what is [bought with luck](../2-build/economy-and-shop.md#4-paid-random-items-random--true-odds), the chances on the list have to stay true.
- **Records from an event do not go on the list of all time.** They would stay up there for good.

The maker can also start one by hand in all servers: a chat command that only listens to their `UserId`, passed on with `MessagingService`. Two of the biggest games of 2025 did that before every weekly update.

## How it ends

Decide this before it begins, and show the last day from the first day on.

- **Stays:** everything people got, bought, built or reached. Nothing is ever taken out of a save.
- **Goes:** the place, the effect, the extra goods in the shop.
- **The event's own money:** say on the first day what becomes of it. Best: the rest turns into normal coins by itself.
- **Still inside** when the place closes: they are brought out, with everything they carry.
- **Not picked up:** a prize somebody earned is given to them the next time they come.
- **Only now?** Say so only if it never comes back.
- **Everything goes back:** light, gravity, speed, size, music. Try it with somebody who came late, somebody who died in the middle, and somebody who left and came back.
- **The same evening:** the snow comes off the icon, the tag off the name, the event out of the text.

## Was it worth it?

Two days later, `./ro stats --days 7`. Were more people there than on the same day a week before? Did more of them come back the next day? Write it in `notes.md`, change one thing, and do it again at the same time next week. If hardly anybody came, try another hour before you build another event.