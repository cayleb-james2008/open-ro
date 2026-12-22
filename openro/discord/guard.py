"""What Open-Ro may ever ask Discord to do. Anything that is not written here is refused before it is sent.

Nothing in this file talks to Discord or writes a file. `api.Gate` runs every request through it.
"""

from __future__ import annotations

import datetime as dt
import re

from ..store import Stop
from .words import flat, texts

# What the bot asks for when it is added, in Discord's own words. No Administrator, no kick, no ban.
# The thread and app rights are here because a bot can only switch off for others what it has itself.
PERMISSIONS = {
    "Create Invite": 0, "Manage Channels": 4, "Manage Server": 5, "View Channels": 10, "Send Messages": 11,
    "Manage Messages": 13, "Embed Links": 14, "Attach Files": 15, "Read Message History": 16,
    "Mention @everyone, @here, and All Roles": 17, "Manage Roles": 28, "Create Public Threads": 35,
    "Create Private Threads": 36, "Send Messages in Threads": 38, "Timeout Members": 40, "Use External Apps": 50}
NEEDED = sum(1 << bit for bit in PERMISSIONS.values())
ADMINISTRATOR = 1 << 3
# Whoever may do one of these is on the team: kick, ban, administrator, channels, server, messages, roles, webhooks,
# time-outs.
TEAM = sum(1 << bit for bit in (1, 2, 3, 4, 5, 13, 28, 29, 40))
VIEW, SEND, PING_ALL = 1 << 10, 1 << 11, 1 << 17
THREADS, OTHER_APPS = 1 << 35 | 1 << 36 | 1 << 38, 1 << 50
FILES_AND_LINKS = 1 << 14 | 1 << 15 | 1 << 16  # and reading what was said before
HARMLESS = VIEW | SEND | THREADS | FILES_AND_LINKS  # all a channel setting of ours may ever allow to people
READ_TEXT = 1 << 19  # the bot may read what people write
SWITCHES = READ_TEXT | 1 << 13 | 1 << 15  # the only app settings a bot can change about itself
FOREVER = {"max_age": 0, "max_uses": 0, "temporary": False, "unique": False}
CARD = 1 << 15  # message flag: laid out as a card
LONGEST_TIMEOUT = dt.timedelta(days=7)
EVERYONE = re.compile(r"@(everyone|here)")
ID = re.compile(r"[0-9]{1,20}")


class Blocked(Stop):
    """This is not something Open-Ro does. The rest of a run can go on."""


class Facts:
    """What Discord itself said about the linked server. A channel, role or filter that is not in here is not ours."""

    def __init__(self, guild: str):
        self.guild = guild
        self.bot = self.bot_role = ""
        self.everyone: int | None = None  # what "@everyone" may do in the whole server
        self.now = dt.datetime.now(dt.timezone.utc)  # by Discord's clock, the one on this computer can be wrong
        self.channels: set = set()
        self.settings: dict = {}  # (channel, role) -> (allow, deny)
        self.weak_roles: set = set()  # give nobody anything a normal member does not have
        self.given_roles: set = set()  # handed out right now by the server's own welcome questions
        self.filters: set = set()  # the word filters this bot made

    def harmless(self, role: str) -> bool:
        """Gives no power, not in the server and not in any channel. Only such a role can be picked by everyone."""
        return role in self.weak_roles and not any(allow & ~HARMLESS for (_, who), (allow, _) in self.settings.items()
                                                   if who == role)

    def learn(self, path: str, answer, sent=None) -> None:
        """Takes in what Discord answered. `sent` is the change that was asked for, if it was one."""
        here = f"guilds/{self.guild}"
        if path == "users/@me":
            self.bot = answer["id"]
        elif path == here:
            power = {role["id"]: int(role["permissions"]) for role in answer["roles"]}
            self.weak_roles = {role["id"] for role in answer["roles"] if role["id"] != self.guild
                               and not role.get("managed") and not power[role["id"]] & ~power[self.guild]}
            self.bot_role = next((role["id"] for role in answer["roles"]
                                  if self.bot and (role.get("tags") or {}).get("bot_id") == self.bot), "")
            self.everyone = power[self.guild]
        elif path == f"{here}/roles/{self.guild}":
            self.everyone = int(sent["permissions"])
        elif path == f"{here}/onboarding":
            self.given_roles = {role for prompt in answer["prompts"] for option in prompt["options"]
                                for role in option["role_ids"]} if answer["enabled"] else set()
        elif path == f"{here}/roles":
            self.weak_roles.add(answer["id"])
        elif path == f"{here}/auto-moderation/rules":
            self.filters |= {row["id"] for row in (answer if isinstance(answer, list) else [answer])
                             if row.get("creator_id") == self.bot}
        elif re.fullmatch(r"channels/\d+/permissions/\d+", path):
            self.settings[tuple(path.split("/")[1::2])] = int(sent["allow"]), int(sent["deny"])
        elif path == f"{here}/channels" or path.endswith(("/threads/active", "/threads/archived/public")) \
                or re.fullmatch(r"channels/\d+", path):
            found = answer if isinstance(answer, list) else answer.get("threads", [answer])
            for channel in found:
                if channel and channel.get("guild_id", self.guild) == self.guild:
                    self.channels.add(channel["id"])
                    if "permission_overwrites" in channel:  # as it is now: a setting that is gone, is gone here too
                        self.settings = {spot: row for spot, row in self.settings.items() if spot[0] != channel["id"]}
                    for row in channel.get("permission_overwrites") or []:
                        self.settings[channel["id"], row["id"]] = int(row["allow"]), int(row["deny"])


def refuse(why: str):
    raise Blocked(f"REFUSED, nothing was sent: {why}")


# ---------------------------------------------------------------- what a change may look like

def _keys(body, *names: str) -> None:
    if not isinstance(body, dict) or not body or set(body) - set(names):
        refuse("Open-Ro never changes that on a server.")


def _server(body, facts, path):
    _keys(body, "verification_level", "explicit_content_filter", "default_message_notifications")


def _app(body, facts, path):
    _keys(body, "flags")
    if body["flags"] & ~SWITCHES:
        refuse("a bot may only switch on reading messages.")


def _role(body, facts, path):
    _keys(body, "name", "permissions", "mentionable")
    if body.get("permissions") != "0" or body.get("mentionable") is not False:
        refuse("a role for pings never gives anyone any power.")


def _everyone(body, facts, path):
    """The one role that is ever edited, and the one right that is ever taken from it."""
    _keys(body, "permissions")
    if path.rsplit("/", 1)[1] != facts.guild or facts.everyone is None \
            or body["permissions"] != str(facts.everyone & ~PING_ALL):
        refuse("the only change to a role is that everyone together can no longer ping everyone.")


def _setting(role: str, row: dict, facts: Facts, before=(0, 0)) -> None:
    allow, deny = int(row.get("allow", 0)), int(row.get("deny", 0))
    if row.get("type") != 0 or role not in (facts.guild, facts.bot_role):
        refuse("channel permissions are only set for everyone together or for the bot, never for a person.")
    fine = HARMLESS | PING_ALL if role == facts.bot_role else HARMLESS  # the gate still checks every ping of the bot
    if allow & ~before[0] & ~fine:
        refuse("that would give people a power.")
    if before[0] & ~allow or before[1] & ~deny:
        refuse("that would take away a permission setting someone made.")


def _one_setting(body, facts, path):
    _keys(body, "allow", "deny", "type")
    channel, role = path.split("/")[1::2]
    _setting(role, body, facts, facts.settings.get((channel, role), (0, 0)))


def _channel(body, facts, path):
    _keys(body, "name", "type", "topic", "parent_id", "permission_overwrites")
    if body.get("type") not in (0, 4) or body.get("parent_id") not in facts.channels | {None}:
        refuse("only text channels and groups are made, inside this server.")
    for row in body.get("permission_overwrites", []):
        _setting(row["id"], row, facts)


def _topic(body, facts, path):
    _keys(body, "topic")


def _order(body, facts, path):
    for move in body if isinstance(body, list) and body else [None]:
        _keys(move, "id", "position", "parent_id")
        if move.get("id") not in facts.channels or move.get("parent_id") not in facts.channels | {None}:
            refuse("that channel is not in this server.")


def _welcome(body, facts, path):
    _keys(body, "prompts", "default_channel_ids", "enabled", "mode")
    roles = {role for prompt in body.get("prompts", []) for option in prompt["options"] for role in option["role_ids"]}
    if any(role not in facts.given_roles and not facts.harmless(role) for role in roles) \
            or set(body.get("default_channel_ids", [])) - facts.channels:
        refuse("the welcome questions may only hand out ping roles, and only show channels of this server.")


def _filter(body, facts, path):
    new = ("name", "event_type", "trigger_type", "enabled") if path.endswith("/rules") else ()
    _keys(body, "trigger_metadata", "actions", *new)
    for action in body.get("actions", []):
        extra = action.get("metadata", {})
        if action["type"] not in (1, 2, 3) or extra.get("channel_id") not in facts.channels | {None} \
                or extra.get("duration_seconds", 0) > 86400:
            refuse("a word filter may block, tell the team in this server, or time someone out for a day at most.")


def _timeout(body, facts, path):
    _keys(body, "communication_disabled_until")
    until = body["communication_disabled_until"]
    try:
        fine = until is None or facts.now < dt.datetime.fromisoformat(until) <= facts.now + LONGEST_TIMEOUT
    except (ValueError, TypeError):
        fine = False
    if not fine:
        refuse("a time-out ends in the future, in a week at most.")


def _invite(body, facts, path):
    if body != FOREVER:
        refuse("only one lasting invite link is made.")


def _message(body, facts, path):
    _keys(body, "content", "components", "flags", "message_reference")
    text = "\n".join(texts([body.get("content", ""), body.get("components", [])]))
    if EVERYONE.search(flat(text)):
        refuse("the text has @everyone or @here in it. Open-Ro never pings a whole server. Take it out.")
    if len(body.get("content", "")) > 2000 or len(text) > 4000:
        refuse("the text is too long. A post has 2000 characters at most, a card 4000.")
    answered = body.get("message_reference", {"message_id": "0"})
    if body.get("flags", CARD) != CARD or set(answered) != {"message_id"} or not ID.fullmatch(answered["message_id"]):
        refuse("that kind of message is not used.")


def _nothing(body, facts, path):
    if body is not None:
        refuse("a delete takes nothing but the message.")


# {g} is the linked server, {c} one of its channels or threads, {f} a word filter this bot made, {id} any id.
# A read has no rule for its body.
ROUTES = {
    "GET users/@me": None, "GET users/@me/guilds": None, "GET applications/@me": None,
    "GET guilds/{g}": None, "GET guilds/{g}/channels": None, "GET guilds/{g}/onboarding": None,
    "GET guilds/{g}/invites": None, "GET guilds/{g}/auto-moderation/rules": None, "GET guilds/{g}/threads/active": None,
    "GET channels/{id}": None,  # the answer is only passed on if the channel is in the linked server
    "GET channels/{c}/messages": None, "GET channels/{c}/messages/{id}": None,
    "GET channels/{c}/threads/archived/public": None,
    "PATCH applications/@me": ({"setup"}, _app),
    "PATCH guilds/{g}": ({"setup"}, _server),
    "POST guilds/{g}/roles": ({"setup"}, _role),
    "PATCH guilds/{g}/roles/{id}": ({"setup"}, _everyone),
    "POST guilds/{g}/channels": ({"setup"}, _channel),
    "PATCH guilds/{g}/channels": ({"setup"}, _order),
    "PUT guilds/{g}/onboarding": ({"setup"}, _welcome),
    "POST guilds/{g}/auto-moderation/rules": ({"setup"}, _filter),
    "PATCH guilds/{g}/auto-moderation/rules/{f}": ({"setup"}, _filter),
    "PATCH channels/{c}": ({"setup"}, _topic),
    "PUT channels/{c}/permissions/{id}": ({"setup"}, _one_setting),
    "POST channels/{c}/invites": ({"setup"}, _invite),
    "PATCH guilds/{g}/members/{id}": ({"timeout"}, _timeout),
    "DELETE channels/{c}/messages/{id}": ({"delete"}, _nothing),
    "PATCH channels/{c}/messages/{id}": ({"card"}, _message),
    "POST channels/{c}/messages": ({"card", "post", "ping", "cheer", "starter"}, _message),
}


def _fits(shape: str, path: str, facts: Facts) -> bool:
    wanted, given = shape.split("/"), path.split("/")
    checks = {"{g}": lambda part: part == facts.guild != "", "{c}": facts.channels.__contains__,
              "{f}": facts.filters.__contains__, "{id}": ID.fullmatch}
    return len(wanted) == len(given) and all(checks.get(want, want.__eq__)(part) for want, part in zip(wanted, given))


def route(method: str, path: str, facts: Facts):
    """The rule for this request. Only an exact match counts."""
    for line, rule in ROUTES.items():
        verb, shape = line.split(" ")
        if verb == method and _fits(shape, path, facts):
            return rule
    return refuse(f"{method} {path} is not something Open-Ro does on this server.")


def check(method: str, path: str, body, kinds, facts: Facts, ping: str, opt_in, reason: str) -> None:
    """Every rule a change has to pass."""
    rule = route(method, path, facts)
    if rule is None or not kinds or not set(kinds) <= rule[0]:
        refuse(f"that change has no limit set for it: {', '.join(kinds) or 'nothing'}.")
    rule[1](body, facts, path)
    if bool(ping) != ("ping" in kinds) or ping and (ping not in opt_in or not facts.harmless(ping)):
        refuse("a ping goes to one role that people pick for themselves, and to nothing else.")
    if rule[0] & {"delete", "timeout"} and not 1 <= len(reason.strip()) <= 150:
        refuse("give a reason, in 150 characters or less.")
