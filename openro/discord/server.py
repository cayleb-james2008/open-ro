"""The linked server as it is right now, and what Open-Ro remembers about it.

game.json keeps what other parts need: the server, its channels, the invite link, and if the chat may be read.
discord/state.json keeps the rest: which roles, groups, cards and filters are ours, and what was asked or cheered for.
"""

from __future__ import annotations

import datetime as dt

from .. import store
from . import api, ledger
from .guard import TEAM
from .ledger import ro
from .plan import plain

KNOWN_SPOTS = ("rules_channel_id", "public_updates_channel_id", "safety_alerts_channel_id", "system_channel_id")


def sent_at(message: str) -> dt.datetime:
    """Every number Discord gives out holds the moment it was made."""
    return dt.datetime.fromtimestamp((int(message) >> 22) / 1000 + 1420070400, dt.timezone.utc)


class Server:
    def __init__(self, slug: str, game: dict):
        self.slug, self.name = slug, game.get("name") or slug
        self.link = dict(game.get("discord") or {})
        self.guild = str(self.link.get("guild") or "")
        if not self.guild:
            raise store.Stop(f"{self.name} has no Discord server yet. Run: {ro(slug, 'start')}")
        self.state, self.here = ledger.state_of(slug), f"guilds/{self.guild}"
        if self.state.get("guild", self.guild) != self.guild:
            self._start_clean()
        self.state["guild"] = self.guild
        self.gate = api.Gate(slug, self.guild)
        self.me = self.gate.get("users/@me")
        try:
            self.info = self.gate.get(self.here, with_counts="true")
        except api.Refused as no:
            if no.status not in (403, 404):
                raise
            raise store.Stop("The bot is not in this server any more: it was taken out, or the server was deleted. "
                             f"Run: {ro(slug, 'start')}") from None
        self.channels = {row["id"]: row for row in self.gate.get(f"{self.here}/channels")}
        self.urgent, self.alarm = [], False  # lines about people in danger, and if one of them is new

    def _start_clean(self) -> None:
        """What is remembered is about another server. It is kept, but it means nothing in this one."""
        old = ledger.home(self.slug) / "state.json"
        store.patiently(lambda: old.replace(old.with_name(f"state-until-{store.today()}.json")))
        self.state = ledger.state_of(self.slug)
        self.link = {key: self.link[key] for key in ("guild", "server", "read_chat") if key in self.link}

    @property
    def community(self) -> bool:
        return "COMMUNITY" in self.info["features"]

    @property
    def hides_some(self) -> bool:
        """Is there a channel for certain that the bot may not see? Discord leaves those out of the list."""
        return any(self.info.get(spot) and self.info[spot] not in self.channels for spot in KNOWN_SPOTS)

    @property
    def now(self) -> dt.datetime:
        """By Discord's clock. The one on this computer can be hours off."""
        return self.gate.facts.now

    @property
    def ids(self) -> dict:
        """The channels of the list that are really there, by name. A removed one is only remembered in `link`."""
        return {name: spot for name, spot in self.link.get("channels", {}).items() if spot in self.channels}

    def save(self, **link) -> None:
        """Only the part about Discord is changed in game.json. Other parts write in that file as well."""
        store.write_json(ledger.home(self.slug) / "state.json", self.state)
        self.link.update(link)
        if store.read_facts(store.game_dir(self.slug) / "game.json").get("discord") != self.link:
            store.change_game(self.slug, discord=dict(self.link))

    def named(self, name: str, kinds=(0, 5)) -> list:
        """The channel we remember under this name, or else every one that is called that."""
        name = plain(name)
        if name in self.ids:
            return [self.channels[self.ids[name]]]
        return sorted((row for row in self.channels.values() if row["type"] in kinds and plain(row["name"]) == name),
                      key=lambda row: (row.get("position", 0), int(row["id"])))

    def find(self, name: str, kinds=(0, 5)) -> dict | None:
        return next(iter(self.named(name, kinds)), None)

    def allowed(self, channel: str, role: str) -> tuple:
        """What this channel allows and forbids for one role."""
        return self.gate.facts.settings.get((channel, role), (0, 0))

    def can(self, channel: str, right: int) -> list:
        """The roles through which members have this right in a channel, worked out the way Discord does it. If
        "@everyone" is one of them, it is everybody. The team (roles with power) and other bots are left out."""
        roles = {role["id"]: role for role in self.info["roles"]}
        basic, found = int(roles[self.guild]["permissions"]), []
        allow, deny = self.allowed(channel, self.guild)
        for spot, role in roles.items():
            own = int(role["permissions"])
            if spot != self.guild and (own & TEAM or role.get("managed")):
                continue
            more, less = self.allowed(channel, spot) if spot != self.guild else (0, 0)
            if (((basic | own) & ~deny | allow) & ~less | more) & right == right:
                found.append("@everyone" if spot == self.guild else role["name"].lstrip("@"))
        return found

    def url(self, channel: str, message: str) -> str:
        return f"https://discord.com/channels/{self.guild}/{channel}/{message}"
