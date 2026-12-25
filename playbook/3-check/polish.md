# Make it as good as the best

**Open this when** the game runs, before calling it finished or publishing, and whenever the person asks "what now?".
**Done when** every row of the 10-area scorecard in `notes.md` says `pass`, backed by a fresh-context reviewer who built none of it.

A game that runs is a first draft. Close the gap to three top games of its genre (`my-games/<game>/bar/`) before inviting players.

## 1. Gate the base first

Check [is it ready?](ready.md) and write every known bug or defect in `notes.md`. Fix broken checks and script errors before polishing visuals.

## 2. Gather evidence before grading

Never ask a reviewer to guess. Capture this set first:
- **Screens & saves:** `./ro play --view small-phone --view phone --view computer --save middle --save late --save yesterday`
- **Action & feel:** `./ro studio video --seconds 5` during the main action (or rapid 3–5 shot burst), plus measured `first reward (s)` and `first purchase (s)` beside the three `bar/` games.
- **Together:** `./ro play --players 2` showing per-player plots/roles, 1-tap Invite button, and visible group bonus.
- **Store art:** `./ro studio shot --clean` for HUD-free wide thumbnail and icon placed small next to `bar/`.
- **Shop:** 3 fair items in `GameConfig.shop`, passing offline tests, zero first-minute popups, game complete without paying.

## 3. Cold Independent Verifier protocol

Hand a **fresh-context subagent/reviewer** (zero build history, no prose summary) ONLY:
1. The user's original idea (`## Their words` in `notes.md`).
2. The `bar/` reference shots and facts.
3. The latest `./ro play` screenshots and video/burst.

Ask it to grade every row below as **`pass`** (meets or beats the weakest of the three `bar/` games, with visual/measured proof) or **`not yet`**. `"Cannot tell"` counts as **`not yet`**. Keep previous tables in `notes.md` so progress stays visible.

| Area | Compare | Passes when |
| --- | --- | --- |
| [Main action](../1-idea/plan.md) | Core 30-second loop | Has two of skill, choice, risk, surprise, growth or others; 20th rep still responds cleanly |
| [First minute](../2-build/first-minute.md) | Seconds to first reward & purchase | No slower than the `bar/` games |
| [Coming back](../1-idea/plan.md#3-coming-back--together) | Next-day hook | Yesterday's save visibly shows growth, new task, or partial bar on the first screen |
| [Together](../1-idea/plan.md#3-coming-back--together) | Two players together | Better with two than alone, and inviting a friend is one tap |
| [Look](craft-and-feel.md) | Same three moments side by side | Fresh verifier finds no major gap beyond taste |
| [Sound](../2-build/effects.md#is-the-sound-there) | Action & milestone audio | Key actions and big moments have distinct sound (note if human still needs to listen) |
| [Feel](craft-and-feel.md) | Main action press on video/burst | Responds within 0.1s; big moments feel bigger than small ones |
| [Phones](craft-and-feel.md#3-phone-performance-budgets) | `small-phone` & `phone` views | Nothing cut off or covered; weight under budget |
| [Shop](../2-build/economy-and-shop.md) | Offers & timing | Three fair items, zero first-minute popups, complete without paying |
| [Icon and pictures](../4-launch/store-page.md#2-would-somebody-pick-it) | Yours small next to `bar/` | Passes the "would somebody pick it" check |

## 4. One change per round

1. Pick the highest-impact **`not yet`** row — always start with **Main action** and **First minute**, because nothing else saves a dull loop. Breakage and broken promises come before polish.
2. Write the hypothesis in `notes.md` (*"Moving the goal bar up cuts first purchase by ~15s"*).
3. Change **only that one thing**.
4. Re-run `./ro check` and `./ro play` from the exact same views/saves, then grade with a **new** cold reviewer.
5. Keep if better; revert if worse and log why so nobody retries it. After two failed rounds on the same row, change approach instead of tweaking details.

## 5. Stop condition

Stop when every row in the latest table says **`pass`** (or you explicitly reported why one cannot be tested yet, like human audio listening), every line in [is it ready?](ready.md) is yes, and no save-loss or game-breaking bug remains. Then [go live](../4-launch/go-live.md) — ten real players teach more than another week of guessing.
