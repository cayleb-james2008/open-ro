"""Who may do what in a channel. A setting a person made always wins. If the list wants something else, that is said."""

from __future__ import annotations

from . import api
from .guard import FILES_AND_LINKS, OTHER_APPS, PING_ALL, SEND, THREADS, VIEW
from .words import one_line

PEOPLE_WRITE = (0, 2, 5, 13, 15)  # text, voice (it has a chat too), news, stage, a list of posts
CLOSED = {"everyone": PING_ALL, "read": PING_ALL | SEND | THREADS | OTHER_APPS, "staff": VIEW}
SAID = {"everyone": "members can no longer ping everyone at once in #{}",
        "read": "close #{}: members can still read it, but from now on only the team writes there",
        "staff": "hide #{} from members"}


def wanted(b, access: str) -> list:
    """What members cannot do, the bot could not do either: Discord takes it from everyone. So the bot gets rights of
    its own, also for pinging a role. It comes first, then it never locks itself out."""
    return [{"id": role, "type": 0, "allow": str(allow), "deny": str(deny)} for role, allow, deny in (
        (b.gate.facts.bot_role, VIEW | SEND | FILES_AND_LINKS | PING_ALL, 0), (b.server.guild, 0, CLOSED[access]))]


def settle(b, row: dict, channel: dict, access: str) -> None:
    """A channel that was already there gets what it needs once. What a person changes afterwards stays."""
    name, about, last = channel["name"], channel.get("about", ""), b.state["settled"].get(row["id"], {})
    if last.get("who") != access:
        _set(b, row["id"], name, access)
    if last and last["about"] != about and (row.get("topic") or "") == last["about"]:
        b.make(f"new text about #{name}", "PATCH", f"channels/{row['id']}", {"topic": about})
    b.state["settled"][row["id"]] = {"who": access, "about": about}


def _set(b, spot: str, name: str, access: str) -> None:
    way = f"the channel's settings, Permissions, {'View Channel' if access == 'staff' else 'Send Messages'}"
    b.gate.get(f"channels/{spot}")  # as it is now: a person may have changed it since this run began
    for want in wanted(b, access):
        role, (allow, deny) = want["id"], b.server.allowed(spot, want["id"])
        new = allow | int(want["allow"]) & ~deny, deny | int(want["deny"]) & ~allow
        if new == (allow, deny):
            continue
        try:
            b.make(SAID[access].format(name) if role == b.server.guild else f"let the bot write in #{name}", "PUT",
                   f"channels/{spot}/permissions/{role}", {"allow": str(new[0]), "deny": str(new[1]), "type": 0})
        except api.Refused as no:
            if no.code != 50013:
                raise
            b.asks.append(f"The bot may not change who can do what in #{name}, so a person has to: {way}, on for the "
                          f"bot's role{'' if access == 'everyone' else ', off for @everyone'}.")
            return
        if b.preview:
            b.gate.facts.settings[spot, role] = new
    _say_what_differs(b, spot, name, access, way)


def elsewhere(b) -> None:
    """Channels that are not on the list. In a new server they are made safe too. In a used one it is asked, once."""
    if b.state.get("elsewhere"):
        return
    if b.state["began"] == "empty":
        _nobody_pings_all(b)
    ours, there = b.ids.values(), b.server.channels.values()
    rows = [row for row in there if row["type"] in PEOPLE_WRITE and row["id"] not in ours
            and "@everyone" in b.server.can(row["id"], VIEW | SEND | PING_ALL)]
    names = [("the chat of " if row["type"] in (2, 13) else "#") + one_line(row["name"], 40) for row in rows]
    if rows and b.state["began"] == "empty":
        for row, name in zip(rows, names):
            allow, deny = b.server.allowed(row["id"], b.server.guild)
            b.make(f"members can no longer ping everyone at once in {name}", "PUT",
                   f"channels/{row['id']}/permissions/{b.server.guild}",
                   {"allow": str(allow), "deny": str(deny | PING_ALL), "type": 0})
    elif rows:
        more = f" and {len(names) - 5} more" if len(names) > 5 else ""
        b.asks.append(f"Members can still ping everyone at once in {', '.join(names[:5])}{more}. Shall that stop in "
                      "the whole server? A person does that: Server Settings, Roles, then the permissions of "
                      "@everyone, \"Mention @everyone, @here, and All Roles\" off.")
    if not b.preview:
        b.state["elsewhere"] = True
        b.save()


def _nobody_pings_all(b) -> None:
    """A new server lets every member ping everyone, also in channels somebody makes later."""
    now = b.gate.facts.everyone
    if not now & PING_ALL:
        return
    try:
        b.make("members can no longer ping everyone at once, anywhere in the server", "PATCH",
               f"{b.server.here}/roles/{b.server.guild}", {"permissions": str(now & ~PING_ALL)})
    except api.Refused as no:
        if no.code != 50013:
            raise
        b.asks.append("The bot may not stop members from pinging everyone in the whole server, so a person has to: "
                      "Server Settings, Roles, @everyone, \"Mention @everyone, @here, and All Roles\" off.")


def _say_what_differs(b, spot: str, name: str, access: str, way: str) -> None:
    can = b.server.can(spot, VIEW if access == "staff" else VIEW | SEND)
    if access == "everyone" and "@everyone" not in can:
        b.notes.append(f"Not everybody can write in #{name}. A person set that, or the list did before. To open it: "
                       f"{way}, on for @everyone.")
    elif access != "everyone" and can:
        people = "Everyone" if "@everyone" in can else f"People with the role {one_line(' or '.join(can))}"
        b.notes.append(f"{people} can still {'see' if access == 'staff' else 'write in'} #{name}, because a person "
                       f"allowed that. To close it: {way}, off for them.")
