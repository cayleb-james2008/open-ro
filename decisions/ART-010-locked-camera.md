---
type: decision
status: accepted
updated: 2026-12-11
---

# ART-010: Lock the camera in convert; the body stays the start key's size and planted feet stay put

- Date: 2026-12-11
- Asked for by the coordinator after the desktop's grade of both goblin attack clips, under Cayleb's ask to get the workflow right on quality and then scale it up. Not yet seen by him.
- Why: both attacks (8 s and 4 s, re-downloaded from Flow, converted with ART-009) read well and kept the character, but Omni pushed the camera in mid-swing: the 8 s clip grew to 1.41 to 1.47x the area with feet sliding up to 20.8 px; the 4 s clip grew to 1.69x and snapped back to 1.13x. That is camera movement, not drawing, so it is fixed from the clip file with no new credits.
- How: each raw frame's body is measured against the start frame by three measures that different poses fool (stance width, the column height above the feet, lower-body area); the median is the frame's size, smoothed over 5 frames. The frame is scaled back about its feet before it is snapped to the grid, and with `--planted` the feet go back under the start key's feet.
- Pass/fail after the lock: a pose's body more than 1.1x or less than 1/1.1x the start key's; planted feet more than 2 art px from the start key's. The prompt also asks Flow for "locked camera, no zoom, fixed framing".
- Rules out: accepting a zoomed clip as final; shrinking the art to fit; regenerating a clip only because Omni zoomed.
- Keeps: everything in ART-009. `--free-camera` turns the lock off only for a clip whose camera move is wanted.
- Enforced by: `pixel_from_video.py convert` (on by default for video clips; `camera` sizes and foot shifts in the check JSON), `body_scale_problems`, `pixel_frames.check_frames(max_slide=2)`, and the skill's Omni prompt.
