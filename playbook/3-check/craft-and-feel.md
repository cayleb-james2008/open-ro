# Craft, feel and phone speed

**Open this when** the game runs and you need to judge its visuals, interaction feel, and performance on low-end phones.
**Done when** three visual rounds leave no major flaw, a blind reviewer answers every feel question correctly, and the busiest moment stays under phone budgets.

## 1. Visual polish rounds

1. Run `./ro play --save middle --save late` (and `./ro studio shot --camera X Y Z --look X Y Z` from saved coordinates so before/after shots match).
2. Compare side by side against `my-games/<game>/bar/` at phone size.
3. List the **three worst concrete flaws** (e.g., *"ground is one flat green"*, not *"could be nicer"*). Fix only those three, re-shoot, keep if better or revert if worse.

| Symptom | Fix |
| --- | --- |
| Flat ground | Add path, subtle patches, grass tufts, stones |
| Everything equally bright | Calm the background; save bright saturation for interactive objects |
| Flat lighting | Lower sun angle slightly, enable shadows, start with `core.look.set("sunny")` |
| Scattered props | Cluster in groups of 3–5 with slight rotation/scale variation |
| Blocky piles / mixed styles | Replace with [real models](../2-build/assets-and-motion.md) in one consistent style |
| Z-fighting / floating | Ground properly; offset coplanar surfaces by 0.25 studs |
| Dead scene | Add ambient motion (water, birds, flag, idle creature) |

Save liked/disliked shots into `my-games/<game>/media/yes` and `media/no` with the user's words as filenames. When asking a fresh reviewer to grade new shots, slip one `media/no` shot in unlabeled as a sanity check — if it passes, discard the review.

## 2. Feel check (one press, two pictures)

For every main action and button in the first ten minutes, capture `shot -> click/press/walk -> shot` on phone view (`./ro studio view phone`). Never trigger actions from code — that hides dead buttons.

Give only the two screenshots to a fresh reviewer:
> *You have never seen this game. Picture 1 is before one press, Picture 2 is right after. From the images only (say "cannot tell" if missing): What happened? What did the player gain or lose? What would you do next?*

Verify across all key moments:
- **First screen:** clear goal, one focal point.
- **Invalid press (too expensive/locked/far):** clearly says why and what is missing.
- **Next goal:** visible at 1, 5 and 10 minutes with progress bar and reward.
- **Big moment (win/level/rare):** wide banner ~1s; small rewards stay small.
- **Losing:** why it happened, one hint for next time, fast retry.
- **20× repeat:** responds within 0.1s every time, no nagging popups.
- **Waiting:** never >10s idle in the first ten minutes.
- **Returning player (`--save yesterday`):** shows offline progress/what's new without repeating the tutorial.

Capture big moments with `./ro studio video --seconds 5` (or rapid sequential shots if video returns empty).

## 3. Phone performance budgets

Two-thirds of Roblox players are on Android, many with 4 GB RAM or less. Measure at the **busiest** spot with `./ro studio weight` (and `./ro play` for spawn):

| Metric (single frame) | Target | Too heavy |
| --- | --- | --- |
| Triangles | < 500,000 | > 1,000,000 |
| Draw calls | < 500 | > 1,000 |

If over budget, cut in order:
1. **Reuse identical models** (instancing beats 50 unique meshes).
2. **Swap heaviest meshes** for lower-triangle versions.
3. **Reduce overdraw** (fewer layered leaves, glass, smoke).
4. **One shadowed sun** (`CastShadow = false` on lamps and small decor).
5. **Disable `CanCollide`/`CanTouch`/`CanQuery` on decor**; cap texture sizes (512px world, 256px icons).
6. **Check leaks:** compare `./ro studio weight` at minute 1 vs minute 10 (disconnect listeners, clean up `left` player tables, stop closed `ViewportFrame`s).
7. **Server tick:** update AI/loops at ~10 Hz, not 60 Hz; replicate deltas only.
8. **Load time:** keep distant islands/heavy assets in `ServerStorage`, not `ReplicatedStorage`.

Studio runs on a strong computer. Note in `notes.md` that real old-phone FPS (`Performance Stats`, target >=30 FPS) still needs a human check on a phone.

## 4. Pre-roll wait & mobile/tablet parity

- **`Player.Presence` pre-roll wait:** Some devices show pre-join ads or stay on loading screens after `PlayerAdded`. `core` (`Sessions.luau`) waits until `Player.Presence.Name ~= "Loading"` with a safe fallback when the enum or property is absent (ready for the Feb 15, 2027 rollout). Never start countdowns, hazards, or tutorial popups before `joined` fires.
- **Mobile vs. tablet parity:** Check both phone and tablet layouts (`./ro studio view phone`, `./ro play` tablet pass). Watch thumb reach, overlapping corner badges, and text scaling on narrower tablet aspect ratios — never assume a layout that passes on phone passes on tablet.
