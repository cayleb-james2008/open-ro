# QA and playtest
Skills: `studio-pipeline`, `game-feel-juice`, `ui-critic-rubric`, `content-safety`.
Tools: `scripts/verify_captures.py` (real-PNG gate), `scripts/gameplay_video.py` (record, cut, check).
Templates: `templates/e2e-walkthrough-matrix.md`.

0. **Define done first.** List in `state/<game>.md` every flow this build must prove: each screen, each button, each battle mode, Tower floors, AFK idle/rejoin/teleport, auto-restart, and each timer. A flow with no evidence line is not tested.
1. **Real Studio build, real screenshots.** A stand-in is not proof. Every capture passes `python3 scripts/verify_captures.py check <png> --viewport desktop|mobile` before it counts: desktop is 1920x1080, mobile is 844x390 or 844x448. A renamed file, a truncated PNG, a blank frame or the wrong viewport is a failed playtest, not a screenshot. Judge UI with `ui-critic-rubric` on those captures.
2. **Audit the mocks before trusting a pass.** Search the tested paths for `RunService:IsStudio()`, `studio`, `mock`, `stub`, `fake`. Write down every branch they hide. A Studio mock never proves a path: prove each hidden branch on a live server, or with a harness that runs the real server module and fakes only the Roblox API at its edge (`TeleportService`, `Players.Idled`, the clock). Why this rule exists: the AFK kick bug shipped because Studio stubbed the real teleport path and the mock always succeeded.
3. **AFK idle, rejoin and teleport.** Test with AFK off and on, foreground and backgrounded (a throttled window must not stretch the countdown):
   - The idle clock starts at client startup and keeps wall-clock time; toggling AFK on later does not reset it to zero.
   - The rejoin fires before the server's kick timeout, with margin, and only when the player was truly idle.
   - A failed or slow `TeleportAsync` (private server, same server, `TeleportInitFailed`) retries or falls back; a client that never teleports shows a timeout path instead of hanging forever.
   - After rejoin the player lands back in the same save, with no lost progress and no duplicate reward.
4. **Auto-restart and timer UI sync.** For Stage and Tower modes, with Skip on and off:
   - Auto-restart stays on through a transient cooldown or server wait, and turns off only when the player does or the run truly ends.
   - The on-screen countdown between floors and between battles equals the real server delay. Measure both (server log timestamp vs. the number the UI showed) and fail on a mismatch over one second.
   - The timer keeps ticking in the background, after a rejoin, and while a modal is open.
5. **Full walkthrough on both viewports.** Use the matrix template: open and close every screen, press every button at least once, win and lose every battle mode, advance and fail a Tower floor, and check for clipped text, overlapping frames and unreachable buttons (`FightStartBtn` on mobile). Two viewports, one pass each, no "it works on desktop".
6. **Studio's Playtest Agent** on the main loop (for the card/idle genre: summon flow, tower loop). It returns Pass, Fail, Inconclusive or Error with a report, has a turn cap and a daily cap, and can false-pass. Treat it as a hint and attach its report next to your own screenshots.
7. **Playtest, then one change.** After each report propose the single next fix, apply it, re-test. One change at a time.
8. **Run the gates in `checks/README.md`.** Anything red blocks the publish.
9. **Record the release video** while the playtest runs: `python3 scripts/gameplay_video.py record --display :99 --seconds 30 --out raw.mp4`, cut the core loop, then `check`. Stills are not footage.
10. **Copy hygiene** on the shipped strings: run the name gate (`checks/name-gate/`) together with this playtest, so a new screen's text cannot ship a real IP name.
11. **Test only your own game in Studio.** Never bot-play live Roblox games.
