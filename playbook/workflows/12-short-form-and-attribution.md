---
type: workflow
status: active
updated: 2026-12-20
---

# Short-form organic distribution and attribution codes
Skills: `tiktok-content-machine`, `launch-loop`, `ads-optimizer`.
Tools: `scripts/tiktok_machine.py`, `scripts/flow_omni_video.py`.
Release and posting authority: `../rules/standing-rules.md` (on-demand playbook workflow only — never a background cron/daemon; owner greenlit Google Flow credits and created `@harmony.games.rblx` on 2026-12-10; confirm before live public posting unless explicitly instructed for that batch).

Running paid Roblox Sponsored Ads on a cold, zero-player listing burns Robux before retention and the 100-engaged-player Kids & Select gate (`07-launch-loop.md`) hold. Short-form vertical video (TikTok, YouTube Shorts, Instagram Reels) brings real first players without Roblox ad spend and builds a compounding channel across launches.

## Owner-approved stack and workflow (2026-12-10)
- **Mode:** **On-demand Open-Ro playbook workflow** (explicitly not automated via background cron/daemon) targeting **4–6 posts/day** during active game pushes.
- **Account:** `@harmony.games.rblx` (locked via `--expected-handle`; Flow credits greenlit by owner 2026-12-10).
- **Images / Keyframes:** **ChatGPT Image Gen** (`chatgpt-imagegen` CLI on Chromium CDP `9222`, Instant tier = unlimited, `$0`), using `--mode edit --ref-image <hero_ref.png>` from one canonical Pinterest-backed character reference so identity stays consistent across every beat.
- **Video clips:** **Google Flow `Omni 1.2 Flash`** (`scripts/flow_omni_video.py`, `9:16`, `720p`, `Frames` mode, `x1`, `~24 credits` per 8s clip with native synchronized voice + SFX). Three 8s Omni 1.2 clips + a 2.8s FFmpeg CTA end-card produce one crisp ~27s vertical TikTok for ~72 Flow credits (~288–432 credits/day for 4–6 posts).
- **Assembly & guardrails (`owner, 2026-12-15`):** `scripts/tiktok_machine.py` enforces `--enemy`, `--enemy-ref`, `--raid-or-event`, `--gameplay-clip`, `--game-logo`, and `composition_engine = "openmotion"` alongside `--max-credits`, composes `1080x1920` `-14 LUFS` MP4s via **OpenMotion** (`openmotion_brief.json`) with a real Studio gameplay cut and centered game-logo + CTA code wrap-up, and locks TikTok Studio uploads behind a fail-closed `--expected-handle` account guard plus `--armed` live-post gate.
- **Trap:** Do not generate generic villain slop; before `render-clips`, run `tiktok_machine.py check-grounding` and require `--enemy`, `--enemy-ref`, and `--raid-or-event` to be real in-game and grounded in game configs/assets.

## Keep external clips separate from Roblox Home gameplay video
- **Roblox Home / game-page video (`09-gameplay-video.md`):** real Studio footage only, zero audio/voiceover/marketing text, strictly compliant with Roblox video rules.
- **External short-form (TikTok / Shorts / Reels):** 25–30s vertical (`9:16`) 5-beat story clips generated via `tiktok-content-machine` (ChatGPT Image Gen + Google Flow Omni 1.2 Flash + FFmpeg assembly) or mixed with real gameplay climax cuts.

## 3-Stage `"In This Town"` -> `Omni 1.2` Story Engine (`45–60s`, `1.4–2.6s` rapid cuts)
Default `--story-format in-this-town` (`45–60s`, `~260–264 WPM`, 11 beats: `Rule -> Mechanics -> Proof A/B -> Exception/Loophole -> Trouble @35% -> Escalation -> Idea @64% -> Twist @74% -> Seamless Gameplay Cut -> Punch Callback -> Centered Logo Wrap-Up`; plus `--story-format sanji-30s` `30–35s` 5-beat arc):
1. **Stage 1 (`roblox-studio-r6` via `scripts/story_stage/` or `town-story-engine`, `$0` default — NO Blender cube rigs!):** Build characters with **Roblox Studio R6 `HumanoidDescription` avatars (`Players:CreateHumanoidModelFromDescriptionAsync`) + real textured card/item decals** (`scripts/story_stage/{templates,town,director}.luau`, [48](48-video-ad-formulas.md)) when a Studio game build exists, or MIT `CocajolaOffical/town-story-engine` catalog Roblox rigs + spring-bounce acting + `make_video.py check` when no game build exists yet. Crude Blender primitive cube rigs (`square eyes`, boxy primitive limbs) and blank white planes are explicitly banned.
2. **Stage 2 (`render-clips`, optional VFX pass):** Feed Stage-1 clips (`--video-ref`) + hero/enemy refs into `Omni 1.2 Flash` (`9:16`, `720p`, credit-capped) only when VFX polish adds clear value.
3. **Stage 3 (`assemble`):** Clean trending captions + seamless real GPU-accelerated Sober gameplay cut (`>= 18` real unique FPS enforced fail-closed by `mpdecimate`; **NEVER** `"REAL IN-GAME FOOTAGE"` banner!) + centered logo (`--game-logo`) + `CODE: <CODE>` wrap-up (`1080x1920`, `-14 LUFS`).

## Closed-loop per-video attribution codes
Do not judge videos by vanity views. `scripts/tiktok_machine.py plan` emits `attribution_codes.luau` wired straight into the game's `UPD <version>` -> `Codes` tab (`04-weekly-update-and-liveops.md`):
1. Every video gets its own short code (e.g. `SHADOW01`..`SHADOW06`) granting the **exact same starter boost** (starter currency + 1 free rare summon/ticket).
2. Log every server-validated redemption to telemetry (`code_redeemed` with `{ code, player_age_minutes, first_session }`) alongside first-session rebirth and spend metrics.
3. Match `tiktok-ledger.jsonl` against in-game code redemptions in `state/<game>.md`: scale story archetypes that convert real players past minute 5 and drop hooks that bring empty clicks.

## Operational rules
1. **Script-first & credit-capped:** review `batch.json` before spending credits; always pass `--max-credits` to `render-clips`.
2. **Account hygiene & lock:** post from an established/dedicated Roblox game account (never an unrelated personal or brand account); `tiktok_machine.py plan` records `--expected-handle` in `batch.json`, and `upload` reads `expected_handle` from `--batch` (no `--expected-handle` flag on `upload`) and hard-refuses mismatched handles. When TikTok Studio shows a `"Continue to post?"` confirmation modal after clicking `Post`, click `"Post now"` to complete publishing.
3. **Rapid phone-bug loop:** watch live funnel drop-offs and comments in the first 48 hours after a clip spikes; fix any mobile UI overlap (`844x390`) or first-5-minute stall immediately before scaling the next batch.