"""What Discord's "no" means, in plain words, with what to do about it."""

from __future__ import annotations

from .ledger import ro
from .words import one_line

WHY = {
    10003: "That channel does not exist any more.",
    10004: "The bot is not in that server any more. Run: {start}",
    10007: "That person is not in the server.",
    10008: "That message does not exist any more.",
    30005: "The server is full of roles (250). A person has to delete some first.",
    30013: "The server is full of channels (500). A person has to delete some first.",
    30016: "The server has too many invite links (1000). A person has to delete some first.",
    50001: "The bot cannot see that channel. A person has to let it in: the channel's settings, Permissions, add the "
           "bot's role, then allow View Channel.",
    50005: "That message was written by someone else, so the bot cannot change it.",
    50008: "That channel is not for normal messages.",
    50013: "The bot may not do that here. If it is about a channel, a person can let it in: the channel's settings, "
           "Permissions, add the bot's role, then allow View Channel and Send Messages. If it is about someone: nobody "
           "can time out the owner or an admin, and the bot's role has to be above theirs in Server Settings, Roles.",
    60003: "This server wants two-step login from everyone who looks after it. The person who made the bot has to turn "
           "it on in their own Discord settings, under My Account.",
    200000: "The server's own word filter stopped that text. Say it in other words.",
    350000: "Discord wants at least 7 channels everyone can see, and 5 of them to write in, before it asks new members "
            "questions. Add some to server.json. Or make the list of pings in there empty, then nobody is asked.",
}
WHY[350001] = WHY[350000]


def plain(slug: str, status: int, code: int, answer: dict) -> str:
    if code in WHY:
        return WHY[code].replace("{start}", ro(slug, "start"))
    if 300 <= status < 400:
        return "Discord tried to send this somewhere else. That was not followed. Try again later."
    if status >= 500:
        return f"Discord has a problem right now ({status}). Try again later."
    said = [one_line(text) for text in (answer.get("message"), where(answer.get("errors"))) if text]
    return f"Discord said no ({status}, {code})" + (f": {'. '.join(said)}" if said else ".")


def where(errors, path: tuple = ()) -> str:
    """The first thing Discord names as wrong: which part of what was sent, and why."""
    if not isinstance(errors, dict):
        return ""
    for problem in errors.get("_errors") or []:
        return f"{' > '.join(path) or 'all of it'}: {problem['message'] if isinstance(problem, dict) else problem}"
    return next(filter(None, (where(part, (*path, str(name))) for name, part in errors.items())), "")
