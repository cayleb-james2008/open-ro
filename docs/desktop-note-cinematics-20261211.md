# Note for the desktop: cutscenes start from one image with both frames (Dec 11)

Pull open-ro `main` so you have this version (new `cinematic-cutscene` skill, `scripts/cinematic_frames.py`, and `flow_omni_video.py --cinematic`).

Why: Cayleb, Dec 11: team-ups, ultimates and anything that needs a cutscene can play as a short cinematic in a pop-up panel, pair-ups in game can use the frame-by-frame method, and background animations looked good from Omni 1.2. "all this only works with reference images + propper prompting and nailing the start and end frames for the animation before hand using chatgpt and generating both in 1 shot."

Goal for you: when a game needs a team-up, ultimate or other cutscene, make it with his art steps the way the `cinematic-cutscene` skill says: references first, one image with the start and end frames together, `cinematic_frames.py split`, then Omni through `flow_omni_video.py --cinematic` (it refuses frames that didn't come from one image, so no credits go to a mismatched pair). Done means the clip's start and end match the frames, it's the same characters throughout, nothing is cut off, a fresh grader agrees, and Cayleb sees it playing in its panel to judge.

Cost: one image generation per cutscene plus the Omni clip's Flow credits.
