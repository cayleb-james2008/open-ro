#!/usr/bin/env python3
"""Open Chromium CDP 9222 agent tabs silently in the background inside named Tab Groups.

Never restarts Chromium, never calls bring_to_front() / Page.bringToFront, and never
touches Cayleb's own tabs or credentials.

Usage:
  from cdp_quiet_tab import open_quiet_page

  browser = p.chromium.connect_over_cdp("http://127.0.0.1:9222")
  page = open_quiet_page(browser, group="Flow Omni")

CLI:
  python3 scripts/cdp_quiet_tab.py status
  python3 scripts/cdp_quiet_tab.py open --url https://flow.google.com/ --group "Flow Omni"
  python3 scripts/cdp_quiet_tab.py cleanup-loose
"""

from __future__ import annotations

import argparse
import json
import os
import re
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

DEFAULT_CDP_URL = os.environ.get("OPENRO_CDP_URL", "http://127.0.0.1:9222")
AGENT_TAB_GROUPS_ID = "cidkebieaphglbppeilpmbkjahmkkaph"
AGENT_TAB_GROUPS_DIR = Path(
    os.environ.get(
        "OPENRO_TAB_GROUPS_EXT_DIR",
        str(Path.home() / "Documents" / "ChatGPT" / "Apotheka Videos" / "workflow" / "orchestration" / "agent-tab-groups"),
    )
)
SAFE_JUNK_URL_PREFIXES = (
    "about:blank",
    "chrome-error://",
    f"chrome-extension://{AGENT_TAB_GROUPS_ID}/control.html",
)


def _slug(value: str) -> str:
    cleaned = re.sub(r"[^a-z0-9]+", "-", (value or "agents").strip().lower()).strip("-")
    return cleaned or "agents"


def resolve_group_token(group: str = "Agents", token: str | None = None) -> str:
    """Return a deterministic group token without cross-process 3-tab group collisions."""
    if token:
        return _slug(token)
    env_tok = os.environ.get("OPENRO_BROWSER_TOKEN", "").strip()
    if env_tok:
        return _slug(env_tok)
    return f"{_slug(group)}-{os.getpid()}"


def build_grouped_url(
    url: str = "about:blank",
    *,
    group: str = "Agents",
    token: str | None = None,
    keep: bool = False,
) -> str:
    """Attach #ag=<token>&n=<group> marker for the agent-tab-groups extension."""
    resolved_group = (group or "Agents").strip()[:40] or "Agents"
    resolved_token = resolve_group_token(resolved_group, token)
    params = [("ag", resolved_token), ("n", resolved_group)]
    if keep:
        params.append(("keep", "1"))
    marker = urllib.parse.urlencode(params)
    if "#" in url:
        base, frag = url.split("#", 1)
        sep = "&" if frag else ""
        return f"{base}#{frag}{sep}{marker}"
    return f"{url}#{marker}"


def ensure_tab_groups_extension(browser: Any) -> str | None:
    """Ensure agent-tab-groups is loaded in live Chromium without restarting the browser."""
    if browser is None or not hasattr(browser, "new_browser_cdp_session"):
        return None
    sess = browser.new_browser_cdp_session()
    try:
        targets = sess.send("Target.getTargets").get("targetInfos", [])
        if any(AGENT_TAB_GROUPS_ID in t.get("url", "") for t in targets):
            return AGENT_TAB_GROUPS_ID
        if AGENT_TAB_GROUPS_DIR.is_dir():
            res = sess.send("Extensions.loadUnpacked", {"path": str(AGENT_TAB_GROUPS_DIR)})
            return res.get("id") or AGENT_TAB_GROUPS_ID
    except Exception:
        return None
    finally:
        try:
            sess.detach()
        except Exception:
            pass
    return None


def open_quiet_page(
    browser: Any,
    context: Any | None = None,
    *,
    url: str = "about:blank",
    group: str = "Agents",
    token: str | None = None,
    keep: bool = False,
    timeout_ms: int = 5000,
    wait_until: str = "domcontentloaded",
    goto_timeout_ms: int = 45000,
) -> Any:
    """Open a background Chromium tab inside a named Tab Group without stealing focus."""
    ctx = context
    if ctx is None and browser is not None and getattr(browser, "contexts", None):
        ctx = browser.contexts[0]
    if ctx is None:
        raise ValueError("open_quiet_page requires a Playwright browser or context")

    effective_group = os.environ.get("OPENRO_BROWSER_GROUP", "").strip() or group
    if browser is not None and hasattr(browser, "new_browser_cdp_session") and hasattr(ctx, "expect_page"):
        ensure_tab_groups_extension(browser)
        marker_url = build_grouped_url("about:blank", group=effective_group, token=token, keep=keep)
        sess = browser.new_browser_cdp_session()
        try:
            with ctx.expect_page(timeout=timeout_ms) as page_info:
                sess.send("Target.createTarget", {"url": marker_url, "background": True})
            page = page_info.value
        finally:
            try:
                sess.detach()
            except Exception:
                pass
        # Give agent-tab-groups a beat to move the new tab into its colored group before navigation.
        time.sleep(0.15)
        if url and url != "about:blank":
            page.goto(url, wait_until=wait_until, timeout=goto_timeout_ms)
        return page

    # Unit-test / non-CDP launch fallback
    page = ctx.new_page()
    if url and url != "about:blank":
        page.goto(url, wait_until=wait_until, timeout=goto_timeout_ms)
    return page


def cdp_status(cdp_url: str = DEFAULT_CDP_URL) -> dict[str, Any]:
    """Read open page URLs/titles (no cookies or headers) from CDP /json/list."""
    endpoint = cdp_url.rstrip("/") + "/json/list"
    with urllib.request.urlopen(endpoint, timeout=5) as resp:
        targets = json.loads(resp.read().decode("utf-8"))
    pages = [
        {"id": t.get("id", ""), "title": t.get("title", ""), "url": t.get("url", "")}
        for t in targets
        if t.get("type") == "page"
    ]
    return {"ok": True, "cdp_url": cdp_url, "page_count": len(pages), "pages": pages}


def cleanup_loose_tabs(cdp_url: str = DEFAULT_CDP_URL) -> dict[str, Any]:
    """Close only leftover junk tabs (about:blank, chrome-error://, control.html); never touch user tabs."""
    from playwright.sync_api import sync_playwright

    closed: list[dict[str, str]] = []
    with sync_playwright() as p:
        browser = p.chromium.connect_over_cdp(cdp_url)
        sess = browser.new_browser_cdp_session()
        try:
            targets = sess.send("Target.getTargets").get("targetInfos", [])
            for t in targets:
                if t.get("type") != "page":
                    continue
                url = t.get("url", "")
                if any(url.startswith(pref) for pref in SAFE_JUNK_URL_PREFIXES):
                    sess.send("Target.closeTarget", {"targetId": t["targetId"]})
                    closed.append({"targetId": t["targetId"], "url": url})
        finally:
            try:
                sess.detach()
            except Exception:
                pass
            browser.close()
    return {"ok": True, "closed_count": len(closed), "closed": closed}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Quiet background Chromium CDP 9222 tab & Tab Group helper")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_st = sub.add_parser("status", help="List open CDP page URLs and titles")
    p_st.add_argument("--cdp-url", default=DEFAULT_CDP_URL)

    p_op = sub.add_parser("open", help="Open one quiet background tab in a named agent tab group")
    p_op.add_argument("--url", default="about:blank")
    p_op.add_argument("--group", default="Agents")
    p_op.add_argument("--token", default=None)
    p_op.add_argument("--cdp-url", default=DEFAULT_CDP_URL)
    p_op.add_argument("--close-immediately", action="store_true", help="Smoke-test open + close without leaving a tab")

    p_cl = sub.add_parser("cleanup-loose", help="Close only stale about:blank/chrome-error/control.html tabs")
    p_cl.add_argument("--cdp-url", default=DEFAULT_CDP_URL)

    args = ap.parse_args(argv)
    if args.cmd == "status":
        print(json.dumps(cdp_status(args.cdp_url), indent=2))
        return 0
    if args.cmd == "cleanup-loose":
        print(json.dumps(cleanup_loose_tabs(args.cdp_url), indent=2))
        return 0
    if args.cmd == "open":
        from playwright.sync_api import sync_playwright

        with sync_playwright() as p:
            browser = p.chromium.connect_over_cdp(args.cdp_url)
            page = open_quiet_page(browser, url=args.url, group=args.group, token=args.token)
            res = {"ok": True, "url": page.url, "group": args.group}
            if args.close_immediately:
                page.close()
                res["closed"] = True
            browser.close()
        print(json.dumps(res, indent=2))
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
