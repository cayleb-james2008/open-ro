# The session round

**Open this when** you resume a game in a new session or the person asks what needs doing next.
**Done when** `./ro today` has nothing urgent left for you and the person gets one short plain-English summary.

```sh
./ro today
```

Open-Ro is **session-bounded** — there are no background timers or daemons. Every time you open a session, `./ro today` lists what needs doing across the game, store page, numbers, Discord, and ads, most important first.

## When nothing urgent is waiting

Pick **one** finished, verified improvement in this order:
1. **What the person asked for** (check `notes.md`).
2. **Broken:** live script errors (`./ro stats`).
3. **Leaving:** earliest drop-off step ([updates and numbers](updates-and-numbers.md)).
4. **Seen:** play the first five minutes on phone view; fix whatever made you wait, search or re-read.
5. **Asked for:** recurring bugs/ideas from on-demand `./ro discord digest`.
6. **Next feature:** one item from `Not in v1` in `notes.md`.
7. **Visual polish:** weakest corner via [craft and feel](../3-check/craft-and-feel.md).

One bug reaching real players gets a failing test added to `tests/` before shipping anything else.

## After a release

Run `./ro stats --days 1` the next day. Any new script error, drop in session time, or drop in sales compared to the same weekday last week? Roll back immediately with `./ro publish --undo`, then diagnose.

## Good cadence

- **Any session:** fix errors first.
- **Weekly / bi-weekly:** one small visible update (Friday/Saturday lands best before weekend traffic).
- **Monthly:** check 6 weeks ahead for seasonal events ([events](events.md)) and [Roblox announcements](https://devforum.roblox.com/c/updates/announcements/36) — log any breaking dates in `notes.md`.

## Close the session

```sh
./ro today --note "Second island is open. 212 played yesterday, 40 more than last Friday. Want the boat red or yellow?"
```

Tell the person the same three things: what changed, real measured numbers (or "none yet"), and at most one question.
