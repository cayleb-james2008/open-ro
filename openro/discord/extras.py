"""How people get in, and what they are asked: the invite link and the questions for new members."""

from __future__ import annotations

from .guard import FOREVER, VIEW


def invite(b) -> None:
    """One link that never runs out, made by the bot itself. A link somebody else made can hand out a role, or only be
    for a few people, and Discord does not always say so."""
    known, b.server.link["invite"] = b.state.get("invite", ""), ""  # a link that is gone is never given to anyone
    if b.plan.get("invite") is not True:
        return
    rows = b.gate.get(f"{b.server.here}/invites")
    code = next((row["code"] for row in rows if row["code"] == known or _ours(b, row)), None)
    if not code:
        if b.taken_away("The invite link (invite)", known):
            return
        door = next((spot for spot in b.ids.values() if "@everyone" in b.server.can(spot, VIEW)), None)
        if not door:
            return
        code = b.make("an invite link that never runs out", "POST", f"channels/{door}/invites", FOREVER).get("code", "")
    b.state["invite"], b.server.link["invite"] = code, f"https://discord.gg/{code}"
    b.save()


def _ours(b, row: dict) -> bool:
    return (row.get("inviter") or {}).get("id") == b.server.me["id"] and row.get("max_age") == row.get("max_uses") == 0


# ---------------------------------------------------------------- questions for new members

def welcome(b) -> None:
    """New members pick their own pings. That needs a Community server, and only a person can turn Community on."""
    if not b.server.community or not b.pings:
        return
    now, had = b.gate.get(f"{b.server.here}/onboarding"), b.state["pings"]
    if now["prompts"] and not now["enabled"] and not had:
        b.asks.append("The server has questions for new members that somebody switched off, so nobody can pick pings. "
                      "Shall they go on again? A person does that: Server Settings, Onboarding. If they do not want "
                      "that: make the list of pings in server.json empty.")
        return
    asked = {role for prompt in now["prompts"] for option in prompt["options"] for role in option["role_ids"]}
    there = now["enabled"] and bool(asked & set(had.values()))
    if had and not there and b.taken_away("The question for new members (ping_question)", had):
        return
    missing = [ping for ping in b.plan["pings"] if b.pings.get(ping["name"], "") not in asked | {""} and not (
        there and b.taken_away(f"The ping {ping['name']} in the question for new members", had.get(ping["name"])))]
    seen = b.state.setdefault("start", [])
    start = [spot for spot in now["default_channel_ids"] if spot in b.server.channels]
    more = [spot for spot in _open(b, now["enabled"]) if spot not in start + seen]
    if missing or more or not now["enabled"]:
        b.make("new members can pick their pings", "PUT", f"{b.server.here}/onboarding", {
            "prompts": _prompts(b, now["prompts"], missing), "enabled": True, "mode": now.get("mode", 0),
            "default_channel_ids": start + more})
    b.state["pings"] = {name: role for name, role in b.pings.items() if role in asked or any(
        ping["name"] == name for ping in missing)}
    b.state["start"] = list(dict.fromkeys(seen + start + more))
    b.save()


def _open(b, chosen: bool) -> list:
    """The channels a new member starts with. If somebody chose them before, only ours are added. If not, new members
    saw everything until now, so that stays."""
    rows = b.ids.values() if chosen else [row["id"] for row in b.server.channels.values() if row["type"] in (0, 5, 15)]
    return [spot for spot in rows if "@everyone" in b.server.can(spot, VIEW)]


def _prompts(b, prompts: list, missing: list) -> list:
    """The questions that are there, and ours. Discord answers with one shape and takes another."""
    questions = [_kept(prompt) for prompt in prompts]
    # Numbers of our own, as is known to work. Discord gives its own ones, which are kept from then on.
    options = [{"id": str(number), "title": ping["name"], "description": ping.get("about", ""),
                "role_ids": [b.pings[ping["name"]]], "channel_ids": []}
               for number, ping in enumerate(b.plan["pings"], 2) if ping in missing]
    ours = next((prompt for prompt in questions if any(set(option["role_ids"]) & set(b.pings.values())
                                                       for option in prompt["options"])), None)
    if ours:
        ours["options"] += options
    elif options:  # Discord wants a number here even for a new question, and replaces it
        questions.append({"id": "1", "type": 0, "title": b.plan["ping_question"],
                          "single_select": False, "required": False, "in_onboarding": True, "options": options})
    return questions


def _kept(prompt: dict) -> dict:
    options = []
    for option in prompt["options"]:
        emoji = option.get("emoji") or {}
        options.append({**{key: value for key, value in option.items() if key != "emoji"}, "emoji_id": emoji.get("id"),
                        "emoji_name": emoji.get("name"), "emoji_animated": bool(emoji.get("animated"))})
    return {**prompt, "options": options}
