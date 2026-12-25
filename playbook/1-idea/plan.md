# Plan the game

**Open this when** somebody wants a new game or says the game feels boring.
**Done when** the 10-line plan, the three loops, and what is left out are written in `my-games/<game>/notes.md`.

## 1. Ten-line plan in `notes.md`

One sentence per line. If a line needs two sentences, the idea is still too big.

| Line | Example |
| --- | --- |
| Their words | "a game where you grow lemons and sell them" |
| Main action | Pick lemons, sell them, buy more trees |
| First ten seconds | A ripe lemon glows ahead; touch it and it pops into your basket |
| Thirty-second loop | Pick, dodge wind/slope, sell, buy a faster tree |
| One-visit goal | Finish the hill terrace; see the orchard gate waiting above |
| Coming back | Trees kept growing while away (with a cap) |
| What is new | Lemons roll downhill, so placement matters |
| Look | Sunny island, round shapes, warm yellow and teal |
| Not in v1 | Pets, trading, second island |

A new game starts empty. It must be fun **alone**; friends make it better, never required.

## 2. Three loops

| Loop | Decide in one line |
| --- | --- |
| **30 seconds** | What you do, what takes skill/risk, what you get, how it feels and sounds |
| **One visit** | What you reach today, the big moment, what is visibly waiting next |
| **One day** | Why you return: something kept growing, daily gift, three daily tasks, or half-finished bar |

Build and play the 30-second loop **first**. If it bores you by the fifth rep, fix it now — pets, shops or a second map will not save it.

Give the loop at least **two** of: **skill** (timing/aiming), **choice** (trade-offs), **risk** (push further or bank), **surprise** (rare rolls), **visible growth** (bigger tools/base), **other people** (help/race/show off). Two upgrades that almost always lift a flat loop:
- **Two-beat skill** instead of one click (aim, then time the hit).
- **Rhythm**: two normal beats, then one special/bigger beat.

Keep three goals alive: next minute, this visit, coming days. Show the nearest one on screen with a progress bar and reward.

## 3. Coming back & Together

Pick at least two **coming back** hooks and build the first before going online:
- **Offline growth** (capped, shown on the first screen when returning).
- **Growing daily gift** (missing a day pauses, never resets).
- **Daily tasks** (three a day, one finishable in 5 minutes: [quests and NPCs](../2-build/systems/quests-and-npcs.md)).
- **Saved partial goal** (bar stays where they left it).

Add at least one **together** hook (and a 1-tap Invite button calling `SocialService:PromptGameInvite(player)` after `CanSendGameInviteAsync`, both inside `pcall`, never granting exclusive power for inviting): **help** (shared bonus), **show off** (visible base/pet/trail/[top list](../2-build/systems/top-lists.md)), or **compete** (loser still earns something).

## 4. Names, characters and "you pick"

- Name what you do ("Grow a Lemon Island", not "Citrus Legends X"). Avoid the word "Roblox". Search Roblox first so you are not penalized with reduced exposure for looking like a copy.
- When they say "you pick", pick one small idea from a clear twist (collect/build/escape/grow/race + weather/light/gravity/food/ice), tell them in one sentence, and start.
- Make up original characters unless they asked for famous ones. If they asked for famous ones, state the risk once (games can stay up or be removed overnight by the IP holder; licensed options exist in [rules](../help/rules.md)) and follow their choice.
- Check [genre traps](../2-build/genre-traps.md) for your game type, then offer safe alternatives instead of flat refusals for anything Roblox bans (betting -> points-only guessing, dating -> pets/friends, heavy gore -> confetti pop, real brands -> made-up shops).

**Next:** [study three top games](study.md), then build [the first minute](../2-build/first-minute.md).
