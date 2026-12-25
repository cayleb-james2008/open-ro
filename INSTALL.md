# Install Open-Ro

Install Open-Ro once on a Windows PC or Mac. All games you make live in `my-games/` inside the folder and stay untouched when you update.

## For AI agents

Follow these steps exactly without inventing flags:

1. Clone or pull to a clean path (skip if already inside a folder with `START.md` and `openro/`):
   ```sh
   git clone --depth 1 https://github.com/cayleb-james2008/open-ro ~/Documents/open-ro
   cd ~/Documents/open-ro
   ```
   No git available? Download and extract https://github.com/cayleb-james2008/open-ro/archive/refs/heads/main.zip to `~/Documents/open-ro`.
2. Run the setup command (PowerShell on Windows, Terminal on Mac):
   ```sh
   ./ro start
   ```
   Wait for it to finish. It fetches the free helper tools and checks for Roblox Studio.
3. Verify the installation and read the exact output:
   ```sh
   ./ro --help
   ./ro me
   ```
4. Read [AGENTS.md](AGENTS.md) and follow [START.md](START.md) for the user's request.
5. If Roblox Studio is missing, print the steps from `./ro clicks studio` for the user. If a desktop app (such as Claude Desktop or Codex) loads skills from a plugin directory, tell the user to restart that app after linking the skill.

## Multi-host notes

| Host / Agent | How it loads Open-Ro |
| --- | --- |
| Claude Code | Reads `CLAUDE.md` (`@AGENTS.md`) or `.claude-plugin/plugin.json` (`skills/open-ro/SKILL.md`) |
| Codex / OpenCode / Antigravity | Reads `AGENTS.md` in the Open-Ro folder or `skills/open-ro/SKILL.md` |
| Cursor / Windsurf / other folder agents | Point the agent at `START.md` in the cloned folder |

## Update

```sh
./ro update
```

Updates never touch `my-games/`. Roll back one version with `./ro update --undo`.

## Uninstall (keeping your games)

1. Move `my-games/` out of the Open-Ro folder to somewhere safe (for example `~/Documents/my-roblox-games`).
2. Delete the `open-ro` folder.
3. If you linked the plugin or skill folder into another agent app, remove that symlink or folder.
