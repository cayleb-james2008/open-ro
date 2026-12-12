---
name: cinematic-cutscene
description: Use when a game needs a team-up, pair-up, ultimate or other one-off cutscene, a short cinematic shown in a pop-up panel, or an animated background. Start and end frames are drawn together in one image with reference images first, cut with `cinematic_frames.py split`, and only then animated (Omni 1.2 in Flow); a job without one-shot frames is refused.
---

# Cutscenes, team-ups, ultimates and animated backgrounds

owner(2026-12-11): "for the pair up animations/making unique animations like that we could go about the same method, or make cutscenes that breifly popup on screen in a panel as a cinematic for there teamups, ultimate moves/whatever we need a cutscene for. Background animations were also looking good when generated with omni 1.2 previously. remember all this only works with reference images + propper prompting and nailing the start and end frames for the animation before hand using chatgpt and generating both in 1 shot." (decision ART-016)

## Pick the route

- **In-game sprite animation** (a pair-up move played on the battlefield, a unique attack): the same frame-by-frame method as any pixel-art action, `pixel-keyframe`, from the character's reference sheet.
- **Cinematic in a pop-up panel** (team-ups, ultimates, anything that needs a cutscene): a short clip that plays in a panel over the game, then closes. Route below.
- **Animated background:** Omni 1.2 in Flow has worked well here; for a seamless loop use `pixel_loop_forge.py flow-loop` (start image as its own end image). A background that moves from one state to another uses the route below.

## Cinematic route

1. **Reference images.** Gather the references for everyone in the shot (each character's reference sheet or show references, and the setting) before prompting. Never prompt from memory.
   **Reference discipline (owner, 2026-12-12): "only the character, the scene, and the goal".** Attach exactly one character ref per fighter in the shot + one scene ref + goal text, nothing else by default:
   - **Style congruence:** each anchor must come from the same style family as the target output — the shipped game sprite when the output is game pixel art, an illustration/show ref when the output is illustrated. An off-style anchor drags the output off-target.
   - **Diegetic scene:** the scene ref is the subject's own-world place (their actual landscape/realm from the fiction, or the game's own backdrop assets), sourced as a real reference image/crop and recorded with its pin/source. No decorative, stock or unrelated backgrounds — a mismatched backdrop ref is a wrong generation, not a creative choice.
   - **Goal + audit:** motion, camera and FX direction ("all the special stuff") live in the goal/prompt text, not in extra images. Record the exact attached-ref list (filenames + sha256 + pin/source) with every generation. An attempt made with wrong refs (off-style anchor, wrong/unrelated scene, extra clutter images) is a rejected attempt: recorded, never shipped, regenerate clean — never patch around it.
   *Worked example (APX lane W13, 2026-12-12): a Fire Fist ultimate attempt attaching a volcano/lava backdrop was rejected whole, never patched; the clean recipe was his shipped in-game sprite as character ref + Marineford, his own-world execution-square landscape, as scene ref + goal text carrying the airborne strike, camera and flame FX. The rule is the discipline, not a volcano ban.*
2. **Both frames in one shot.** In the owner's image tool (ChatGPT image gen), with the references attached, prompt for ONE image holding the start frame and the end frame side by side (start left, end right; or start top, end bottom), same characters, same scale, same camera, with a clear gutter between the panels. Both frames are generated together so they match; never draw them in two separate generations.
3. **Cut and check.** `python3 scripts/cinematic_frames.py split oneshot.png -o cine/<game>/<name>` writes `start.png`, `end.png` and `frames.json` (which one image they came from). `python3 scripts/cinematic_frames.py check cine/<game>/<name>` exits 1 if the frames are missing, did not come from one image, were swapped or edited after the split, or are the same picture.
4. **Animate between them.** `python3 scripts/flow_omni_video.py "<motion prompt>" -o clip.mp4 --cinematic cine/<game>/<name> --aspect 16:9` runs Omni 1.2 in Frames mode from start to end. It runs the same check first and refuses (exit 4, no credits spent) if the frames aren't from one shot. Prompt the motion between the two frames, the camera, and effects from the characters' own show moves only (ART-011). This Flow step spends credits (~24 per 8 s clip, workflow 12) and needs the owner's yes before any run; never run it on your own.
5. **Pack the finished clip.** `python3 scripts/cutscene_sheet.py pack --video clip.mp4 --seconds <panel seconds> [--impact 0.62] --fps 20 --frame-width 512 --max-sheet-side 1024 -o sheet.png` writes `sheet.png` plus `sheet.json` (assetName, frameSize, columns, frameCount, fps, seconds, sourceSha256), centre-cropped to the target aspect (16:9 by default, no stretch) with the frame stepped down until the sheet fits the ship limit. `python3 scripts/cutscene_sheet.py check sheet.png` exits 1 unless the dimensions, the frame count against columns/rows and the playback duration (frameCount/fps within 5% of seconds) all verify. Game specifics (slot names, the CLIPS table, the manifest) stay in the game's own thin wrapper, which calls `pack`/`check`; Anime Pixel X: `python3 tools/cutscene_from_video.py --video clip.mp4 --slot XULT_TIDE --kind xUltimate --apply`.
6. **Grade and show.** A fresh grader who didn't make the clip checks: start and end match the frames, same characters throughout, nothing cut off. Cayleb sees the clip in its panel and has the last word.

## Who makes what

Clips of a show's characters and their signature moves are made by the owner's desktop pipeline through his own art steps. Open-Ro supplies the route, `cinematic_frames.py`, `flow_omni_video.py`, `cutscene_sheet.py` (`pack`/`check`) and the checks; cloud agents test the tooling on original material only.
