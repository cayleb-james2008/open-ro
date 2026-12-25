# Is it ready?

**Open this when** real players are about to try the game for the first time or after a meaningful update.
**Done when** every applicable check is verified yes, and any untested item (e.g. old phone, live Robux) is stated honestly.

## 1. Run all three checks

```sh
./ro check
./ro play
./ro play --players 2
```

All three exit clean and every picture has been opened. An unrun check counts as failed.

## 2. Release checklist

- **Core loop works:** New player reaches first reward without help; dying/falling/leaving mid-action breaks nothing; win and lose both lead somewhere clear; countdown timers match reality within 1s.
- **Saves & cleanup:** Test save persistence across `leave` + `join` (and once in private Roblox). Confirm `newSave` contains zero Studio test overrides. If updating a live game, an old save still loads and you know `./ro publish --undo`.
- **Controls & UI:** Every button works (zero "coming soon"); every menu closes on touch/mouse/controller; keyboard actions have touch buttons; menus fit new, mid-progress and billion-coin saves; zero dev/placeholder words.
- **Multiplayer & safety:** Two players cannot steal/block/break each other's stuff; server size matches plot count (`./ro page set --server-size N`); hostile input tests pass ([safe and fair](safe.md)); no per-click DataStore writes; shared lists read/written on timers only.
- **Art & feel:** Hero assets are [real models](../2-build/assets-and-motion.md) in one style; `./ro play` doesn't flag blockiness; phone weight passes `./ro studio weight` ([craft and feel](craft-and-feel.md)); blind [pretend players](players.md) played this build; 10-area [scorecard](polish.md) is filled for this version.
- **Compliance (Dec 2026):** Person knows about any third-party IP/music risks; Roblox chat only and `TextService` filtering on player text; zero blood/bare skin/hits/aimed guns/crosshairs in icon or thumbnails; content maturity answers match current game; Robux items state exact contents.

## 3. State what nobody could test in Studio

Always tell the person honestly if any of these remain untested:
- Old Android phone FPS over 5–15 minutes.
- Real 20-player server load.
- Live Robux purchase delivery.
- Human listening to sound effects and music.
