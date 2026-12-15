---
type: workflow
status: active
updated: 2026-12-15
---
# Live-play reference scout: record and play niche competitors in isolated Sober

owner(2026-12-15): "Instead of just watching videos from YouTube... actually playtesting the games using Sober on my desktop and recording you playing it. And that would be the best way to collect references for the game and how it actually plays through, and having an agent maybe play it for an hour, see what it can learn about the full gameplay loop in that hour, and recreating it."

Tools: `scripts/live_play_scout.py`, `scripts/bar_check.py`, `scripts/player_panel.py`.

YouTube cuts hide real menu friction, upgrade costs, idle loops, exact sound mix, and live pacing. Whenever a live Roblox competitor Place ID is available (via [27 Source intake](27-source-intake.md)), playtest it directly with `scripts/live_play_scout.py` inside a strictly isolated headless Sway + Xwayland compositor and feed its sliced moment clips straight into [28 Comparable bar loop](28-comparable-bar-loop.md).

## Hard isolation rules (never break these)
- **Never touch `:0` or `:99`:** `live_play_scout.py` enforces `assert_safe_display()` and launches a private headless Sway (`WLR_BACKENDS=headless`, private `XDG_RUNTIME_DIR`) with `Xwayland` on an isolated display (`1920x1080 scale 1`), never `:0` (owner's desktop) or `:99` (Studio).
- **Never hijack desktop input or personal Sober:** `assert_no_personal_sober()` refuses launch if `pgrep -x sober` finds Cayleb's personal Sober already active unless `--isolated-data-dir` (separate test account) is provided, so an active session is never signed out. Clean up ONLY PIDs spawned by the scout.
- **Zero credential exposure:** Never read, print, or copy cookies, `.env*`, or `~/.var/app/org.vinegarhq.Sober` auth files.
- **Cap heavy video work:** `grim -t ppm -` pipes frames into `/home/cayleb/Work/scratch/games-20261214/capped ffmpeg` (`1920x1080` + PipeWire sink monitor `.monitor`). Note `x11grab` reads blank frames on Vulkan/EGL Sober and `wtype` is ignored by Sober's X11 window; use `grim` + `python-xlib` `XTest` (`root.warp_pointer` + `xtest.fake_input`).

## 1. Run the 60-minute live scout
```bash
python3 scripts/live_play_scout.py \
  --place-id 111605641107400 \
  --slug melt-steal-egg \
  --duration-minutes 60 \
  --out ~/Work/vault/references/live-play/melt-steal-egg
```
Outputs inside `--out`:
- `full_capture.mp4` (`1920x1080` video + game audio)
- `session_log.jsonl` (timestamped turns: `minute`, `currency`, `upgrades`, `unlocks`, `guardian_alert`, `feel_note`, `moment_tag`, `action`)
- `moments/` (`0s_spawn`, `first_grab`, `first_upgrade`, `minigame`, `rare_reveal`, `shop` — each exported as `<tag>.mp4`, `<tag>_frames/frame_*.png` for `scripts/bar_check.py`, and `<tag>_sheet.png` — never GIFs!)
- `breakdown.md` (progression, currency curve, chase telemetry, and ready-to-run `bar_check.py` commands)

## 2. Handle real-time *Steal a ___* chase beats properly
owner(2026-12-15): "For the Steal a ___ game, you'll have to reference people playing that specific part online, which is kind of tragic. But for other games, it shouldn't be a problem. You'll have to be able to identify this on the fly if that's part of the gameplay loop so that you don't get stuck and think it's broken or something."

1. **Instant retreat / `grab_and_sprint` macro:** The moment the scout sees `grabbed_prize` or `guardian_alert.detected` (`{"escape_base": true}` or atomic `{"grab_and_sprint": {"key": "e", "hold_s": 0.9, "retreat_key": "s", "retreat_s": 3.0, "sprint": true}}`), it bolts back to base immediately with zero LLM inference pause. Log guardian wake-up delay, chase speed vs. starter speed, and boot-upgrade thresholds in `breakdown.md`.
2. **Never misclassify tight chases as broken games:** `detect_twitch_chase()` automatically flags repeated pickup -> reset loops faster than LLM vision latency (`2–4s/turn`) as `classification: "twitch_chase_mechanic"` with `needs_human_clip_ref: true` in `session_log.jsonl` and `breakdown.md`.
3. **Hybrid reference pairing:** Use Sober's uncut UI/economy/map/shop/audio ground truth (`full_capture.mp4` + `breakdown.md`), and pair only the flagged `needs_human_clip_ref` twitch beat with a real human gameplay clip when checking chase feel in [28 Comparable bar loop](28-comparable-bar-loop.md).

## 3. Feed directly into `bar_check.py`
```bash
python3 scripts/bar_check.py \
  ~/Work/vault/references/live-play/melt-steal-egg/moments/0s_spawn_frames \
  <our_studio_frames> \
  -o bar_compare_sheet.png --json-out bar_report.json --grade
```
