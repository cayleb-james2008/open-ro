# Simulated users (`npm run sim:users -- --round N [--only id,id]`)

Twelve personas drive the real UI in their own first-run sandbox (own ports from 18975, own data and HOME, no AI tools on PATH,
no Studio, no keys; a stub model stands in for the AI account). They type with typos, wait, give up, reload and come back.
Studio, Sober and plugin controls are blocked in the browser, so a run can never touch a real Studio window or the live app.

Output: `.out/sim/round-N.json` (full), `rounds/round-N.md` (committed, compared with the round before) and screenshots in `.out/sim/round-N/<persona>/`.
Frictions have stable ids (`jargon:*`, `stale:*`, `stall:*`, `findability:*`, `deadend:*`) so rounds compare. Score = severity x personas hit.
Needs a built debug binary (`npm run check:ui` builds it). Model output quality is out of scope here.
