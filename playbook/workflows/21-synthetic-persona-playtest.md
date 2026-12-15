---
type: workflow
status: active
updated: 2026-12-14
---

# Synthetic Player Persona Playtest (15–20 Min Blind Cold-Play Loop)

Skills: `studio-pipeline`, `game-feel-juice`, `ui-critic-rubric`, `roblox-craft-bar`, `world-craft-bar`.
Tools: `scripts/persona_playtest.py`, `scripts/escaped_defect_audit.py`, `scripts/studio_quick_signin.py`, `scripts/blender_scene_grader.py`, `scripts/verify_captures.py`, `scripts/anim_filmstrip_check.py`.
Personas: [playbook/personas/README.md](../personas/README.md) (`01` through `06`).

owner(2026-12-13): *"we could create a bunch of different profiles, which could just be as simple as .md files or prompts for agents that will put them in perspectives of different types of players attracted to our game ... We're not going for everybody, we're going for one niche, and that's the steal a blank niche ... hand them the game in an environment and say play for 15-20 minutes straight, let me know what's confusing for the player, how you like it, and what definitely needs improvements based on the gameplay."*

## Why Blind Persona Playtesting Exists

Automated unit tests and scripted capture harnesses prove code compiles and modals open, but they **miss human feel and FTUE friction**: backwards shop booths, dead animations while lifting weights or walking, mystery icons, stray dev hotkeys (`Q`/`C`/`X`), self-merch character outfits, or boring catch sequences. Running a fresh blind agent wearing one of the 6 `"Steal a ___"` persona profiles for 15–20 minutes catches those defects BEFORE the owner spends manual playtest time.

## Blind Cold-Play Rules (Mandatory)
1. **Fresh Context:** Spawn a fresh persona playtest agent (`gemini-4-hydrogen-high` for fast perception/critique, or `gemini-4-neon-high` for deep spatial/loop audits). Give it ONLY the persona `.md` profile and the compiled `.rbxlx` place path — **NEVER** give it the game's Luau source code, config tables, or dev notes.
2. **`CaptureDebugHotkeys = OFF`:** `scripts/persona_playtest.py start` strictly launches Play Solo (`F5`) with zero debug hooks and blocks `F8`. If pressing `Q`, `C`, `X`, `H`, `M`, `J`, or `T` triggers a camera jump or teleport, log it immediately as a `blocker`.
3. **Sequential `:99` Execution:** Only one headless Studio `:99` session runs at a time, and NEVER while the owner is playtesting live on their desktop. Always finish with `persona_playtest.py stop` verifying `vinegar_instances == []`.
4. **Evidence-Only Reporting:** Every note attaches the exact `frames/step_NNN.png` observed via `read_file`.

## Standard 15–20 Minute Session Loop

```sh
# 1. Start blind Play Solo session on :99 (CaptureDebugHotkeys OFF)
python3 scripts/persona_playtest.py start \
    --place /path/to/game/build/game.rbxlx \
    --persona playbook/personas/03-steal-a-blank-veteran.md \
    --out ~/Work/scratch/persona_run_03 --minutes 15 --json

# 2. Observe initial spawn frame (0-2m FTUE) via read_file on frames/step_000.png
python3 scripts/persona_playtest.py look --session ~/Work/scratch/persona_run_03 --json

# 3. Walk, look around, click UI, test stray keys, play full loop (2-8m & 8-20m)
python3 scripts/persona_playtest.py act --session ~/Work/scratch/persona_run_03 --look-drag 180 0 --json
python3 scripts/persona_playtest.py act --session ~/Work/scratch/persona_run_03 --move w --sec 2.5 --jump --json
python3 scripts/persona_playtest.py act --session ~/Work/scratch/persona_run_03 --click 0.50 0.86 --json

# 4. Log structured observations as you discover them
python3 scripts/persona_playtest.py note --session ~/Work/scratch/persona_run_03 \
    --severity major --category map \
    --text "Shop booth faces away from hub spawn and has no overhead sign."

# 5. Log all 10 mandatory adversarial visual audit checks (required for non-dry-run ready_for_owner=True)
python3 scripts/persona_playtest.py audit --session ~/Work/scratch/persona_run_03 \
    --check boot_hero_clarity --status pass --frame step_000.png \
    --evidence "Loading screen renders vivid 3D hero and Golden Nimbus immediately on frame 0." --json
# ...repeat for all 10 checks in VISUAL_AUDIT_CHECKS (boot_hero_clarity, walk_sprint_anatomy,
#    companion_follow_pace, action_anim_grip, pen_wander_sightline, flight_pose_camera,
#    reveal_stage_backdrop, phone_desktop_text_fit, hud_collision_clean, video_proof_smooth)

# 6. Compile REPORT.md + summary.json + highlights_sheet.png visual contact sheet
python3 scripts/persona_playtest.py report --session ~/Work/scratch/persona_run_03 --json

# 7. Gracefully close Studio and verify zero lingering Vinegar instances
python3 scripts/persona_playtest.py stop --session ~/Work/scratch/persona_run_03 --json
```

## Offline Visual Proof Pre-Flight (Before `:99` or When Studio Is Offline)

Never burn live `:99` Studio time discovering layout crushes, buried meshes, or truncated badges that offline visual tools catch in seconds:
1. **3D Assets & Hub Dioramas:** Run `scripts/blender_scene_grader.py grade --inputs ... --out-dir ... --diorama ... --json` (`nm == 0`, `bd == 0`, tri budget, aspect checks) and inspect EVERY 4-angle contact sheet and hub diorama PNG via `read_file` for sunken meshes, backwards stalls, or clipped diorama edges.
2. **2D UI Screens (`1920x1080` + `844x390`):** Run the game's exact-asset 2D UI compositor (reading live Luau layout configs + real PNG art) and inspect EVERY rendered screen via `read_file` to eliminate text truncation, left-rail chrome bleed, overlapping modals/pills, and rectangular glow seams before launching `:99`.
3. **Engine Craft, Escaped-Defect & Anti-Spam Specs:** Run `python3 scripts/escaped_defect_audit.py audit --game-root <dir> --json` (`UiKitSlices` keys, UI PNG existence, double-sided plaza `SurfaceGui`s, nil `.Text`, `UIScale`-safe `ScrollingFrame` culling, TopBar `Y >= 46`, modal `Active = true` click-sinks, banned `"rune"`/`"dice"` copy, zero tofu, Check 10 `R15AnimBank.luau` arm-angle bounds & `LAYOUT_AUDIT` `TextFits`) and verify pure Lune tests cover cutscene skip/death/spam-click handback, symmetric stair/exit AABB clearance, `CubicV2` easing (never legacy `Cubic`), `Part.Color = Color3.new(1, 1, 1)` under textured `MaterialVariant`s, and declarative HUD Slot Lanes + `5 Motion Verbs` (never `Back In` on `Exit`).
4. **24fps Feature Videos -> 6-Frame Contact Sheets:** Record per-feature MP4s and verify every clip with `python3 scripts/anim_filmstrip_check.py video-to-sheet --video <clip.mp4> --out <sheet.png> --frames 6 --json` before cold visual review.

## Mandatory Pre-Owner Hand-Back Gate (`owner 2026-12-13`)

Every iteration BEFORE handing a build back to the owner MUST include BOTH:
1. **Proactive Full-Game Senior-Review Quality Pass:** Audit every screen, modal, badge contrast (`SECRET`/`LEGENDARY` legibility), layout alignment (`0` overlaps at desktop & phone), animation, retention loops (Index Zone Completion Rewards, Hot-Streak/Pity meter, non-intrusive Rare-Catch banner, Offline Earnings modal), and core gameplay loop — NEVER ship merely minimal patches for the owner's named points.
2. **Live `:99` Blind Synthetic Persona Playtests + `0–10` Ideal-Player Scoreboard + 10-Point Adversarial Visual Audit Gate:** Run blind persona playtest(s) via `scripts/persona_playtest.py` (`CaptureDebugHotkeys = OFF`), capture `>= 5` frames, log all 10 `VISUAL_AUDIT_CHECKS` via `persona_playtest.py audit` with real frame + observation evidence (zero default-10.0 rubber-stamping; missing checks yield `INCOMPLETE_AUDIT` and `ready_for_owner = false`), fix **ALL `blocker` and `major` findings**, reach **`ready_for_owner == true`** (`overall_score >= 8.5/10`, all 10 audit checks `pass`), and complete a fresh **cold visual capture check** (`read_file` on desktop/mobile screenshots, videos, and filmstrips) before queueing the game for the owner.

## Studio OAuth Expiry Recovery (`Login via Browser` / `Quick Sign-in`)

If a `:99` run fails to authenticate (`invalid_grant: Token has been revoked`), recover the saved Vinegar Studio session cleanly using `scripts/studio_quick_signin.py` before resuming playtests:
1. Check current text-log state: `python3 scripts/studio_quick_signin.py status --json`.
2. Launch `org.vinegarhq.Vinegar` (silently pinned on workspace 5 on `:0` if Wine's `msedgewebview2.exe` stalls on `:99`). After ~18s, Studio pops the native Qt `480×198` `Launch Failed` dialog (`[Login via Browser]` at local `(230, 146)`, `[Try Again]` at `(384, 146)`).
3. Right before approving (so the PKCE `code_challenge`/`state` is fresh), run `python3 scripts/studio_quick_signin.py trigger-browser --display :0 --json` — sends X11 `XSendEvent` onto `[Login via Browser]` and verifies `RbxQt::openUrl` (`https://apis.roblox.com/oauth/v1/authorize`) in the Studio text log *(if WebView2 renders a live 6-character Quick Sign-in code instead, the browser target is `https://www.roblox.com/crossdevicelogin/ConfirmCode`)*.
4. On the owner's already-logged-in browser (`authorize.roblox.com`), check for a CAPTCHA or a signed-out browser and **stop for those**; fetch an emailed verification code yourself (workflow 03 item 33). Then approve `[Continue]` (`Tab -> Return` via `/usr/bin/wtype`) and `"Open Vinegar Studio?"` (`Tab -> Return` on `roblox-studio-auth://`).
5. Run `python3 scripts/studio_quick_signin.py await-auth --json` to confirm `Successfully received external login code` + `login [end][success]` + `Authenticated : YES` and wait `5s` for session flush. Close **only** newly opened auth tabs (never disturb the user's tabs/workspace), then gracefully close Studio (`WM_DELETE_WINDOW`) before starting `:99`.
- **Hard Safety Rules:** NEVER read, copy, print, or modify cookie/credential files (`LoggedInUsersStore`, `.env*`, tokens); NEVER solve or bypass a CAPTCHA, or any 2FA other than a code he said to take from his email; always preserve the user's workspace and open tabs.

## Closing the Loop (Persona Findings -> Permanent Open-Ro Gates)

After a persona session finishes:
1. Triage `REPORT.md` + `highlights_sheet.png` (`blocker` -> `major` -> `polish`).
2. Fix every `blocker` and `major` in the target game repo.
3. Apply the **Recursive Escaped-Defect Graduation Loop** (`20-game-test-suite-meta-workflow.md`): graduate recurring UX/gameplay failures into permanent Open-Ro rules and Luau `.spec.luau` checks so the next game never repeats them.
4. Re-run the failing persona(s) before queuing the game for the owner's final live playtest!
