# Updates and numbers

**Open this when** a game is live and you want to read player stats, pick the next change, or ship an update safely.
**Done when** the weakest funnel metric is identified, one change is shipped cleanly with backwards-compatible saves, and you know how to roll back.

## 1. Read the numbers (fix the earliest leak)

```sh
./ro stats
```

| Signal | Meaning | Fix |
| --- | --- | --- |
| Almost no visitors | Restricted reach (friends/16+) | [Go live](../4-launch/go-live.md) |
| Script errors | Broken for real players | Fix immediately |
| Avg visit <3 min | Weak onboarding | [First minute](../2-build/first-minute.md) |
| Long visit, low day-1 return | Fun once, no return hook | [Plan & loops](../1-idea/plan.md) |
| Returns day 1, drops day 7 | Content runs out | Next unlock / [events](events.md) |
| Good retention, low visits | Discovery bottleneck | [Store page](../4-launch/store-page.md), free [videos](../4-launch/videos.md), then [ads](../4-launch/roblox-ads.md) |
| Stays, nobody buys | Shop value or timing | [Economy and shop](../2-build/economy-and-shop.md) |

Below ~100 players/week, stats are noisy — watch 3 real friends play instead. Compare whole days (Saturday to Saturday), never across a launch day.

Track onboarding steps in `GameConfig.steps` with `core.log("first sale", session)` (6 non-skippable steps max). Check Creator Hub **Analytics -> Funnel** for the biggest drop-off.

- **Session logs:** Review raw join-to-leave duration and last completed step alongside aggregates so sudden drops trace to one exact action.
- **Tablet vs. phone drop-off:** Split onboarding funnel and D1 retention by device (`phone` vs `tablet`). A gap between them almost always points to hitboxes, button sizing, or modal clipping rather than gameplay.
- **Comeback notifications (max 3):** Cap automated comeback/re-engagement notifications at **3 per player** before backing off — more than 3 annoys churned players and drives mutes.

**Discovery note:** Home recommendations prioritize click-to-play, 1m/3m survival, D1–D28 retention, and session time (up to 60m/day). A **reduced exposure** banner usually means your name/art looks too close to another game, promises Robux, or misleads. Never buy fake visits or votes.

## 2. Ship updates safely

- **Additive saves only:** Never rename, delete, or reinterpret save fields. Bump `version` and migrate in `fixSave`. Test loading an old save fixture.
- **Side-by-side compatibility:** Old and new servers run briefly together — keep remote/item/product names stable.
- **Paid items stay forever**, even if retired from the shop.
- **Isolate risky changes** in their own release so `./ro publish --undo` reverts cleanly.

```sh
./ro check
./ro play
./ro publish --note "second island"
```

Active servers keep old code until empty (`--restart` migrates within 10 minutes). Next day run `./ro stats --days 1`; if errors spike or metrics drop, run `./ro publish --undo` first and investigate second.

## 3. Announce what shipped

- One short in-game changelog toast on return (plain dates, no "v63").
- `[UPDATE]` tag in game title + refreshed thumbnail.
- Short [Discord](../4-launch/discord.md) post + optional Creator Hub **Events & Updates** line.
- For major drops, swap icon countdown (`24 HOURS` -> `NOW` -> normal) only if the release time is locked and art is pre-approved.

## 4. Roblox platform timeline (2026–2027)

| Date | Change | Action |
| --- | --- | --- |
| Dec 2026 | Some phones show pre-join ads | Wait until player is loaded before starting hazards (`core` already does) |
| Jan 12, 2027 | `RejectCharacterDeletions` enforced | No client `Character:Destroy()` (`./ro check` catches this) |
| Jan 15, 2027 | `PlayerOwnsBundleAsync` privacy | Client checks `LocalPlayer` only (`./ro check` catches this) |
| Jan 21, 2027 | `GetProductInfoAsync` returns `ProductId = 0` for assets/passes | Keep the ID you passed in (`./ro check` catches this) |
| Feb 15, 2027 | `Player.Presence` pre-roll wait | Wait until `Player.Presence.Name ~= "Loading"` (`core` already does, with safe fallback) |
| Feb 18, 2027 | `AnimationConstraint` replaces `Motor6D` on player rigs | Use `Animator` / `FindFirstChildWhichIsA("AnimationConstraint")` |
