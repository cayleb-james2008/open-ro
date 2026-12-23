"""The pictures on Roblox's own start page. From two on, Roblox finds out which one works best for whom.

They are sent apart from the pictures on the game's own page, and have numbers of their own:
https://create.roblox.com/docs/cloud/guides/experience-icons-and-thumbnails
"""

from __future__ import annotations

from .. import store
from . import api, key, pictures, state
from .answers import Refused, Unsure, part, rows, whole, words

FEWEST, MOST = 2, 5
WIDE, HIGH, HEAVY = 1920, 1080, 3_000_000  # https://create.roblox.com/docs/production/publishing/thumbnails
WAIT = 60  # seconds for Roblox to take in the new ones, all of them together
STUCK = 60  # minutes after which an upload that is still not done counts as lost
MORE = "Give two to five, also files that are on the page already: ./ro page picture thumbnail FILE FILE"


# ---------------------------------------------------------------- what is there

def look(ids: dict) -> dict:
    """{"set": the set that counts now, "active": its pictures, "all": {picture: what Roblox says about it}}"""
    known, query = {}, {}
    for _ in range(100):
        answer = api.call("start pictures", ids, query=query)
        known.update({str(one.get("homepageThumbnailId")): one for one in rows(answer, "homepageThumbnails")})
        if not answer.get("nextCursor"):
            break
        query = {"nextCursor": answer["nextCursor"]}
    sets = rows(api.call("active start pictures", ids, query={"status": "Active"}), "personalizedConfigs")
    now = sets[0] if sets else {}
    shown = [str(one.get("homepageThumbnailId")) for one in rows(now, "thumbnails")
             if one.get("personalizedThumbnailStatus") != "Inactive"]
    return {"set": str(now.get("id") or ""), "active": shown, "all": known}


def opinion(one: dict) -> str:
    """What Roblox thinks of a picture: "yes", "no", or "" while it is still looking at it."""
    if one.get("moderationStatus") == "Rejected" or one.get("homepageThumbnailStatus") == "Spammy":
        return "no"
    return "yes" if one.get("moderationStatus") == "Approved" else ""


def count(now: dict) -> tuple[int, int, int]:
    """(active, how many of those Roblox still looks at, how many more it does not want)"""
    said = [opinion(part(now["all"], one)) for one in now["active"]]
    return len(said) - said.count("no"), said.count(""), said.count("no")


def show(ids: dict) -> tuple[str, str]:
    """(what is on the start page now, what is wrong with that or nothing), for ./ro page show."""
    try:
        good, looking, bad = count(look(ids))
    except store.Stop as problem:
        return "not known", why(problem)
    line = f"{good} active" if good else "MISSING"
    line += f", Roblox is still looking at {looking} of them" if looking else ""
    line += f" ({bad} not approved by Roblox)" if bad else ""
    if good >= FEWEST:
        return line, ""
    few = "Only one picture is" if good else "No picture is"
    return line, (f"{few} active on Roblox's own start page. From two on, Roblox finds out which one works best for "
                  f"whom. {MORE}")


def why(problem: store.Stop) -> str:
    if isinstance(problem, Refused) and problem.status in (401, 403):
        return (f"The key may not work on Roblox's own start page yet. Open it at {key.WHERE}, add universe.thumbnail "
                "with Read and Write for this game under Access Permissions, and save it.")
    return str(problem)


# ---------------------------------------------------------------- putting them there

def put(slug: str, game: dict, files: list, only: bool) -> None:
    """`files`: (name, picture). Makes the newest ones active, five at most. They are on the game's own page by now, so
    a no here is said and takes nothing back."""
    try:
        _put(slug, game, files, only)
    except store.Stop as problem:
        lost = isinstance(problem, Unsure)
        print("NOT CERTAIN: Roblox did not say whether these are active on its own start page now." if lost else
              f"NOT DONE: Roblox's own start page still shows what it showed before. {why(problem)}")
        print(f"{'Run' if lost else 'Then run'} the same command again. It looks first: no picture is uploaded twice.")


def _put(slug: str, game: dict, files: list, only: bool) -> None:
    ids, fitting = state.ids(game), {pictures.mark(one): (name, one) for name, one in files if fits(name, one)}
    names = {mark: name for mark, (name, _) in list(fitting.items())[:MOST]}
    if not names:
        return
    _follow(slug, game)  # what an earlier run sent
    there = look(ids)["all"]
    _settle(slug, game, there, names)
    for mark in names:
        _send(slug, game, mark, *fitting[mark], there)
    _follow(slug, game, names, WAIT)
    was, good, late = look(ids), [], []
    for mark, name in names.items():
        row = pictures.known(slug, game, mark)
        number = row.get("start")
        if "before" in row:  # it was sent, and Roblox did not say yet what became of it
            late.append(name)
        elif not number or opinion(part(was["all"], number)) == "no":
            print(f"NOT DONE: Roblox did not take {name} for its own start page. Make a different one: no blood, "
                  "nobody undressed, no real people, no brands, no writing that promises something.")
        else:
            good.append(number)
    keep = [] if only and not late else [one for one in was["active"] if opinion(part(was["all"], one)) != "no"]
    want = list(dict.fromkeys(good + keep))[:MOST]
    if good and set(want) != set(was["active"]):
        if was["set"]:  # the same set goes on, with what Roblox learned about it so far
            api.call("change start pictures", ids, body={"id": was["set"], "homepageThumbnailIds": want})
        else:
            api.call("choose start pictures", ids, body={"homepageThumbnailIds": want})
    _tell(look(ids), was, late)


def _tell(now: dict, was: dict, late: list) -> None:
    good, looking, _ = count(now)
    gone = len(set(was["active"]) - set(now["active"]))
    print(f"On Roblox's own start page {good or 'no'} picture{' is' if good == 1 else 's are'} active now."
          + (" People see one of them when Roblox shows the game there." if good > 1 else "")
          + (f" {gone} older {'one is' if gone == 1 else 'ones are'} not active there any more." if gone else ""))
    if late:
        print(f"Roblox is still taking in {', '.join(late)}. Run the same command again in ten minutes. No picture is "
              "uploaded twice.")
    elif good < FEWEST:
        print(f"From two on, Roblox finds out which one works best for whom. {MORE}")
    if looking:
        print(f"Roblox is still looking at {looking} of them before it shows them. See later how that ended: ./ro page "
              "show")


def fits(name: str, picture: tuple) -> bool:
    """The start page takes less than the game's own page."""
    kind, data = picture
    _, width, height = pictures.measure(data)
    if width <= WIDE and height <= HIGH and len(data) < HEAVY:
        return True
    what = f"{width} x {height}" if width > WIDE else f"{len(data) / 1e6:.1f} MB"
    print(f"TOO BIG: {name} is {what}. It is on the game's page, but Roblox's own start page takes {WIDE} x {HIGH} and "
          "less than 3 MB. Save it as a JPG of that size. Then run the command again with that file in its place, "
          "every other file that should stay on the page, and --only.")
    return False


# ---------------------------------------------------------------- each picture once

def _send(slug: str, game: dict, mark: str, name: str, picture: tuple, there: dict) -> None:
    """Sends a picture that is not there yet."""
    row = pictures.known(slug, game, mark)
    fresh = row.get("start") and state.minutes_since(row.get("sent")) < STUCK  # the list can be a little behind
    if row.get("job") or row.get("start") in there or fresh:
        return
    pictures.keep(slug, game, mark, start=None, before=list(there), sent=store.now())
    try:
        answer = api.call("add start picture", state.ids(game), form=[("files", picture)], seconds=300)
    except Refused as no:
        pictures.keep(slug, game, mark, before=None, sent=None)
        raise Refused(f"{name} was not uploaded there. {no}", no.status, no.words) from None
    except Unsure:
        answer = {}
    job = next(iter(part(answer, "fileToOperationIdDict").values()), None)
    if not job:
        raise store.Stop(f"Roblox did not say whether {name} arrived there. Wait two minutes.")
    pictures.keep(slug, game, mark, job=str(job))


def _follow(slug: str, game: dict, marks: dict | None = None, most: int = 0) -> None:
    """Asks what became of these uploads, or of all, until Roblox gave each a number or `most` seconds are over."""
    jobs = {str(row["job"]): mark for mark, row in pictures.every(slug, game).items()
            if row.get("job") and (marks is None or mark in marks)}
    pause, spent = 1.0, 0.0
    while jobs:
        try:
            answer = api.call("start picture progress", state.ids(game), query={"operationIds": list(jobs)})
        except Refused as no:
            if no.status not in (400, 404):
                raise
            for mark in jobs.values():  # it does not know them any more, so they are looked for in the list
                pictures.keep(slug, game, mark, job=None)
            return
        ended = part(answer, "uploadThumbnailStatusDict")
        for job in set(jobs) & set(ended):
            number = part(ended, job).get("homepageThumbnailId")
            pictures.keep(slug, game, jobs.pop(job), start=str(number) if number else None, job=None, before=None)
        if spent >= most:
            break
        api.sleep(pause)
        spent, pause = spent + pause, min(10.0, pause * 1.5)
    for mark in jobs.values():
        if state.minutes_since(pictures.known(slug, game, mark).get("sent")) > STUCK:
            pictures.keep(slug, game, mark, job=None)


def _settle(slug: str, game: dict, there: dict, names: dict) -> None:
    """What got lost on the way the last time is in the list by now, or it never arrived and can be sent again. Nothing
    else is sent before that is known: later nobody could tell them apart."""
    every = pictures.every(slug, game)
    open_ = [mark for mark in every if "before" in every[mark]]
    lost = [mark for mark in open_ if not every[mark].get("job")]
    if not lost:
        return
    if lost != open_:
        raise store.Stop("Roblox is still taking in pictures from the last try. Wait ten minutes.")
    lost.sort(key=lambda mark: state.clock(every[mark].get("sent")))
    new = sorted(set(there) - set(words(every[lost[0]], "before")) - {row.get("start") for row in every.values()},
                 key=lambda one: whole(there[one].get("assetId")))  # they were sent one by one, so in this order
    named = ", ".join(names.get(mark, "an older one") for mark in lost)
    if len(new) < len(lost):
        if state.minutes_since(every[lost[-1]].get("sent")) < 2:
            raise store.Stop(f"Roblox may still be taking in {named} from the last try. Wait two minutes.")
        if new:
            print(f"Not all of these arrived the last time, and Roblox does not say which: {named}. They are sent "
                  "again. At worst a copy that nobody uses stays on Roblox.")
            new = []
    for spot, mark in enumerate(lost):
        pictures.keep(slug, game, mark, start=new[spot] if new else None, before=None)
