# Go through a whole game (audit)

**Open this when** a quick look did not expose what is wrong, or before a major release.
**Done when** every relevant group is checked with proof (screenshot, number, or code line) and the top three issues are presented plainly.

For a live Roblox game, first [protect live saves](existing-game.md#1-protect-live-saves-first-both-link-and-folder-paths). Run the automated tools first so you never audit by hand what they already check:

```sh
./ro play
./ro studio scripts
./ro check
./ro play --players 2
./ro stats
```

Audit the first two groups **before reading code** (or delegate to a fresh subagent). Mark each item `good`, `bad`, `not tested`, or `n/a` in `notes.md`.

## Audit checklist

1. **First visit:** Load-to-move time (~10s on phone); every idle timer in first 10m; solo playable without waiting for player #2; no stray debug hotkeys (`./ro studio press F`).
2. **Screen clarity:** Fresh reviewer names next goal from every screenshot; signs/bars/codes match reality; empty and billion-coin states both fit; no expired events or `"soon"` buttons; text not baked into images (translation).
3. **Gameplay:** Skill pays more than mashing; spectating <=10% of round (skippable); clear end-of-content state; clear death reason + fast retry; optimistic client feedback + server authority; anti-cheat never kicks honest players.
4. **Progression & Economy:** New unlocks hit target minutes ([economy and shop](../2-build/economy-and-shop.md)); upgrades produce measurable difference; endgame goal exists; rebirth clearly lists kept vs lost.
5. **Shop:** Passes/products grant reliably on death/rejoin; all IDs match `./ro sell list` (another game's ID works in Studio, breaks live); paying doesn't trivialize gameplay.
6. **Multiplayer:** Server size matches plot count (`./ro page show`); mid-round join and leave handled cleanly; high-level players cannot grief beginners.
7. **Retention:** Last screen previews tomorrow's growth/task; returning screen welcomes without re-running tutorial; D1 retention vs peers (`./ro stats`).
8. **Phones:** Every `KeyCode` has a touch button; smallest phone shows zero clipping; old phone CPU/GPU <33ms after 15m; crash monitoring clean on Dashboard.
9. **Safety & Saves (manual check):** Verify `Touched`/`Triggered` handlers check distance/rate/state; hourly exploit cap; failed save loads never overwrite; saves run periodically + purchase + leave + `BindToClose`; session locking prevents dual-server overwrites; atomic swaps stop dupes; codes/secrets only in `ServerStorage`/`ServerScriptService`; admin commands check `UserId`; daily rewards use server `os.time`.
10. **Store & Compliance (Dec 2026):** Store art matches actual first visit; top feedback addressed; no reduced-exposure banner; maturity answers match content; no custom chat or raw `TextBox` broadcast; third-party IP/music risks disclosed; no blood/bare skin/hits/crosshairs in thumbnails; `./ro studio log` free of deleted-asset warnings.

## Prioritize into top three

Rank findings: **blocks play -> safety/save loss/moderation -> first 5 minutes -> everything else**. Break ties by fastest verified fix. Present **2 strengths + top 3 fixes** with pictures and plain sentences; keep the rest in `notes.md`. Fix one at a time, then re-verify those groups.
