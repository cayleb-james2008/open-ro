#!/usr/bin/env python3
"""Discord server blueprint validator, state renderer, and fail-closed provisioner (Open-Ro).

Validates a game's `discord-server-blueprint.json` before any outward Discord action:
  - Unique channel names across all categories (case-insensitive, stripped of '#').
  - Opt-in ping roles only: fails hard if any role, ping target, or post body uses
    `@everyone` or `@here`.
  - Required seed posts present and non-empty: `welcome`, `rules`, `faq`, `codes`,
    and `launch` (with channel references verified against the blueprint).
  - Permanent invite schema check: rejects expiring widget invites (`max_age > 0`,
    `is_widget: true`, `source: "widget"`, or non-null `expires_at` timestamps).
  - Renders/updates `playbook/state/<game>.md` Discord mapping table (`--state-out`).
  - `--apply` requires an explicit `--token-env <ENV_VAR_NAME>` (never a raw token
    argument), fails closed if unset, and never prints or writes any secret value.

Usage:
  python3 scripts/discord_server_provision.py --dry-run \
      --blueprint docs/launch/discord-server-blueprint.json \
      --state-out playbook/state/my-game.md --json
  python3 scripts/discord_server_provision.py --apply \
      --blueprint docs/launch/discord-server-blueprint.json \
      --token-env DISCORD_BOT_TOKEN --json
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

REQUIRED_POST_KINDS = ("welcome", "rules", "faq", "codes", "launch")
FORBIDDEN_PING_RE = re.compile(r"@(?:everyone|here)\b", re.IGNORECASE)
INVITE_URL_RE = re.compile(r"^https://(?:discord\.gg|discord\.com/invite)/[A-Za-z0-9_-]+/?$")
DISCORD_API_BASE = "https://discord.com/api/v10"


def _slugify_channel(raw: str) -> str:
    s = raw.strip().lstrip("#").lower()
    # Strip leading non-ascii/emoji decorators while keeping core channel slug
    s = re.sub(r"^[^\w-]+", "", s)
    s = re.sub(r"\s+", "-", s)
    return s.strip("-")


def _normalize_categories(data: dict[str, Any]) -> tuple[list[dict[str, Any]], list[str]]:
    problems: list[str] = []
    categories: list[dict[str, Any]] = []

    raw_cats = data.get("categories")
    if isinstance(raw_cats, list) and raw_cats:
        for idx, cat in enumerate(raw_cats):
            if not isinstance(cat, dict):
                problems.append(f"categories[{idx}] must be an object")
                continue
            cname = str(cat.get("name") or "").strip()
            if not cname:
                problems.append(f"categories[{idx}] is missing 'name'")
                cname = f"category_{idx}"
            raw_chans = cat.get("channels")
            if not isinstance(raw_chans, list) or not raw_chans:
                problems.append(f"category {cname!r} has no channels")
                raw_chans = []
            chans: list[dict[str, Any]] = []
            for cidx, ch in enumerate(raw_chans):
                if isinstance(ch, str):
                    chans.append({"name": ch.strip(), "type": "text", "topic": "", "read_only": False})
                elif isinstance(ch, dict):
                    ch_name = str(ch.get("name") or "").strip()
                    if not ch_name:
                        problems.append(f"category {cname!r} channel[{cidx}] missing 'name'")
                        continue
                    chans.append(
                        {
                            "name": ch_name,
                            "type": str(ch.get("type") or "text").lower(),
                            "topic": str(ch.get("topic") or "").strip(),
                            "read_only": bool(ch.get("read_only", False)),
                        }
                    )
                else:
                    problems.append(f"category {cname!r} channel[{cidx}] must be string or object")
            categories.append({"name": cname, "channels": chans})
    elif isinstance(data.get("channels"), list) and data["channels"]:
        chans = []
        for ch in data["channels"]:
            if isinstance(ch, str):
                chans.append({"name": ch.strip(), "type": "text", "topic": "", "read_only": False})
            elif isinstance(ch, dict) and ch.get("name"):
                chans.append(
                    {
                        "name": str(ch["name"]).strip(),
                        "type": str(ch.get("type") or "text").lower(),
                        "topic": str(ch.get("topic") or "").strip(),
                        "read_only": bool(ch.get("read_only", False)),
                    }
                )
        categories.append({"name": "General", "channels": chans})
    else:
        problems.append("blueprint must define at least one category with channels")

    return categories, problems


def _normalize_roles(data: dict[str, Any]) -> tuple[list[dict[str, Any]], list[str]]:
    problems: list[str] = []
    roles: list[dict[str, Any]] = []

    raw_roles = data.get("roles")
    raw_pings = data.get("ping_roles") or data.get("opt_in_roles")

    combined: list[tuple[Any, bool]] = []
    if isinstance(raw_roles, list):
        combined.extend((r, False) for r in raw_roles)
    if isinstance(raw_pings, list):
        combined.extend((r, True) for r in raw_pings)

    seen_names: set[str] = set()
    for item, from_ping_list in combined:
        if isinstance(item, str):
            name = item.strip()
            role = {
                "name": name,
                "opt_in": True if from_ping_list else True,
                "is_ping_role": from_ping_list or ("ping" in name.lower()),
                "mentionable": False,
                "color": None,
            }
        elif isinstance(item, dict):
            name = str(item.get("name") or "").strip()
            kind = str(item.get("kind") or item.get("type") or "").lower()
            is_ping = bool(
                from_ping_list
                or item.get("is_ping_role")
                or item.get("ping")
                or kind in ("ping", "opt-in", "opt_in")
                or "ping" in name.lower()
            )
            opt_in = bool(item.get("opt_in", True if (from_ping_list or kind in ("opt-in", "opt_in")) else (not kind in ("staff", "admin", "mod", "bot"))))
            role = {
                "name": name,
                "opt_in": opt_in,
                "is_ping_role": is_ping,
                "mentionable": bool(item.get("mentionable", False)),
                "color": item.get("color"),
                "kind": kind or ("opt-in" if opt_in else "staff"),
            }
        else:
            problems.append(f"invalid role entry: {item!r}")
            continue

        if not role["name"]:
            problems.append("role entry has empty name")
            continue
        if FORBIDDEN_PING_RE.search(role["name"]) or role["name"].lower() in ("everyone", "here"):
            problems.append(f"FORBIDDEN_MASS_PING: role {role['name']!r} uses @everyone/@here")
            continue
        if role["is_ping_role"] and not role["opt_in"]:
            problems.append(f"ping role {role['name']!r} must be opt-in (opt_in: true)")
        key = role["name"].lower()
        if key not in seen_names:
            seen_names.add(key)
            roles.append(role)

    opt_in_roles = [r for r in roles if r["opt_in"]]
    if not opt_in_roles:
        problems.append("blueprint must define at least one opt-in ping role (never @everyone/@here)")

    return roles, problems


def _normalize_posts(data: dict[str, Any]) -> tuple[list[dict[str, Any]], list[str]]:
    problems: list[str] = []
    posts: list[dict[str, Any]] = []
    raw = data.get("posts") or data.get("seed_posts") or data.get("initial_posts") or data.get("messages")

    if isinstance(raw, dict):
        for key, val in raw.items():
            if isinstance(val, str):
                posts.append({"id": str(key).lower(), "channel": str(key).lower(), "title": str(key), "body": val.strip()})
            elif isinstance(val, dict):
                body = str(val.get("body") or val.get("content") or val.get("text") or "").strip()
                posts.append(
                    {
                        "id": str(val.get("id") or val.get("kind") or key).lower(),
                        "channel": str(val.get("channel") or key).strip(),
                        "title": str(val.get("title") or key).strip(),
                        "body": body,
                        "ping_role": val.get("ping_role"),
                    }
                )
            else:
                problems.append(f"post {key!r} has invalid type")
    elif isinstance(raw, list):
        for idx, item in enumerate(raw):
            if not isinstance(item, dict):
                problems.append(f"posts[{idx}] must be an object")
                continue
            body = str(item.get("body") or item.get("content") or item.get("text") or "").strip()
            pid = str(item.get("id") or item.get("kind") or item.get("type") or item.get("channel") or f"post_{idx}").lower()
            posts.append(
                {
                    "id": pid,
                    "channel": str(item.get("channel") or "").strip(),
                    "title": str(item.get("title") or pid).strip(),
                    "body": body,
                    "ping_role": item.get("ping_role"),
                }
            )
    else:
        problems.append("blueprint must define 'posts' (welcome, rules, faq, codes, launch)")

    return posts, problems


def _validate_invite(data: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    problems: list[str] = []
    raw = data.get("permanent_invite")
    if raw is None:
        raw = data.get("invite")

    info: dict[str, Any] = {
        "url": None,
        "status": "NEEDS-OWNER",
        "max_age": 0,
        "max_uses": 0,
        "expires_at": None,
        "is_permanent": True,
    }
    if raw is None or raw == "":
        return info, problems

    if isinstance(raw, str):
        val = raw.strip()
        if val.upper() in ("PENDING", "TBD", "NEEDS-OWNER", "NONE"):
            info["status"] = val.upper()
            return info, problems
        if not INVITE_URL_RE.match(val):
            problems.append(f"invalid invite URL format: {val!r}")
        info["url"] = val
        info["status"] = "configured"
        return info, problems

    if isinstance(raw, dict):
        url = str(raw.get("url") or "").strip()
        if url and url.upper() not in ("PENDING", "TBD", "NEEDS-OWNER", "NONE"):
            if not INVITE_URL_RE.match(url):
                problems.append(f"invalid permanent invite URL: {url!r}")
            info["url"] = url
            info["status"] = "configured"
        elif url:
            info["status"] = url.upper()

        source = str(raw.get("source") or "").lower()
        if raw.get("is_widget") is True or source == "widget":
            problems.append("widget invites expire in ~24h and are forbidden as permanent invites")
            info["is_permanent"] = False

        max_age = raw.get("max_age", 0)
        if isinstance(max_age, (int, float)) and max_age != 0:
            problems.append(f"permanent invite must have max_age == 0 (never expires), got {max_age}")
            info["is_permanent"] = False
        info["max_age"] = int(max_age) if isinstance(max_age, (int, float)) else 0

        max_uses = raw.get("max_uses", 0)
        if isinstance(max_uses, (int, float)) and max_uses < 0:
            problems.append(f"invite max_uses must be >= 0 (0 = unlimited), got {max_uses}")
        info["max_uses"] = int(max_uses) if isinstance(max_uses, (int, float)) else 0

        expires_at = raw.get("expires_at")
        if expires_at not in (None, "", "never", "NEVER"):
            problems.append(f"permanent invite cannot have an expiration timestamp ({expires_at!r})")
            info["is_permanent"] = False
        info["expires_at"] = expires_at
        if raw.get("is_permanent") is False:
            problems.append("invite explicitly marked is_permanent=false")
            info["is_permanent"] = False
        return info, problems

    problems.append(f"invalid invite field type: {type(raw).__name__}")
    return info, problems


def validate_blueprint(data: dict[str, Any]) -> dict[str, Any]:
    """Validate a Discord server blueprint dict and return normalized summary + problems."""
    problems: list[str] = []
    if not isinstance(data, dict):
        return {"ok": False, "problems": ["blueprint JSON root must be an object"]}

    game_name = str(data.get("game_name") or data.get("game") or data.get("server_name") or data.get("name") or "").strip()
    server_name = str(data.get("server_name") or data.get("name") or game_name).strip()
    if not game_name:
        problems.append("blueprint missing 'game_name' / 'server_name'")

    guild_id = data.get("guild_id")
    guild_id_str = str(guild_id).strip() if guild_id not in (None, "") else None
    bot_info = data.get("bot") or {}
    if isinstance(bot_info, str):
        bot_name = bot_info
    elif isinstance(bot_info, dict):
        bot_name = str(bot_info.get("name") or bot_info.get("alias") or "not connected")
    else:
        bot_name = "not connected"

    categories, cat_probs = _normalize_categories(data)
    problems.extend(cat_probs)

    # Check channel name uniqueness across all categories
    seen_channels: dict[str, str] = {}
    all_channel_slugs: set[str] = set()
    total_channels = 0
    for cat in categories:
        for ch in cat["channels"]:
            total_channels += 1
            slug = _slugify_channel(ch["name"])
            ch["slug"] = slug
            if not slug:
                problems.append(f"channel {ch['name']!r} in category {cat['name']!r} has empty slug")
                continue
            if slug in seen_channels:
                problems.append(
                    f"duplicate channel name #{slug} (in both {seen_channels[slug]!r} and {cat['name']!r})"
                )
            else:
                seen_channels[slug] = cat["name"]
                all_channel_slugs.add(slug)

    roles, role_probs = _normalize_roles(data)
    problems.extend(role_probs)

    posts, post_probs = _normalize_posts(data)
    problems.extend(post_probs)

    # Verify required seed posts + forbid @everyone/@here in any post
    matched_kinds: set[str] = set()
    for p in posts:
        haystack = f"{p['id']} {p['channel']} {p['title']}".lower()
        for kind in REQUIRED_POST_KINDS:
            if kind in haystack:
                matched_kinds.add(kind)
        if not p["body"]:
            problems.append(f"post {p['id']!r} has empty body")
        if FORBIDDEN_PING_RE.search(p["body"]) or FORBIDDEN_PING_RE.search(p["title"]):
            problems.append(f"FORBIDDEN_MASS_PING: post {p['id']!r} contains @everyone or @here")
        ping_role = p.get("ping_role")
        if isinstance(ping_role, str) and FORBIDDEN_PING_RE.search(ping_role):
            problems.append(f"FORBIDDEN_MASS_PING: post {p['id']!r} targets {ping_role!r}")
        if p["channel"]:
            ch_slug = _slugify_channel(p["channel"])
            if all_channel_slugs and ch_slug not in all_channel_slugs:
                problems.append(f"post {p['id']!r} references unknown channel #{ch_slug}")

    missing_posts = [k for k in REQUIRED_POST_KINDS if k not in matched_kinds]
    if missing_posts:
        problems.append(f"missing required seed post(s): {', '.join(missing_posts)}")

    invite_info, invite_probs = _validate_invite(data)
    problems.extend(invite_probs)

    # Check raw blueprint text for any accidental token leaks
    raw_dump = json.dumps(data)
    if re.search(r"fgmcp_|ropilot_secret|MT[A-Za-z0-9_-]{22,}\.[A-Za-z0-9_-]{6}\.[A-Za-z0-9_-]{25,}", raw_dump):
        problems.append("blueprint contains a token-like secret string; never store tokens in blueprints")

    return {
        "ok": len(problems) == 0,
        "game_name": game_name,
        "server_name": server_name,
        "guild_id": guild_id_str,
        "bot": bot_name,
        "category_count": len(categories),
        "channel_count": total_channels,
        "categories": categories,
        "roles": roles,
        "opt_in_roles": [r["name"] for r in roles if r["opt_in"]],
        "posts": [{"id": p["id"], "channel": p["channel"], "title": p["title"], "length": len(p["body"])} for p in posts],
        "matched_post_kinds": sorted(matched_kinds),
        "invite": invite_info,
        "problems": problems,
    }


def render_state_markdown(summary: dict[str, Any], *, today: str | None = None) -> str:
    """Render an Obsidian/GitHub-valid state/<game>.md Discord section table."""
    date_str = today or dt.date.today().isoformat()
    guild = summary.get("guild_id") or "PENDING (NEEDS-OWNER)"
    inv = summary.get("invite") or {}
    inv_display = inv.get("url") or f"{inv.get('status', 'NEEDS-OWNER')} (expires: never)"
    if inv.get("url"):
        inv_display = f"{inv['url']} (expires: never)"

    all_channels = [f"#{ch['slug']}" for cat in summary.get("categories", []) for ch in cat["channels"]]
    opt_roles = ", ".join(summary.get("opt_in_roles", [])) or "none"

    lines = [
        "---",
        "type: state",
        "status: active",
        f"updated: {date_str}",
        "---",
        "",
        f"# {summary.get('game_name') or 'Game'}",
        "",
        "## Discord Mapping",
        "",
        f"- Server: {summary.get('server_name') or summary.get('game_name')} (`{guild}`)",
        f"- Permanent invite: {inv_display}",
        f"- Channels ({len(all_channels)}): {', '.join(all_channels)}",
        f"- Ping roles (opt-in only, never `@everyone`/`@here`): {opt_roles}",
        f"- Bot: {summary.get('bot') or 'not connected'}",
        "",
        "| Category | Channel | Type | Read-Only | Topic |",
        "| --- | --- | --- | --- | --- |",
    ]
    for cat in summary.get("categories", []):
        for ch in cat["channels"]:
            ro = "yes" if ch.get("read_only") else "no"
            topic = (ch.get("topic") or "").replace("|", "\\|")
            lines.append(f"| {cat['name']} | `#{ch['slug']}` | {ch['type']} | {ro} | {topic} |")

    lines.extend(
        [
            "",
            "| Seed Post | Channel | Length |",
            "| --- | --- | --- |",
        ]
    )
    for p in summary.get("posts", []):
        lines.append(f"| `{p['id']}` | `#{_slugify_channel(p['channel'])}` | {p['length']} chars |")
    lines.append("")
    return "\n".join(lines)


def write_state_file(state_path: Path, summary: dict[str, Any]) -> None:
    """Write or update `state/<game>.md` preserving existing top-level sections if present."""
    rendered = render_state_markdown(summary)
    state_path.parent.mkdir(parents=True, exist_ok=True)
    if not state_path.is_file():
        state_path.write_text(rendered, encoding="utf-8")
        return

    existing = state_path.read_text(encoding="utf-8", errors="replace")
    marker = "## Discord Mapping"
    section_body = rendered[rendered.index(marker) :]
    if marker in existing:
        head = existing[: existing.index(marker)].rstrip()
        state_path.write_text(head + "\n\n" + section_body, encoding="utf-8")
    else:
        state_path.write_text(existing.rstrip() + "\n\n" + section_body, encoding="utf-8")


def _discord_api_call(method: str, endpoint: str, token: str, payload: dict[str, Any] | None = None) -> Any:
    url = f"{DISCORD_API_BASE}{endpoint}"
    body = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(
        url,
        data=body,
        method=method,
        headers={
            "Authorization": f"Bot {token}",
            "Content-Type": "application/json",
            "User-Agent": "OpenRoDiscordProvision/1.0",
        },
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        raw = resp.read().decode("utf-8")
        return json.loads(raw) if raw else {}


def apply_blueprint(
    summary: dict[str, Any],
    *,
    token_env: str,
    api_call=_discord_api_call,
) -> dict[str, Any]:
    """Fail-closed Discord REST application using an env var token (never printed/stored)."""
    result: dict[str, Any] = {
        "applied": False,
        "token_env": token_env,
        "created_roles": [],
        "created_categories": [],
        "created_channels": [],
        "problems": [],
    }
    if not token_env or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", token_env):
        result["problems"].append("TOKEN_ENV_INVALID: --token-env must be an environment variable name")
        return result

    token = os.environ.get(token_env, "").strip()
    if not token:
        result["problems"].append(
            f"TOKEN_ENV_UNSET: environment variable {token_env} is not set (fail-closed; no API calls made)"
        )
        return result

    guild_id = summary.get("guild_id")
    if not guild_id or not re.fullmatch(r"\d{16,22}", str(guild_id)):
        result["problems"].append(
            "NEEDS_OWNER_GUILD: blueprint guild_id is missing or not a numeric Discord snowflake"
        )
        return result

    try:
        existing_roles = api_call("GET", f"/guilds/{guild_id}/roles", token)
        existing_role_names = {str(r.get("name", "")).lower() for r in existing_roles if isinstance(r, dict)}
        for role in summary.get("roles", []):
            if role["name"].lower() not in existing_role_names:
                api_call(
                    "POST",
                    f"/guilds/{guild_id}/roles",
                    token,
                    {"name": role["name"], "mentionable": bool(role.get("mentionable", False))},
                )
                result["created_roles"].append(role["name"])

        existing_channels = api_call("GET", f"/guilds/{guild_id}/channels", token)
        cat_ids: dict[str, str] = {}
        chan_slugs: set[str] = set()
        for ch in existing_channels:
            if not isinstance(ch, dict):
                continue
            if ch.get("type") == 4 and ch.get("name") and ch.get("id"):
                cat_ids[str(ch["name"]).lower()] = str(ch["id"])
            elif ch.get("name"):
                chan_slugs.add(_slugify_channel(str(ch["name"])))

        type_map = {"text": 0, "voice": 2, "announcement": 5, "news": 5, "forum": 15}
        for cat in summary.get("categories", []):
            cid = cat_ids.get(cat["name"].lower())
            if not cid:
                created_cat = api_call(
                    "POST",
                    f"/guilds/{guild_id}/channels",
                    token,
                    {"name": cat["name"], "type": 4},
                )
                cid = str(created_cat.get("id", ""))
                cat_ids[cat["name"].lower()] = cid
                result["created_categories"].append(cat["name"])
            for ch in cat["channels"]:
                if ch["slug"] not in chan_slugs:
                    payload: dict[str, Any] = {
                        "name": ch["slug"],
                        "type": type_map.get(ch["type"], 0),
                    }
                    if cid:
                        payload["parent_id"] = cid
                    if ch.get("topic"):
                        payload["topic"] = ch["topic"]
                    api_call("POST", f"/guilds/{guild_id}/channels", token, payload)
                    chan_slugs.add(ch["slug"])
                    result["created_channels"].append(ch["slug"])
        result["applied"] = True
    except urllib.error.HTTPError as exc:
        result["problems"].append(f"Discord API HTTP {exc.code}: {exc.reason}")
    except Exception as exc:
        result["problems"].append(f"Discord API error: {exc}")

    return result


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", help="validate blueprint and render plan without API calls")
    mode.add_argument("--apply", action="store_true", help="apply validated blueprint via Discord API (requires --token-env)")
    parser.add_argument("--blueprint", required=True, help="path to discord-server-blueprint.json")
    parser.add_argument("--state-out", help="optional path to render/update state/<game>.md mapping table")
    parser.add_argument(
        "--token-env",
        default="",
        help="environment variable name holding Bot token (required for --apply; never pass raw secrets)",
    )
    parser.add_argument(
        "--json",
        nargs="?",
        const="-",
        default=None,
        help="print JSON to stdout (--json) or write JSON report to path",
    )
    return parser


def _emit_json(arg_json: str | None, payload: dict[str, Any]) -> None:
    if arg_json == "-":
        print(json.dumps(payload, indent=2))
    elif arg_json:
        jp = Path(arg_json)
        jp.parent.mkdir(parents=True, exist_ok=True)
        jp.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    bp_path = Path(args.blueprint)
    if not bp_path.is_file():
        report = {"ok": False, "mode": "apply" if args.apply else "dry-run", "problems": [f"blueprint not found: {bp_path}"]}
        _emit_json(args.json, report)
        if args.json != "-":
            print(f"FAIL blueprint not found: {bp_path}")
        return 1

    try:
        data = json.loads(bp_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        report = {"ok": False, "mode": "apply" if args.apply else "dry-run", "problems": [f"invalid JSON: {exc}"]}
        _emit_json(args.json, report)
        if args.json != "-":
            print(f"FAIL invalid JSON: {exc}")
        return 1

    summary = validate_blueprint(data)
    summary["mode"] = "apply" if args.apply else "dry-run"
    summary["blueprint"] = str(bp_path)

    if summary["ok"] and args.state_out:
        write_state_file(Path(args.state_out), summary)
        summary["state_out"] = str(args.state_out)

    if args.apply:
        if not summary["ok"]:
            summary["apply"] = {"applied": False, "problems": ["skipped apply because blueprint validation failed"]}
        else:
            apply_res = apply_blueprint(summary, token_env=args.token_env)
            summary["apply"] = apply_res
            if apply_res["problems"]:
                summary["problems"].extend(apply_res["problems"])
                summary["ok"] = False

    _emit_json(args.json, summary)
    if args.json != "-":
        status = "PASS" if summary["ok"] else "FAIL"
        print(
            f"{status} [{summary['mode']}] server={summary.get('server_name')!r} "
            f"categories={summary.get('category_count', 0)} channels={summary.get('channel_count', 0)} "
            f"opt_in_roles={len(summary.get('opt_in_roles', []))}"
        )
        for prob in summary["problems"]:
            print(f"  - {prob}")
    return 0 if summary["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
