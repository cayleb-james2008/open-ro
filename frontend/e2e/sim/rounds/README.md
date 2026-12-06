# Rounds

One file per round, newest last. Scores: severity x personas hit, lower is better.

| Round | What changed | Goals | Frictions | Score |
|---|---|---|---|---|
| 1 | baseline on `main` before any fix | 6/6 | 12 | 48 (37 under today's rules: Explorer and Luau are Roblox words, and text behind the setup card no longer counts as clutter) |
| 3 | no-AI bar and dead end, plain words, phone Play button, tap sizes | 6/6 | 4 | 10 |
| 4 | same code, today's rules (merged `main`) | 6/6 | 4 | 8 |
| 5 | Ship wording, phone tap sizes, clutter measured around the chat (six personas) | 6/6 | 1 | 1 |
| 6 | nine more cases: wrong key, slow AI, keyboard-only, tablet, 320 px phone, reload mid-build; stopped team says why and can retry; 44px touch rule | 12/12 | 0 | 0 |
| 7 | clutter measured as every painted word on screen (stricter); first build screen cut from 308 to 159 words for real | 12/12 | 0 | 0 |

`budget.json` is the CI ratchet (`npm run check:users`, twelve personas): every persona must reach its goal and the score may not rise above it. It sits a little above the latest score so one flaky tap does not fail a build. Lower it when a round improves.
