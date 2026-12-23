"""Give the server what is on the list and not there yet. Nothing in here deletes or renames anything.

What a person takes away by hand stays away: only `setup`, which someone asks for, brings it back.
"""

from __future__ import annotations

from .. import store
from . import api, cards, extras, filters, guard, ledger, rights
from .guard import VIEW
from .ledger import ro
from .plan import plain, who

MEANS = {"everyone": "", "read": " (only the team writes there)", "staff": " (members cannot see it)"}
# 2: the account is older than five minutes. Throwaway accounts made to spam have to wait.
SAFER = {"verification_level": 2, "explicit_content_filter": 2, "default_message_notifications": 1}
ONLY_THIS = (api.Refused, guard.Blocked, ledger.Enough)  # this one thing cannot be done now, the next one can


def carry_out(build: Build) -> int:
    """Builds, and says plainly what was added and what was not, also when it had to stop halfway."""
    try:
        build.run()
    except store.Stop:
        show(build)
        raise
    show(build)
    if not (build.done or build.open or build.notes or build.asks):
        print("Everything on the list is there. Nothing had to be added.")
    return 1 if build.open else 0


def show(build: Build) -> None:
    for title, lines in (("WOULD CHANGE" if build.preview else "CHANGED", build.done), ("NOT DONE", build.open),
                         ("LEFT ALONE", build.notes), ("ASK THE PERSON", build.asks)):
        if lines:
            print(f"{title}:\n" + "\n".join(f"- {line}" for line in lines))


def is_new(server) -> bool:
    """Nobody is in it but the owner and the bot, and it has only what Discord puts in a new server."""
    groups = sum(row["type"] == 4 for row in server.channels.values())
    people = server.info.get("approximate_member_count") or 0
    return 0 < people <= 2 and groups <= 2 and len(server.channels) - groups <= 2 and not server.hides_some


class Build:
    def __init__(self, server, plan: dict, preview: bool = False, bring_back: bool = False):
        self.server, self.plan, self.preview, self.bring_back = server, plan, preview, bring_back
        self.state, self.gate = server.state, server.gate
        self.known = server.link.setdefault("channels", {})  # by name, also the ones that were removed by hand
        self.pings: dict = {}  # name -> role, only the ones that are safe to hand out
        self.hidden: set = set()  # channels that are there, but the bot may not see them
        self.done: list = []  # what was changed
        self.open: list = []  # what could not be done, and why
        self.notes: list = []  # what was left alone on purpose
        self.asks: list = []  # what only the person can decide

    @property
    def ids(self) -> dict:
        return self.server.ids

    def run(self) -> Build:
        again = ro(self.server.slug, "start")
        if not self.gate.facts.bot_role:
            raise store.Stop(f"The bot has no rights of its own in this server yet. Run: {again}")
        if "began" not in self.state:
            empty = is_new(self.server)
            if not (empty or self.preview or self.bring_back):
                raise store.Stop("People already use this server and they have not seen the plan yet, so nothing was "
                                 f"changed. Run: {again}")
            self.state["began"] = "empty" if empty else "in use"
        self.state["community"] = self.server.community  # for the daily check, which never asks Discord
        self._know_the_bot()
        for name, step in (("safer settings", Build.settings), ("ping roles", Build.roles),
                           ("channels", Build.channels), ("other channels", rights.elsewhere),
                           ("order", Build.arrange), ("invite link", extras.invite),
                           ("filters", filters.place), ("pings for new members", extras.welcome),
                           ("cards", cards.place)):
            self.attempt(name, lambda step=step: step(self))
        self.save()
        return self

    def attempt(self, what: str, step) -> None:
        """One "no" does not stop the rest. It is always reported."""
        try:
            step()
        except ONLY_THIS as no:
            self.open.append(f"{what}: {no}")

    def make(self, words: str, method: str, path: str, body, kinds=("setup",)) -> dict:
        """One change. A preview only writes down what it would do."""
        answer = {"id": f"preview-{len(self.done)}"} if self.preview else \
            self.gate.write(method, path, body, kinds, words)
        self.done.append(words)
        return answer

    def save(self) -> None:
        """After every single step, so a run that is cut short never makes something twice."""
        if not self.preview:
            self.server.save()

    def taken_away(self, what: str, known) -> bool:
        if known and not self.bring_back:
            self.asks.append(f"{what} was removed by hand. Keep it gone? Then take it out of server.json. Or bring it "
                             f"back? Then run: {ro(self.server.slug, 'setup')}")
        return bool(known) and not self.bring_back

    def _know_the_bot(self) -> None:
        """A bot that was let in again has a new role, so its rights in the channels are gone. Another bot cannot
        change the cards of the old one either."""
        now, was = [self.server.me["id"], self.gate.facts.bot_role], self.state.get("bot")
        if was and was != now:
            self.state["settled"].clear()
        if was and was[0] != now[0]:
            for name, card in self.state["cards"].items():
                cards.old_one(self, name, card)
            self.state["cards"].clear()
        self.state["bot"] = now

    # ---------------------------------------------------------------- steps
    def settings(self) -> None:
        """Only ever safer than it was, and only once: what a person changes afterwards stays."""
        if self.state.get("settings") and not self.bring_back:
            return
        body = {name: level for name, level in SAFER.items() if (self.server.info.get(name) or 0) < level}
        if body:
            self.make("safer settings: new members need a checked email address and an account older than five minutes, pictures are scanned, and pings are "
                      "quiet unless someone is mentioned", "PATCH", self.server.here, body)
        self.state["settings"] = True
        self.save()

    def roles(self) -> None:
        there = {row["id"]: row for row in self.server.info["roles"]}
        for ping in self.plan["pings"]:
            name, known = ping["name"], self.state["roles"].get(ping["name"])
            words = f"role {name}, for people who want that ping"
            if known not in there:
                if self.taken_away(f"The role {name}", known):
                    continue
                twin = next((row["id"] for row in there.values() if plain(row["name"]) == plain(name)), None)
                if twin and not ledger.made(self.server.slug, words, twin):
                    self.open.append(f"The server already has a role {name}. Open-Ro did not make it and it may open a "
                                     "private channel, so it is not used for pings. AGENT: give this ping another name "
                                     f"in server.json, like \"{name} ping\", or take it out.")
                    continue
                known = twin or self.make(words, "POST", f"{self.server.here}/roles",
                                          {"name": name, "permissions": "0", "mentionable": False})["id"]
                self.state["roles"][name] = known
                self.save()
            if known in there and not self.gate.facts.harmless(known):
                self.open.append(f"The role {name} now gives people extra powers, so nobody can pick it for pings. A "
                                 "person can take those away in Server Settings, Roles.")
                continue
            self.pings[name] = known

    def channels(self) -> None:
        for group in self.plan["groups"]:
            for channel in group["channels"]:
                self.attempt(f"#{channel['name']}", lambda group=group, channel=channel: self._channel(group, channel))

    def _channel(self, group: dict, channel: dict) -> None:
        name, access = channel["name"], who(group, channel)
        known = self.known.get(plain(name))
        if known and known not in self.server.channels and self._hidden(name, known):
            return
        row = self.server.channels.get(known) or self._same_name(channel, access)
        if row:
            self.known[plain(name)] = row["id"]
            rights.settle(self, row, channel, access)
        elif not self.taken_away(f"#{name}", known):
            parent, about = self._group(group), channel.get("about", "")
            row = self.make(f"channel #{name}{MEANS[access]}", "POST", f"{self.server.here}/channels", {
                "name": name, "type": 0, "topic": about, "parent_id": parent,
                "permission_overwrites": rights.wanted(self, access)})
            self.server.channels[row["id"]] = {"name": name, "type": 0, "parent_id": parent, **row}
            self.known[plain(name)] = row["id"]
            self.state["settled"][row["id"]] = {"who": access, "about": about}
        self.save()

    def _hidden(self, name: str, known: str) -> bool:
        """A channel can be missing from the list because the bot may not see it. Then a second one would be wrong."""
        try:
            self.gate.get(f"channels/{known}")
        except api.Refused as no:
            if no.status == 404:
                return False
            self.hidden.add(plain(name))
            self.open.append(f"#{name}: {no} If it has to stay like that, take #{name} out of server.json.")
        return True

    def _same_name(self, channel: dict, access: str) -> dict | None:
        kinds = (0, 5, 15) if channel.get("digest") else (0, 5)  # people may also post ideas and bugs in a forum
        row = self.server.find(channel["name"], kinds)
        return row if row and (access != "staff" or not self.server.can(row["id"], VIEW)) else None

    def _group(self, group: dict) -> str:
        """The heading a new channel goes under. Only made when something goes in it."""
        name, access, rows = group["name"], who(group, {}), self.server.channels
        known = self.state["groups"].get(name)
        if known not in rows:
            known = next((row["id"] for row in rows.values() if row["type"] == 4 and plain(row["name"]) == plain(name)
                          and (access != "staff" or not self.server.can(row["id"], VIEW))), None)
        if not known:
            row = self.make(f"group {name}{MEANS[access]}", "POST", f"{self.server.here}/channels", {
                "name": name, "type": 4, "permission_overwrites": rights.wanted(self, access)})
            self.server.channels[row["id"]] = {"name": name, "type": 4, "parent_id": None, **row}
            known = row["id"]
        self.state["groups"][name] = known
        self.save()
        return known

    # ---------------------------------------------------------------- order
    def arrange(self) -> None:
        """In a brand-new server our groups go on top. A server people already use keeps its order."""
        if self.state["began"] != "empty" or self.state.get("arranged"):
            return
        rows, ours = self.server.channels, list(self.state["groups"].values())
        general = rows.get(self.ids.get("general"), {})
        home = next((self.state["groups"].get(group["name"]) for group in self.plan["groups"]
                     if any(channel["name"] == "general" for channel in group["channels"])), None)
        old = general.get("parent_id")
        alone = [row for row in rows.values() if row.get("parent_id") == old] == [general]
        if home and old and old not in ours and alone:
            self.make("move #general into its group", "PATCH", f"{self.server.here}/channels",
                      [{"id": general["id"], "parent_id": home, "position": 0}])
        others = sorted((row for row in rows.values() if row["type"] == 4 and row["id"] not in ours),
                        key=lambda row: row.get("position", 0))
        if ours and others:
            self.make("put the new groups on top", "PATCH", f"{self.server.here}/channels",
                      [{"id": spot, "position": number}
                       for number, spot in enumerate(ours + [row["id"] for row in others])])
        self.state["arranged"] = True
        self.save()
