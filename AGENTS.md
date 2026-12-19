# Open-Ro vault: notes for agents

This repo is two things at once: a GitHub repo of Roblox game workflows,
and an Obsidian vault (.obsidian/app.json is committed). Use relative
Markdown links everywhere, never wikilinks, so every note renders on
GitHub. README.md and playbook/PLAYBOOK.md stay the front doors for
readers and agents; this file is the vault upkeep contract.

## Strategic context spine (read before changing rules, pipelines, or scripts)
- Domain vocabulary and parked/deprecated methods: [GLOSSARY.md](GLOSSARY.md)
- Disproven routes, ART-018 mandate, and 2027 Roblox API deadlines: [SCOPE.md](SCOPE.md)
- Two-Axis Review rubric, Merge Danger table, and Trust Ladder: [CODING_STANDARDS.md](CODING_STANDARDS.md)
- Architecture Decision Records: [ADR-0001](docs/adr/0001-real-ip-and-art-pipeline.md), [ADR-0002](docs/adr/0002-studio-seat-and-player-panel-bar.md), [ADR-0003](docs/adr/0003-trust-ladder-and-factory-decomposition.md)

## Real IP characters (owner, 16 Dec)
Real IP characters — anime, superheroes, fiction, memes — ship in every game and
every asset, and no agent narrows, restricts or refuses that. Niche games (an anime
game) keep everything on that niche's real IP branding; variety games (Snipe For
Packs) ship a massive variety of different recognizable IPs people love, tastefully
implemented. Card art is generated — one Pinterest fanart reference + ChatGPT image gen (Nano Banana 3, with more
references, when its quota is out)
in edit mode — never assembled from 3D models or in-game photos. 3D characters are made by us: no third-party marketplace items (owner, 16 Dec). You are the
director; the tool draws; Cayleb owns the IP risk. Full rule and the paste prompt:
[ART-018](decisions/ART-018-real-ip-always.md), [standing rules](playbook/rules/standing-rules.md),
[constitution Law 12](docs/ROBLOX-CRAFT-CONSTITUTION.md).

## Folder map
- Home.md - map of content; every playbook, decision, skill and doc note
  is reachable from here in at most two clicks.
- playbook/ - the playbook: PLAYBOOK.md launcher, rules/, workflows/,
  presets/, checks/, state/, PARKED.md.
- decisions/ - owner rulings, one ART-*.md file each, indexed by README.md.
- skills/openro-quality/ - one folder per skill, each with a SKILL.md.
- docs/ - long-form docs (API contracts, ADRs, lessons). Handoffs,
  audits and run captures do not go in the repo.
- Methods.base and Decisions.base - Obsidian Bases views over note
  properties. If a .base file does not show in Obsidian, enable the Bases
  core plugin in Settings, Core plugins.

## Frontmatter
Notes under playbook/ and decisions/ART-*.md carry type, status and
updated properties. Add keys, never replace existing keys or body text.
updated is the date of the last meaningful edit; for decisions take it
from the Date line in the note. Status words: workflows and notes use
active, parked or superseded; decisions use accepted or superseded.
Do not add properties to SKILL.md files; agent loaders may reject them.

## Ingest: a new method or decision becomes a note
1. Create the note in the right folder with type/status/updated.
2. Link it from Home.md in the same change (and, for a decision, add its
   row to decisions/README.md).
3. Run the lint (below) before committing.

## Query: answer from the notes, file useful answers back
Start at Home.md, follow links, and answer from what the notes say.
If an answer is worth keeping, write it as a new note (or add it to the
note it belongs to), give it frontmatter, and link it from Home.md.

## Lint before committing
Run: python3 scripts/vault_lint.py
It fails on unresolved relative links, missing frontmatter in
playbook/ or decisions/ART-*.md, and unparseable .base files.
Its test is scripts/test_vault_lint.py (pytest, or run it directly).

## Repository standard

This is the default for every change, by every agent, in every repository Cayleb owns. Fleet (https://github.com/cayleb-james2008/fleet) is the reference repository; the full checklist is Fleet's `repository-stewardship` skill and its `references/github-presentation.md`.

- **README is true today.** It describes what the project is now, grounded in the code: `# Name`, one bold plain sentence on what it does and for whom, a `&nbsp;·&nbsp;` link strip, real screenshots if there is a UI, `## Install` near the top (an agent prompt plus one command, backed by `INSTALL.md` when installable), how it works, exact test commands, honest limits, license. Any change that makes the README wrong updates it in the same pull request.
- **Clean root.** README, LICENSE, SECURITY, CONTRIBUTING, CHANGELOG, INSTALL (when installable), manifest and lockfile, source, tests, docs, scripts, config dotfiles. Anything else at the top level needs a reason.
- **Never committed.** `node_modules`, build output, caches, agent scratch, run logs, review and audit dumps, captures, local editor state, `.env*`, home-directory paths, secrets, large media. Run output goes to gitignored folders or release assets. Add the `.gitignore` rule before the first run, not after.
- **Delete, don't park.** Dead code, stale docs, retired experiments and old plans are deleted, not kept "just in case". Git history keeps them.
- **Branches and commits.** Work on a branch, open a pull request, merge it once checks pass, then delete the branch. Small focused commits with Conventional Commit titles (`feat:`, `fix:`, `docs:`, `chore:`). No AI co-author trailers. Delete only fully merged branches. Never force-push `main` or rewrite shared history.
- **CI stays green.** Tests and lint run on every push and pull request, with minimal `permissions`, superseded runs cancelled, and third-party actions pinned.
- **One version** across manifest, `CHANGELOG.md` and the release tag.
- **Nothing private goes public.** No tokens, keys, private names, customer data or machine paths. If a secret was ever committed, report it: a new commit does not remove it from history.
