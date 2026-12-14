---
name: video-to-r6
description: Make a Roblox R15 or R6 animation from a few seconds of video of a person (a file or a YouTube link), with a film strip comparing the rig with the clip. Use for attacks, summons, emotes, idles and any motion a real person can act out.
---

# Video to Roblox animation

owner(2026-12-14): "pull the top areas where motions gonna be happening, find something on youtube and then turn it into a r6 animation ... they might need touchups"

1. **List the moments that matter** in the game (attack, summon, win, idle, shop greet). One clip each.
2. **Pick a clip:** one person, whole body in frame, camera still, the motion readable from the side or front, 1 to 4 seconds.
3. `python3 scripts/video_to_r6.py <link or file> --start S --end E --name Slash --out ~/Work/scratch/anim/slash` writes `Slash.lua` (paste in Studio with an R6 rig selected), `.rbxmx`, `.json` and `Slash.png`.
   **R15 games (Seal, Fly):** add `--rig r15`, plus `--loop` for walk, run and idle. It writes `Slash.luau`, one clip in the shape `assets/r15_anims/R15AnimBank.luau` holds. Full-body anime shots with a steady camera track (tested on the Chika dance, 119 of 120 frames); close-ups, cuts and flat cartoon sprites do not.
4. **Open the strip.** Every frame of the rig must read as the frame above it. Wrong or frozen limbs: choose a clearer clip or a different angle.
5. **Touch-up, because tracking alone is flat:** add a wind-up before the hit (pull back 0.1 to 0.2 s), speed up the strike, hold 2 to 3 frames on impact, overshoot and settle on the way out. Then film it in Studio and put that beside the clip again (`scripts/bar_check.py`) before shipping.

The reference video is only studied, never shipped or uploaded. Tracking weak spots: motion straight toward the camera, hidden legs, spins, fast hands.
Source of the tracking and R6 maths: [UPSTREAM.md](web/UPSTREAM.md). Text-to-motion (Kimodo, Roblox `generate_animation`) is for motion nobody can act out.
