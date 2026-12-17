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
