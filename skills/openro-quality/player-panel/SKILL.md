---
name: player-panel
description: Playtest a Roblox game with several simulated player types on cheap vision models, in real Studio play, and get one ranked report of where they get stuck, bored or leave. Use before any game update or release, and whenever asked to playtest, test retention, or find what stops players staying or paying.
---

# Player panel

Read [the workflow](../../../playbook/workflows/24-player-panel.md), then run one command:

```sh
python3 ~/Work/projects/open-ro/scripts/player_panel.py run <game> [--place <fresh build.rbxlx>]
```

`<game>` is a key in `playbook/games.json`. Build the place first so the panel plays what you are about to ship.
The command probes the models, plays each player in turn on the shared Studio seat, and writes `REPORT.md`,
`panel.png` and `results.json` under `~/Work/scratch/player-panel/`.

## Brief for a coordinator to hand to a separate agent

> Playtest `<game>` with the Open-Ro player panel. Read `skills/openro-quality/player-panel/SKILL.md`.
> Build the current version, run the panel, then open `panel.png` and at least the frames behind the top two
> fixes. Report in plain words: how many players stayed (say it is modeled), the ranked fixes, one picture,
> and anything the frames show that the players missed. Do not read the game's code before the run, do not
> change the game, and do not publish.
