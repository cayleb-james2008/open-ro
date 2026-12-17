---
type: moc
status: active
updated: 2026-12-17
---

# Open-Ro vault home

This folder is a GitHub repo and an Obsidian vault at the same time. Start here, then follow the links. Every link is a relative Markdown link, so this page also works on GitHub.

Start: [Playbook](playbook/PLAYBOOK.md) - [glossary](GLOSSARY.md) - [scope & deadlines](SCOPE.md) - [coding standards](CODING_STANDARDS.md) - [standing rules](playbook/rules/standing-rules.md) - [game taste](playbook/rules/game-taste.md) - [decisions index](decisions/README.md) - [checks](playbook/checks/README.md) - [skills](skills/openro-quality/) - [how agents keep this vault](AGENTS.md)

Strategic spine & ADRs: [GLOSSARY.md](GLOSSARY.md) - [SCOPE.md](SCOPE.md) - [CODING_STANDARDS.md](CODING_STANDARDS.md) - [ADR-0001 Real IP & art](docs/adr/0001-real-ip-and-art-pipeline.md) - [ADR-0002 Studio seat & player panel](docs/adr/0002-studio-seat-and-player-panel-bar.md) - [ADR-0003 Trust ladder & factory decomposition](docs/adr/0003-trust-ladder-and-factory-decomposition.md)

Moved notes: [Anime Pixel X features](playbook/references/anime-pixel-x-features.md), [older art text](playbook/references/anime-pixel-x-art-history.md), [APX history](playbook/state/history/anime-card-legends.md), [card game history](playbook/state/history/untitled-anime-card-game.md)

Live tables: [Workflows and skills by status](Methods.base) - [All decisions](Decisions.base)

## Active games (owner, 15 Dec)

- Snipe For Packs (new, 16 Dec): [preset](playbook/presets/snipe-for-packs.md), [state](playbook/state/snipe-for-packs.md)
- Steal and Smith (parked, parts reused): [preset](playbook/presets/steal-and-smith.md), [state](playbook/state/steal-and-smith.md)
- Untitled Anime Card Game: [preset](playbook/presets/untitled-anime-card-game.md), [state](playbook/state/untitled-anime-card-game.md)
- Anime Pixel X: [preset](playbook/presets/anime-card-legends.md), [state](playbook/state/anime-card-legends.md)

## Playbook

- [Open-Ro Playbook](playbook/PLAYBOOK.md) - How to finish, grow and run a Roblox game, for an agent (Antigravity swarm, Claude desktop, anything that can read...
- [Historical: 2026-12-09 pause](playbook/PARKED.md) - Open-Ro stopped being a standalone game maker/IDE on 2026-12-09, because Roblox Build and Studio's agents make the...
- [Cayleb's standing rules (for any agent picking this up)](playbook/rules/standing-rules.md) - Cayleb brings a goal; take it to done on your own.
- [Delusional goals, proven floors (core principle)](playbook/rules/delusional-goals.md) - owner(2026-12-11), sending Hassan's test of Lauren Tan's post that prompts "should feel a little delusional": "Good but...

## Workflows

- [The factory loop: one closed loop from message to live game](playbook/workflows/00-factory-loop.md) - `scripts/factory.py`: where each game is, the next step, new games, building, measuring.
- [Economy and balance](playbook/workflows/01-economy-and-balance.md) - Write the pacing targets into state/<game>.md first.
- [Core loop design](playbook/workflows/38-core-loop-design.md) - 30-second, session and day loops; sinks, sources, rebirth, collection, social.
- [Server authority and saves](playbook/workflows/36-server-authority-and-saves.md) - remote validation, rate limits, session locks, migrations, hostile-value and data-loss tests.
- [Monetization](playbook/workflows/37-monetization.md) - receipts, pass ownership and free trials, live prices, paid random items.
- [Analytics and onboarding](playbook/workflows/39-analytics-and-onboarding.md) - funnels and economy events from day one, the first minute.
- [Mobile UI and performance](playbook/workflows/40-mobile-ui-and-performance.md) - phone first, measured budgets.
- [Live-ops safety](playbook/workflows/41-live-ops-safety.md) - flags, rollback, save compatibility, dated Roblox changes.
- [Policy, moderation and localization](playbook/workflows/42-policy-moderation-localization.md) - text filtering, maturity questionnaire, trading, translation.
- [Taste check](playbook/workflows/44-taste-gate.md) - per-game art bible with yes and no pictures, then a second reviewer before he sees it ([template](playbook/templates/art-bible.md)).
- [Art pipeline](playbook/workflows/02-art-pipeline.md) - Cayleb's art decisions are in decisions/ at the repo root (ART-001 to ART-018, newest first where they differ; ART-014...
- [Pixel fast path: pin to in-game still, without the takeover detours](playbook/workflows/02b-pixel-fast-path.md) - owner(2026-12-12): the attack effects from the takeover are "fine, as good as we're going to get with the pixel...
- [Polish loop checklist — copy per game](playbook/workflows/03b-polish-loop-checklist.md) - Copy into the game's task folder or state/<game>.md.
- [Polish loop — baseline, then highest-leverage slices](playbook/workflows/03b-polish-loop.md) - Trigger: you think the game is done, or the owner says "complete the game".
- [QA and playtest](playbook/workflows/03-qa-and-playtest.md) - Tools: scripts/verify_captures.py (real-PNG gate), scripts/gameplay_video.py (record, cut, check),...
- [Weekly update and live ops](playbook/workflows/04-weekly-update-and-liveops.md) - Release and announcement authority: ../rules/standing-rules.md and the selected game preset.
- [Ads](playbook/workflows/05-ads.md) - Spend cap is 1,000 Robux unless the owner says otherwise.
- [Discord](playbook/workflows/06-discord.md) - Prepare announcements and server changes independently.
- [Launch today: idea to public in one run](playbook/workflows/45-launch-today.md) - charts, repo and place, server, store, game page, the person-only steps, measuring.
- [Scout, measure, kill or grow](playbook/workflows/07-launch-loop.md) - Follow skills/openro-quality/launch-loop/SKILL.md.
- [Ask your game a question](playbook/workflows/08-ask-your-game.md) - Take the user's plain question ("why do people quit at level 3?") and answer it from the funnel numbers in...
- [Gameplay video for Home and the game page](playbook/workflows/09-gameplay-video.md) - Roblox plays an uploaded gameplay video in Recommended For You on Home and first on the game page (announced...
- [Update cadence and rollout](playbook/workflows/10-update-cadence.md) - Release and announcement authority: ../rules/standing-rules.md and the selected game preset.
- [Update run: a patch a day that grows the factory](playbook/workflows/23-update-run.md) - rank, fix with a failing check first, compare, publish, record what was learned.
- [Release: checks, build, publish authority, live parity, run line](playbook/workflows/35-release.md) - one path from a saved build to a live version.
- [Comparable bar loop: visual, motion, UI & sightline parity](playbook/workflows/33-comparable-bar-loop.md) - 6-dimension `scripts/bar_check.py --grade` parity gate (`>= 8.0`, zero player-noticeable gaps).
- [Live-play reference scout: isolated Sober capture & moment slicing](playbook/workflows/34-live-play-reference-scout.md) - isolated headless Sway + `grim` -> `capped ffmpeg` + `XTest` competitor scout via `scripts/live_play_scout.py`.
- [Achievements](playbook/workflows/31-achievements.md) - data-driven list, saved progress, rewards, free badges; modules in `playbook/modules/achievements/`.
- [Events: update events and automatic admin events](playbook/workflows/32-events.md) - same start in every server from server time, owner trigger, true odds; modules in `playbook/modules/events/`.
- [Radar: stay current with nobody in the loop](playbook/workflows/43-radar.md) - daily `scripts/radar.py` files checked web findings into [radar notes](playbook/radar/README.md).
- [Map build: plan, gray-box, then dress](playbook/workflows/25-map-build.md) - grid plan and walk test before art, one recipe per piece, hide the edge.
- [Game feel gate: could a stranger follow the game?](playbook/workflows/26-game-feel-gate.md) - blind before-and-after check of every tap, plus first screen, big moments, collectibles and prices.
- [Source intake: what he sends gets built](playbook/workflows/27-source-intake.md) - save, extract, ledger per game, build, player panel, report with pictures.
- [Asset jobs: one fresh session per asset](skills/openro-quality/asset-jobs/SKILL.md) - job sheets, fan-out runner, blind judge; also [video to R6 animation](skills/openro-quality/video-to-r6/SKILL.md).
- [Release packaging and asset parity](playbook/workflows/11-release-packaging.md) - Release and upload authority: ../rules/standing-rules.md and the selected game preset; prepare local artifacts first...
- [Short-form organic distribution and attribution codes](playbook/workflows/12-short-form-and-attribution.md) - Tools: scripts/tiktok_machine.py, scripts/flow_omni_video.py.
- [UI taste and layout presets](playbook/workflows/13-ui-taste-and-presets.md) - Tools: scripts/ui_readability_check.py, scripts/verify_captures.py.
- [Vibe-coding lessons from xQc's Roblox series — kept and rejected](playbook/workflows/14-vibe-coding-lessons.md) - Spot improvement mined 2026-12-12 from xQc's AI Roblox building series (playlist PLDjvTChhIpl0), judged against this...
- [Source-clip pixelate: ultimates and X-pairs from the real animated scene](playbook/workflows/15-source-clip-pixelate.md) - scripts/cutscene_sheet.py, yt-dlp, ffmpeg.
- [Own-edge loop: beyond what is public](playbook/workflows/17-own-edge-loop.md) - How outside methods become candidates, get tested on our own games, and only then become defaults (12 Dec 2026).
- [Community methods from kel's vault: the defaults](playbook/workflows/16-community-methods.md) - The defaults for 3D models, UI, maps and generators from the Roblox AI-dev community, 12 Dec 2026.
- [ForgeGUI + RoPilot + 8-Piece UI Kit](playbook/workflows/18-forgegui-ropilot-methods.md) - Production UI kit and Studio agent companion workflows.
- [Blender model & 100% voxel map workflow](playbook/workflows/19-twinplayz-blender-model-method.md) - Escalating stepped-voxel sheets, square-stud brick bakes, and 100% voxel-only map audits.
- [Game test-suite meta-workflow (7-layer pyramid & recursive graduation)](playbook/workflows/20-game-test-suite-meta-workflow.md) - 7-Layer Verification Pyramid (`scripts/test_suite_meta_audit.py`), recursive escaped-defect graduation, dynamic weather, House Jazz/Boom Bap + thwoky SFX, and Discord provisioning (`scripts/discord_server_provision.py`).
- [Player panel: many player types, one ranked report](playbook/workflows/24-player-panel.md) - cheap vision models play real Studio play as different players via `scripts/player_panel.py`.
- [Synthetic player persona playtest (15–20m blind cold-play)](playbook/workflows/21-synthetic-persona-playtest.md) - Blind 15–20m player-POV playtests via `scripts/persona_playtest.py` and 6 grounded `"Steal a ___"` player personas ([playbook/personas/README.md](playbook/personas/README.md)).
- [Stylized 3D object modeling & SOTA Roblox VFX](playbook/workflows/22-object-modeling-and-vfx.md) - MIT `object-modeling` ring/chamfer/recess/`buried.remove` Blender workflow paired with 3-tier Roblox VFX (emissive particles, layered beams/trails, 3D shockwave rings, damped camera shake + FOV kick + bloom pulse).
- [Character auras from words](playbook/workflows/46-character-auras.md) - any character's particle aura from one sentence: vocabulary, game-agnostic Luau kit, textures drawn by code, matched to show and card, with a judge step.
- [Video ad formulas: In This Town, luck number, ranking moments](playbook/workflows/48-video-ad-formulas.md) - three measured short-ad formulas (beats, captions, fonts, music, layout) with links only, and how to build them from real game capture.
- [discord-announcement-templates](playbook/workflows/discord-announcement-templates.md) - Voice: a friendly community helper talking with players.

### Workflow templates

- [End-to-end walkthrough matrix (template)](playbook/workflows/templates/e2e-walkthrough-matrix.md) - Copy into the game's task folder (or state/<game>.md) and fill it for THIS build.
- [Game feature map (user-POV template)](playbook/workflows/templates/game-feature-map.md) - Copy this file to features/README.md or docs/feature-map.md in your Roblox game repository and replace the bracketed...
- [Goal brief (delusional target, proven floor)](playbook/workflows/templates/goal-brief.md) - Goal: <outcome in plain words>, measured as <metric>, <lower|higher> is better.
- [ComfyUI graphs for the free local pixel route](workflows/comfy/README.md) - API-format exports (Workflow > Export (API)) used by scripts/comfy_run.py, set up as the pixel-animate-local skill...

## Presets

- [Anime Pixel X production preset (was Anime Card Legends)](playbook/presets/anime-card-legends.md) - owner(2026-12-11): the game is now branded Anime Pixel X.
- [Snipe for Anime Pixel production preset](playbook/presets/snipe-for-anime-pixel.md) - Target: ~/Work/projects/snipe-for-anime-pixel.
- [Untitled Anime Card Game production preset](playbook/presets/untitled-anime-card-game.md) - Target: ~/Work/projects/untitled-anime-card-game-v2 and its own delegated worktrees only.
- [Snipe For Packs production preset](playbook/presets/snipe-for-packs.md) - active; snipe packs, rip characters.
- [Steal and Smith production preset](playbook/presets/steal-and-smith.md) - parked 16 Dec; steal ore, forge gear.
- Parked (15 Dec): [Seal an Anime preset](playbook/presets/seal-an-anime.md), [Fly Anime into Space preset](playbook/presets/fly-anime-into-space.md).
- [Pixel route history](playbook/references/pixel-route-history.md) - the replaced 10 to 11 Dec pixel art routes.

## Game state

- [<game name>](playbook/state/GAME-TEMPLATE.md) - Template for a new game state file: what shipped, numbers, lessons and open items.
- [Anime Pixel X (was Anime Card Legends)](playbook/state/anime-card-legends.md) - owner(2026-12-11): renamed to Anime Pixel X; repo, place and group keep the old names.
- [Snipe for Anime Pixel](playbook/state/snipe-for-anime-pixel.md) - Page / link: none yet (no place, no publish).
- [Snipe For Packs](playbook/state/snipe-for-packs.md) - launching 16 Dec.
- [Steal and Smith](playbook/state/steal-and-smith.md) - parked; private place.
- Parked (15 Dec): [Seal an Anime](playbook/state/seal-an-anime.md), [Fly Anime into Space](playbook/state/fly-anime-into-space.md), [Break and Steal an Anime Egg](playbook/state/break-and-steal-an-anime-egg.md), [v2](playbook/state/break-and-steal-an-anime-egg-v2.md), [Reel a Myth](playbook/state/reel-a-myth.md), [Smith for Loot](playbook/state/smith-for-loot.md), [Sneeze for Eggs](playbook/state/sneeze-for-eggs.md), [Steal a Meme Pack](playbook/state/steal-a-meme-pack.md), [Untitled Anime Tower Defense](playbook/state/untitled-anime-tower-defense.md), [Untitled Street Game](playbook/state/untitled-street-game.md).
- [Untitled Anime Card Game](playbook/state/untitled-anime-card-game.md) - Page / link: roblox.com/games/112916648108736 (live, ages 16+; Creator Hub asks for 100 highly engaged players, 1 at...

## Checks

- [Gates before anything ships](playbook/checks/README.md) - Content safety. No blood, gore, wounds or substances (smoking, vaping, drugs), nudity or revealing outfits in any...
- [Luau anti-slop and Studio-mock audit](playbook/checks/luau-quality/README.md) - Deterministic, read-only Trust Pyramid audit for Roblox/Luau game repositories (scripts/luau_slop_audit.py, Python 3...
- [Project copy checks](playbook/checks/name-gate/README.md) - This optional helper checks project-configured copy terms and internal labels.
- [Repo invariants gate](scripts/verify_invariants.py) - pack, vault, strategic spine, factory.py line ceiling (<=1550L), zero /home/<user> paths, and 2027 Roblox API deadline audit.
- [Factory gate orchestration & freshness](scripts/factory_gates.py) - deep gate planning, execution, input hashing, JSON summarization, checksummed evidence, and freshness/readiness checks.
- [2027 Roblox API deadline audit](scripts/roblox_deadline_audit.py) - static Luau gate for RejectCharacterDeletions, client cross-player PlayerOwnsBundleAsync, and GetProductInfoAsync.ProductId.

## Decisions

- [Decisions index](decisions/README.md) - the owner rulings table, one file per decision
- [All decisions by status](Decisions.base) - live Bases table, newest first
- [ART-001: No paid PixelLab plan; the free route has to match PixelLab, at one consistent quality](decisions/ART-001-no-paid-pixellab.md)
- [ART-002: Characters at about twice the old pixel density: 128 px canvases, bosses 192](decisions/ART-002-sprite-size.md)
- [ART-003: 8 to 12 drawn poses per action at 24 fps, with holds](decisions/ART-003-drawn-poses.md)
- [ART-004: No ChatGPT image generation for animation frames](decisions/ART-004-no-chatgpt-frames.md)
- [ART-005: Real anime characters only, in covered outfits from the show, never invented ones](decisions/ART-005-real-ip-show-outfits.md)
- [ART-006: No green fringe, no ghosted or overlaid frames](decisions/ART-006-clean-frames.md)
- [ART-007: Nothing clips out of frame, neither the character nor any effect](decisions/ART-007-no-clipping.md)
- [ART-008: Character animations come from a start/end pose sheet, with Omni 1.2 Flash drawing the motion between](decisions/ART-008-keypose-sheet-omni.md)
- [ART-009: One Omni clip per whole action, from its start key; where it ends is a note, not a reject](decisions/ART-009-whole-action-omni-clips.md)
- [ART-010: Lock the camera in convert; the body stays the start key's size and planted feet stay put](decisions/ART-010-locked-camera.md)
- [ART-011: Omni prompt rules and the pass rule (effects, hit, acceptance)](decisions/ART-011-prompt-and-pass-rules.md)
- [ART-012: padded framing, edge-touch reruns, parallel generations](decisions/ART-012-padded-framing-parallel-seeds.md)
- [ART-013: Ingredients route for Omni clips (start and end poses)](decisions/ART-013-ingredients-route.md)
- [ART-014: Pixel-art characters are animated frame by frame from the owner's 4x4 reference sheet (ACL and pixel art only)](decisions/ART-014-frame-by-frame-pixel-default.md)
- [ART-015: Effects are their own layer at the sprite's pixel size, and uncovered-looking bodies are flagged (ACL and pixel art)](decisions/ART-015-effect-layer-and-cover-check.md)
- [ART-017: Code-drawn pixel characters as a route with no image generation (proposed)](decisions/ART-017-code-drawn-characters-option.md)
- [ART-016: Cutscenes start from one image holding both frames, with references](decisions/ART-016-cinematic-one-shot-frames.md)
- [ART-018: Real IP characters in every game and asset; zero IP refusals; no agent narrows it (owner, 16 Dec)](decisions/ART-018-real-ip-always.md)

## Skills

One folder per skill under skills/openro-quality/. Each link opens that folder SKILL.md.

- [AAA Roblox Workflows (Clean-Room)](skills/openro-quality/aaa-roblox-workflows/SKILL.md) - Seven AAA Roblox production workflows adapted from open-source game engines: Effekseer 4x4 VFX flipbooks, Material Maker 4-map...
- [Ads optimizer](skills/openro-quality/ads-optimizer/SKILL.md) - Run and tune a game's Roblox ads day to day: adopt the campaign, read plays from Ads Manager, pause weak thumbnails, brief new...
- [Animated UI forge](skills/openro-quality/animated-ui-forge/SKILL.md) - Animate UI that used to be static (card frames, the game logo, banners, buttons, menu transitions, backdrops) with the same video...
- [Anime Art Forge (OpenRO Built-In Default Pipeline)](skills/openro-quality/anime-art-forge/SKILL.md) - Default high-craft anime art, single-reference style-locked Night+Day UI icon pipeline, Zero-Lazy-Icons & tiered upgrade...
- [Cutscenes, team-ups, ultimates and animated backgrounds](skills/openro-quality/cinematic-cutscene/SKILL.md) - Use when a game needs a team-up, pair-up, ultimate or other one-off cutscene, a short cinematic shown in a pop-up panel, or an...
- [Content safety](skills/openro-quality/content-safety/SKILL.md) - Hard all-ages rule for every image Open-Ro makes or imports: no blood, gore, wounds, or substances (alcohol, smoking, vaping,...
- [Forma modeling](skills/openro-quality/forma-modeling/SKILL.md) - Build blocky Roblox props, pets, creatures and capsules as code with Forma (fast, free, verified watertight) through...
- [Game feel and juice](skills/openro-quality/game-feel-juice/SKILL.md) - Numeric game-feel bar for Roblox simulators (hit/crush/break impact, coin and gem rewards, capsule/egg openings, UI tweens,...
- [Hero Forge Quality](skills/openro-quality/hero-forge-quality/SKILL.md) - The quality bar and exact tool loop for a hero 3D asset in OpenRO.
- [Icon craft bar](skills/openro-quality/icon-craft-bar/SKILL.md) - The measurable quality bar, per-kind recipes and generate-audit-critic-regenerate loop for Roblox simulator/anime game icons...
- [Launch loop](skills/openro-quality/launch-loop/SKILL.md) - Scout, ship small, measure, then kill or grow each game, and learn from every publish.
- [Monetization, Multi-Page Modals & Production Plaza Bar](skills/openro-quality/monetization-and-pages/SKILL.md) - Clean-room obsidian-glass HUD, multi-page Collection/Summon-Store/Battlepass UI flows, configurable MarketplaceService Robux...
- [Object modeling (MIT `arthur-pedro/blender-object-bundle`)](skills/openro-quality/object-modeling/SKILL.md) - Stylized toy low-poly Blender modeling (`rings.py`, `measure.py`, `workshop.py`, `buried.py`, `architecture.py`): ring-by-ring floors, 2-3x thickened trim, single chamfer, recesses, ~2% lean, `plate_roof`/`bend_roof`, and buried-face culling.
- [Pixel animation: the model draws every frame](skills/openro-quality/pixel-animate-from-chatgpt/SKILL.md) - Use when making or remaking any pixel-art character (default route: 128 px master, PixelLab draws the animation frames), goon or...
- [Pixel animation, free and local: open video model draws, code snaps to the master](skills/openro-quality/pixel-animate-local/SKILL.md) - Fallback routes for pixel-art animation in an Open-Ro game (the default is now frame by frame in the pixel-keyframe skill,...
- [Frame-by-frame pixel animation from the owner's reference sheet](skills/openro-quality/pixel-keyframe/SKILL.md) - Use when animating a pixel-art character, goon or boss for an Open-Ro game frame by frame from the owner's own 4x4 (or older 4x3)...
- [Code-drawn pixel characters](skills/openro-quality/code-sprites/SKILL.md) - Draw and animate pixel characters in code with no image model, one cheap worker per character.
- [Pixel Sprite Forge (3-Lane Hybrid -> Roblox)](skills/openro-quality/pixel-sprite-forge/SKILL.md) - 3-lane hybrid pixel-art workflow for Open-Ro powered by 0x0funky/agent-sprite-forge: (1) generate2dsprite ruler-locked pixel...
- [Placeholder art slots](skills/openro-quality/placeholder-art-slots/SKILL.md) - When a character, pet, icon or poster cannot be made as final art yet, ship a plain placeholder tagged with the real subject it...
- [Polished HUD](skills/openro-quality/polished-hud/SKILL.md) - The quality bar and exact tool loop for a Roblox HUD in OpenRO.
- [Reference first](skills/openro-quality/reference-first-craft/SKILL.md) - Build models, animations, effects, maps and UI from a reference, then compare and fix until they match.
- [Reference to Roblox model](skills/openro-quality/reference-to-roblox-model/SKILL.md) - Make higher-quality textured Roblox 3D weapons, props, buildings or creatures from a short brief using a reference, a real mesh,...
- [Stylized Craft Bar](skills/openro-quality/roblox-craft-bar/SKILL.md) - Clean-room craft bar for stylized Roblox UI, SmoothVoxel worlds, PBR assets, and hero units in OpenRO.
- [Studio Production Pipeline (Phased Departments & Visual Critique)](skills/openro-quality/studio-pipeline/SKILL.md) - Phased 9-department AAA Roblox production workflow (Director, Architect, Sculptor, Artisan, Lookdev, Engineer, Juice, Economist,...
- [TikTok Content Machine (ChatGPT Image Gen + Google Flow Omni 1.2 Flash)](skills/openro-quality/tiktok-content-machine/SKILL.md) - On-demand Open-Ro playbook workflow for generating 4-6 post batches of Roblox story TikToks using ChatGPT Image Gen (consistent...
- [Trending Simulator Production Systems Bar (Clean-Room)](skills/openro-quality/trending-simulator-systems/SKILL.md) - Production architecture bar for front-page 10k-100k CCU Roblox simulator, collector, and gacha games: session-locked DataStores,...
- [UI critic rubric](skills/openro-quality/ui-critic-rubric/SKILL.md) - A weighted 0-10 scoring rubric and critic instructions for judging Roblox game UI and icon screenshots (icons, hierarchy,...
- [UI style lock](skills/openro-quality/ui-style-lock/SKILL.md) - How a game keeps one UI look.
- [UI style recipes](skills/openro-quality/ui-style-recipes/SKILL.md) - Pick and build a Roblox UI style from the player's references, defaulting to the Dark ACX Obsidian toolset preset.
- [VFX and model pipeline](skills/openro-quality/vfx-model-pipeline/SKILL.md) - Make VFX and 3D models look like the best Roblox AI tools (ForgeGUI, Roblox Assistant).
- [Watch and Map (Strict Watch-Only Research)](skills/openro-quality/watch-and-map/SKILL.md) - Watch-only competitive research for Roblox games.
- [World Craft Bar](skills/openro-quality/world-craft-bar/SKILL.md) - Zero-lollipop 3D environment, architecture, lighting, and non-overlapping world billboard standard for OpenRO.

## Docs

- [Ads optimizer](docs/ADS-OPTIMIZER.md) - Open-Ro tunes a game's Roblox ads from its analytics.
- [OpenRO v0.11 API: Universal Anything-to-API / Anything-to-CLI Tool Adapters (#52)](docs/API-V011-adapters.md) - Contract for @openro-ui, @openro-agent, and @openro-team.
- [OpenRO v0.11 API: Shared Secrets, Open Cloud, Reference Search, Art & Audio/Mesh Assets](docs/API-V011-assets.md) - Contract for @openro-ui, @openro-agent, @openro-team, and the game drivers.
- [OpenRO v0.12 — Creator Hub CDP Automation & Open Cloud Pipeline Upgrades](docs/API-V011-creator-hub.md) - Documents the HTTP routes, Rust helpers, security guarantees, and Open Cloud pipeline upgrades added for #68 and #69.
- [OpenRO v0.11 API — Stylized Blender Mesh Pipeline](docs/API-V011-mesh.md) - Headless Blender mesh pipeline producing Roblox-ready, UV-unwrapped, Cycles-baked props (colour multiplied by ambient...
- [OpenRO v0.11 — Study Ledger & Contract-Driven Checks (`#62`)](docs/API-V011-study.md) - Loopback-only HTTP API (403 Forbidden for non-loopback Host) and Rust library contract in crate::study_check for #63...
- [OpenRO v0.11 API: Teamwork Mode (Multi-Agent Board, Scheduler & Verifier Gate)](docs/API-V011-teamwork.md) - Contract for @openro-ui and qa-openro.
- [OpenRO v0.11 API: projects, sync, playtest runner, Open Cloud](docs/API-V011.md) - Contract for @openro-ui and the game workers.
- [Asset Forge v1.40.0](docs/ASSET-FORGE-v140.md) - A first-class, reusable Reference-Blended Sheet -> Image-to-3D -> Blender Polish pipeline.
- [Asset Forge v1.41.0 — agent-native parts workflow](docs/ASSET-FORGE-v141.md) - Agent-native parts workflow for Asset Forge v1.41.0.
- [End-to-End Autopilot map — OpenRO v1.40.0](docs/E2E-AUTOPILOT-v140.md) - Scope: an honest map of what the code in this branch actually does.
- [Handoff: VFX and model quality (Dec 8 2026)](docs/HANDOFF-vfx-models.md) - Done: - Skill vfx-model-pipeline: lighting/bloom preset, layered effects, image-to-3D budgets, asset contract. -...
- [Handoff (8 Dec 2026)](docs/HANDOFF.md) - Handoff note from 8 Dec 2026.
- [Releasing Open-Ro](docs/RELEASING.md) - How Open-Ro releases are built and published.
- [Open-Ro v3 Roblox Craft Constitution (Primary-Sourced Architecture)](docs/ROBLOX-CRAFT-CONSTITUTION.md) - Every Open-Ro crate, Blender/ChatGPT craft pipeline, Luau kit, swarm role charter, and verification gate enforces these...
- [Note for the desktop: cutscenes start from one image with both frames (Dec 11)](docs/desktop-note-cinematics-20261211.md) - Why: Cayleb, Dec 11: team-ups, ultimates and anything that needs a cutscene can play as a short cinematic in a pop-up...
- [Desktop note: delusional goals, proven floors (Dec 11)](docs/desktop-note-delusional-goals-20261211.md) - From now on, every goal you hand a worker that has a number in it reads like this:
- [Note for the desktop: put the new effect layer on the ACL cast (Dec 11)](docs/desktop-note-effect-layer-cast-20261211.md) - Why: Cayleb graded the new effect layer on Dec 11, "Looks right" and "Looks drawn in", and asked for it to be the...
- [Note for the desktop: Finger Bearer gets a robe, and effects now blend in (Dec 11)](docs/desktop-note-finger-bearer-robe-20261211.md) - Why: Cayleb, Dec 11: "finger bearers gotta keep a shirt/rope, its a fully nude looking cursed spirit, even with no...
- [Note for the desktop: ACL animation is frame by frame now (Dec 11)](docs/desktop-note-frame-by-frame-20261211.md) - What changed: Cayleb made frame by frame the default for Anime Card Legends and for pixel-art character animation...
- [v1.41.0 Swarm-by-default API](docs/v141-swarm-api.md) - Swarm is the default execution model for every OpenRO chat task.
- [v1.42.0 - Sober confined Vulkan backend](docs/v142-sober-vulkan.md) - Sober confined Vulkan backend (v1.42.0).
- [OpenRO v1.43.0 — Phase 0 Empirical Capability Audit (2026-11-28)](docs/v143-phase0-audit.md) - Phase 0 empirical capability audit, 2026-11-28.
- [v1.43.0 - Sober host compositor audit (evidence-only)](docs/v143-sober-host-audit.md) - Evidence-only audit of the Sober host compositor.
- [Open-Ro v2.0.1 — Studio Pipeline Architecture](docs/v200-studio-architecture.md) - SmoothVoxel Terrain Engine (src/terrain.rs) - Tool: terrain_sculpt / POST /api/projects/:id/terrain/sculpt - Generates...
- [Voxel 3D methods removed (2026-12-12)](docs/voxel-methods-removed-20261212.md) - Owner, 2026-12-12, on the game that used them: "please wipe everything weve done in terms of work, save that our...

## Top-level docs

- [Open-Ro README](README.md) - Workflows, skills and scripts that let a coding agent make and grow Roblox games.
- [Installing Open-Ro](INSTALL.md) - If the user sent you https://github.com/cayleb-james2008/open-ro and asked you to install Open-Ro, run these steps:
- [v1.52.0 (2026-11-30)](CHANGELOG.md) - Games start from one core player: the launch loop now asks for one reference game, one player type, one core mechanic...
- [Contributing to open-ro](CONTRIBUTING.md) - Thanks for contributing to open-ro.
- [Security Policy](SECURITY.md) - Security fixes are applied to the latest minor release on main.
- [Contributor Covenant Code of Conduct](CODE_OF_CONDUCT.md) - We as members, contributors, and leaders pledge to make participation in our community a harassment-free experience for...
