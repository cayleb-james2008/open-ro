"""A small Discord that lives in memory, so no test ever talks to the real one.

It keeps Discord's own rules where they matter to us: permissions, channels the bot cannot see, Community before
onboarding, how many AutoMod rules of each kind fit, and message text that stays hidden until a bot may read it.
Shapes and limits are from Discord's public docs, December 2026.
"""

from __future__ import annotations

import json
import re
import threading
from datetime import datetime, timedelta, timezone

from test_discord_people import No, People, need

KEY = ".".join(("x" * 24, "y" * 6, "not-a-real-key-" + "z" * 20))
AGENT = "DiscordBot (https://github.com/cayleb-james2008/open-ro, 3)"
BIT = {"CREATE_INSTANT_INVITE": 0, "ADMINISTRATOR": 3, "MANAGE_CHANNELS": 4, "MANAGE_GUILD": 5, "VIEW_CHANNEL": 10,
       "SEND_MESSAGES": 11, "MANAGE_MESSAGES": 13, "ATTACH_FILES": 15, "READ_MESSAGE_HISTORY": 16,
       "MENTION_EVERYONE": 17, "MANAGE_ROLES": 28, "CREATE_PUBLIC_THREADS": 35, "SEND_MESSAGES_IN_THREADS": 38,
       "MODERATE_MEMBERS": 40, "USE_EXTERNAL_APPS": 50}
# What every member of a new server can do. Yes, that includes pinging everyone.
MEMBERS = sum(1 << bit for bit in (0, 6, 10, 11, 14, 15, 16, 17, 18, 20, 21, 26, 31, 35, 36, 37, 38, 49, 50))
HELPER = sum(1 << bit for bit in (0, 4, 5, 10, 11, 13, 14, 15, 16, 17, 28, 35, 36, 38, 40, 50))
ROUTES = (
    ("GET", r"users/@me", "who"), ("GET", r"users/@me/guilds", "servers"),
    ("GET PATCH", r"applications/@me", "application"), ("GET PATCH", r"guilds/(\d+)", "server_info"),
    ("POST", r"guilds/(\d+)/roles", "add_role"), ("PATCH", r"guilds/(\d+)/roles/(\d+)", "edit_role"), ("GET POST PATCH", r"guilds/(\d+)/channels", "channel_list"),
    ("GET PUT", r"guilds/(\d+)/onboarding", "welcome"),
    ("GET POST", r"guilds/(\d+)/auto-moderation/rules", "filters"), ("GET", r"guilds/(\d+)/invites", "invite_list"),
    ("PATCH", r"guilds/(\d+)/auto-moderation/rules/(\d+)", "one_filter"),
    ("GET", r"guilds/(\d+)/threads/active", "active_threads"), ("PATCH", r"guilds/(\d+)/members/(\d+)", "member"),
    ("GET PATCH", r"channels/(\d+)", "one_channel"), ("PUT", r"channels/(\d+)/permissions/(\d+)", "setting"),
    ("POST", r"channels/(\d+)/invites", "add_invite"), ("GET POST", r"channels/(\d+)/messages", "chat"),
    ("GET PATCH DELETE", r"channels/(\d+)/messages/(\d+)", "one_message"),
    ("GET", r"channels/(\d+)/threads/archived/public", "old_threads"))


class Discord(People):
    def __init__(self):
        self.count, self.ahead, self.lock = 0, timedelta(), threading.RLock()
        self.app = {"id": self.new_id(), "name": "Game Helper", "flags": 0, "owner": {"id": self.new_id()}}
        self.me = {"id": self.app["id"], "username": "Game Helper", "bot": True}
        self.guilds, self.channels, self.messages, self.rules, self.invites = {}, {}, {}, {}, {}
        self.onboarding, self.timeouts, self.roblox = {}, {}, {"visits": 0, "upVotes": 0}
        self.people, self.members = 2, set()  # how many are in a server (the owner and the bot), and who said something
        self.seen, self.trouble, self.hook = [], [], None

    def things(self) -> dict:
        """Everything that is in it, so a test can start from a copy."""
        return {name: part for name, part in vars(self).items() if name not in ("lock", "hook", "seen", "trouble")}

    # ------------------------------------------------ what a test sets up or looks at
    def now(self) -> datetime:
        return datetime.now(timezone.utc) + self.ahead

    def new_id(self, at: datetime | None = None) -> str:
        self.count += 1
        return str((int((at or self.now()).timestamp() * 1000) - 1420070400000) << 22 | self.count)

    def add_server(self, name="Sky Hop Club", community=False, rights=HELPER, starter=True, owner=None) -> str:
        """A server the bot was let into. It belongs to the person who made the bot, unless said otherwise."""
        g = self.new_id()
        self.guilds[g] = {"id": g, "name": name, "owner_id": owner or self.app["owner"]["id"], "verification_level": 0,
                          "features": ["COMMUNITY"] if community else [], "explicit_content_filter": 0,
                          "default_message_notifications": 0, "roles": [
                              {"id": g, "name": "@everyone", "permissions": str(MEMBERS), "managed": False},
                              self.bot_role(rights)]}
        self.rules[g], self.invites[g] = [], []
        self.onboarding[g] = {"guild_id": g, "prompts": [], "default_channel_ids": [], "enabled": False, "mode": 0}
        if starter:
            self.add_channel(g, "general", parent=self.add_channel(g, "Text Channels", 4))
            self.add_channel(g, "General", 2, self.add_channel(g, "Voice Channels", 4))
        return g

    def bot_role(self, rights=HELPER) -> dict:
        return {"id": self.new_id(), "name": self.me["username"], "permissions": str(rights), "managed": True,
                "tags": {"bot_id": self.me["id"]}}

    def let_in_again(self, g: str, new_bot=False) -> None:
        """The bot was thrown out and came back, or another one came. The old role is gone, with all its rights."""
        old = self.guilds[g]["roles"][1]["id"]
        if new_bot:
            self.app = {**self.app, "id": self.new_id()}
            self.me = {**self.me, "id": self.app["id"]}
        self.guilds[g]["roles"][1] = self.bot_role()
        for channel in self.channels.values():
            channel["permission_overwrites"] = [row for row in channel["permission_overwrites"] if row["id"] != old]

    def show_the_bot(self, channel: str) -> None:
        """A person opens the settings of a channel and allows the bot's role to see it."""
        row = self.channels[channel]
        role = self.guilds[row["guild_id"]]["roles"][1]["id"]
        row["permission_overwrites"].append({"id": role, "type": 0, "allow": str(1 << 10 | 1 << 11), "deny": "0"})

    def add_role_by_hand(self, g: str, name: str, permissions=0) -> str:
        role = {"id": self.new_id(), "name": name, "permissions": str(permissions), "managed": False}
        self.guilds[g]["roles"].append(role)
        return role["id"]

    def add_channel(self, g: str, name: str, kind=0, parent=None, settings=(), **more) -> str:
        c = self.new_id()
        spot = sum(row["guild_id"] == g for row in self.channels.values())
        self.channels[c] = {"id": c, "guild_id": g, "name": name, "type": kind, "parent_id": parent, "topic": None,
                            "position": spot, "permission_overwrites": [dict(row) for row in settings], **more}
        self.messages[c] = []
        return c

    def say(self, channel: str, text: str, by="Robin", hours_ago=0.0, **more) -> str:
        """A message from a player."""
        at = self.now() - timedelta(hours=hours_ago)
        row = {"id": self.new_id(at), "channel_id": channel, "type": 0, "content": text, "components": [],
               "author": {"id": more.pop("author", str(900000000000000000 + sum(map(ord, by)))), "username": by.lower(),
                          "global_name": by}, "timestamp": at.isoformat(), **more}
        self.messages[channel].append(row)
        self.members.add(row["author"]["id"])
        return row["id"]

    def named(self, g: str, name: str) -> dict:
        return next(row for row in self.channels.values() if row["guild_id"] == g and row["name"] == name)

    def said(self, g: str, name: str) -> list:
        return self.messages[self.named(g, name)["id"]]

    def can(self, channel: dict, bit: str, bot=False, role="") -> bool:
        """What a normal member can really do in a channel, worked out the way Discord does it. Or the bot, or somebody
        with one role."""
        guild = self.guilds[channel["guild_id"]]
        roles = [row for row in guild["roles"] if row["id"] in (guild["id"], role) or (bot and row.get("tags"))]
        have = 0
        for row in roles:
            have |= int(row["permissions"])
        if have & 1 << BIT["ADMINISTRATOR"]:
            return True
        settings = {row["id"]: row for row in channel["permission_overwrites"]}
        for one in roles:  # @everyone comes first, a role of your own is stronger
            row = settings.get(one["id"], {})
            have = have & ~int(row.get("deny", 0)) | int(row.get("allow", 0))
        return bool(have & 1 << BIT["VIEW_CHANNEL"]) and bool(have & 1 << BIT[bit])

    def plan_trouble(self, route: str, reply, times=1) -> None:
        """The next requests on this route get this answer. None: it is done, but the answer gets lost on the way."""
        self.trouble += [(route, reply)] * times

    # ------------------------------------------------ requests
    def answer(self, method: str, path: str, query: dict, raw: bytes, headers):
        row = {"route": f"{method} {path}", "query": query, "auth": headers.get("Authorization"), "file": None,
               "agent": headers.get("User-Agent"), "reason": headers.get("X-Audit-Log-Reason"), "body": None}
        if "multipart" in (headers.get("Content-Type") or ""):
            edge = b"--" + headers["Content-Type"].split("boundary=")[1].encode()
            parts = [part.strip(b"\r\n").split(b"\r\n\r\n", 1) for part in raw.split(edge)[1:-1]]
            row["body"], row["file"] = json.loads(parts[0][1]), parts[1]
        elif raw:
            row["body"] = json.loads(raw)
        with self.lock:
            self.seen.append(row)
            if self.hook:
                self.hook(row)
            for spot, (route, reply) in enumerate(self.trouble):
                if re.search(route, row["route"]):
                    del self.trouble[spot]
                    if reply is None:
                        self.work_out(method, path, row)
                    return reply
            try:
                return self.work_out(method, path, row)
            except No as no:
                return no.reply

    def work_out(self, method, path, row):
        if path.startswith("roblox/"):
            return 200, {}, {"data": [{"id": int(row["query"]["universeIds"]), **self.roblox}]}
        need(row["auth"] == "Bot " + KEY, 401, 0, "401: Unauthorized")
        need(row["agent"] == AGENT, 403, 40333, "internal network error")
        for methods, shape, name in ROUTES:
            found = re.fullmatch(shape, path)
            if found and method in methods.split():
                need(not found.groups() or path.startswith("channels/") or found[1] in self.guilds, 404, 10004,
                     "Unknown Guild")
                result = getattr(self, name)(method, row, *found.groups())
                return (204, {}, None) if result is None else (200, {}, result)
        raise No(404, 0, "404: Not Found")

    def right(self, g: str, name: str) -> None:
        have = int(self.guilds[g]["roles"][1]["permissions"]) | MEMBERS
        need(have & (1 << BIT[name] | 8), 403, 50013, "Missing Permissions")

    def seen_channel(self, c: str, *rights: str) -> dict:
        need(c in self.channels, 404, 10003, "Unknown Channel")
        need(self.can(self.channels[c], "VIEW_CHANNEL", bot=True), 403, 50001, "Missing Access")
        for name in rights:
            need(self.can(self.channels[c], name, bot=True), 403, 50013, "Missing Permissions")
        return self.channels[c]

    def who(self, method, row):
        return self.me

    def servers(self, method, row):
        return [{"id": g["id"], "name": g["name"], "features": g["features"],
                 "permissions": str(MEMBERS | int(g["roles"][1]["permissions"]))} for g in self.guilds.values()]

    def application(self, method, row):
        if method == "PATCH":
            need(not row["body"]["flags"] & ~(1 << 13 | 1 << 15 | 1 << 19))
            self.app["flags"] = row["body"]["flags"]
        return self.app

    def server_info(self, method, row, g):
        if method == "PATCH":
            self.right(g, "MANAGE_GUILD")
            need("features" not in row["body"], 403, 50013, "Missing Permissions")
            self.guilds[g].update(row["body"])
        count = {"approximate_member_count": self.people} if row["query"].get("with_counts") == "true" else {}
        return {**self.guilds[g], **count}

    def add_role(self, method, row, g):
        self.right(g, "MANAGE_ROLES")
        self.guilds[g]["roles"].append({"id": self.new_id(), "managed": False, **row["body"]})
        return self.guilds[g]["roles"][-1]

    def edit_role(self, method, row, g, spot):
        """A bot can only give what it has itself. Taking away is fine."""
        self.right(g, "MANAGE_ROLES")
        role = next(one for one in self.guilds[g]["roles"] if one["id"] == spot)
        more = int(row["body"]["permissions"]) & ~int(role["permissions"])
        need(not more & ~int(self.guilds[g]["roles"][1]["permissions"]), 403, 50013, "Missing Permissions")
        role.update(row["body"])
        return role

    def fair(self, g, settings) -> None:
        """A bot can only set what it may do itself."""
        have = int(self.guilds[g]["roles"][1]["permissions"]) | MEMBERS
        for setting in settings:
            touched = int(setting.get("allow", 0)) | int(setting.get("deny", 0))
            need(not touched & ~have or have & 8, 403, 50013, "Missing Permissions")

    def channel_list(self, method, row, g):
        mine = [c for c in self.channels.values() if c["guild_id"] == g and c["type"] not in (10, 11, 12)]
        if method == "GET":
            return [c for c in mine if self.can(c, "VIEW_CHANNEL", bot=True)]
        self.right(g, "MANAGE_CHANNELS")
        if method == "PATCH":
            need(sum("parent_id" in move for move in row["body"]) < 2, 400, 40009, "One parent at a time")
            for move in row["body"]:
                self.channels[move["id"]].update(move)
            return None
        body = dict(row["body"])
        need(1 <= len(body["name"]) <= 100 and len(body.get("topic") or "") <= 1024 and body["type"] in (0, 2, 4))
        self.fair(g, body.get("permission_overwrites", []))
        return self.channels[self.add_channel(g, body["name"], body["type"], body.get("parent_id"),
                                              body.get("permission_overwrites", []), topic=body.get("topic"))]

    def one_channel(self, method, row, c):
        channel = self.seen_channel(c)
        if method == "PATCH":
            self.right(channel["guild_id"], "MANAGE_CHANNELS")
            need(len(row["body"].get("topic") or "") <= 1024)
            channel.update(row["body"])
        return channel

    def setting(self, method, row, c, target):
        channel = self.seen_channel(c)
        self.right(channel["guild_id"], "MANAGE_ROLES")
        self.fair(channel["guild_id"], [row["body"]])
        kept = [old for old in channel["permission_overwrites"] if old["id"] != target]
        channel["permission_overwrites"] = kept + [{"id": target, "allow": "0", "deny": "0", **row["body"]}]

    def active_threads(self, method, row, g):
        return {"threads": [c for c in self.channels.values() if c["guild_id"] == g and c["type"] == 11
                            and not c.get("archived")], "members": []}

    def old_threads(self, method, row, c):
        self.seen_channel(c, "READ_MESSAGE_HISTORY")
        return {"threads": [t for t in self.channels.values() if t["parent_id"] == c and t.get("archived")],
                "members": [], "has_more": False}
