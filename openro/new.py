"""`./ro new`: start a game from the empty starter, with saving, buying, menus and anti-cheat already working."""

from __future__ import annotations

import shutil

from . import build, existing, store

STARTER = store.ROOT / "starter"
TEXT = {".luau", ".json", ".md", ".toml", ".txt"}

NOTES = """# {name}

## The idea, in their words

{idea}

## What the player does

Write one line each before building: what they do in the first ten seconds, what they do over and over, what makes them
come back tomorrow.

## Decided

- {day}: started.

## Next

- Make the first minute fun. See playbook/2-build/first-minute.md.
"""


def add_args(parser) -> None:
    parser.add_argument("name", nargs="?", help="the game's name")
    parser.add_argument("--idea", default="", help="what the person asked for, in their own words")
    parser.add_argument("--link", help="they already have a game on Roblox: the address of its page")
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


def start(name: str, idea: str) -> str:
    """Written down before anything else, so a run that is cut off can be finished. What is in the folder already stays."""
    if name.isascii() and not any(map(str.isalnum, name)):
        raise store.Stop("Give the game a name with at least one letter or number in it.")
    there = store.called(name, store.games())
    if there:
        raise store.Stop(f"There is already a game called {name}. Pick another name, or go on with it: ./ro today {there}")
    slug = store.new_slug(name)
    folder = store.game_dir(slug)
    store.save_game(slug, {"name": name, "slug": slug, "idea": idea, "stage": "building", "made": store.today()})
    if (folder / "project").exists():
        print(f"There were files in {folder / 'project'} already, from a game without a game.json. They were kept.\n")
    else:
        copy_starter(name, slug)
    if not (folder / "notes.md").exists():
        store.write_text(folder / "notes.md", NOTES.format(name=name, idea=idea or "(ask them)", day=store.today()))
    return slug


def run(args) -> int:
    if args.link:
        return existing.adopt(args.link)
    if args.game:
        slug, game = store.pick(args.game)
        if game.get("theirs"):
            raise store.Stop(f"{slug} is kept on Roblox, so it needs no project folder. See it: ./ro play {slug}")
        copy_starter(game.get("name") or slug, slug)
    else:
        if not args.name:
            raise store.Stop('Give it a name: ./ro new "Lemon Island" --idea "what they asked for". A name can change later.')
        slug = start(" ".join(args.name.split()), args.idea)
    folder = build.project(slug)
    print(f"""{slug} is ready in {folder}.

NEXT
1. Read {folder / 'README.md'}: how a game is put together. It is short.
2. Fill in "What the player does" in {store.game_dir(slug) / 'notes.md'}.
3. Read the page for its kind in playbook/2-build/recipes, and look at ./ro showroom before you draw your own
4. Build the first minute, then see it: ./ro play {slug}""")
    return 0
