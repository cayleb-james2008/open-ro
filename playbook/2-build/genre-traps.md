# Genre traps and first-minute bars

**Open this when** you pick a game genre in [plan.md](../1-idea/plan.md) or before building a genre's core loop.
**Done when** your genre's first-minute bar passes in `./ro play` and none of its failure modes remain.

Pick **one** primary genre. A second genre is a corner activity at most. Build systems from [systems/](systems/README.md).

| Genre | First-minute bar | Non-obvious Roblox traps |
| --- | --- | --- |
| **Obby** | First jump + first checkpoint within 10s; clear sightline to next platform | Platforms too thin for phone thumb aim; punishing fall restarts far back; `CanCollide` vs visual mismatch; moving parts that don't carry the player cleanly (use server/client-synced physics, see [obstacles](systems/obstacles.md)) |
| **Tycoon** | Spawn at your own named plot; first button costs what's already in the till; first machine moves within 30s | Others pressing your buttons (check owner on server); max 3 visible buttons at once; waiting with nothing for hands to do; identical-looking machines with bigger numbers; late-game money with nothing left to buy |
| **Collecting / Sim** | Items glow around spawn; sell spot within 60 studs; bag fills in ~20s; first tool upgrade <60s | Pure click-number-up with no movement/risk/skill; invisible tool upgrades; 12-digit inflation by day 2; paid eggs without `random = true` odds rules ([economy-and-shop](economy-and-shop.md)) |
| **Growing / Farm** | Plot ready; seed plants and first crop pops/matures fast (<30s); sell booth visible | Offline growth uncapped or un-shown on return; crops that look flat at late tiers (add size/glow/mutation contrast); forgetting to hide empty-plot prompts until claimed |
| **Rounds** | Join mid-round and play/practice/spectate within seconds; short countdown (<10s) | Waiting 3 minutes in an empty lobby; single player stuck forever waiting for player #2 (support bots or solo mode); round ends leaving players stranded |
| **Survival** | Threat/goal clear in 10s; dark blue moody lighting instead of pitch black | Pitch-black night where phones see nothing; silent hits from behind (always telegraph with sound/windup); losing 100% progress on death; downed friends left with nothing to do |
| **Tower defense** | Whole path visible from spawn; enough coins for 2 towers; first wave in 10s; glowing build spot | Single best tower trivializes waves (test each tower solo); blocking placement during waves; phone taps placing beside the finger (preview + confirm); hidden tower range; VFX hiding the path |
| **Fighting** | First hit/dummy within 10s; safe spawn bubble tuned (`SpawnLocation.Duration = 0`, 3s custom shield ended on attack) | Trusting client hit/damage claims; hits through walls (raycast `onlyTheMap`); server-side knockback doing nothing (send push to target client); no thumb auto-facing on phones; hits closer than 0.25s blurring together |
| **Roleplay / Town** | Clear landmark/starter home + one interactive role within 20s | Huge empty map; custom chat (banned — use Roblox chat only); player text/names shown unfiltered (`TextService:FilterStringAsync`); bedrooms/outfits triggering automated moderation |
| **Racing** | Vehicle spawns ready on track; big next-gate arrow; boost pad in first 5s | Unsteerable phone controls; flip-locked cars with no reset button; lap shortcuts unchecked on server (require ordered checkpoints); winner leaves loser with zero reward |
| **Escape / Story** | First room solvable in <4 min with clear visual clue | Hidden pixel-hunt switches; text walls nobody reads on phones; single key carried by a player who leaves/dies (respawn key on leave/death); no retry feedback on death |

**Starter numbers rule of thumb:** First purchase ~30s, second ~2m, third ~4m, each next ~1.5x longer. First big milestone in one visit. Keep multipliers **additive** where possible so progression never explodes.
