---
type: workflow
status: active
updated: 2026-12-15
---
# Live-play reference scout: full-game Sober playtest & targeted YouTube beat fallback

owner(2026-12-15): "Instead of even trying to macro those parts of the game, just source a clip online from a YouTube video like we were doing for the whole thing before, except for only those specific parts you can't actually play through, and then just playing throughout the rest of the game like a normal player would if you can't, or seeing what all the UI looks like, the layouts, etc. This doesn't need to be an hour playtest, that was just an example, but it needs to be a playtest of the full game so the agent can understand everything and have reference videos to show and as the bar for whatever features or things it's implementing with the map or the 3D or the animation or the gameplay loop, etc."

Tools: `scripts/live_play_scout.py`, `scripts/bar_check.py`, `scripts/player_panel.py`.

Whenever a live Roblox competitor Place ID is available (via [27 Source intake](27-source-intake.md)), playtest it directly with `scripts/live_play_scout.py` inside a strictly isolated headless Sway + Xwayland compositor until the full game is covered, then pass its sliced moment clips straight into [33 Comparable bar loop](33-comparable-bar-loop.md).

## Only real gameplay is a reference
owner(2026-12-16): "one of the reference videos you grabbed is showing a scripter for the HUD ... that's a cheat, a hack, and not the real game's HUD and shouldn't be used as a UI reference." Before using any video, sample frames and check for script-hub or executor overlays (for example "Express Hub", "script hub", "auto farm"); discard it if found.

## Hard isolation rules (never break these)
- **Never touch `:0` or `:99`:** `live_play_scout.py` enforces `assert_safe_display()` and launches a private headless Sway (`WLR_BACKENDS=headless`, private `XDG_RUNTIME_DIR`) with `Xwayland` on an isolated display (`1920x1080 scale 1`), never `:0` (owner's desktop) or `:99` (Studio).
- **Never hijack desktop input or personal Sober:** `assert_no_personal_sober()` refuses launch if `pgrep -x sober` finds Cayleb's personal Sober already active unless `--isolated-data-dir` (separate test account) is provided, so an active session is never signed out. Clean up ONLY PIDs spawned by the scout.
- **Off the real desktop:** Sober's launcher itself gets the private display, and a Sober window on the desktop stops the scout's own copy. It needs a Hyprland session to watch, so without one it does not launch.
- **Game sound only, nothing bought:** audio is recorded from a private silent sink, never the speakers. Before every click the screen is read (tesseract); on a purchase prompt the scout presses Cancel or nothing (`proposed(claude, 2026-12-16)`).
- **Zero credential exposure:** Never read, print, or copy cookies, `.env*`, or `~/.var/app/org.vinegarhq.Sober` auth files.
- **Cap heavy video work:** `grim -t ppm -` pipes frames into `~/Work/scratch/games-20261214/capped ffmpeg` (`1920x1080` + PipeWire sink monitor `.monitor`). Note `x11grab` reads blank frames on Vulkan/EGL Sober and `wtype` is ignored by Sober's X11 window; use `grim` + `python-xlib` `XTest` (`root.warp_pointer` + `xtest.fake_input`).

## 1. Goal-driven full-game Sober scout (stop when full game is covered)
Do **not** force a rigid 60-minute timer. Play like a normal player until all 6 full-game coverage areas (`COVERAGE_AREAS`) are captured cleanly (with `--duration-minutes` acting only as a ceiling, default `20`):
1. `spawn_map` (spawn sightline, zones, landmarks, edges)
2. `models_3d` (props, collectibles, NPCs/guardians, bases)
3. `ui_layouts` (HUD, top/side buttons, index/codex, modals, prompts)
4. `shops_economy` (shop prices, upgrade tiers, pass ladder, income)
5. `loop_animations` (core pickup/action loop, character & VFX motion)
6. `audio` (BGM, UI clicks, SFX mix captured via PipeWire monitor)

```bash
python3 scripts/live_play_scout.py \
  --place-id 111605641107400 \
  --slug melt-steal-egg \
  --out ~/Work/vault/references/live-play/melt-steal-egg
```
Outputs inside `--out`:
- `full_capture.mp4` (`1920x1080` video + game audio)
- `session_log.jsonl` (timestamped turns: `minute`, `covered_areas`, `currency`, `upgrades`, `unlocks`, `guardian_alert`, `feel_note`, `moment_tag`, `action`)
- `moments/` (`0s_spawn`, `first_grab`, `first_upgrade`, `minigame`, `rare_reveal`, `shop` — each exported as `<tag>.mp4`, `<tag>_frames/frame_*.png` for `scripts/bar_check.py`, and `<tag>_sheet.png` — never GIFs!)
- `breakdown.md` (coverage checklist, progression, chase telemetry, and ready-to-run `bar_check.py` commands)

## 1b. The owner plays, we record (`scripts/record_owner_play.py`)

When he offers to play the reference himself, record him: it beats any scout, which cannot aim, open menus or reach the
late game. Start it only after he says he is in the game.

```bash
python3 scripts/record_owner_play.py --out ~/Work/vault/references/live-play/<game>/owner-play --minutes 10
```

It records only the game window and only the game's sound, pauses when that window's workspace is not on screen, and
writes a manifest. Ask him to touch every mechanic once: shoot, train, buy, shop, index, rebirth, events.

## 2. Targeted YouTube clip fallback (zero reflex macros)
When a tight twitch/chase beat (e.g. *Steal a ___* guardian chase) exceeds vision-loop turn latency:
1. **No macro hacks:** Do not build timing macros to brute-force twitch chases. `detect_twitch_chase()` flags the session cleanly with `classification: "twitch_chase_mechanic"` and `needs_youtube_clip_ref: true` (never misdiagnosing the game as broken).
2. **Keep exploring Sober normally:** Continue touring all UI screens, layouts, shops, index, map, 3D assets, animations, and audio in Sober.
3. **Source YouTube ONLY for the flagged beat:**
```bash
python3 scripts/live_play_scout.py merge-youtube-beat \
  --beat guardian_chase_escape \
  --youtube-url "https://www.youtube.com/watch?v=..." \
  --start-s 42 --dur-s 6 \
  --out ~/Work/vault/references/live-play/melt-steal-egg/moments
```

## 3. Feed directly into `bar_check.py`
```bash
python3 scripts/bar_check.py \
  ~/Work/vault/references/live-play/melt-steal-egg/moments/0s_spawn_frames \
  <our_studio_frames> \
  -o bar_compare_sheet.png --json-out bar_report.json --grade
```
