---
type: template
status: active
updated: 2026-12-15
---

# __GAME_NAME__ feature map

Written from the player's point of view. If a button moves, update this file. If a feature
fails for a player, fix the game.

| Feature | How the player reaches it | Server rule | Spec |
| --- | --- | --- | --- |
| Join | Spawn on the hub; your plot appears across a bridge | Lowest free plot, profile loaded once | `server.spec`, `world.spec` |
| Grow | Wait; fruit swells and turns its colour | `Orchard.grow` on the server tick | `orchard.spec` |
| Pick | Prompt on your own ripe tree | Owner only, within reach, basket has room | `server.spec` |
| Golden fruit | Random on pick (5%), worth 5x | Server rolls | `orchard.spec` |
| Sell | Prompt at the fruit stand | Within reach | `server.spec` |
| Plant | HUD tree buttons; a full orchard replaces its cheapest tree | Cost checked, rate limited | `orchard.spec`, `server.spec` |
| Basket | HUD Basket button | Cost and max level checked | `orchard.spec` |
| Rain | Last 30s of every 90s, 2x growth, darker sky | Server clock | `orchard.spec` |
| Sound toggle | HUD Sound button | Client only | `client.spec` |
| Buy coins | Right-hand HUD button, hidden until it has an id and a price | Saved with its receipt id before Roblox is told it was granted | `store.spec`, `client.spec` |
| Big Basket pass | Right-hand HUD button | Trials open it for the visit; only a purchase is saved | `store.spec` |
| Analytics | Automatic | Live servers only; failures ignored | `store.spec` |
| Saving | Automatic on leave, shutdown and every 2 minutes | One session holds the profile lock; only it may write | `server.spec` |

## Studio proof still needed

Capture each at 1920x1080 and 844x390, then check with Open-Ro's capture verifier.

- [ ] Join, walk to the plot, pick, sell, plant, upgrade with real input
- [ ] Set the `LAYOUT_AUDIT` attribute on the client `Main` script: zero problems
- [ ] Pick reach looks right on an R15 character
- [ ] HUD clears the thumbstick, jump button and top bar on a phone
- [ ] Rejoin on a published test place keeps coins and trees
- [ ] Buy the product and the pass in a test place; start a pass trial and let it end
- [ ] Funnel and economy events appear in Creator Hub analytics
