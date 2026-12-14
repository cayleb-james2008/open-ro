# object-modeling

A [Claude Code](https://claude.com/claude-code) skill to model **objects and buildings in a toy low-poly style** in
Blender: props, furniture, street pieces, houses, shops. Claude writes a Python generator script (the script is the
source, the mesh is output), measures it against your reference, checks the mesh is closed and shows side-by-side
renders. It can also teach you to model the piece by hand, step by step.

The method: build ring by ring ("floors"), sharp corners or a single straight chamfer, details as recesses with
straight walls, walls that flare toward the eave, chunky stylized accessories (protruding frames, big roof plates,
oversized lanterns), light drawn roofs (one bent slab per slope with a few loose plates), a triangle budget, and a
slight lean at the end so nothing looks like CAD.

It teaches principles, not templates: Claude asks for your reference first (ideally images in 3 views), lists
what defines the piece and models *that* piece in the style. The examples and ready pieces show the principles
applied once; they are not meant to be pasted into every building.

## What is inside
| Path | What it is |
|---|---|
| `SKILL.md` | The instructions Claude follows. |
| `./scripts/rings.py` | Rings, steps, recesses, bend, mesh check. |
| `./scripts/workshop.py` | The `Workshop`: crooked boxes, lathe, tubes, planks, stones, bushes; walls by floors, light plate roofs bent at a few nodes, lean. |
| `./scripts/buried.py` | Removes the faces buried inside other blocks before export. |
| `./scripts/architecture.py` | Windows, doors, awnings, valances, lanterns, signs, benches, pots, chimneys; stylized frames, framed windows, roof plates, sconces, potted plants. |
| `./scripts/measure.py` | Import a reference, measure sections, compare tables, read colors, render. |
| `examples/street_lamp.py` | A whole street lamp. |
| `examples/cottage.py` | A whole cottage with a shop front. |

Try an example without Claude: `blender -b --factory-startup -P examples/cottage.py` prints the mesh check; open
Blender and run it from the Text Editor to see it.

## Requirements
- [Claude Code](https://claude.com/claude-code).
- [Blender](https://www.blender.org/download/) 4.2 or newer (tested on 5.2). Nothing else: the scripts only use
  Blender's bundled Python.
- Recommended: the [Blender MCP](https://github.com/ahujasid/blender-mcp) server, so Claude drives your open Blender
  live and sees the result:
  1. Install [uv](https://docs.astral.sh/uv/getting-started/installation/) (`uvx` comes with it).
  2. In Blender: Edit > Preferences > Add-ons > Install from Disk, pick the `addon.py` from the blender-mcp repository,
     enable it, then in the 3D view sidebar (N) open the BlenderMCP tab and click "Connect".
  3. Register the server in Claude Code: `claude mcp add blender -- uvx blender-mcp`.

  Without the MCP, Claude can still run every script in the background:
  `blender -b --factory-startup -P <script.py>` (add Blender to your PATH or use its full path).

## Install
Install the [arthur-pedro/blender-object-bundle](https://github.com/arthur-pedro/blender-object-bundle) plugin (vendored cleanly under MIT license with upstream attribution), or copy this folder into a skills folder:
- for every project: `~/.claude/skills/object-modeling/` (Windows: `%USERPROFILE%\.claude\skills\object-modeling\`);
- for one project: `<project>/.claude/skills/object-modeling/`.

Then ask Claude Code naturally ("model a mailbox like this reference", "make a cottage"), or call it directly with `/object-modeling`.

## Make it yours
The skill is generic on purpose. Put your project's rules in the project's `CLAUDE.md` (or a docs page it points to):
palette and material names, object name prefixes, where generators live, how to export, the look you like. Claude
reads them first and applies the skill on top.

## License
MIT: use it, change it, ship it in commercial projects. See `LICENSE`.
