---
type: rule
status: active
updated: 2026-12-17
---

# Game quality rubric: 11 pillars & measurable requirements

Every Open-Ro Roblox game (`playbook/PLAYBOOK.md`, [game taste](game-taste.md)) must ship against this 11-pillar standard and translate every subjective quality word into a verifiable engineering check. Never judge a build complete from "feels okay" prose; run `python3 scripts/game_quality_audit.py --game-root <game> --json` alongside `verify.sh` and visual Studio checks.

## The 11 Pillars

### 1. Gameplay Pacing
- **Standard:** fast-paced, frictionless, momentum-driven, low-latency, rapid-fire, bite-sized, escalating, `<=5s` time-to-fun, burst-driven, self-paced, downtime-minimized, micro-objective-driven, high-tempo.
- **Exact bar:** Players hit their first meaningful action (`<=5s` after spawn/control) with zero mandatory reading walls, zero dead wait screens between waves/pulls, and crisp escalating encounters.

### 2. UI Visual Design
- **Standard:** chunky, high-contrast, saturated, iconographic, toy-like, outlined, layered, stylized, HUD-light, modular, rarity-coded, tactile, visually hierarchical, thumbnail-readable, art-directed.
- **Exact bar:** Visual-first layouts (icons, card art, sockets, progress bars, reward tiles) replace prose blocks; rarity/tier color coding is unmistakable even at thumbnail scale; buttons and badges use the game's cohesive generated/pixel art kit rather than flat grey boxes.

### 3. UX & Player Interaction
- **Standard:** intuitive, mobile-first (`844x390`), contextual, self-explanatory, discoverable, low cognitive load, thumb-friendly (`>=44x44` px touch-safe areas, zero overlap), progressive disclosure, diegetic guidance, seamless, predictable, forgiving, affordance-driven, one-tap interaction, context-sensitive.
- **Exact bar:** Every primary loop can be entered in one tap; secondary systems unlock progressively when relevant; programmatic + visual overlap checks on `844x390` mobile and `1920x1080` desktop report `0` clipped text and `0` overlapping interactive controls.

### 4. Animation & Motion Design
- **Standard:** juicy, snappy, spring-based, elastic, punchy, fluid, exaggerated, squash & stretch, anticipation, overshoot, follow-through, staggered, procedural, tween-driven, reactive, secondary motion, micro-interactions, impact frames, kinetic typography, choreographed.
- **Exact bar:** Buttons lift on hover, compress cleanly on press (`0.94 -> 1.0` Back/spring overshoot), lists/loot stagger in, progress bars ease cleanly, and high-tier reveals/impacts feature anticipation, overshoot, and kinetic pop (with reduced-motion gating where supported).

### 5. Game Feel & Audiovisual Feedback
- **Standard:** game juice, visceral, weighty, responsive, kinetic, spectacular, multi-sensory, satisfying, explosive, cascading, screen-space feedback, hitstop, camera impulse, particle-rich, audiovisual synchronization, dynamic soundscape, reward fanfare, rarity-scaled feedback.
- **Exact bar:** Every tap, hit, roll, claim, and crit pairs synchronized visual impact (particles, screen shake/hitstop, animated number rollups) with SFX; reward presentation scales visibly and audibly by rarity tier.

### 6. Gameplay Loops & Mechanics
- **Standard:** core loop, meta loop, nested loops, compounding progression, risk-reward, push-your-luck, collection-driven, completionist-driven, incremental, emergent/systemic, mastery-driven, replayable, evergreen, combinatorial, accessible depth, automation-driven.
- **Exact bar:** An immediate 30-second core action feeds nested upgrade/evolution/relic/risk-reward loops (e.g., push-your-luck gauntlets, timed skill checks, elemental/synergy squad building) rather than a single linear clicker.

### 7. Progression & Reward Design
- **Standard:** reward cadence, reward density, milestone-driven, aspirational, escalating payoff, power fantasy, vertical+horizontal progression, prestige, collection completion, chase items, pity system, reward telegraphing, anticipation curve, progression gating, meaningful scarcity, parallel progression, goal stacking.
- **Exact bar:** Visible pity counters, deterministic milestone rails, prestige/rebirth multipliers, horizontal collection/codex completion goals, and chase variants (evolutions/mutations/secrets) reinforce parallel progression paths with clear 30–60 minute pacing (`test_economy_60m`).

### 8. World Design & Aesthetics
- **Standard:** cohesive stylized backdrop/world, oversaturated, silhouette-driven, ambient motion, lived-in feel, environmental storytelling, particle-rich atmosphere.
- **Exact bar:** Both 3D arenas/zones and 2D/UI sanctums project unmistakable silhouettes, ambient secondary motion (idle breathing, landmarks, swaying foliage, glowing cores), weather/environmental particles, and interactive world props without visual clutter.

### 9. Social & Viral Mechanics
- **Standard:** social-first, spectacle-driven, social flex, status signaling, cooperative, competitive, clip-worthy, unpredictable, server-wide events / rare-pull chat or banner announcements, shared anticipation, social discovery, brag-worthy, organic virality.
- **Exact bar:** Rare pulls, world bosses, admin surges, leaderboards, squad inspect/showcase, and server-wide announcements broadcast big wins to the whole lobby to spark shared excitement and organic clips.

### 10. Retention & Live Operations
- **Standard:** FTUE (`<=5s` time-to-first-reward), retention-oriented, session-friendly, LiveOps seasonal/weekly cadence, content runway, catch-up, re-engagement, long-tail progression, replay incentives, extensible.
- **Exact bar:** Daily/playtime rewards, rotating events, working promo codes, comeback/away catch-up earnings, and repeatable weekly/biweekly update hooks (`UpdateLog`, seasonal banners, timed events) keep Day-1 and Day-7 players returning.

### 11. Technical Quality & Implementation
- **Standard:** data-driven registries (`Config/*`), component-based UI, modular architecture, server-authoritative, replication-aware, performance-budgeted, device-adaptive, frame-rate-independent, event-driven, schema-driven, instrumented, regression-tested, design-token-driven, state-driven UI.
- **Exact bar:** Game economies, enemies, packs, zones, and rewards live in centralized `Config/*` data registries; currencies, rolls, and combat stay strictly server-authoritative; automated tests (`verify.sh`), static analysis (`selene`, `luau-lsp`), and analytics/telemetry guard every ship.

## Weak Prompt -> Measurable Requirement Translation Table

| Weak Prompt | Measurable Engineering Requirement |
|---|---|
| **Satisfying UI** | Spring button animations, hover feedback, press compression & synchronized click SFX |
| **Fast gameplay** | `<=5s` target for first meaningful interaction after control |
| **Exciting rewards** | Rarity-scaled reveals, particles, SFX, & animated reward counters |
| **Alive world** | Ambient motion, idle animations, environmental particles, & interactive props |
| **Fun progression** | Nested core + meta loops, visible milestones, & meaningful upgrade choices |
| **Mobile-friendly** | Adaptive layouts, thumb-friendly controls, `>=44x44` touch-safe areas, zero overlaps |
| **Polished** | Zero abrupt transitions, inconsistent spacing, missing feedback, or placeholder assets |
| **Scalable** | Centralized data registries (`Config/*`) defining items, zones, enemies, & rewards |
| **Engaging** | Clear immediate (session-start), session-length, & long-term objectives |

## Audit Command
Run the deterministic rubric auditor against any game directory:

```bash
python3 scripts/game_quality_audit.py --game-root <path-to-game> --json
```
