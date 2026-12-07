# Simulated users (`npm run sim:users -- --round N [--only id,id]`)

Twelve personas (`--group core`, the default) drive the real UI in their own first-run sandbox (own ports from 18975, own data and HOME, no AI tools on PATH,
no Studio, no keys; a stub model stands in for the AI account). They type with typos, wait, give up, reload and come back.
Studio, Sober and plugin controls are blocked in the browser, so a run can never touch a real Studio window or the live app.

Output: `.out/sim/round-N.json` (full), `rounds/round-N.md` (committed, compared with the round before) and screenshots in `.out/sim/round-N/<persona>/`.
Frictions have stable ids (`jargon:*`, `stale:*`, `stall:*`, `findability:*`, `deadend:*`) so rounds compare. Score = severity x personas hit.
Needs a built debug binary (`npm run check:ui` builds it). Model output quality is out of scope here.

## Launch journeys (`npm run check:journeys`, `--group launch`)

Sixteen more in `journeys.mjs`, own CI job: first launch with no key, bad address, key pasted with spaces, vague one-liner, changing their mind, an unsafe ask, phone Ship/Settings, screen reader, Wi-Fi drop, tab closed mid-build, publish with no Roblox key, Discord, ads, other languages, a 600-message chat, 200% zoom. Each ends with `plain()`: no jargon or raw error text on screen, and a way forward (a control to press, a message box that still types). Budget for this group is the `launch` key in `budget.json`.
