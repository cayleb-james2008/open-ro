"""The part of the stand-in Discord that is about people: messages, invites, time-outs and the welcome questions."""

from __future__ import annotations

import re
from datetime import datetime, timedelta


class No(Exception):
    def __init__(self, status: int, code: int, message: str, errors=None):
        self.reply = (status, {}, {"code": code, "message": message, **({"errors": errors} if errors else {})})


def need(fine, status=400, code=50035, message="Invalid Form Body", errors=None) -> None:
    if not fine:
        raise No(status, code, message, errors)


def texts(value) -> list:
    """Every text inside cards within cards."""
    if isinstance(value, dict):
        return [text for key, part in value.items() for text in ([part] if key == "content" else texts(part))]
    return [text for part in value for text in texts(part)] if isinstance(value, list) else []


class People:
    def chat(self, method, row, c):
        channel = self.seen_channel(c)
        if method == "GET":
            return self.newest(channel, row["query"])
        need(channel["type"] in (0, 5, 11), 400, 50008, "Cannot send messages in a non-text channel")
        self.seen_channel(c, "SEND_MESSAGES_IN_THREADS" if channel["type"] == 11 else "SEND_MESSAGES",
                          *(["ATTACH_FILES"] if row["file"] else []))
        body, to = row["body"], row["body"].get("message_reference")
        need(body.get("content") or body.get("components") or row["file"], 400, 50006, "Cannot send an empty message")
        need(not to or any(one["id"] == to["message_id"] for one in self.messages[c]), errors={
            "message_reference": {"_errors": [{"code": "REPLIES_UNKNOWN_MESSAGE", "message": "Unknown message"}]}})
        message = {"id": self.new_id(), "channel_id": c, "type": 19 if to else 0, "author": self.me, "content": "",
                   "components": [], "timestamp": self.now().isoformat(), **({"message_reference": to} if to else {}),
                   "attachments": [{"id": "0"}] if row["file"] else []}
        self.fill(message, body)
        self.messages[c].append(message)
        return message

    def fill(self, message, body) -> None:
        """Works out who really gets a ping, with Discord's own (unsafe) default when nothing is said about it."""
        asked = body.get("allowed_mentions", {"parse": ["users", "roles", "everyone"]})
        need(not ("roles" in asked and "roles" in asked["parse"]))
        cards = bool(body.get("flags", 0) & 1 << 15)
        need(not (cards and body.get("content")) and len(body.get("content", "")) <= 2000)
        said = body.get("content", "") + "\n".join(texts(body.get("components", [])))
        need(len(said) <= 4000)
        message.update({key: body[key] for key in ("content", "components", "flags") if key in body})
        message["mention_everyone"] = "everyone" in asked["parse"] and bool(re.search("@(everyone|here)", said))
        channel = self.channels[message["channel_id"]]
        may = {role["id"] for role in self.guilds[channel["guild_id"]]["roles"] if role.get("mentionable")}
        message["mention_roles"] = [role for role in re.findall(r"<@&(\d+)>", said)
                                    if (role in asked.get("roles", []) or "roles" in asked["parse"])
                                    and (role in may or self.can(channel, "MENTION_EVERYONE", bot=True))]

    def newest(self, channel, query):
        limit = int(query.get("limit", 50))
        need(1 <= limit <= 100 and not set(query) - {"limit", "before"})
        if not self.can(channel, "READ_MESSAGE_HISTORY", bot=True):
            return []
        rows = sorted(self.messages[channel["id"]], key=lambda row: int(row["id"]), reverse=True)
        rows = [row for row in rows if int(row["id"]) < int(query.get("before", 1 << 63))]
        return [self.shown(row) for row in rows[:limit]]

    def shown(self, message):
        """Text from people stays hidden until the bot is allowed to read it. Its own text it always sees."""
        if message["author"]["id"] == self.me["id"] or self.app["flags"] & (1 << 18 | 1 << 19):
            return message
        return {**message, "content": "", "components": [], "attachments": []}

    def one_message(self, method, row, c, m):
        self.seen_channel(c)
        message = next((found for found in self.messages[c] if found["id"] == m), None)
        need(message, 404, 10008, "Unknown Message")
        mine = message["author"]["id"] == self.me["id"]
        if method == "PATCH":
            need(mine, 403, 50005, "Cannot edit a message authored by another user")
            self.fill(message, row["body"])
        if method == "DELETE":
            if not mine:
                self.seen_channel(c, "MANAGE_MESSAGES")
            self.messages[c].remove(message)
            return None
        return self.shown(message)

    def member(self, method, row, g, user):
        self.right(g, "MODERATE_MEMBERS")
        need(set(row["body"]) == {"communication_disabled_until"})
        need(user != self.guilds[g]["owner_id"], 403, 50013, "Missing Permissions")
        need(user in self.members, 404, 10007, "Unknown Member")
        until = row["body"]["communication_disabled_until"]
        need(until is None or datetime.fromisoformat(until) - self.now() <= timedelta(days=28))
        self.timeouts[user] = until
        return {"user": {"id": user}, "communication_disabled_until": until}

    def add_invite(self, method, row, c):
        channel = self.seen_channel(c, "CREATE_INSTANT_INVITE")
        invites = self.invites[channel["guild_id"]]
        invites.append({"code": f"skyhop{len(invites) + 1}", "type": 0, "channel": {"id": c}, "inviter": self.me,
                        "max_age": 86400, "max_uses": 0, "temporary": False, **row["body"]})
        return invites[-1]

    def invite_list(self, method, row, g):
        self.right(g, "MANAGE_GUILD")
        return self.invites[g]

    def welcome(self, method, row, g):
        """Onboarding: only on a Community server, with 7 channels for everyone and 5 of them to talk in."""
        if method == "GET":
            return self.onboarding[g]
        self.right(g, "MANAGE_GUILD")
        self.right(g, "MANAGE_ROLES")
        body = row["body"]
        shown = [self.channels[c] for c in body["default_channel_ids"]]
        talk = sum(self.can(c, "SEND_MESSAGES") for c in shown)
        enough = len(shown) >= 7 and talk >= 5 and all(self.can(c, "VIEW_CHANNEL") for c in shown)
        need(not body["enabled"] or enough and "COMMUNITY" in self.guilds[g]["features"], 400, 350000,
             "Cannot enable onboarding, requirements are not met")
        prompts = []
        for prompt in body["prompts"]:
            need(prompt.get("id") and 1 <= len(prompt["title"]) <= 100 and prompt["options"])
            options = []
            for option in prompt["options"]:
                need("emoji" not in option and (option["role_ids"] or option["channel_ids"]))
                need(len(option["title"]) <= 50 and len(option.get("description") or "") <= 100)
                emoji = {"id": option.get("emoji_id"), "name": option.get("emoji_name"),
                         "animated": option.get("emoji_animated", False)}
                kept = {key: value for key, value in option.items() if not key.startswith("emoji_")}
                options.append({"id": self.new_id(), **kept, "emoji": emoji})
            prompts.append({**prompt, "options": options})
        self.onboarding[g].update(body, prompts=prompts)
        return self.onboarding[g]

    def filters(self, method, row, g):
        """AutoMod: at most 6 word rules and one of every other kind."""
        self.right(g, "MANAGE_GUILD")
        if method == "GET":
            return self.rules[g]
        kind, most = row["body"]["trigger_type"], {1: 6, 3: 1, 4: 1, 5: 1}
        need(sum(rule["trigger_type"] == kind for rule in self.rules[g]) < most[kind], errors={
            "trigger_type": {"_errors": [{"code": "MAX", "message": "Too many rules of this kind"}]}})
        self.fine_filter(kind, row["body"])
        self.rules[g].append({"id": self.new_id(), "creator_id": self.me["id"], "enabled": False, **row["body"]})
        return self.rules[g][-1]

    def one_filter(self, method, row, g, spot):
        self.right(g, "MANAGE_GUILD")
        rule = next((rule for rule in self.rules[g] if rule["id"] == spot), None)
        need(rule, 404, 10066, "Unknown Auto Moderation Rule")
        self.fine_filter(rule["trigger_type"], {**rule, **row["body"]})
        rule.update(row["body"])
        return rule

    def fine_filter(self, kind, body) -> None:
        about = body.get("trigger_metadata", {})
        for part, most, longest in (("keyword_filter", 1000, 60), ("allow_list", 100 if kind == 1 else 1000, 60),
                                    ("regex_patterns", 10, 260)):
            words = about.get(part, [])
            wrong = [str(spot) for spot, word in enumerate(words) if len(word) > longest]
            need(len(words) <= most and not wrong, errors={"trigger_metadata": {part: {wrong[0] if wrong else "x": {
                "_errors": [{"code": "BASE_TYPE_MAX_LENGTH", "message": f"Must be {longest} or fewer in length."}]}}}})
        for action in body["actions"]:
            extra = action.get("metadata", {})
            need(action["type"] != 3 or kind in (1, 5) and extra["duration_seconds"] <= 2419200)
            need(action["type"] != 2 or extra["channel_id"] in self.channels)
            need(len(extra.get("custom_message") or "") <= 150)
