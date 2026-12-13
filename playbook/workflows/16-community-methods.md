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

## Responsive UI Polish, HUD Slots & Motion Verbs (`fwjelaa-vault`)

Source: `~/Work/assets/fwjelaa-vault/` (`fwjelaa-ui-builder`, *HUD Design*, *UI Motion Language and Timing*, *What Craft Looks Like on Roblox*, `Porcelain-Line-FREE-kit`, `UI-Icon-Pack`, CC BY 4.0).

- **Declarative HUD Slot Lanes (Overlap-Free by Construction):** Never hand-position HUD badges feature-by-feature. Declare stackable lanes (`TOP`, `RIGHT_BOTTOM`) with `8px` gaps, `belowInset = true` (`GuiService.TopbarInset.Max.Y + 8`), and `fit = true` (`SlotScale` clamped `0.55..1.0` on short phones), running automated overlap checks against the exact placement function. Keep the center third clear for the world; put status near the top, one giant primary action where the thumb/eye rests at the bottom, and grouped square menu buttons on the left rail.
- **Safe-area, TopBar clickability & modal click-sinks:** Split edge-to-edge art (`ScreenInsets = None`, `Active = false`) from interactive panels (`CoreUISafeInsets` / `DeviceSafeInsets`). Read `GuiService.TopbarInset` live and keep top-right interactive HUD buttons (`SFX: ON`, etc.) at **`Y >= 46`** with `Active = true` so Roblox's CoreGui TopBar strip never eats clicks. Full-screen modal backdrops/scrims MUST set **`Active = true`** so underlying HUD buttons cannot steal clicks, and FTUE/Toast notifications must dock clear of primary CTAs (`DEPLOY` / `SUMMON`). Author at `1920×1080` with ONE clamped device `UIScale` per branch (`>= 12 px` drawn text floor, `>= 44 px` touch targets, `>= 8 px` gaps); put hover/press pop on a child `UIScale` (`AnchorPoint = 0.5, 0.5`); never combine `TextScaled` with `AutomaticSize`; avoid retired `Gotham` (use heavy `FontFace` like `BuilderSansExtraBold`).
- **`UIScale`-invariant `ScrollingFrame` virtualization & hidden-modal preload (`scripts/escaped_defect_audit.py`):** Never compare scaled `CanvasPosition.Y` directly against raw unscaled pixel strides when culling `ViewportFrame`s — always test screen-space `AbsolutePosition.Y` / `AbsoluteSize.Y`. Preload hidden-modal icons, Deal cards, Zone emblems, and `UiKitSlices` textures via `ContentProvider:PreloadAsync` at boot; back 9-slice modals with an instant opaque `ModalSolidBacking` (`BackgroundTransparency <= 0.06`) + stroked `CloseXLabel` behind close icons; wrap `ViewportFrame` previews in permanent `WorldModel`s centered by `pivotOffset = -bboxCF.Position` with `Heartbeat:Once` camera nudges on open and scroll.
- **5 UI Motion Verbs & Interruption Safety:** Route every UI tween through one token module: **Enter** (`Out` / `Back Out` from scale `0.92`, `0.18–0.30 s`), **Exit** (`Quad/Quint In`, `0.10–0.18 s` — ~`0.54–0.75×` enter, **NEVER `Back In`** on exits), **Move** (`clamp(0.12 + 0.012*sqrt(px), 0.15, 0.45)` in screen px), **Feedback** (`0.06–0.12 s` down / `0.20–0.30 s` back), and **Emphasis** (`0.25–0.45 s`). Accept input from the first visible frame, check `Enum.PlaybackState.Completed` AND current open intent before hiding so rapid `10 taps/s` toggling settles cleanly, pause hidden idle shimmers, bind `Activated` + `GuiService.SelectedObject` for gamepad, and honour `GuiService.ReducedMotionEnabled` (swap movement for fades/color) plus `PreferredTextSize = Largest`.
- **Iconography & Reference Packs:** Treat downloaded community UI packs (`roblox_ui_references`, `UI-Icon-Pack`) as look-only references unless per-folder licenses are cleared (e.g., CC0 rank/keyboard folders only); ship cohesive style-locked custom icons readable at `40 px` with crisp dark outlines and subtle shadows.
- **Same-frame Client Response + Pure Lune-Tested Feel Curves:** Answer combat, swings, throws, and purchases on the input frame locally while the server decides outcomes (using capped timestamp rewind for timing-critical blocks/parries). Keep tension/pacing/reveal timing curves in pure, deterministic, Lune-tested Luau modules driven by lightweight Server Attributes, and unit-test every edge race (spam click mid-reveal, death mid-cutscene, walking out mid-animation). See [22-object-modeling-and-vfx.md](22-object-modeling-and-vfx.md) for numeric VFX, animation, cutscene, lighting, camera-shake, and hub draw-call budgets.

## Simulator Map Grammars & Measured Engine Gotchas (`fwjelaa-vault`)

Source: `~/Work/assets/fwjelaa-vault/unpacked/Roblox-Maps-by-fwjelaa/` (`research/00-measured.md`, `research/04-stylized-and-level-design.md`, `roblox-art-pipeline`, CC BY 4.0 / credit: fwjelaa, FWJ STUDIOS).

- **Pick One Map Grammar Up Front:** `Linear Route` (spawn -> biome bands -> giant hero weenie at far end, ground arrows + 1-tap `SPAWN` return), `Hub-and-Spoke` (central meta hub + `×2.5–3` cost-laddered gated zones), `Symmetric Quadrants` (4–6 plots with generous negative space + edge shops + central event hub), `Two-Row Lane` (bases facing a central walkway with bright green entry pads), or `Vertical Ascent` (terraced landmark gates climbing upward).
- **Hard Movement & Scale Metrics:** At Roblox default `WalkSpeed = 16`, `JumpHeight = 7.2`, `Gravity = 196.2`, max flat jump is `~8.7 studs` — cap required jumps at **`<= 6 studs`**, doors/halls `>= 10 studs`, and place a POI every `80–130 studs` (`5–8 s` walk).
- **Measured Roblox Material & Mesh Gotchas:**
  - `MaterialVariant.ColorMap` multiplies by `Part.Color`: default grey `(163,162,165)` darkens textures ~36% — set `Part.Color = Color3.new(1, 1, 1)` under textured `MaterialVariant`s.
  - GLB color-only alpha textures (`MeshPart.TextureID`) render **black** at `Transparency = 0` — use `SurfaceAppearance.AlphaMode = Transparency` (or `Transparency = 0.02`).
  - Share one `MeshId` across repeated props for GPU instancing (never Unions for repeated props); set `CollisionFidelity = Box` on small decor via `ApplyMesh(AssetService:CreateMeshPartAsync(...))` when scripting.

## Quality-Score Ledger & Benchmark Discipline (`fwjelaa-vault`)

Source: `~/Work/assets/fwjelaa-vault/REVIEW.md`, `quality-score`, `council-method`, and *Luau Performance Patterns with Benchmarks* (CC BY 4.0).

- **Pre-flight -> Score -> Fix lowest -> Log -> Distill:** Before creating a model, map, UI, or VFX asset, write a 3–6 line pre-flight naming the known pitfalls to avoid. Score against a fixed rubric (`8.5/10` pass bar; any hard-gate failure caps score at `5.0`); fix only the lowest-scoring, highest-weight criterion per round (`<= 3` rounds); use blind median-of-3 reviewers (with calibration anchors, escalating only on split) for final pass/fail; log outcomes to a JSONL ledger and distill recurring wins/misses every ~10 assets (aligns directly with [17-own-edge-loop.md](17-own-edge-loop.md)).
- **Measure hot Luau properly:** Benchmark hot loops with warm-up + sink + median-of-7 + heap delta against real frame budgets; ignore micro-wins `< 0.1 ms/frame` and focus on structural wins (shared `BulkMoveTo` loops, client-side pooling, draw-call reduction).
