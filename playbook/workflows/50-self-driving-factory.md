---
type: workflow
status: active
updated: 2026-12-17
---

# Self-Driving Factory: Signal Inbox, Follow-Ups, and Proactive Ideation

Skills: `launch-loop`, `game-update-run`, `studio-pipeline`.

This workflow closes the autonomous loop around [the factory loop](00-factory-loop.md): instead of waiting for manual bug triage or hand-written briefs, the factory continuously harvests local signals, checks post-release health, distills a private per-game Player Pulse wiki, and proposes rubric-scored NLSpecs hardened by an adversarial critic.

## 1. Signal Inbox and Replay Vision Scanning

All signal state, feedback history, follow-ups, and per-game Player Pulse wikis live strictly locally under `FACTORY_HOME/signals/` and `FACTORY_HOME/wiki/` (default `~/Work/scratch/factory/`, never inside a public git repository).

```sh
python3 scripts/factory.py signals scan                # harvest gates, player panels, sanitized Discord counts, metrics, 60-day deadlines
python3 scripts/factory.py signals inbox               # top 5 ranked open signals (attention budget)
python3 scripts/factory.py signals wiki <game>         # distill private Player Pulse wiki to FACTORY_HOME/wiki/<game>.md
python3 scripts/factory.py signals dismiss <id> --reason "false positive"
python3 scripts/factory.py signals resolve <id> --note "fixed in commit abc1234"
```

What `factory_signals.py` harvests:
- **Gate reports**: `FACTORY_HOME/gates/<game>/latest.json` blocking and advisory failures.
- **Replay Vision behavioral signals**: [player panel](24-player-panel.md) `REPORT.md` and `results.json` across `~/Work/scratch/player-panel/*/REPORT.md` and `FACTORY_HOME/proof/<game>/*/panel-*/REPORT.md`, extracting blockers, majors, script errors, stuck sessions, and dead buttons.
- **Sanitized community friction counts**: aggregate category and section counts from private Discord digests (`~/Work/scratch/openro-games/reports/*.md`). Raw member text, handles, and IDs are never stored or emitted.
- **Funnel drops**: `factory_metrics.latest` alerts (`>35%` first-minute exit, `<2.5%` CTR, negative conversion delta).
- **Platform horizon**: upcoming 60-day deadlines from `playbook/radar/deadlines.json` ([radar](43-radar.md)).

Signals cluster semantically by `(area, game)` with token-Jaccard `>= 0.35`, and `rank_inbox` adapts priority weights from `dismiss` vs `resolve` outcomes.

## 2. Post-Release Follow-Up Checks (`SignalReportCheck`)

Every [release](35-release.md) logged in `game-runs.jsonl` gets an automated post-release health check:

```sh
python3 scripts/factory.py follow-up schedule [game]    # schedule 24h check (or --delay-hours 0)
python3 scripts/factory.py follow-up check-due         # evaluate due checks and auto-emit REGRESSION signals on failure
```

Each check verifies:
1. `live.json` script parity receipt for the published SHA and version.
2. `factory_metrics` regression comparison against the prior version (funnel conversion drop, first-minute exit spike, D1 or CTR drop).
3. Fresh `latest.json` gate pass.

Any failure auto-emits a high-severity `REGRESSION` blocker signal directly into the Signal Inbox.

## 3. Proactive NLSpec Ideator and Challenge Loop

```sh
python3 scripts/factory.py ideate game <game>          # 3 NLSpecs: core_loop, monetization_flex, polish_feel
python3 scripts/factory.py ideate challenge "<idea>"   # blind-spot critique + 3 stronger mutations
python3 scripts/factory.py ideate next-game            # top 3 next-game NLSpecs ready for factory.py scaffold
```

Pass `--live` to run `opencode-go/muse-ember-1.1-free` as proposer plus `claude-agent/sonnet` as adversarial critic (default is deterministic offline synthesis). Every NLSpec carries:
- 5 Roblox rubric axes (`d1_retention_lift`, `arpu_monetization_lift`, `viral_discoverability`, `build_speed_leverage`, `verifiability`).
- **Merge Danger** (`door_type` `1-way` vs `2-way` x `blast_radius` -> `review_depth`), automatically escalating DataStore, Receipt, GamePass, Economy, and Publish changes to `1-way` + `large` -> `adversarial`.
- **Smart-zone tickets** (2-4 vertical-slice tracer bullets) and **dual-axis review checks** (`spec_checks` + `standards_checks`).
