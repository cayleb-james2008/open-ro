"""`./ro new`: start a game from the empty starter, with saving, buying, menus and anti-cheat already working."""

from __future__ import annotations

import shutil
from pathlib import Path

from . import bring, build, existing, store

STARTER = store.ROOT / "starter"
TEXT = {".luau", ".json", ".md", ".toml", ".txt"}

NOTES = """# {name}

## Their words

{idea}

## Plan

10-line game spine (fill in before building):
- First 10 seconds:
- Core loop:
- First win / reward:
- What brings them back tomorrow:

## Current slice & Next

- {day}: started.
- Next: build the first minute and play it (`./ro play {slug}`). See playbook/2-build/first-minute.md.

## Top-game scorecard

| Area | Status |
| --- | --- |
| Main action | not yet |
| First minute | not yet |
| Coming back | not yet |
| Together | not yet |
| Look | not yet |
| Sound | not yet |
| Feel | not yet |
| Phones | not yet |
| Shop | not yet |
| Icon and pictures | not yet |

## Known issues & choices

- {day}: started.
"""


def add_args(parser) -> None:
    parser.add_argument("name", nargs="?", help="the game's name")
    parser.add_argument("--idea", default="", help="what the person asked for, in their own words")
    parser.add_argument("--link", help="they already have a game on Roblox: the address of its page")
    parser.add_argument("--folder", help="they already have a game as a folder on this computer: it is copied in")
    parser.add_argument("--game", help="give a game that is already listed its project folder")


def _fill(text: str, name: str, slug: str) -> str:
    safe = name.replace("\\", "").replace('"', "'").replace("\n", " ")
    return text.replace("__GAME_NAME__", safe).replace("__GAME_SLUG__", slug)


def copy_starter(name: str, slug: str) -> None:
    target = store.game_dir(slug) / "project"
    if target.exists():
        raise store.Stop(f"{target} is there already, so nothing was changed.")
    fresh = target.with_name(".project-new")
    shutil.rmtree(fresh, ignore_errors=True)
    shutil.copytree(STARTER, fresh, ignore=shutil.ignore_patterns("build", "__pycache__", "*.lock"))
    for path in fresh.rglob("*"):
        if path.is_file() and path.suffix in TEXT:
            text = path.read_text(encoding="utf-8")
            if "__GAME_" in text:
                store.write_text(path, _fill(text, name, slug))
    fresh.rename(target)


def start(name: str, idea: str, source=None) -> str:
    """Written down before anything else, so a run that is cut off can be finished. What is in the folder already stays."""
    if name.isascii() and not any(map(str.isalnum, name)):
        raise store.Stop("Give the game a name with at least one letter or number in it.")
    there = store.called(name, store.games())
    if there:
        raise store.Stop(f"There is already a game called {name}. Pick another name, or go on with it: ./ro today {there}")
    slug = store.new_slug(name)
    folder = store.game_dir(slug)
    there = (folder / "project").exists()
    brought = str(source) if source else there  # not made here, so nothing may tidy or rewrite its code
    store.save_game(slug, {"name": name, "slug": slug, "idea": idea, "stage": "building", "made": store.today(),
                           **({"brought": brought} if brought else {})})
    if there:
        print(f"There were files in {folder / 'project'} already, from a game without a game.json. They were kept.\n")
    elif not source:
        copy_starter(name, slug)
    if not (folder / "notes.md").exists():
        store.write_text(folder / "notes.md", NOTES.format(name=name, slug=slug, idea=idea or "(ask them)", day=store.today()))
    return slug


def run(args) -> int:
    if args.link:
        return existing.adopt(args.link)
    if args.folder:
        source = bring.source_of(args.folder)
        slug = start(" ".join((args.name or source.name).split()), args.idea, source)
        bring.ready(slug, source, bring.copy(source, slug))
        return 0
    if args.game:
        slug, game = store.pick(args.game)
        if game.get("theirs"):
            raise store.Stop(f"{slug} is kept on Roblox, so it needs no project folder. See it: ./ro play {slug}")
        brought = game.get("brought")
        if isinstance(brought, str) and not (store.game_dir(slug) / "project").exists():  # the copy was cut off
            bring.ready(slug, Path(brought), bring.copy(bring.source_of(brought), slug))
            return 0
        copy_starter(game.get("name") or slug, slug)
    else:
        if not args.name:
            raise store.Stop('Give it a name: ./ro new "Lemon Island" --idea "what they asked for". A name can change later.')
        slug = start(" ".join(args.name.split()), args.idea)
    folder = build.project(slug)
    print(f"""{slug} is ready in {folder}.

NEXT
1. Read {folder / 'README.md'}: how a game is put together. It is short.
2. Fill in "## Plan" in {store.game_dir(slug) / 'notes.md'}.
3. Read playbook/2-build/genre-traps.md for genre traps to avoid.
4. Build the first minute, then see it: ./ro play {slug}""")
    return 0
