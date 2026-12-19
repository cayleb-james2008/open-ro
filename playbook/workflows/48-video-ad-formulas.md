---
type: workflow
status: active
updated: 2026-12-18
---

# Video ad formulas: In This Town, luck number, ranking moments
Skills: `launch-loop`, `studio-pipeline`. Related: [short-form distribution](12-short-form-and-attribution.md) (where the vertical ads go), [gameplay video](09-gameplay-video.md) (the Roblox preview video), [ads](05-ads.md), [source intake](27-source-intake.md).

owner(2026-12-16: "make video ads ... in the style of these ... (there's tons of in this town reels, you'll have to tune them around relevance/taking place in our game's world, but feeling the same. also please keep these as references for strong roblox game ad formulas in the future, and add them to open-ro), everything's gotta be similar from music, to visuals, to pacing, stylization, fonts, spacing, etc...")

Three saved shorts, measured frame by frame and word by word. This file keeps the numbers and the order of beats, never the footage: the repo holds links and timing only (no third-party video, audio or frames). Everything below was measured on 16 Dec 2026 from the downloaded files.

| Short | Link | Length | Format |
|---|---|---|---|
| "In This Town, Never Let the Monsters Know You Can See Them" (Kip Stories) | <https://youtube.com/shorts/gzGATcOnUYw> | 171 s, 60 fps | A. story |
| "58,320,000 Luck in Snipe For Animals" | <https://youtube.com/shorts/GisXQQeWFm0> | 37.7 s, 60 fps | B. luck number |
| "Ranking Throw Food For Animals Wild Moments" | <https://youtube.com/shorts/5MwH0zeUR7w> | 53.9 s, 30 fps | C. ranking |

Three more "In this town" shorts by the same channel, measured the same way and cut by the same formula (views on 16 Dec 2026): <https://youtube.com/shorts/NrnMMKJuis4> (8.3M), <https://youtube.com/shorts/erl_V_OMVUs> (6.3M), <https://youtube.com/shorts/A_x9mHo0kfE> (5.2M). The channel posts several a day under the title pattern "In This Town, <rule>"; search it when a fresh example is needed.

## Ground rules (every ad)
- **Real values only.** Every number on screen (luck, odds, counts, prices) comes from the game's own output, recorded in the real build. No invented player counts, milestones, timers or earnings.
- **Story ads (A) live in their own town**, built in the game's blocky style: no game HUD, prompts, signs or nameplates in any frame. The cast is the game's own characters and one of its creatures as the monster. Never a franchise character, and never generated art or video of one.
- **NO crude Blender primitive cube rigs (hard ban):** Never build `"In This Town"` Roblox characters as Blender box/cube primitives (`square eyes`, boxy primitive limbs) or cards/props as blank white rectangles. Story ads MUST use **Roblox Studio R6 `HumanoidDescription` avatars (`Players:CreateHumanoidModelFromDescriptionAsync`) + real textured card/item decals (`Decal` / `SurfaceGui` `ImageLabel`)** via `scripts/story_stage/` (`templates.luau`, `town.luau`, `director.luau`) or `town-story-engine` real Roblox catalog rigs ([12](12-short-form-and-attribution.md)).
- **Gameplay ads (B, C) are real captures** with the game's own HUD. Use the launch build, so everything shown is in the game today.
- **Frame it as the update**, not a release, when it is one (for the December 2026 game: "Christmas Update").
- **Music is original or royalty free**, with the licence written into the run report. The commercial track under the luck short was identified (Shazam: "MONTAGEM URANIUM (Slowed)" by ZAYLO). It is not reproduced: same tempo and key, own arrangement.
- Clean for moderation: no blood, no gore, no "kill" in a script.
- Nothing is posted or uploaded without the owner's yes. 9:16 masters are for short-form ([12](12-short-form-and-attribution.md)); the Roblox preview video needs its own 16:9, text-free, voice-free cut ([09](09-gameplay-video.md)).

## A. "In this town" story (45 to 60 s adaptation of a 171 s original)
**Measured on the original.** 750 words in 171 s = **263 words per minute**, a new shot on almost every phrase: 147 cuts, **mean 1.16 s and median 1.08 s per shot**, 90% of shots under 1.8 s; only the opening (4.9 s) and closing (3.8 s) shots run past 3 s. First person, young narrator (median pitch 162 Hz), flat fast read, no pause over 0.4 s except right before the twist. Bed: soft bell and piano, about **123 BPM, E minor**, -14.6 LUFS overall; the original has no cut sound effects.

**Captions.** One word at a time, replaced by the next word with no gap. Arial Bold look, **102 px on a 1080x1920 frame**, white fill, dark outline (about 6 px) and soft drop shadow, centred horizontally, **baseline at y = 1366** (71% down). Key phrases turn red (242,105,85) for danger or orange (255,169,69) for emphasis; every other word stays white. Nothing else sits on the lower third except the end card.

**Beat order** (the original's seconds; scale to the target length, our two 48 to 51 s versions keep the same proportions):
| Share of run | Original | What happens |
|---|---|---|
| 0 to 2% | 0 to 3.4 s | "In this town, there are monsters everywhere. And if they find out you can see them, they ..." Hook = the world, then the one rule |
| 2 to 4% | 3.6 to 6.8 | Self-intro: name and age, "I see monsters every day. So does everybody else. We just can't show it." |
| 4 to 8% | 7.6 to 14.1 | How the test works and the price of failing, shown in one concrete image |
| 8 to 29% | 14.4 to 49 | Three or four ordinary "proofs" of the rule (walk home, school, bus, kitchen). One shot each, one new object each |
| 29 to 40% | 49 to 69 | A friend appears: the story turns personal |
| 40 to 69% | 69 to 117 | The friend asks "who else can?"; each name the narrator gives is gone within days (shoes left on the road) and the narrator explains it away |
| 69 to 76% | 117 to 130 | **Twist** in one image that re-reads everything before it (the class photo) |
| 76 to 95% | 130 to 162 | The reveal runs, the ritual, the threat reaches the narrator |
| 95 to 100% | 162 to 170 | The narrator speaks to the viewer ("I told him about you ... now he's looking at you"), then the opening line comes back as a closing line |

**Camera and cut language.** One subject per shot. Close-ups on faces and objects, a low angle for the monster, wide establishing shots only at the start of a scene. A slow push-in of about 3.5% over each shot keeps stills alive. Night scenes are dark but readable.

**Our adaptation.** Capture in Studio from a purpose-built town (`scripts/story_stage/town.luau`: street, houses, fences, lamps, big tree, hills, falling snow) with real Roblox R6 `HumanoidDescription` characters + `FacePlate` expressions + textured card/item decals (`scripts/story_stage/templates.luau`, `director.luau`), then cut at the narration's word times (the shot list is generated from the aligned words, so each cut lands on its phrase). Local, free parts: Kokoro-82M narration (Apache-2.0, blended young voice), WhisperX word alignment on CPU. Bed: Carol of the Bells (public domain) as music box and pad at 123 BPM E minor. Light effects on beats (door, steps, thump, growl). The monster must be a creature or boss from the game, and the plot must be relevant to the game.

## B. Luck-number short (the "58,320,000 Luck" format)
Layout: 1080x1920; the 16:9 gameplay sits in a **band at y 340 to 1580** (1080x1240); above and below it the same footage, zoomed and blurred. No text of its own: all numbers are the game's.
Audio: no narration. Bass-heavy phonk beat, about **103 BPM, G minor**, very loud (**-6.8 LUFS**). Drop at 10.5 s, calm part 28.5 to 31 s, a hit on every tier.
| t (s) | What the viewer sees | Sound |
|---|---|---|
| 0 to 1.2 | player holds the gun, low angle; gun thrown up spinning against the sky | whoosh |
| 1.2 to 2.3 | gun lands in the arms, big close-up of it | heavy clunk |
| 2.3 to 2.75 | strobe to black, first-person "SHOOT AN ANIMAL!" | |
| 2.75 to 5 | scope pans across the zones, holds on the target | |
| 5 to 5.5 | FIRE: white muzzle flash and shake | shot |
| 5.5 to 6.25 | speed lines, "Luck x1" appears and jumps to the top | |
| 6 to 8.75 | dice fly in and land in a row, the top counter climbs x6, x36, x648, x3,240, x116,640 (new colour each step) | one tick per die |
| 8.75 to 10.5 | the final number (58,320,000) slams in the middle, then docks at the top | big hit, beat drop at 10.5 |
| 10.5 to 13.25 | the bullet chases down the lane through zone banners (~0.3 s each), hit bursts the target | impact |
| 13.25 to 28.5 | the egg grows tier by tier, a rising "[1 in N]" label above it (16, 64, 160, 560, 2,880, 15,200, 46,400, 240,000); each tier flashes, its name slams in huge then settles at the bottom, 2 to 3 s per tier | rising hits |
| 28.5 to 34.5 | pull back, calm, riser, then a blast | boom |
| 34.5 to 37.7 | white flash, the odds label, the name types in letter by letter, rarity, "CLICK TO CONTINUE", confetti | type ticks, fanfare |

**Our adaptation** (31 s): gun toss and land, scope pan, fire, the real card row and the "Luck" counter climbing, the pack growing to MASSIVE then TITAN, the run home, the rip, the Secret pull with its real odds. Re-record from the launch build so the numbers are whatever the game produced (the luck shot is forced to a real outcome through capture-only hooks; the odds and names are the game's).

## C. Ranking short ("Ranking <game> Wild Moments, ending is the wildest")
Layout: **white header block at y 0 to 339**: line 1 red "RANKING" + white game title, line 2 mint "FOR <GAME WORD>" + white "WILD MOMENTS"; Anton, squeezed to fit, heavy black outline (about 9 px) and drop shadow. Under it the subtitle **"[ Ending is the wildest ]"** (Montserrat ExtraBold, about 66 px, white, centred at y 413). The footage band runs y 339 to 1580, blurred copy fills the rest.
List: four rows at x = 75, y = 872 / 1043 / 1215 / 1383 (Figtree SemiBold about 62 px, with an emoji at the end of the label). Numbers are coloured (1 yellow, 2 cyan, 3 orange, 4 white). The countdown starts at **4 and ends at 1 = the wildest**; a row's label appears when its moment starts and dims to half after it.
Captions: one word at a time in Anton (about 118 px), colour cycling cyan, yellow, green, white, lower third (cyan word at y 1454 to 1538).
Audio: **129 BPM** bright groove (about -12 LUFS). Narration is a short flat line of the form "Bro got an ultra-rare infinity. Bro got the impossible." in the first 3 seconds, silence while the long moments play, and "Bro got the wildest animal." at 37.5 s for the last moment.
Moments are the game's own big-win screens, each 10 to 25 s in the original, ordered by how wild they are; the footage is untouched.

**Our adaptation** (33 s): four real moments of the Christmas build, each introduced by a "Bro got ..." line: the golden Christmas gift shot in the village, a Titan pack, the impossible luck counter, the Secret creature. Shorter than the original because every moment is already a tight clip.

## Run it (one command)
Use the parameterized generator `scripts/video_ad_studio.py` driven by a per-game `ads.json` manifest (no game-specific paths or titles hardcoded):
1. Initialize & validate config: `python3 scripts/video_ad_studio.py init-config --game <slug> --title "<Game Title>" --out ads.json` and `python3 scripts/video_ad_studio.py validate --config ads.json --check-files`.
2. Render all 3 vertical formats + the silent 16:9 Roblox Home gameplay preview: `python3 scripts/video_ad_studio.py render --config ads.json [--only all|story|luck|ranking|preview]`. `render --only story` fails closed unless the in-Studio frame audit (`framecheck_<id>.json`) exists with zero findings, and writes 0.25 s contact sheets to `<work_dir>/framecheck/<id>/` after render. Run the gate and sheets on their own with `python3 scripts/video_ad_studio.py framecheck --config ads.json`.
3. QC & launch-kit check: `python3 scripts/video_ad_studio.py qc out/*.mp4 --json`, verify the 16:9 preview with `scripts/gameplay_video.py`, and run `python3 scripts/launch_package_gate.py audit --game-root <game> --json`.
4. Cold judge: a fresh reviewer gets only the ask, the contact sheets, and the beat table; fix the biggest gaps; log the round.

*(Legacy scratch reference: `~/Work/scratch/iter-1216/ads/` held the initial prototype scripts `make_ads.sh`, `render.py`, `cuts.py`, `make_luck.py`, `make_rank.py`, `render_story.py`, `wide.py` before promotion to `scripts/video_ad_studio.py`.)*

## Checks before any ad goes anywhere
- [ ] **Frame check (hard gate): in Studio every 0.25s, project actor and card boxes to screen and fail on overlaps, edge crops (except marked close-ups), parts inside scenery, actors floating over 0.5 studs, untextured cards; after render, contact sheets every 0.25s reviewed by an image-capable model. Done only when both lists are empty.** Studio findings live in `framecheck_<id>.json` (overlaps, edge crops except marked close-ups, parts inside scenery, floating > 0.5 studs, untextured cards, empty/tiny subjects, caption over subject); post-render sheets are written to `<work_dir>/framecheck/<id>/` and a fresh image-capable reviewer must report an empty overlap/clipping/nonsense list.
- [ ] Hand-typed staging never ships unchecked: cards are held in the raised hand or clearly mid-flight with real art (never card backs / unattended floats over faces or torsos), actors have feet on the ground, the giant is scaled to the street, and every shot auto-frames a readable subject. Captions use per-shot placement/size data (`shots[i].caption = {y, size}`) and never cover a face, card or main subject.
- [ ] Beat table of the ad matches the format above (hook line, caption look, shot length, twist or tier order).
- [ ] Story ads use Roblox Studio R6 `HumanoidDescription` avatars (`scripts/story_stage/`) or `town-story-engine` catalog rigs + real textured card/item decals (zero crude Blender cube rigs or blank white rectangles).
- [ ] Side-by-side sheet against the reference exists and was judged by someone who did not make it.
- [ ] Every number on screen can be found in the capture's event log.
- [ ] No game HUD in story frames; only the game's own characters and creatures; no franchise character.
- [ ] Licence line for each sound source written in the run report.
- [ ] 16:9 preview cut: real gameplay only, no text, no voice, under 30 MB, 6 to 60 s ([09](09-gameplay-video.md)).
- [ ] Owner's yes before anything is posted or uploaded.

## What to improve next
- [12](12-short-form-and-attribution.md) lists "1.4 to 2.6 s" shots for the story format; the measured original is 1.16 s on average (147 cuts in 171 s). Use the measured figure when cutting.
- The Studio-capture path here and the Blender path in [12](12-short-form-and-attribution.md) (`town-story-engine`) make the same format two ways. Use Studio capture when the ad must show the game's own look and characters; use the engine when no game build exists yet.
