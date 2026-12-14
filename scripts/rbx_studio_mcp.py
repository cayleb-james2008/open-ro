#!/usr/bin/env python3
"""rbx-studio-mcp (MIT, https://github.com/EL4CTEO/rbx-studio-mcp) for our Studio jobs.

  rbx_studio_mcp.py install   build the pinned, read and patched copy, and add its plugin to Studio
  rbx_studio_mcp.py           run the MCP server over stdio (what .mcp.json points at)
  rbx_studio_mcp.py remove    take its plugin out of Studio

The patch removes its two routes that let anything on this machine, game code included, start an AI agent
or call tools. Its cloud tools stay without a key: publishing goes through roblox_cloud.py.
"""
import os
import shutil
import subprocess
import sys
from pathlib import Path

REPO = "https://github.com/EL4CTEO/rbx-studio-mcp.git"
COMMIT = "5b3289cdcf77be5acaf664865dda19f3e44848d3"  # 1.4.0; read the diff before moving it
PATCH = Path(__file__).resolve().with_name("rbx_studio_mcp.patch")
SOURCE = Path.home() / ".local/share/openro/rbx-studio-mcp"
BINARY = SOURCE / "server/target/release/rbx-studio-mcp"
PLUGIN = (Path.home() / ".var/app/org.vinegarhq.Vinegar/data/vinegar/prefixes/studio/drive_c/users"
          / Path.home().name / "AppData/Local/Roblox/Plugins/StudioMCP.rbxmx")


def run(*command):
    subprocess.run(command, check=True, cwd=SOURCE if SOURCE.is_dir() else None)


def install():
    if not SOURCE.is_dir():
        SOURCE.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["git", "clone", "-q", REPO, str(SOURCE)], check=True)
    run("git", "checkout", "-q", "--force", COMMIT)  # our own clone: only the patch is ever on top
    run("git", "apply", str(PATCH))
    run("cargo", "build", "--release", "--locked", "--manifest-path", "server/Cargo.toml")
    built = max(BINARY.parent.glob("build/**/StudioMCP.rbxmx"), key=lambda p: p.stat().st_mtime)
    PLUGIN.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(built, PLUGIN.with_suffix(".incoming"))
    PLUGIN.with_suffix(".incoming").replace(PLUGIN)
    print(f"installed {BINARY}\nplugin {PLUGIN}")


def main():
    action = sys.argv[1] if len(sys.argv) > 1 else "serve"
    if action == "install":
        install()
    elif action == "remove":
        PLUGIN.unlink(missing_ok=True)
    elif action == "serve":
        if not BINARY.is_file():
            sys.exit("not built: run rbx_studio_mcp.py install")
        env = {k: v for k, v in os.environ.items() if not k.startswith("ROBLOX_")}  # no cloud key
        os.execve(BINARY, [str(BINARY)], env)
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
