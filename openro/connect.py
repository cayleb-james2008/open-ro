"""Connect an account without a key ever touching the chat.

`connect roblox` opens a small page on this computer. It shows the clicks in plain words and has one box to paste the
key into. The key is tested with the service, then kept in ~/.openro/keys. The agent only learns "connected" or "not yet".
"""

from __future__ import annotations

import argparse
import html

from . import clicks, page, rounds, store


def checker(name: str):
    if name == "roblox":
        from .roblox import api
        return api.check_key
    if name == "discord":
        from .discord import api
        return api.check_token
    from .ads import roblox
    return roblox.check_key


def make_server(name: str, check):
    """`check(value)` returns what to tell the person, or raises store.Stop."""
    steps = clicks.steps(name)

    def answer(fields: dict) -> str:
        value = str(fields.get("value", "")).strip()
        try:
            say = check(value)
        except OSError:  # the page would only say that it has closed
            raise store.Stop("The internet did not answer. Check it, then press Connect again.") from None
        store.save_key(name, value)
        return say

    items = "".join(f"<li>{clicks.as_html(step)}</li>" for step in steps["do"])
    body = (f'<ol>{items}</ol><form><label>{html.escape(steps["box"])}<input name="value" type="password" '
            'autocomplete="off" spellcheck="false" required></label><button>Connect</button></form>')
    return page.make_server(steps["title"], steps["why"], body, "This page is only on your computer. The key is saved "
                            "here and is never shown to your agent.", answer)


def add_args(parser) -> None:
    parser.add_argument("account", choices=store.KEY_NAMES)
    parser.add_argument("--check", action="store_true", help="is it connected yet?")
    parser.add_argument("--again", action="store_true", help="replace the key that is there")
    parser.add_argument("--forget", action="store_true", help="delete the saved key from this computer")
    parser.add_argument("--serve", action="store_true", help=argparse.SUPPRESS)


def run(args) -> int:
    name, title = args.account, args.account.replace("-", " ").title()
    connected = store.has_key(name)
    if args.forget or args.again or args.serve or not (args.check or connected):
        rounds.refuse_in_round("connecting an account")
    if args.forget:
        print(f"{title} is disconnected." if store.forget_key(name) else f"{title} was not connected.")
        return 0
    if args.serve:
        return page.serve(*make_server(name, checker(name)))
    if args.check or (connected and not args.again):
        if not connected:
            print(f"NOT YET: the person has not finished connecting {title}.")
            return 1
        print(f"CONNECTED: {checker(name)(store.key(name))}")
        return 0
    url = page.open_for_person(["connect", name])
    print(f"Local page: {url}")
    print(f"TELL THE PERSON: a page just opened in your browser. It shows what to click to connect {title}. Paste the "
          "key there, not here in the chat, and tell me when it says Connected.")
    print(f"When they say it is done: ./ro connect {name} --check")
    return 0
