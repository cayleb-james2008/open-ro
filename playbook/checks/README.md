---
type: check
status: active
updated: 2026-12-11
---

# Gates before anything ships
1. **Content safety.** No blood, gore, wounds or substances (smoking, vaping, drugs), nudity or revealing outfits in any generated or uploaded image. Run the check after every generation and again on every image right before a Roblox upload; a hit holds the image until the owner decides regen or keep (`content-safety`, "Before every Roblox upload"). Reference: `skills/openro-quality/content-safety/SKILL.md`, code in `src/content_safety*.rs`.
2. **Naming.** Follow the target game's naming decisions in public text and preserve internal save IDs.
3. **Art.** Scored with `skills/openro-quality/ui-critic-rubric/SKILL.md` on a real screenshot; style locked to the set's anchors.
4. **Real Studio playtest & UI escalation check** on desktop (`1920x1080`) and mobile (`844x390`), following the game's feature map (`workflows/templates/game-feature-map.md`), with every capture passing `scripts/verify_captures.py`, plus Playtest Agent report (hint only). Any auto-HIGH UI defect blocks ship: unlabeled button, `844x390` clipping/overlap, dead-end error, color-only state, or unconfirmed Robux/destructive action. Full walkthrough in `workflows/03-qa-and-playtest.md`.
5. **Retention gates** from `workflows/07-launch-loop.md`.
6. **Gameplay video.** A current gameplay video exists for the release and passes `python3 scripts/gameplay_video.py check`. Uploading it is the owner's go; see `workflows/09-gameplay-video.md`.
7. **Self-check** of your summary to the owner: point first, short, a one-line "Assumed:" for anything guessed.
8. **Live-server reliability (solo AFK teleport).** Solo-server `TeleportAsync(game.PlaceId)` can fail with `GameEnded` on shutdown; resumed data is read via `TeleportService:GetLocalPlayerTeleportData()` (never server-only `LocalPlayer:GetJoinData()`), elapsed AFK counters are capped at the packet validator limit, resumed auto-roll/auto-climb waits for profile load, and `TeleportInitFailed` retries fall back to `TeleportOptions.ShouldReserveServer = true`. Detail in `workflows/03-qa-and-playtest.md` §3.
9. **Live audio permission.** After first publish, the Creator Hub Error Report shows no `Failed to load sound: Requester does not have permission for Asset` — uploaded audio carries an explicit grant for this experience.
10. **Release-builder parity.** `build_release.py` invokes the same character-art release gate as `verify.sh`; a direct release build cannot bypass it.
11. **Live click-through modal & overlap verification.** owner(2026-12-10): Every multi-tab modal (especially `Update Log`: `Latest`, `All Updates`, `Codes`, and clicking individual update cards) MUST be proven by real Studio mouse clicks confirming the visible content actually switches and zero panels overlap at both `1920x1080` and `844x390` — static Lune mount tests alone do not prove interactive UI works.
12. **Luau anti-slop, Studio-mock & feature-map audit.** Run `python3 scripts/luau_slop_audit.py <game-repo>` (detail in `checks/luau-quality/README.md`): audit every production `RunService:IsStudio()` branch, >1,000-line non-test Luau file, legacy/tiny/clustered wait hack, `--!nocheck`/`luacheck: ignore`/`:: any` type bypass, workaround comment, and maintain a user-POV feature map (`features/README.md` or `docs/feature-map.md`, template in `workflows/templates/game-feature-map.md`).
13. **Measured claims carry a goal report.** owner(2026-12-11): any result that claims a number (faster, smaller, higher grade, better retention, cheaper, quicker) ships with a goal report that passes `python3 scripts/goal_report.py check report.json --repo <checkout> --base <start branch>`: extreme target, before and after on one named benchmark, no edited tests or graders, and a floor claim only with proof plus a fresh agent's failed try to beat it. Rule: `rules/delusional-goals.md`.
