---
type: workflow
status: active
updated: 2026-12-15
---

# Server authority and saves
Skills: `trending-simulator-systems`, `studio-pipeline`.
proposed(claude, 2026-12-15): the method below is a suggestion, not an owner gate. Roblox facts carry their source; owner rules are in [standing rules](../rules/standing-rules.md).

The client asks, the server decides and saves. Anything a client sends can be forged, at any rate, with any value ([Roblox security](https://create.roblox.com/docs/scripting/security/security-tactics)).

## Remotes
1. Send intent ("buy upgrade 3"), never results (price, damage, reward, item data, luck).
2. The server checks, in order: player's profile is loaded; argument types; value is finite, whole where it should be, inside bounds (`x ~= x` catches NaN); ids exist in config; the player owns it; can afford it; is close enough; cooldown has passed.
3. Every remote has a per-player rate limit. Drop extra calls quietly.
4. One list of all remotes, so a new one cannot skip validation or testing.
5. Never yield between checking a balance and spending it, or lock that player's action while it runs.
6. Secrets, rules and odds live in `ServerScriptService` or `ServerStorage`. Studio-only and admin remotes do not exist in the released build, or check the caller on the server.

## Saves
- One loader, with a session lock so two servers cannot both write a profile. Use [ProfileStore](https://github.com/MadStudioRoblox/ProfileStore) (Apache-2.0: `StartSessionAsync`, `Reconcile`, `EndSession`, `OnSessionEnd`) or the template's `src/server/ProfileStore.luau`.
- A profile that did not load is never saved. Tell the player and retry or kick; do not hand out a blank one.
- Release on leave and on shutdown (`BindToClose`). Autosave while playing.
- Each value is limited to 4,194,304 characters per key; store ids and numbers, not whole item definitions.
- Version the data (`SchemaVersion`). Migrations run in order, only add or convert, never silently drop. A server that finds a newer version than it knows does not write.

## Prove it: anti-exploit test
Boot the real server script in specs (template: `tests/server.spec.luau`) and fire **every** remote with: nothing, wrong type, `-1`, `0`, `1.5`, a huge number, `math.huge`, `0/0`, a very long string, a nested table, another player's id or item, a locked zone, and the same valid call 100 times at once. After each: no error, no gain, balances never negative or NaN, save still loads.

## Prove it: data-loss test
With a fake data store: read fails, write fails, player leaves during load, rejoin on a second server while the first still holds the lock, server shuts down mid-session, old-schema save loads, newer-schema save is left untouched. Then join, progress, rejoin in a real published test place and check the progress is there.
