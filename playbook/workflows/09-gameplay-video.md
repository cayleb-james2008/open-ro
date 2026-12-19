---
type: workflow
status: active
updated: 2026-12-10
---

# Gameplay video for Home and the game page
Skills: `studio-pipeline`, `launch-loop`. Tool: `scripts/gameplay_video.py` (record, cut, check).

Roblox plays an uploaded gameplay video in Recommended For You on Home and first on the game page (announced 2026-08-31; YouTube videos left game pages on 2026-09-30). In Roblox's own tests, games with a video saw up to +39% playtime from Home. That is directional, not a promise. Roblox Sponsored campaigns now also automatically include the experience's uploaded gameplay video alongside the ad thumbnails — so this video is a day-0 launch deliverable (see step 5), shipped before any Sponsored spend, not a polish item added after launch.

1. Record the real game using **GPU-accelerated Isolated Sober** (`scripts/live_play_scout.py --fps 30` inside isolated headless Sway + Vulkan Sober, NEVER software-rendered `Xvfb :99` Studio which stutters to ~2–3 unique FPS inside a 30fps container!). Captured stills are not footage.
2. Cut the first seconds to the core loop: `python3 scripts/gameplay_video.py cut --input raw.mp4 --segments 0-5,12-18 --out gameplay.mp4`. No audio, no overlays.
3. Check it: `python3 scripts/gameplay_video.py check gameplay.mp4` (`--min-unique-fps 18`). It runs `ffmpeg mpdecimate` and fails exit `1` if real unique FPS `< 18` or any Roblox video limit fails.
4. Look at it. The first seconds must show what a player does; if they show a menu or a loading screen, cut differently.
5. Upload with the owner's go: Creator Hub, Configure, Places, pick the place, Videos. Three uploads a month per experience, free. Review takes about a day and the status shows in Creator Hub. Make a current, checked video exist from day 0 (record it during the first full playtest, `03-qa-and-playtest.md` step 9), because Sponsored picks the uploaded video up automatically; after uploading, confirm in Creator Hub / Ads Manager that the live experience and any Sponsored campaign are carrying it.
6. After it is live, read the result in Creator Hub analytics: turn on "Show annotations" and look for the Video annotation in Acquisition, Engagement and Retention.

Rules the video must follow (Roblox video guidelines):
- real, current in-game footage, with the core loop obvious in the first seconds
- no cinematic trailer, dramatized gameplay or graphics enhanced beyond what a player sees
- no real-life footage, voiceover, narration, voice chat or music with lyrics
- text overlays only to describe gameplay, never an advertisement or a claim
- nothing shown that is not in the game today
- mp4 or mov, at most 30 MB, 6 to 60 seconds, at most 4096x2160, landscape preferred
- Xbox, PlayStation and VR do not show video thumbnails

Creative direction (owner, 2026-12-09): no intro - open on real gameplay - and end on an ultimate effect or a rare moment. See `05-ads.md`.

## Frame check (every captured or staged video)

Run the automatic frame check before a video is shared or uploaded: **in Studio every 0.25s, project actor and card boxes to screen and fail on overlaps, edge crops (except marked close-ups), parts inside scenery, actors floating over 0.5 studs, untextured cards; after render, contact sheets every 0.25s reviewed by an image-capable model. Done only when both lists are empty.**

- In-Studio part: the story director (`scripts/story_stage/director.luau`) audits every 0.25 s and writes `framecheck_<id>.json`; any finding fails the check.
- After render: `python3 scripts/video_ad_studio.py framecheck --config ads.json` verifies the Studio audit and writes 0.25 s contact sheets (`<work_dir>/framecheck/<id>/sheet_*.jpg`); a fresh image-capable model opens every sheet and lists overlaps, clipping or nonsense in a reviewer verdict. Both lists must be empty to ship.
