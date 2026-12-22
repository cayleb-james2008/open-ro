"""The word filters. Discord runs them by itself, day and night, also when this computer is off."""

from __future__ import annotations

from .plan import LISTS, STOPS

TELL_TEAM, BLOCK, TIME_OUT = 2, 1, 3
MOST_WORD_FILTERS = 6  # Discord allows no more, and one of every other kind
BY_HAND = "A person can do that: Server Settings, AutoMod."


def place(b) -> None:
    if "alerts" in b.hidden:
        b.open.append("The filters stay as they are until the bot can see #alerts, because that is where they report.")
        return
    there = b.gate.get(f"{b.server.here}/auto-moderation/rules")
    for rule in b.plan["filters"]:
        b.attempt(f"filter {rule['name']}", lambda rule=rule: _place(b, rule, there))


def _place(b, rule: dict, there: list) -> None:
    name, kind, known = rule["name"], STOPS[rule["stops"]], b.state["filters"].get(rule["name"])
    want = {"trigger_metadata": _about(b, rule, kind), "actions": _then(b, rule)}
    if not want["actions"]:
        b.notes.append(f"The filter {name} only tells the team, and there is no #alerts to tell it in.")
        return
    row = next((row for row in there if known and row["id"] == known["id"]), None)
    if row and known["sent"] == want:
        return
    mine = bool(row) and row.get("creator_id") == b.server.me["id"]
    if row and mine:
        b.make(f"filter {name}, as it is in the list now", "PATCH",
               f"{b.server.here}/auto-moderation/rules/{row['id']}", _changed(row, known["sent"], want))
    elif row:
        b.notes.append(f"The filter {name} was made by somebody else, so it does not change with the list. {BY_HAND}")
    else:
        row = next((row for row in there if row["name"] == name or kind != 1 and row["trigger_type"] == kind), None)
        if not row and b.taken_away(f"The filter {name}", known):
            return
        if not row and kind == 1 and sum(one["trigger_type"] == 1 for one in there) >= MOST_WORD_FILTERS:
            b.notes.append(f"There is no room for the filter {name}: the server has {MOST_WORD_FILTERS} word filters, "
                           f"and Discord allows no more. Its words can go into one of those. {BY_HAND}")
            return
        if row and row.get("creator_id") != b.server.me["id"]:
            b.notes.append(f"The server has its own filter against {rule['stops']}, so that one stays as it is"
                           + ("." if row["enabled"] else f", but it is switched off. Turn it on? {BY_HAND}"))
        if not row:
            row = b.make(f"filter {name}", "POST", f"{b.server.here}/auto-moderation/rules", {
                "name": name, "event_type": 1, "trigger_type": kind, "enabled": True, **want})
            there.append({"name": name, "trigger_type": kind, "creator_id": b.server.me["id"], **row})
    b.state["filters"][name] = {"id": row["id"], "sent": want}
    b.save()


def _changed(row: dict, sent: dict, want: dict) -> dict:
    """Only what is new in the list since the last time. What a person changed in the filter by hand stays."""
    body = {}
    if want["trigger_metadata"] != sent["trigger_metadata"]:
        body["trigger_metadata"] = {part: _merged(row["trigger_metadata"].get(part), sent["trigger_metadata"].get(part),
                                                  value) for part, value in want["trigger_metadata"].items()}
    if want["actions"] != sent["actions"]:
        body["actions"] = want["actions"]
    return body


def _merged(now, sent, want):
    if want == sent:
        return want if now is None else now
    if not isinstance(want, list):
        return want
    now, sent = now or [], sent or []
    return [one for one in want if one in now or one not in sent] + [one for one in now if one not in sent + want]


def _about(b, rule: dict, kind: int) -> dict:
    if kind == STOPS["pings"]:
        return {"mention_total_limit": rule.get("most", 5), "mention_raid_protection_enabled": True}
    if kind == STOPS["bad words"]:
        return {"presets": sorted(LISTS[name] for name in rule["lists"]), "allow_list": rule.get("allow", [])}
    if kind == STOPS["spam"]:
        return {}
    words, code = rule.get("words", []), b.server.link.get("invite", "").rsplit("/", 1)[-1]
    about_links = code and any("discord" in word for word in words)  # the link of this server may be shared in it
    own = [f"*discord.gg/{code}*", f"*discord.com/invite/{code}*"] if about_links else []
    return {"keyword_filter": words, "regex_patterns": rule.get("patterns", []),
            "allow_list": rule.get("allow", []) + own}


def _then(b, rule: dict) -> list:
    """Block it, tell the team, and for the worst ones a short time-out. `alert_only` only tells the team."""
    steps = [] if rule.get("alert_only") else \
        [{"type": BLOCK, "metadata": {"custom_message": rule["say"]} if rule.get("say") else {}}]
    if b.ids.get("alerts"):
        steps.append({"type": TELL_TEAM, "metadata": {"channel_id": b.ids["alerts"]}})
    if rule.get("timeout_minutes"):
        steps.append({"type": TIME_OUT, "metadata": {"duration_seconds": rule["timeout_minutes"] * 60}})
    return steps
