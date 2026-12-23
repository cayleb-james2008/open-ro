"""What a player's device may not decide: how much they get, what it costs, whose things it changes."""

from __future__ import annotations

from .story import GIVES, RECORDS, Event, Story, kept, last, marks, money, near, texts, words
from .trees import problem
from .values import ENOUGH, GATE, HELD, HIGH, LOW, TRUST, shown


def judge(story: Story, asks: dict, pays: set) -> list:
    """The problems in what one request did. `pays` are the names of things that something can be bought with."""
    out: dict = {}
    who = {"requests": f'the request "{story.name}"', "event": "at this pad or prompt"}.get(
        story.kind, f"the remote {last(story.name)}")

    def say(event: Event, rank: int, text: str, fix: str) -> None:
        file, line = event.where
        out[file.path, line, text] = problem(file, line, rank, text, fix)

    events = story.events
    taken = {shown(path) for one in events if one.what == "take" for path in one.asked}
    taken |= {name for one in events if one.what in ("take", "remove") for name in one.value.hidden}
    given = {shown(path) for one in events if one.what in GIVES for path in one.asked} | story.loose
    changed = {one.path for one in events if one.what in ("take", "set", "remove")}
    for one in events:
        mine = kept(one.path)
        thing, names = last(one.path), [path for path in one.asked if "Instance" not in marks(one, path.split(".")[0])]
        said = " and ".join(dict.fromkeys(f'"{shown(path)}"' for path in names))
        low = all(LOW in marks(one, path) for path in names)
        top = all(marks(one, path) & {HIGH, HELD} for path in names)
        if one.what in ("gain", "set") and names and (mine or money(one.path, pays)):
            numbers = not any(marks(one, path) & {"string", "boolean", "Vector3"} for path in names)
            held = all(HELD in marks(one, path) for path in names) and low
            score = any(word in RECORDS for word in words(thing)) or thing in pays
            matched = all(shown(path) in taken for path in names)
            free = one.what == "gain" and not (matched and (low or top)) or one.what == "set" and score and not held
            if numbers and free:
                say(one, 0, f"The player's device decides how much is added to {thing}: {said} in {who}. A cheater "
                    "sends any number.", "work out the amount here on the server, from GameConfig or from what the "
                    "server counted. The device only says what the player wants to do.")
        if one.what == "take" and (mine or money(one.path, pays)):
            if names and not any(shown(path) in given for path in names) and any(
                    other.what in GIVES and kept(other.path) and not other.asked for other in events):
                say(one, 0, f"The player's device says what it costs: {said} in {who}. A cheater sends 0, or less.",
                    "look the price up here on the server, in GameConfig.")
            elif names and not low:
                say(one, 0, f"{said} in {who} can be a negative number, and taking away a negative number gives "
                    f"{thing}.",
                    f"before this: if {shown(names[0])} < 1 then return false end. For a whole number, write "
                    "\"integer\" in args.")
            elif not (ENOUGH in marks(one, one.path) or TRUST in marks(one, "") or one.value.floor
                      or any(HELD in marks(one, path) for path in one.asked)):
                say(one, 1, f"This takes {thing} without checking first that there is enough, so anybody can do it "
                    f"with nothing ({who}).", f'before this: if {one.path} < price then return false, "notEnough" end.'
                    if story.kind == "requests" else f"before this: if {one.path} < price then return end.")
        if (one.what == "gain" and not one.asked and mine and money(one.path, pays) and "every" not in asks
                and story.kind != "event" and not marks(one, "") & {GATE, TRUST} and not one.value.uses & changed):
            say(one, 1, f"Anybody who asks gets {thing}, ten times a second: {who} never checks that they earned it.",
                "check something the server knows first (they are close enough, the round is over, a time has "
                "passed), and say how often it may be asked with `every`.")
        if one.what in GIVES and mine:
            loose = one.loose
            if loose and one.value.const is not None and one.value.const is not False:
                say(one, 1, 'The player\'s device picks what changes in the save, with any name it likes: '
                    f'"{loose[0]}" in {who}.',
                    f"check that it is a real one first: if not GameConfig.items[{loose[0]}] then return false end.")
            typed = list(texts(one, one.value)) if one.what != "gain" else []
            if typed and not loose:
                say(one, 2, f'"{typed[0]}" in {who} is saved exactly as the player\'s device sent it.',
                    "if it is one of your names, check that it exists and that they own it. If the player typed it, "
                    "filter it first with TextService:FilterStringAsync.")
        if one.what == "told":
            for name in dict.fromkeys(texts(one, one.value)):
                say(one, 2, f'What the player typed ("{name}" in {who}) is shown to everybody without Roblox\'s '
                    'filter.',
                    "run it through TextService:FilterStringAsync first. Roblox takes games offline for this.")
        if one.what == "repeat" and names and not top:
            say(one, 1, f"This repeats as often as the player's device says ({said} in {who}). A huge number freezes "
                "the server for everybody.", f"before this: if {shown(names[0])} > 100 then return false end.")
        if one.what == "harm" or last(one.path) == "Health" and one.asked:
            far = [path for path in one.asked if not near(one, path)]
            hit = [path for path in one.value.asked if not marks(one, path) & {HIGH, HELD}]
            if far:
                say(one, 1, f'A cheater can do this to anything on the whole map: {who} never checks how far away '
                    f'"{shown(far[0]).split(".")[0]}" is.',
                    f"before this: if not core.near(session, {shown(far[0]).split('.')[0]}, 12) then return false end.")
            elif hit:
                say(one, 0, f'The player\'s device says how much damage it does: "{shown(hit[0])}" in {who}.',
                    "take the damage from GameConfig or from what the player holds on the server.")
    return list(out.values())


def forgotten(story: Story, asks: dict, func) -> list:
    """Parameters that `args` does not list. The core throws such a request away."""
    count = len((asks["args"].parts or {})) if "args" in asks else 0
    extra = [param for param in func.node.params[1:] if param != "..."][count:]
    if story.kind != "requests" or not extra:
        return []
    return [{"file": func.file.path, "line": func.node.line, "must": True, "rank": 2,
             "say": f'"{extra[0]}" in the request "{story.name}" is always nil: `args` does not list it, and a request '
             'that sends more than `args` says is thrown away.',
             "fix": 'add its kind to args, for example args = { "string", "integer" }.'}]


def check(told: list) -> list:
    told = [one for one in told if one[0].kind in ("requests", "remote", "event")]
    pays = {last(one.path) for story, _, _ in told for one in story.events if one.what == "take" and kept(one.path)}
    out = []
    for story, asks, func in told:
        gives = any(one.what in GIVES and kept(one.path) for one in story.events)
        if story.kind != "event" or gives:  # a pad may also take something as a punishment
            out += judge(story, asks, pays) + forgotten(story, asks, func)
    return out
