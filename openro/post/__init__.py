"""`./ro post VIDEO --text "..."`: put a video on TikTok, YouTube and Instagram, from the person's own accounts.

It uses a browser window of its own in which the person signed in once. Without --yes everything is filled in and only the last
button is left, so somebody can look first. What was posted is written down, and nothing is posted twice.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

from .. import rounds, store
from . import browser
from .sites import SITES

LONGEST = 2200  # letters; TikTok and Instagram cut off what is longer
TITLE = 100
AI_LABEL = ("TELL THE PERSON, for TikTok: this cannot set the label for AI. If the video has an AI voice, or AI pictures that look "
            "real, open \"Show more\" in the browser window and switch on \"AI-generated content\" before you say yes.")


def add_args(parser) -> None:
    parser.add_argument("video", nargs="?", help="the video; leave out to see what was posted")
    parser.add_argument("--text", default="", help="the words under it, with two to four #tags at the end")
    parser.add_argument("--title", default="", help="for YouTube; the first line of the text when left out")
    parser.add_argument("--on", nargs="+", choices=list(SITES), help="only there")
    parser.add_argument("--yes", action="store_true", help="the person said yes: press the last button")
    parser.add_argument("--kids", action="store_true", help="the video is made for children (YouTube asks)")
    parser.add_argument("--sign-in", action="store_true", help="open the window for the person to sign in")
    parser.add_argument("--again", action="store_true", help="post it although it was posted there before")
    parser.add_argument("--game", help="which game; leave out for the one you worked on last")


def book(slug: str) -> Path:
    return store.game_dir(slug) / "media" / "posted.jsonl"


def _waiting() -> Path:
    return browser.home() / "waiting.json"


def find(slug: str, name: str) -> Path:
    file = Path(name) if Path(name).is_file() else store.game_dir(slug) / "media" / name
    if not file.is_file():
        raise store.Stop(f"There is no video {name}. Make one first: ./ro video PLAN.json")
    if file.suffix.lower() not in (".mp4", ".mov"):
        raise store.Stop(f"{file.name} is not a video these sites take. Use the .mp4 that ./ro video made.")
    return file.resolve()


def show(slug: str) -> int:
    rows = store.read_lines(book(slug))
    for row in rows[-20:]:
        print(f"{row['at'][:10]}  {SITES[row['on']].name:<10} {row['as']:<24} {row['video']}  {row.get('link') or ''}")
    if not rows:
        print('Nothing was posted for this game yet. Post one: ./ro post story.mp4 --text "words #tag"')
    return 0


def sign_in(names: list[str]) -> int:
    browser.start(*(SITES[name].sign_in for name in names))
    print(f"TELL THE PERSON: a browser window just opened with {', '.join(SITES[name].name for name in names)}. Sign in there once, with "
          "the account the videos should come from. The sign-in stays on this computer and I never see your password. Then close "
          "the window and tell me.")
    return 0


def fill(name: str, job: dict, mark: str, at: str) -> tuple[browser.Tab, str]:
    """The tab with everything filled in. One that was filled before and is still open is used again."""
    left = store.read_json(_waiting(), {}).get(name) or {}
    if left.get("mark") == mark:
        try:
            return browser.Tab(at, known=left["tab"]), left["as"]
        except (OSError, store.Stop):
            pass  # somebody closed it
    site, tab = SITES[name], browser.Tab(at, SITES[name].page)
    who = site.who(tab)
    if who is None:
        tab.close()
        raise Out(site.name)
    try:
        site.fill(tab, job)
    except browser.Lost as lost:
        lost.tab = tab
        raise
    store.write_json(_waiting(), {**store.read_json(_waiting(), {}), name: {"tab": tab.name, "mark": mark, "as": who}})
    return tab, who


class Out(Exception):
    """Nobody is signed in on this site."""


def one(name: str, job: dict, args, slug: str, at: str) -> bool:
    site, tab, picture = SITES[name], None, store.game_dir(slug) / "media" / "posted" / f"{job['file'].stem}-{name}.png"
    mark = hashlib.sha256(f"{job['file']} {job['file'].stat().st_mtime_ns} {job['title']} {job['text']} {job['kids']}".encode()).hexdigest()[:20]
    try:
        tab, who = fill(name, job, mark, at)
        if not args.yes:
            print(f"{site.name}: ready to post as {who}, not posted yet. Look at it: {tab.picture(picture)}")
        else:
            link = site.send(tab)
            store.append_line(book(slug), {"at": store.now(), "on": name, "as": who, "video": job["file"].name, "link": link, "text": job["text"]})
            store.write_json(_waiting(), {key: row for key, row in store.read_json(_waiting(), {}).items() if key != name})
            print(f"{site.name}: POSTED as {who}. {link} Picture: {tab.picture(picture)}")
        for note in tab.notes:
            print(f"  look at: {note}")
        if args.yes:
            tab.close()
        return True
    except Out:
        print(f"{site.name}: nobody is signed in. Open the window for the person: ./ro post --sign-in --on {name}")
    except browser.Lost as what:
        tab = tab or what.tab
        print(f"{site.name}: I could not find {what}. The site may look different now. The window is still open, with what was filled in so "
              f"far. Look at it: {tab.picture(picture)}\n  TELL THE PERSON: please finish this one in the browser window yourself. "
              + ("It may be posted already, so look at your profile first." if args.yes else ""))
    return False


def where(asked: list[str] | None) -> list[str]:
    """The sites to use. From 13 to 15 only YouTube, unless another one was asked for by name."""
    young = store.person().get("age") == "13-15"
    if asked:
        if young and "tiktok" in asked:
            print("TELL THE PERSON: TikTok shows videos from people of 13 to 15 to nobody they do not know.")
        return asked
    if not young:
        return list(SITES)
    print("From 13 to 15 this uses YouTube only: TikTok shows their videos to nobody new, and Instagram keeps the account "
          "private until a parent changes that. Another site only if they ask for it: --on NAME")
    return ["youtube"]


def run(args) -> int:
    if args.yes:  # the person's yes cannot be given while nobody is there
        rounds.refuse_in_round("posting")
    slug, _ = store.pick(args.game)
    if store.person().get("age") == "under-13" and (args.video or args.sign_in):
        raise store.Stop("These sites are for people of 13 and older. A parent can post the video from their own account: give them the file.")
    if args.sign_in:
        return sign_in(where(args.on))
    if not args.video:
        return show(slug)
    file, text = find(slug, args.video), args.text.strip()
    if not text:
        raise store.Stop('Write what stands under the video: --text "He never opened it again. #roblox #robloxstory"')
    if len(text) > LONGEST:
        raise store.Stop(f"The text has {len(text)} letters. At most {LONGEST}, and one or two sentences work best.")
    done = {row["on"] for row in store.read_lines(book(slug)) if row["video"] == file.name}
    title = (args.title or text.split("\n")[0]).strip()[:TITLE]
    job, fine = {"file": file, "text": text, "title": title, "kids": args.kids}, True
    on = where(args.on)
    names = [name for name in on if args.again or name not in done]
    for name in on:
        if name not in names:
            print(f"{SITES[name].name}: {file.name} was posted there before. Once is enough; --again posts it once more.")
    at = browser.reach() if names else ""
    for name in names:
        fine = one(name, job, args, slug, at) and fine
    if "tiktok" in names and not args.yes:
        print(AI_LABEL)
    if names and not args.yes and fine:
        print("Nothing is public yet. OPEN the pictures. When the person has said yes to posting: the same command with --yes")
    return 0 if fine else 1