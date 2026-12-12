---
type: workflow
status: active
updated: 2026-12-12
---

# Source-clip pixelate: ultimates and X-pairs from the real animated scene

Skills: `cinematic-cutscene`. Tools: `scripts/flow_omni_video.py`,
`scripts/cutscene_sheet.py`, `yt-dlp`, `ffmpeg`.

owner(2026-12-12): "Just take the clip from fucking YouTube of them using their
attack and feed it to Google Omni 1.2 and just tell it to pixelate it, bro...
I literally just wanted a pixelated version of the main character thing with
our own characters from our pixelated world, but of like an actual animated
scene"; "you need to build out the workflow behind it before you can build
out the actual every single fucking thing."

This is the **default route for ultimates and X-pairs** (and other panel
cutscenes where the character has a signature move in the show). The motion,
camera and performance come from the real animation; only the style changes.
The generated-frames route is the fallback (see the note at the end).

**END-FRAME-FREE (owner, 2026-12-12): "I think us adding a end frame is
limiting the creativity of the model too much with the actual attack."**
Attack and ultimate generations must NOT pin an end frame: where the move
ends is the model's creative choice inside the prompt constraints. Direct
impact timing in the prompt text, the clip seconds, and pack-time impact
sampling (`--impact`, step 4) — never with a supplied end still. A pinned
end frame collapses the attack into a morph between two stills and kills
the invented motion in between (the APX W13 generated-frames failure:
stagnant, arm-glitch). This source-clip route already satisfies the rule —
the motion comes from the real clip — so it binds the fallback below and
any future frames-mode use.

## 0. Tool capability, checked 2026-12-12 (W23, no generation spend)

Verified in code (`scripts/flow_omni_video.py`):

- `--mode ingredients` is a real mode next to `--mode frames` (:622); the
  composer switch selects the "Ingredients" button (:284).
- `--ingredient` is repeatable (:627), and `_attach_ingredient` (:158-172)
  accepts any file whose extension is in `SUPPORTED_MEDIA_EXTS` (:40-53),
  which includes `.mp4`, `.m4v`, `.mov`, `.3gp`, `.avi` as well as images.
  Proven locally without CDP: a `.txt` file raises
  `ValueError: Unsupported Flow ingredient extension`, video extensions pass
  the gate.
- Ingredients mode attaches every `--ingredient` in order (:495-496) and does
  not require a start frame. Frames mode still refuses to run without one.
- Flow is driven over the shared Chromium CDP profile (default
  `http://127.0.0.1:9222`); the credit cost is read from Flow's banner and
  capped by `--max-clip-credits` (default 30) before anything generates.

**Unverified, and the pilot must prove it:** that Flow's web UI actually
accepts an `.mp4` as an ingredient and treats it as the motion source. Two
code facts bound what the tool can promise:

- `--dry-run` returns **before** any ingredient is attached (:477-493, attach
  at :495), so a passing dry run proves composer settings and credit cost
  only — never video ingestion. In this lane the dry run was allowed but not
  run against live Flow; no credits were spent checking.
- `_click_uploaded_asset` (:129-156) finds the uploaded card by filename, but
  its fallback clicks the first `img` tile in the picker (:145-149). For a
  video card that fallback can pick the wrong asset silently.

Pilot proof (one clip, owner's yes to spend first): run the real command
below with the trimmed source as the only change from a known-good frames
run, screenshot the composer **before** Generate showing the video chip with
the trimmed filename in the prompt box, then grade the output strip against
the source strip (step 4). If the chip is missing, shows a different asset,
or Flow rejects the file format, stop, record Flow's exact message, and use
the manual step instead — do not spend on a batch:

Manual/CDP fallback (same shared Chromium, CDP 9222, no new tooling): open
the Flow project, Settings → Video → **Ingredients**, model Omni 1.2 Flash,
panel aspect, x1. Click **Add ingredients to the prompt box** → **Upload
media** → select the trimmed `.mp4`. Wait for the upload spinner to clear,
click the card **named after the trimmed file** (never the first tile), click
**Add to prompt**, and screenshot the composer with the video chip visible.
Only then enter the prompt and generate.

## 1. Pick the source moment

- The actual show moment of the character performing their signature move —
  anticipation, the move, the impact frame, and the hold/recovery. Not a
  still, not a pose from a thumbnail, not another character's move.
- Record in the sourcing table (step 5): source URL, start/end timestamps,
  why this moment (what reads best and why), the game slot/world-place, and
  the panel timing it must land on (e.g. an XULT panel of 1.4 s with impact
  at 0.62).
- Reject the moment if the move leaves frame, the camera cuts away mid-move,
  a close-up/dialogue beat interrupts it, or text/logo sits over the action.

## 2. Download, trim, and keep strip evidence

```bash
yt-dlp -f "bv*[height<=720]+ba/b[height<=720]" -o "src_full.mp4" "<SOURCE_URL>"
ffmpeg -y -ss <START> -to <END> -i src_full.mp4 -an -c:v libx264 -crf 18 trimmed.mp4
ffprobe -v error -show_entries format=duration -of csv=p=0 trimmed.mp4
ffmpeg -y -i trimmed.mp4 -vf "fps=5,scale=320:-1,tile=8x3" -frames:v 1 source-strip.png
sha256sum trimmed.mp4   # record beside the table row; raw source stays in the job scratch folder, never committed
```

Trim tight to the move: the segment should contain the windup and the impact
and end on the hold, with no cutaway. The panel duration is set at pack time
(step 4), not by the input length — but a tighter segment means the pack
samples the move instead of skipping across it. Flow's length picker floors
the input (the tool's `--seconds` help: Omni offers 3–15 s and the run fails
before generating if the set length is unavailable), so record both the
input seconds fed to Flow and the panel seconds packed; if Flow's minimum
stretches the move, the pilot strip grade (step 4) decides whether the
result reads at panel speed.

## 3. Pixelate with Omni 1.2 (owner's yes to spend first)

One-line prompt template (the tool collapses whitespace):

```text
Pixelate this exact animated scene into 16-bit pixel art: keep the same
motion, camera movement, framing and timing frame for frame; the character
becomes our pixel sprite character performing <signature move> in
<world/place>; chunky visible pixels, limited sprite palette, crisp pixel
edges, <weapon/FX colour> effects. No redrawn or distorted anatomy, no extra
limbs, no new characters, no text, subtitles, logos or watermarks, no smooth
anime or photoreal rendering, no style drift between frames.
```

If the game sprite is also attached as an ingredient (identity/style anchor),
the prompt must say which input is which — "the video is the motion source;
the sprite image is the character's identity and pixel style" — and the
pre-Generate screenshot must show **both** chips in the composer.

```bash
# Preflight only: composer settings + credit cost. Does NOT attach the video (see step 0).
python3 scripts/flow_omni_video.py "<prompt>" -o pixelated.mp4 \
  --mode ingredients --ingredient trimmed.mp4 \
  --model omni --aspect 16:9 --resolution 720p --seconds <INPUT_SECONDS> \
  --max-clip-credits 30 --dry-run

# Real run: same command without --dry-run, after the owner's yes to spend.
```

`--aspect` is the panel aspect; `--seconds` is the length picked in Flow (see
step 2 note). The credit ceiling is enforced from Flow's own banner before
generation; a run that would exceed it stops without spending.

## 4. Pack, then the side-by-side gate

```bash
python3 scripts/cutscene_sheet.py pack --video pixelated.mp4 --seconds <PANEL_SECONDS> \
  [--impact 0.62] --fps 20 --frame-width 512 --max-sheet-side 1024 -o sheet.png
python3 scripts/cutscene_sheet.py check sheet.png
ffmpeg -y -i pixelated.mp4 -vf "fps=5,scale=320:-1,tile=8x3" -frames:v 1 pixelated-strip.png
```

`pack` centre-crops to the panel aspect, steps the frame size down until the
sheet fits the ship limit (≤1024 px per side by default), and writes the JSON
record; `check` exits 1 unless dimensions, frame count and playback duration
verify. Game specifics (slot names, the CLIPS table, the manifest) stay in
the game's own thin wrapper, which calls `pack`/`check`.

**Review gate:** before any batch spend is approved, the owner sees the
source strip and the pixelated strip side by side (PNG only — never send
video/GIF to a model, 400102), plus the packed sheet. Grade per clip: the
move matches the source frame for frame (impact lands where the panel timing
says it should), the character reads as the game's pixel character in their
own world, feet/grounding and anatomy survive the pixelate, no text or
watermark, no style drift frame to frame. One pilot clip per move passes this
gate before the batch is priced and approved. A fresh grader who did not make
the clip runs the same strip check; the owner has the last word.

## 5. Per-move sourcing table

One row per move, kept with the job (game lane owns its copy):

| Character | Signature move | Slot / world-place | Source clip URL | Source start–end | Panel (s / impact) | Trimmed sha256 | Flow input s | Pilot verdict |
|---|---|---|---|---|---|---|---|---|
| | | e.g. XULT_TIDE / own-world place | | mm:ss.s–mm:ss.s | 1.4 / 0.62 | | | |

## Fallback: generated frames — start-frame-only by default

When no usable source moment exists (an original move with no show footage),
or a source-pixelate pilot fails the anatomy/motion gate after one clean
retry, fall back to the generated route in the `cinematic-cutscene` skill
**start-frame-only**: `flow_omni_video.py --mode frames --start-image
<start.png>` with NO `--end-image` (the tool's End image is optional;
Frames mode refuses only a missing start). The prompt directs the motion
and where the move ends; do not pin an end still for an attack/ultimate
(see END-FRAME-FREE above). Start+end pinned frames — both drawn together
in one ChatGPT image, cut with `cinematic_frames.py split`, animated with
`--cinematic` — are only for a loop that must close (e.g. an ambient
background loop), and say so explicitly in the job record when used.
It is the fallback because the generated route repeatedly failed on ultimates
(owner, 2026-12-12: v1 rejected as stagnant/grounded/arm-glitch; v3 frames
still not right) — the model had to invent motion the source clip already has.
Reference discipline (character + own-world scene + goal) applies to that
route's frame generation exactly as before.