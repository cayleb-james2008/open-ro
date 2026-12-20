---
type: workflow
status: active
updated: 2026-12-20
---
# Taste check: art bible and second reviewer

owner(2026-12-16): "I think were at the point where the tools are there for creating the peices, and taste/style is still the real struggle."
owner(2026-12-14): "compare it to bar before turning any of the work in or considering it finished".
The method below is proposed(claude, 2026-12-16). Run it on anything a player sees, before he sees it. It costs one model call.

## 1. Once per game: the art bible
Copy [the template](../templates/art-bible.md) to the game's `docs/ART_BIBLE.md` and put 3 to 6 pictures in each of `docs/art/yes/` and `docs/art/no/` (`yes-1-hud.png`, `no-1-plastic.png`; PNG or JPEG).
- **Yes:** only his references, the niche leader's captures, or pieces he accepted.
- **No:** things he rejected, with his words. A weak picture you picked yourself is marked `proposed`.

| Game | Start the yes pictures from | His rejections to turn into no pictures |
|---|---|---|
| Steal and Smith | vault `references/feel/steal-and-smith/`, `references/roblox-icon-style/steal-and-smith/` | his no-copied-colours rule: judge craft, not palette ([preset](../presets/steal-and-smith.md)) |
| Untitled Anime Card Game | game `assets/images/cards/_cards_waveb_contact.png`, `shadow_monarch.png`; vault `references/roblox-icon-style/untitled-anime-card-game/` | six fingers on a card; pixel cards in this game ([preset](../presets/untitled-anime-card-game.md)) |
| Anime Pixel X | `~/Work/handoff/acl/m3-style-lock/` (lineup, m4 HUD captures); vault `references/feel/anime-pixel-x/` | "more like a minifigure"; "gojo is leaking out in those sheets" ([preset](../presets/anime-card-legends.md)) |
| Store art, every game | vault `references/roblox-icon-style/owner-curated-20261215/` (`STYLE-BAR.md`) | "too plastic-y"; generic characters; unnamed places in a niche game |

The `vault` is `~/Work/vault`. The `roblox-art-director` skill's `~/Work/studio-art/` teardowns and tools are not on this machine: skip them.

## 2. Every visual change: the second reviewer
Capture it from the real game at the size a player sees it (1920x1080, 844x390). Then, from the game's folder:

```sh
d=$(mktemp -d -p ~/Work/scratch taste-XXXX)
echo '{"agent":{"taste":{"mode":"primary","prompt":"You judge pictures. You have no tools.","permission":{"*":"deny"}}}}' > $d/opencode.json
cp docs/ART_BIBLE.md docs/art/yes/* docs/art/no/* $d/
cp <your capture> $d/cand-1.png
cp docs/art/no/<one picture> $d/cand-2.png      # decoy: vary which number it gets
cd $d && timeout 600 opencode run --standalone --archived --agent taste -m claude-agent/sonnet \
  $(ls *.md *.png *.jpg *.jpeg 2>/dev/null | sed 's/^/-f /') -- "You did not make these. yes-* show what the owner wants, no-* what he rejects, ART_BIBLE.md says why. Also check every cand-* screen against the owner's 50-item AI UI/UX slop gate (~/Work/vault/references/2026-12-20-ai-ui-ux-slop-50-antipatterns.md and playbook/workflows/13-ui-taste-and-presets.md): reject any violation of #1-10 Visual design, #11-25 Game-specific, #26-40 Interaction & UX, or #41-50 AI asset mistakes. For each cand-* file answer one line: PASS or FAIL, the nearest yes or no picture, the bible rule or slop-50 item # it breaks, and the one change that helps most. FAIL anything a player would rank below the yes pictures or that hits a slop-50 anti-pattern. Do not praise." </dev/null
```
In a harness without `opencode`, give the same files and prompt to a fresh session that has not seen your work.

- **50-item AI UI/UX slop rejection (`owner(2026-12-20): "AI UI/UX slop — anti-patterns & solutions"`):** The cold second reviewer must explicitly reject any screen violating the 50-item checklist in `~/Work/vault/references/2026-12-20-ai-ui-ux-slop-50-antipatterns.md` (summarized in [13-ui-taste-and-presets.md](13-ui-taste-and-presets.md)), naming the exact failing item number(s) from `#1–10`, `#11–25`, `#26–40`, or `#41–50`.
- **The decoy must FAIL.** If it passes, the review is void: improve the bible's no pictures and run again.
- A FAIL is not shown to him as done. Fix the named thing and re-run; after 3 tries change the method.
- Save the reply to the game's `verify/taste/<date>-<thing>.md` and put your capture beside the yes picture when you show him.
- His answer goes back into the bible: what he liked into `yes/`, what he rejected into `no/`, with his words and date. This is how it gets better.

## Motion
For a moment that moves (hit, reveal, summon), also run [33](33-comparable-bar-loop.md) on two clips. Its model grade scores motion and map on every input, so a still picture fails it even against itself (checked 16 Dec): use this page for stills.
