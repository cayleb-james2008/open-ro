---
type: workflow
status: active
updated: 2026-12-22
---
# Live-play reference scout: full-game Sober playtest & targeted YouTube beat fallback

owner(2026-12-15): "Instead of even trying to macro those parts of the game, just source a clip online from a YouTube video like we were doing for the whole thing before, except for only those specific parts you can't actually play through, and then just playing throughout the rest of the game like a normal player would if you can't, or seeing what all the UI looks like, the layouts, etc. This doesn't need to be an hour playtest, that was just an example, but it needs to be a playtest of the full game so the agent can understand everything and have reference videos to show and as the bar for whatever features or things it's implementing with the map or the 3D or the animation or the gameplay loop, etc."

Tools: `scripts/live_play_scout.py`, `scripts/live_visit.py`, `scripts/bar_check.py`, `scripts/player_panel.py`.

Whenever a live Roblox competitor Place ID is available (via [27 Source intake](27-source-intake.md)), playtest it directly with `scripts/live_play_scout.py` inside a strictly isolated headless Sway + Xwayland compositor until the full game is covered, then pass its sliced moment clips straight into [33 Comparable bar loop](33-comparable-bar-loop.md).

## Only real gameplay is a reference
owner(2026-12-16): "one of the reference videos you grabbed is showing a scripter for the HUD ... that's a cheat, a hack, and not the real game's HUD and shouldn't be used as a UI reference." Before using any video, sample frames and check for script-hub or executor overlays (for example "Express Hub", "script hub", "auto farm"); discard it if found.

## Hard isolation rules (never break these)
- **Never touch `:0` or `:99`:** `live_play_scout.py` enforces `assert_safe_display()` and launches a private headless Sway (`WLR_BACKENDS=headless`, private `XDG_RUNTIME_DIR`) with `Xwayland` on an isolated display (`1920x1080 scale 1`), never `:0` (owner's desktop) or `:99` (Studio).
- **Never hijack desktop input or personal Sober:** `assert_no_personal_sober()` refuses launch if the owner's Sober is running or starting (`pgrep -x sober`, `flatpak ps`, a `flatpak run` of it) unless `--isolated-data-dir` (separate test account) is provided, so an active session is never signed out. Clean up ONLY PIDs spawned by the scout.
- **Off the real desktop:** Sober's launcher itself gets the private display. The scout's own copy stops the moment the owner opens Roblox (or a window of ours shows on the desktop). It needs a Hyprland session to watch, so without one it does not launch.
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

## 1c. One command at a time: a real visit with real mouse and keyboard

`proposed(claude, 2026-12-22)`. `scripts/live_visit.py` joins a place in the same hidden desktop, with the client opened
natively on Wayland so the mouse keeps working once the game locks it, then does one command at a time: you look at the
picture, decide, and send the next one. The commands are listed in the script's docstring. Use it to:

- prove your own private build as a player before calling it ready (hooks that call a handler are not clicks);
- film a reference's exact motion: step into the thing, film the entry and three or four cycles, and read the timings
  off the file names.

It refuses to start while the owner's client is running or starting, and on a purchase prompt it will not click, hold
the button or send Enter or Space. It ends itself on its time limit, if our window shows on the real desktop, or the
moment the owner opens Roblox. Sober runs one instance at a time, so his may already have been turned away by ours:
after ours is gone, and only if his has ended, his own command is started again, once, by his user manager. The last
line of `driver.log` says which happened. It needs what the scout needs, plus `xkbcli`. Use a new output folder for
each visit.

A visit plays on the signed-in account, so on your own game it plays on that account's real save. Give visits a save of
their own: `--launch-data visit:<name>` reaches the server as `Player:GetJoinData().LaunchData`, and a server that sees
it from the game's owner keeps that session in a separate data store under that name and off the leaderboards. Refuse
the session, never fall back to the real save, when the server cannot tell who is asking.

A worked visit, from join to stop:

```bash
V=~/Work/scratch/visit
python3 scripts/live_visit.py 1234567890 $V 12 &              # place id, output folder, limit in minutes
send() { echo "$1" >> "$V/cmd.jsonl"; }
# send nothing until $V/driver.log says "mouse and keyboard ready"
send '{"wait": 30}'
send '{"shot": "joined"}'                                    # open shots/joined.png; repeat until the world is drawn
send '{"key": "w", "sec": 2}'                                # walk
send '{"to": [0.50, 0.61]}'                                  # two slightly different moves before the click: the
send '{"to": [0.50, 0.62]}'                                  # first one after a game unlocks the mouse is lost
send '{"click": [0.50, 0.62]}'
send '{"film": ["entry", 10, 530, 190, 860, 700]}'           # name, seconds, x, y, width, height in pixels
send '{"key": "w", "sec": 1}'                                # runs while the film does, so the step in is on film
send '{"wait": 10}'
send '{"stop": true}'
```

Frames land in `$V/film/entry/` as `entry_<frame>_<milliseconds>.jpg`, counted from the start of the film, so the time
between two beats is the difference of the last numbers. `driver.log` reports how many frames and how fast. Film a part,
not the whole screen: on the author's machine an 860x700 part comes at about 34 frames a second and the full 1920x1080
at about 6. Commands are done in order, one by one; only `film` runs beside the others, and `stop` cuts it short.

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
