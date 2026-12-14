---
name: video-to-r6
description: Make a Roblox R15 or R6 animation from a few seconds of video of a person (a file or a YouTube link), with a film strip comparing the rig with the clip. Use for attacks, summons, emotes, idles and any motion a real person can act out.
---

# Video to Roblox animation

End to end (source choice, retune, Studio rig proof, landing in a game, licences): [workflow 28](../../../playbook/workflows/28-video-mocap-animation.md).

owner(2026-12-14): "pull the top areas where motions gonna be happening, find something on youtube and then turn it into a r6 animation ... they might need touchups"

1. **List the moments that matter** in the game (attack, summon, win, idle, shop greet). One clip each.
2. **Make the clip with AI (default).** owner(2026-12-14): "If you can generate AI video to make the references for the mocap, then we can generate any kind of motion we'd like to from any angle". All four first tries (ninja run, power-up, flying, floating idle) tracked every frame, including flying and floating, which nobody can act out:
   `python3 scripts/flow_omni_video.py "<camera angle>, the athlete <motion, limb by limb>. <base>" -o ref.mp4 --mode ingredients --aspect 16:9 --seconds 5 --max-clip-credits 15`
   `<base>`: "The person is a slim adult athlete in a plain fitted dark tracksuit and white sneakers, alone, on a plain light grey studio floor against a plain light wall. The camera is completely still, no zoom, no cuts. The whole body from head to feet stays in frame with empty space around it the entire time. Realistic footage, sharp, even light, no music, no text." Don't name a tripod: it gets drawn into the shot. Side view for runs, three-quarter front for poses. A timed-out run may still have made the clip: check the Flow project before generating again.
   **Or find one:** one person, whole body in frame, camera still, the motion readable from the side or front, 1 to 4 seconds.
3. `python3 scripts/video_to_r6.py <link or file> --start S --end E --name Slash --out ~/Work/scratch/anim/slash` writes `Slash.lua` (paste in Studio with an R6 rig selected), `.rbxmx`, `.json` and `Slash.png`.
   **R15 games (Seal, Fly):** add `--rig r15`, plus `--loop` for walk, run and idle. It writes `Slash.luau`, one clip in the shape `assets/r15_anims/R15AnimBank.luau` holds. Full-body anime shots with a steady camera track (tested on the Chika dance, 119 of 120 frames); close-ups, cuts and flat cartoon sprites do not.
4. **Open the strip.** Every frame of the rig must read as the frame above it. Wrong or frozen limbs: choose a clearer clip or a different angle.
5. **Touch-up, because tracking alone is flat:** add a wind-up before the hit (pull back 0.1 to 0.2 s), speed up the strike, hold 2 to 3 frames on impact, overshoot and settle on the way out. Then film it in Studio and put that beside the clip again (`scripts/bar_check.py`) before shipping.

6. **Into the games:** save the capture as `assets/r15_anims/mocap/<bank clip name>.json` (optional keys: `lift` studs to keep a hover, `speed`, `legs` gain for runs filmed in place, `arm_max` degrees), run `python3 scripts/r15_anim_forge.py`, then `stylua` the bank and copy it to each game's `Shared/Anims/`.

**Everyday moves first try a ready-made clip.** Compared 2026-12-14: for run, walk, jump, roll, kick, hit and death the free NVIDIA Kimodo presets (30 of them, `scripts/kimodo_clip.py preset.npz R15_Run --loop`) are smoother and already at game speed. Use AI video for moves with a particular style (ninja run, power-up, flying, floating, throws).

The reference video is only studied, never shipped or uploaded. Tracking weak spots: motion straight toward the camera, hidden legs, spins, fast hands.
Source of the tracking and R6 maths: [UPSTREAM.md](web/UPSTREAM.md). Text-to-motion (Kimodo, Roblox `generate_animation`) is for motion nobody can act out.
