---
name: tiktok-content-machine
description: On-demand Open-Ro playbook workflow for generating 4-6 post batches of Roblox story TikToks using ChatGPT Image Gen (consistent 9:16 keyframes, Instant tier) + Google Flow Omni 1.2 Flash (720p 9:16 video clips with native dialogue and SFX) + FFmpeg safe-zone assembly and closed-loop per-video promo-code attribution.
---

# TikTok Content Machine (ChatGPT Image Gen + Google Flow Omni 1.2 Flash)

On-demand Open-Ro playbook workflow (explicitly **not** an unattended background cron or daemon, per owner direction 2026-12-10) for producing **4–6 post batches** of Roblox short-form organic videos without paid Roblox ads or third-party video-credit platforms.

## Stack and owner rules (2026-12-10)
- **Invocation model:** On-demand workflow run from Open-Ro's playbook when launching or pushing a game — never installed as an unattended background timer.
- **Studio TikTok account:** `@harmony.games.rblx` (default `--expected-handle`; fail-closed guard refuses any other signed-in account).
- **Credits:** Google Flow `Omni 1.2 Flash` credits are greenlit by the owner (2026-12-10) when running this workflow; always pass `--max-credits` as a safety ceiling.
- **Keyframes / Character Visual Style (`owner, 2026-12-15`):** Aligned with `/home/cayleb/Work/vault/references/roblox-icon-style/owner-curated-20261215/STYLE-BAR.md` and `tiktok-content-machine` Stage 1->2->3: blocky Roblox-esque R6/R15 characters rendered in **2D hand-drawn anime ink + painterly cel-shading** (`ref-icon-defeat-anime.png`, `ref-icon-steal-an-anime-pack.png` — **ZERO plastic 3D SmoothPlastic bevels or boxy header/footer overlays!**) with dramatic movie camera angles (worm's-eye low angles, Dutch tilts, whip-pans, foreground depth).
- **3-Stage Apotheka-Style `"In This Town"` -> `Omni 1.2` Pipeline (`owner, 2026-12-15`):**
  1. **Stage 1 — Real 3D `town-story-engine` Story Render (`$0`, `render-previz --previz-engine town-story-engine` default):** Uses MIT `CocajolaOffical/town-story-engine` (Blender 5.3.0 EEVEE, real R6 Roblox avatars + catalog clothing, Potemer spring-bounce acting, real 3D town sets + `life` crowd extras, Edge/Kokoro narration + `pocketsphinx` word timings + `Fredoka-var.ttf` one-word pop captions, gated by `make_video.py check` `0 problem(s)`) to produce a full **45–60s 11-beat `"In This Town"`** (`--story-format in-this-town` default, or `30–35s` `--story-format sanji-30s`) with `1.4–2.6s` rapid cuts. Never replace this with crude 2D Pillow rectangles (`pillow-fallback` is strictly offline test-only).
  2. **Stage 2 — Optional `Omni 1.2 Flash` Visual & VFX Polish (`render-clips`):** Only when Flow VFX adds value, feeds Stage-1 rendered clips (`--video-ref`) + character/boss `--ingredient` refs into `Omni 1.2 Flash` (`9:16`, `720p`, `--max-credits` capped).
  3. **Stage 3 — Clean Trending Assembly (`assemble`):** Burns clean bold white/yellow `Fredoka-var.ttf` center-pop captions (thick black outline + soft shadow at `~62%` height, **ZERO boxy header/footer bars** and **NEVER** `"REAL IN-GAME FOOTAGE — <RAID>"` / `"PLAY:"` banners!), weaves a real GPU-accelerated Sober gameplay cut (**fail-closed `>= 18` real unique FPS via `mpdecimate`, NEVER stuttery `Xvfb :99` software captures**), optional ducked music bed (`-10 dB`), and centered game logo + `CODE: <CODE>` wrap-up (`1080x1920`, `30fps`, `-14 LUFS`).
- **Quiet background Chromium CDP 9222 tabs (`owner, 2026-12-15`):** All Flow / TikTok / ChatGPT CDP scripts MUST open tabs via `scripts/cdp_quiet_tab.py` (`open_quiet_page(..., group=...)`, `Target.createTarget(..., background=True)` + `agent-tab-groups` extension). Never call raw `new_page()` or `bring_to_front()`, never restart Chromium, and close every agent tab when done.
- **Video clips:** `scripts/flow_omni_video.py` driving **Google Flow `Omni 1.2 Flash`** (`9:16`, `720p`, `Frames` mode, `x1`, `~15–24 credits` per 8s clip, native voice + SFX baked into each clip) over the shared Chromium CDP `9222` profile.
- **Real gameplay + centered logo wrap-up + OpenMotion polish (`owner, 2026-12-15`):** Every short-story video MUST embed a **real Studio gameplay clip from the actual game** (`--gameplay-clip`), finish with a **centered game-logo + `CODE: <CODE>` wrap-up scene** (`--game-logo`), and compose motion-graphics transitions/outro polish through **OpenMotion** (`openmotion_*` MCP tools / `openmotion-director` + `openmotion-production`, never hand-editing `~/.local/share/openmotion/data/*.json`). `scripts/tiktok_machine.py assemble` provides the headless FFmpeg verification path (`1080x1920`, `30fps`, `-14 LUFS`, embedding both gameplay cut and centered logo wrap-up).
- **Open-source Roblox viral-short baselines (`playbook/references/open-source-tools.md`):** Positive-only Roblox R6 traits (`2x2x1` torso, flush `1x2x1` limbs, `1x2x1` beveled rectangular block hands, `1.2x1.2x1.2` rounded barrel head, flat 2D face decals, glossy `SmoothPlastic`; never put defect words like `"no fingers"` in positive prompts) adapted from MIT `yuzhang-zhong/roblox-style-video`, Frame-1 motion filling within `6` frames + varied hook actions adapted from MIT `CocajolaOffical/town-story-engine`, and readable character by `1.5s` / `1.4–2.6s` median cuts / `8–12 dB` ducked music bed adapted from MIT `laSenu/roblox-in-this-town`.
- **Account-locked upload:** `scripts/tiktok_machine.py upload` enforces a fail-closed `--expected-handle` check against live TikTok Studio (`tiktok.com/tiktokstudio`) before touching the upload page, defaults to `--draft`, and refuses live `--publish` unless `--armed` is passed after explicit owner approval. Verified (`2026-12-15`): TikTok Studio Desktop Web on `@harmony.games.rblx` currently exposes only `[Post]` (`post_video_button`) and `[Discard]` (`discard_post_button`) with **no `Save draft` button**, so `--mode draft` verifies upload/handle without submitting and waits for explicit owner choice (local review, private `Only you`, `Schedule`, or armed live `--publish`).
- **Separation rule:** Keep Roblox Home / game-page gameplay preview videos (`playbook/workflows/09-gameplay-video.md`, real Studio footage, zero voiceover/overlays) strictly separate from external TikTok story posts.

## On-Demand 4–6 Post Batch Workflow

### Step 0 — Viral hook teardown & real-game grounding (never generic slop)
owner(2026-12-15): `"You gotta include the actual enemies. You can't just have the story be a short story of random slop. It has to be actual references from the game. The enemies that chase the character could be enemies that are in a raid in our game or from the event or something."`
1. Read the target game's real boss/enemy/raid/event configs and art assets BEFORE writing any prompt.
2. Every post MUST name a real in-game enemy (`--enemy`), attach that enemy's real reference image (`--enemy-ref`), set the conflict inside a real in-game raid/boss fight/event (`--raid-or-event`), include a **real Studio gameplay clip** (`--gameplay-clip`), and include a **centered game logo PNG** (`--game-logo`) for OpenMotion composition (`openmotion_brief.json`). Generic villains ("bullies", "demon boss", "shadow boss") or missing gameplay/logo/OpenMotion config fail `check-grounding` / `render-clips` / `assemble`.
3. Pull 3 breakout Roblox story TikToks in the same genre and verify:
   - Motion fills the frame within the **first 6 frames** (character readable by `1.5s`, payoff moment first — vary hook action per video).
   - No shot holds longer than **3 seconds** (median `1.4–2.6s`).
   - The **11-beat `"In This Town"` arc (`45–60s`, default `--story-format in-this-town`)** or **5-beat Sanji arc (`30–35s`, `--story-format sanji-30s`)** mirrors the actual game: `Rule -> Mechanics -> Proof A/B -> Exception/Loophole -> Trouble @35% -> Escalation -> Idea @64% -> Twist @74% -> Seamless Gameplay Cut -> Punch Callback -> Centered Logo + CTA Code Wrap-Up`. Zero `"REAL IN-GAME FOOTAGE"` banner!
   - `--gameplay-clip` MUST pass the **`>= 18` real unique FPS** `mpdecimate` gate (captured via GPU-accelerated Isolated Sober `scripts/live_play_scout.py --fps 30`, NEVER `2–3 FPS` `Xvfb :99` software captures).

### Step 1 — Plan the daily batch (`scripts/tiktok_machine.py plan`)
```bash
python3 scripts/tiktok_machine.py plan \
  --game "Anime Pixel X" \
  --hero "Shadow Monarch" \
  --hero-ref <path/to/hero_ref.png> \
  --enemy "Ant King" \
  --enemy-ref <path/to/enemy_ref.png> \
  --raid-or-event "Jeju Ant Cave Raid" \
  --gameplay-clip <path/to/real_gameplay.mp4> \
  --game-logo <path/to/game_logo.png> \
  --out <scratch-or-game-dir>/tiktok-batch-YYYY-MM-DD \
  --count 5 \
  --code-prefix APX \
  --expected-handle @harmony.games.rblx
```
This writes:
- `batch.json` — 4–6 posts rotating across 6 core-loop story archetypes, each with 4 single-line ChatGPT keyframe prompts, 3 Google Flow Omni 1.2 Flash 8s prompts (with dialogue + SFX), caption, pinned comment, and unique sequential tracking code (`SHADOW01`..`SHADOW05`).
- `attribution_codes.luau` — drop-in table for the game's `UPD -> Codes` tab (every code grants the exact same starter boost and logs `code_redeemed` to server telemetry).

### Step 2 — Stage 1 Code-Animated 3D Previz (`$0`, `render-previz`)
```bash
python3 scripts/tiktok_machine.py render-previz --batch <dir>/batch.json --dry-run
python3 scripts/tiktok_machine.py render-previz --batch <dir>/batch.json
```

### Step 3 — Stage 2 Enhance via `Omni 1.2 Flash` (`render-clips`, credit-capped)
Feeds Stage-1 previz (`--video-ref`) + character/boss refs (`--ingredient`) or keyframes into Flow (`--enhance-mode auto`). Always pass `--max-credits`:
```bash
python3 scripts/tiktok_machine.py render-clips --batch <dir>/batch.json --max-credits 450 --dry-run
python3 scripts/tiktok_machine.py render-clips --batch <dir>/batch.json --max-credits 450
```

### Step 4 — Stage 3 Clean Trending Assembly (Fredoka Center-Pop + Seamless Gameplay + Centered Logo)
Zero boxy header/footer overlays (`"REAL IN-GAME FOOTAGE"` / `"PLAY:"` banners permanently removed); clean `Fredoka-var.ttf` bold center-pop ASS captions + `>= 18` unique FPS gameplay cut + centered logo wrap-up (`1080x1920`, `30fps`, `-14 LUFS`):
```bash
python3 scripts/tiktok_machine.py assemble --batch <dir>/batch.json
```

### Step 5 — Upload / publish (fail-closed account guard)
Verify live Chromium CDP `9222` is signed into the target game's TikTok account (never a personal or unrelated brand account) before uploading. Note: TikTok Studio Desktop Web currently exposes `[Post]` and `[Discard]` with no `Save draft` button (`content?tab=draft` stays empty if discarded), so `--mode draft` verifies upload + account handle without clicking `[Post]` and waits for explicit owner direction (local review, private `Only you`, `Schedule`, or armed live `--publish`):
```bash
# Dry-run account guard check
python3 scripts/tiktok_machine.py upload --batch <dir>/batch.json --post post_01_last-coin-secret --dry-run
# Verify upload & handle without submitting (no Desktop Web Save draft button)
python3 scripts/tiktok_machine.py upload --batch <dir>/batch.json --post post_01_last-coin-secret --mode draft
# Live publish (ONLY when owner has explicitly authorized autopilot posting)
python3 scripts/tiktok_machine.py upload --batch <dir>/batch.json --post post_01_last-coin-secret --mode publish --armed
```

### Step 6 — Close the attribution loop
Match `tiktok-ledger.jsonl` codes against in-game `code_redeemed` + first-5-minute retention in `state/<game>.md`. Keep the highest-converting story archetypes and rotate out hooks that bring low-retention clicks.