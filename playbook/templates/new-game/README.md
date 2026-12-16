---
type: template
status: active
updated: 2026-12-15
---

# __GAME_NAME__

Started __GAME_DATE__ from the Open-Ro new-game template. The seed is a small cloud orchard:
pick ripe fruit, sell it at the stand, plant better trees and grow your basket.

```sh
bash tools/verify.sh        # format, lint, specs, economy sim, name check, build
rojo serve                  # sync into Studio
```

| Path | What it holds |
| --- | --- |
| `src/shared` | Tunables (`Config`), pure rules (`Orchard`), weather, pick pose, sound ids |
| `src/server` | Server authority, saving, purchases, analytics, map building, entry script |
| `src/client` | Phone-first HUD and Robux buttons, sounds, pick reach |
| `tests` | Lune specs, including a boot of the real server script |
| `docs/feature-map.md` | Every player flow and how to prove it |

## Selling things

Create one developer product and one pass in Creator Hub, then put their ids in
`Config.products` and `Config.passes`. An id of 0 is never sold or asked about. Keep these
rules when you add more; `tests/store.spec.luau` checks them:

- Grant a product inside `ProcessReceipt` only, into the saved profile.
- Save only `GetPassOwnershipAsync(...).Owned`. A free trial opens the perk for that visit.
- Never write a price in code.

Analytics (first-visit funnel and coin economy) is sent from live servers only.

## Not proven yet

- Nothing has run in Roblox Studio or on a phone. Capture 1920x1080 and 844x390 first.
- Sounds are not uploaded, so the game is silent. See `src/shared/SoundIds.luau`.
- No art bible yet: write `docs/ART_BIBLE.md` before any art (Open-Ro workflow 44).
- No icon, thumbnail, gameplay video or ads.
- No product or pass exists yet. Purchases, trials and analytics have only run against
  stand-ins.
- The save lock has only run against stand-ins. After a server crash, that player cannot
  save for up to six minutes (`lockSeconds`), and is told so.
