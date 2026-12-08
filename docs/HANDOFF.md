# Handoff (8 Dec 2026)

**8 Dec, later: Crush a Rock is shelved. Do not keep working on it.** Cayleb tried it and found the
generated UI art still shows backgrounds. The PNG corners are already transparent (the existing
`cutout_flat_background` runs), but many icons are about 90% opaque, so they likely carry a drawn
plate that a flat-colour cutout cannot remove. Not fixed.

Goal: Open-Ro builds "Crush a Rock for Anime" from one sentence and it passes a real Roblox Studio
playtest. Public launch waits on that.

## Done and on main
- With Studio set up, game code and run finish need a passing real playtest (#173, #177).
- Sync no longer reports coloured parts as unwritten (#175). Errors carry script and line (#178).
- A slow keyring no longer looks like an Antigravity sign-out (#174).

## Chat "fix it": works (#180)
It used to read files for all 40 steps and never edit. It now fixes the named errors, but can still
report "did not finish" afterwards. A failed ask leaves `<data dir>/last-failed-ask.log`.

## Crush a Rock: passes real play (8 Dec 2026)
Fresh build from the one-line ask: 0 script errors, HUD and crush loop work (#184 makes unuploaded
mesh textures a warning). Picture, clip and place file are in the project Library.
Test data: `~/Work/scratch/openro-crush/data-r23`.

Not done:
- The team run itself was left unfinished (some tasks await verification, UI art task sent back).
- World is plain grey: mesh surface textures need uploading with an Open Cloud key (Cayleb's).
- Cayleb has not played it. Public launch waits on that.

## Next: growth items, in order (none built this round)
1. Daily funnel read that flags the weakest step. `src/liveops.rs` already has funnel steps,
   drop-off alerts and `where_players_leave`; check what is missing before adding (a daily run).
2. First-minute bounce under 10% with a timed auto-playtest.
3. 12% D1 floor.
4. Publish needs a custom thumbnail, plus A/B thumbnails (a new block: confirm with Cayleb).
5. Daily-reward and invite templates.
6. Alert on a stat drop after an impressions jump.
