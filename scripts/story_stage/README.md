# Studio R6 `"In This Town"` Story Stage (`scripts/story_stage/`)

Reusable Roblox Studio stage architecture for **Format A ("In This Town")** narrative ads.

> **Hard Rule:** NEVER build `"In This Town"` Roblox story ads with crude Blender primitive cube rigs (`square eyes`, boxy torsos, or blank white planes). Every Roblox story ad MUST use either:
> 1. **Roblox Studio R6 `HumanoidDescription` avatars** via `Players:CreateHumanoidModelFromDescriptionAsync(..., Enum.HumanoidRigType.R6)` (this directory), or
> 2. **`town-story-engine` catalog Roblox rigs** (`12-short-form-and-attribution.md`).
>
> Cards, pets, weapons, and collectibles held by characters or shown in town scenes MUST render **real textured decals (`Decal` / `SurfaceGui` `ImageLabel`)** from the game's approved `AssetIds`, never blank white rectangles.

## Files

| Script | Runs on | Purpose |
|---|---|---|
| `templates.luau` | Server (`CapStage`) | Builds R6 avatars via `CreateHumanoidModelFromDescriptionAsync` + `FacePlate` + fabric scarves, optionally loads custom `actor_module` actors (`boss` / `creatures`), and constructs metallic framed **textured card/item decals**. |
| `town.luau` | Client (`CapTown`) | Builds an isolated snow/daylight residential town street + bedroom interior away from the live map, with clean lighting and particle weather. |
| `director.luau` | Client (`CapActors`) | Plays JSON storyboard `shots` with 9 `FacePlate` expressions, Motor6D R6 arm/head poses, held textured props (`held_prop`), camera push-in/FOV/shake, `CapGuard` HUD suppression, and `CapLog` cue markers for `scripts/video_ad_studio.py`. |

## Parameterizing for Your Game

Substitute `__CONFIG__` in `templates.luau` and `town.luau` with JSON before executing on Studio capture, and substitute `__DATA__` in `director.luau`:

```json
{
  "cast": {
    "hero": {
      "hair": "376524487",
      "torso": [196, 40, 48],
      "arms": [196, 40, 48],
      "legs": [36, 46, 84],
      "scarf": [248, 248, 250]
    }
  },
  "actor_module": "Server.MyCreatureBuilder",
  "actors": [
    { "name": "headline_boss", "scale": 34, "fn": "build" }
  ],
  "cards": [
    {
      "name": "card_headline",
      "image": "rbxassetid://1234567890",
      "back_image": "rbxassetid://9876543210",
      "frame_color": [255, 206, 70]
    }
  ]
}
```

In `director.luau` shots:
- Reference textured cards either in `shot.props` (`{ kind = "card", image = "rbxassetid://..." }` or `stage_name = "card_headline"`) or in a character's hand via `held_prop = "card_headline"`.
- `CapGuard` automatically hides every `ScreenGui` and `CoreGui` element every frame so zero gameplay HUD leaks into story captures.
- Feed the recorded clip + `events_<id>.txt` (`cue <name>` timestamps from `CapLog`) into `scripts/video_ad_studio.py render --config ads.json --only story`.

## Automatic frame check (template, cannot ship without it)

Frame check wording: **in Studio every 0.25s, project actor and card boxes to screen and fail on overlaps, edge crops (except marked close-ups), parts inside scenery, actors floating over 0.5 studs, untextured cards; after render, contact sheets every 0.25s reviewed by an image-capable model. Done only when both lists are empty.**

- **In Studio (`director.luau`)** - every 0.25 s the director projects actor boxes (all visible parts) and card boxes (held + prop cards) to the capture viewport and appends a finding for: any actor-actor / actor-card / card-card screen overlap; edge crops of actors or cards outside the safe 9:16 rect (shots marked `closeup: true` may crop the body, but never the head/crown or any card); any actor/card part intersecting `CapTown` scenery; actors floating > 0.5 studs above ground or sunk; cards whose art ImageLabel is missing, empty, still unloaded (`IsLoaded`) or shows the blank card back; empty/tiny subjects (largest subject < 0.22 of frame height, any subject < 0.10); and captions whose per-shot reserved band overlaps an actor or card. Results go to `CapLog` attribute `audit`; the capture script writes `framecheck_<id>.json` next to `events_<id>.txt`.
- **Staging rules the audit enforces**: cards are held in the raised hand beside the actor (`pose = { "hold" }` + `card`/`cardScale`/`cardSide`) or fly with real art, never over faces, torsos or as unattended card backs; actors stand on the ground (feet snapped, no mid-air tilt); the giant is scaled to the street; shots auto-frame a readable subject; `shot.caption = { "y": <baseline>, "size": <px>, "box": [x0,y0,x1,y1] }` gives each shot a caption slot that is checked against every subject box.
- **Render gate (`scripts/video_ad_studio.py`)**: `render --only story` (and `framecheck --config ads.json`) refuses to run when `framecheck_<id>.json` is missing, audited 0 ticks, is truncated, or has any finding. Captions use each shot's `caption.y` / `caption.size` (word-timed 1-word captions, moved/resized per shot); shots without caption data fall back to the classic slot.
- **After render**: the renderer (or `framecheck --config ads.json`) writes labelled 0.25 s contact sheets to `<work_dir>/framecheck/<id>/sheet_*.jpg` + `manifest.json`. A fresh image-capable reviewer opens every sheet and lists overlaps, clipping or nonsense; both lists (Studio findings and reviewer findings) must be empty before an ad ships.

Capture command (Seat 2):
`python3 ~/Work/projects/open-ro/scripts/studio_seat.py --seat 2 --wait 21600 --limit 7200 -- python3 build/ads/studio_story/run_studio_story_capture.py --stories <id1>,<id2>,<id3>`
then `python3 scripts/video_ad_studio.py render --config ads.json --only story` and `python3 scripts/video_ad_studio.py framecheck --config ads.json --json`.
