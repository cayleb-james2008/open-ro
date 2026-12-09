# QA and playtest
Skills: `studio-pipeline`, `game-feel-juice`, `ui-critic-rubric`, `content-safety`.
1. Real Studio build, real screenshots. A stand-in is not proof. Record the playtest display while it runs (`python3 scripts/gameplay_video.py record`) so the release has real footage for the gameplay video.
2. Run Studio's Playtest Agent on the main loop (for the card/idle genre: summon flow, tower loop). It returns Pass, Fail, Inconclusive or Error with a report, has a turn cap and a daily cap, and can false-pass. Treat it as a hint and attach its report next to your own screenshots.
3. Playtest, then one change: after each report propose the single next fix, apply it, re-test. One change at a time.
4. Run the gates in `checks/README.md`. Anything red blocks the publish.
5. Test only your own game in Studio. Never bot-play live Roblox games.
