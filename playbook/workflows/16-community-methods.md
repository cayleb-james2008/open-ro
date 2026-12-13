---
type: workflow
status: active
updated: 2026-12-13
---

# Community methods from `kels-vault` & `fwjelaa-vault`: the defaults

owner(2026-12-12): "reauditing the discord server https://discord.com/channels/1574286400965189642/1574287947304272022 e2e and applying your findings as defaults." Earlier the same day: "thats literally all open-ro is supposed to be. workflows and methods which are just prompts backed with code for agents to excecute".

Sources (raw archives stay private on Cayleb's machine — zero third-party prompt text is copied here, and unlicensed kits are data to read only, never vendored):
- **`kels-vault`** (`~/Work/assets/kels-vault/reaudit-2026-12-12/REAUDIT.md`, read 2026-12-12): all 253 threads in its share-your-ideas forums (`2,116` messages) plus `#general` (`13,224` messages).
- **`fwjelaa-vault`** (`~/Work/assets/fwjelaa-vault/REVIEW.md` & `INDEX.md`, dissected 2026-12-12/13): 1,748 Obsidian notes + 25 skills. Vault notes and build scripts carry **CC BY 4.0** (credit: *fwjelaa vault*); code snippets inside notes are usable in games without attribution. VFX, lighting, camera feel, and map composition specifics live in [22-object-modeling-and-vfx.md](22-object-modeling-and-vfx.md).

The game's preset and the art decisions in `decisions/` still come first; these are the defaults when they say nothing. They are public methods, so they are the baseline: [17-own-edge-loop](17-own-edge-loop.md) is how they get measured on our own games and beaten.

## 3D creatures and pets
1. **Ask for "low poly faceted blocky".** "Voxel" makes models out of tiny cubes ([The Professor](https://discord.com/channels/1574286400965189642/1574901515045437530/1574908999487193200)); the stud-style pets in the target games are faceted blocks. Attached references outweigh any style word ([kel](https://discord.com/channels/1574286400965189642/1574901515045437530/1574909285815550065)).
2. **The reference is the source of truth.** Use every view it shows (front for width, side for length and height), add nothing it lacks, mirror the hidden side, and ignore labels and badges. Studs only when the reference has them: the surface's own colour, roughly 1/15 to 1/20 of torso width, sparse and scattered rather than a grid. Spikes are faceted cones; glow parts are emissive faceted crystals. This brief fixed a model the server called "such a terrible result" ([brief](https://discord.com/channels/1574286400965189642/1579266463372677323/1579274734321799218), [detail rules](https://discord.com/channels/1574286400965189642/1579266463372677323/1579273893481418862)).
3. **Feed a reference folder and a multi-view sheet.** A folder of finished models in the target style is "the real driver" and costs tokens ([kel](https://discord.com/channels/1574286400965189642/1574902946532171939/1574902946532171939)). Make the turnaround first (front, side, back, three-quarter) in ChatGPT or Gemini, then keep sending the agent back to it for every detail ([coobdoe](https://discord.com/channels/1574286400965189642/1578832990752997507/1579346670116667523)).
4. **Build in Blender through MCP, then compare renders until it matches.** Expect several repair rounds; a tool call that succeeds is not a match. `../../skills/openro-quality/reference-to-roblox-model/SKILL.md` is the build route.
5. **Rig and motion for animals:** the process in Aspire's Animal Modeling Skill (public beta by 1AspireZ, shared [here](https://discord.com/channels/1574286400965189642/1579662991740108840/1579689789509079090)): one animal per request, basic rig, idle, walk and run, Roblox FBX export.
6. **Train the agent through a vault.** The most-followed modelling thread built a reference vault (about 90 community models from Meshy, [post](https://discord.com/channels/1574286400965189642/1579662991740108840/1579692129222139945)) and let the agent research and collect skills into it ([post](https://discord.com/channels/1574286400965189642/1579662991740108840/1580793891559309333)). That is Open-Ro's own approach: references and skills in the repo's vault, read before building.

Limits: the strongest voxel results in the server come from a private skill ([post](https://discord.com/channels/1574286400965189642/1581242254574751786/1581259730725380259)), and one praised Astra 6.3 one-shot ([post](https://discord.com/channels/1574286400965189642/1581206854674161745/1581206854674161745)) is not proof. Grade every model against the game's references.

## Blocky R15 characters
The server shows no proven method for rigged anime bodies from scratch. Build **official Blocky R15 characters** (`Players:CreateHumanoidModelFromDescription(desc, Enum.HumanoidRigType.R15)` with default `0` body part IDs so Roblox spawns official beveled Blocky R15 `MeshPart`s — `UpperTorso`, `LowerTorso`, `Upper/LowerArm`, `Hand`, `Upper/LowerLeg`, `Foot`, `Head` — plus 2D expression faces, 2D shirt & pants, and `roblox-voxel-forge` brick-textured Blender voxel accessories). Keep `owner(2026-12-13)`: `"we should be building r15 characters but keeping the blocky body parts"`.

## UI and icons
- Reference packs first: the free packs in `~/Work/assets/ui-packs` (each pack's licence is in its README).
- A stud-style UI skill: Stud-UI-Clean-Roblox on GitHub ([shared here](https://discord.com/channels/1574286400965189642/1579945675456643224/1580841931221508183)); read it before running.
- A UI-adjust prompt only works with icons fed in ([Rad1n](https://discord.com/channels/1574286400965189642/1575915127792730162/1577753995609514084)).
- UI and icons must not look AI-made; that is the most common criticism of posted games.

## Maps and building
- Start from the Toolbox, uncopylocked games or free kits, then let the agent customise. The feedback posted games get most is not to let the agent build everything ([one](https://discord.com/channels/1574286400965189642/1575605588589674638/1575641262810333338), [two](https://discord.com/channels/1574286400965189642/1575503159496024174/1575643006575448205)).
- Simulator maps: NoName's free map skill builds a lobby and grows the next zones ([skill](https://discord.com/channels/1574286400965189642/1579952751532580986/1580407153657778306), [how](https://discord.com/channels/1574286400965189642/1579952751532580986/1580612959262998662)). The author asks for a safety review before use.
- A new map is an original variant of a reference map, never a copy ([post](https://discord.com/channels/1574286400965189642/1579739333001478285/1579742266116018210)).

## Choosing a 3D generator
Check the Artificial Analysis 3D leaderboard first ([Aero](https://discord.com/channels/1574286400965189642/1575497293375733800/1576100010049667115)). In one same-sword test Tripo P2 beat Meshy 2.5 and Customuse ([post](https://discord.com/channels/1574286400965189642/1576606635890057286/1579732473632530523)).

## Not adopted
- Whimsica's paid voxel kit ($5) and its free reference-sheet buttons (they post in the server): Cayleb's call.
- "Prompt to make the best roblox UI and maps": a troll post ([Rad1n](https://discord.com/channels/1574286400965189642/1580110938546118787/1580377991253467277)).
- Skills that live elsewhere or stay private: 1rct3ryx's building skill, Exotic's voxel skill, unreleased training stacks, an unreleased VFX skill.
- From `fwjelaa-vault` (`REVIEW.md` safety audit): skip ForgeGUI external API-key prompts, skip PowerShell execution-policy bypasses, skip unverified/unlicensed third-party icon packs, and never vendor unlicensed kits (`make-ragdoll`, `roblox-art-pipeline`) without license clearance.

---

## FTUE & First-60-Seconds Onboarding (`fwjelaa-vault`)

Source: `~/Work/assets/fwjelaa-vault/` (*Onboarding and FTUE - Tutorials That Keep Players*, `fwjelaa-tutorial`, CC BY 4.0). Roblox's 2026 discovery algorithm heavily weighs first-play bounce (`< 60 s` and `61–180 s`) and 28-day retention (playtime capped at `60 min/user/day` — favoring short daily returns over marathons).

- **Timing targets:** Join to player control `<= 10–12 s`; first meaningful core verb in `10–20 s`; first big unmistakable reward `< 60 s` (aim `40 s`); full core loop completed `3+` times inside the first 5 minutes; total tutorial `< 3 min`. Zero "Welcome to..." walls, zero long unskippable intros, zero shop/daily popups during onboarding, and **never gate friend/social play**.
- **One verb, one goal, one pointer:** Two simultaneous arrows cause players to follow neither. Keep objective text `<= 8 words` using the live device's actual input glyph (keyboard/touch/gamepad). Use a **beam** only for off-screen/distant targets, `Highlight` for one in-view interactable, and `ProximityPrompt` for walk-up verbs.
- **Economy-proof & respectful flow:** If a step asks the player to buy/upgrade, top up their currency to the exact price so onboarding can never soft-lock. Show stuck hints only after `6–10 s` without progress and drop the beam as soon as the player acts unaided. Save progress server-side by **step ID** (never numeric index), let players skip (server still pays step rewards), and **always hand off to a visible next goal** (biome gate, quest, or rebirth target) so players never stall at "Tutorial complete".
- **Funnel measurement:** Log every step server-side via `AnalyticsService:LogOnboardingFunnelStepEvent` (use versioned funnel names on step reorders), aiming for `>= 90%` step-to-step retention and `>= 70%` completion; fix the single largest drop first.

## Viral Simulator Loops & Honest Reward Celebrations (`fwjelaa-vault`)

Source: `~/Work/assets/fwjelaa-vault/` (*Teardown - Steal An Egg*, *Viral Game Anatomy*, *Reward Moments and Celebrations*, `fwjelaa-trend-game`, CC BY 4.0).

- **Two-stat resilience:** Pair a **permanent personal stat** that only goes up (speed, zone tier, rebirth multiplier) with a **shared-world tension asset** (cash, eggs, units) so getting raided or hit by a hazard never resets a player to zero. Give every loss counterplay: newcomer grace windows, base lock timers, or steal-back routes.
- **Compact social servers (`6–8` players):** Keep every base/pen within one screen's travel so other players visibly demonstrate the loop and create rivalries without needing chat (critical under 2026 chat age-band rules) while staying well inside mobile part/pet budgets.
- **One clear twist + visible rate/odds:** Top performers combine a known loop with one-sentence differentiation visible in the thumbnail, and headline clickable numbers (`$X/s` rate and `1 in N` rarity denominators). Keep all biomes/speed gates/steals server-validated (never trust client speed or collection distance).
- **Tiered Celebration Ladder (`<= 10%` of session time):** Budget reveal length per rarity so opening loops stay snappy: Common `0.3–0.5 s` -> Uncommon `0.6–0.8 s` -> Rare `1.0–1.5 s` -> Epic `2 s` -> Legendary `3–4 s` -> Top 1–2 tiers `5–6 s`. **Reserve world dimming and HUD hiding exclusively for the top 1–2 tiers** so the moment signals itself before the reveal lands. Sync the audio riser peak to the exact reveal frame and delay confirm/dismiss buttons `~0.3 s` so mashers don't misclick.
- **Honest suspense & safe-moment queue:** Server rolls the outcome *before* animation begins; reels only show items reachable in the player's current pool; escalating glow tells must reflect the real rolled tier (never fake gold-into-Common bait); one single weighted table drives both rolls and the visible odds panel (`PolicyService` fail-closed on paid random items, live odds updated while luck boosts run). In auto-roll/auto-hatch mode, use a compact overhead reveal unless a drop meets the player's interrupt threshold. Queue big celebrations by priority with `0.6 s` merging, safe-moment gating (never interrupt combat/cutscenes/open panels), `20 s` downgrade to toast (anti-starvation), and `0.5×` speed compression when `> 3` queue up.

## Responsive UI Polish & Game-Feel Discipline (`fwjelaa-vault`)

Source: `~/Work/assets/fwjelaa-vault/` (`fwjelaa-ui-builder`, *What Craft Looks Like on Roblox*, CC BY 4.0).

- **Safe-area & scale discipline:** Split edge-to-edge art (`ScreenInsets = None`, `Active = false`) from interactive panels (`CoreUISafeInsets` / `DeviceSafeInsets`). Read `GuiService.TopbarInset` live (never hardcode top bar height). Author at `1920×1080` with ONE clamped device `UIScale` per branch (`>= 12 px` drawn text floor, `>= 44 px` touch targets, `>= 8 px` gaps); put hover/press pop on a child `UIScale` (`AnchorPoint = 0.5, 0.5`); never combine `TextScaled` with `AutomaticSize`; avoid retired `Gotham` (use heavy `FontFace` like `BuilderSansExtraBold`).
- **Input, motion & accessibility:** Bind `Activated` (not `MouseButton1Click`), set `GuiService.SelectedObject` on menu open for gamepad, route all UI tweens through one token module (`0.1–0.2 s` exits faster than `0.2–0.35 s` entrances, `In` easing with zero Back overshoot on exit), pause hidden idle shimmers, make rapid toggling (`10 taps/s`) settle on the last requested intent, and honour `GuiService.ReducedMotionEnabled` (swap movement for fades/color) plus `PreferredTextSize = Largest`.
- **Same-frame client response, server decision:** Answer combat, swings, throws, and purchases on the input frame locally while the server decides outcomes (using capped timestamp rewind for timing-critical blocks/parries). See [22-object-modeling-and-vfx.md](22-object-modeling-and-vfx.md) for the numeric VFX, lighting, camera-shake, and hub draw-call budgets.

## Quality-Score Ledger & Benchmark Discipline (`fwjelaa-vault`)

Source: `~/Work/assets/fwjelaa-vault/REVIEW.md`, `quality-score`, `council-method`, and *Luau Performance Patterns with Benchmarks* (CC BY 4.0).

- **Pre-flight -> Score -> Fix lowest -> Log -> Distill:** Before creating a model, map, UI, or VFX asset, write a 3–6 line pre-flight naming the known pitfalls to avoid. Score against a fixed rubric (`8.5/10` pass bar; any hard-gate failure caps score at `5.0`); fix only the lowest-scoring, highest-weight criterion per round (`<= 3` rounds); use blind median-of-3 reviewers (with calibration anchors, escalating only on split) for final pass/fail; log outcomes to a JSONL ledger and distill recurring wins/misses every ~10 assets (aligns directly with [17-own-edge-loop.md](17-own-edge-loop.md)).
- **Measure hot Luau properly:** Benchmark hot loops with warm-up + sink + median-of-7 + heap delta against real frame budgets; ignore micro-wins `< 0.1 ms/frame` and focus on structural wins (shared `BulkMoveTo` loops, client-side pooling, draw-call reduction).
