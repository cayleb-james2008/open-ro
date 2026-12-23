"""`openro discord`: set up and run a game's Discord server. With no word behind it, it does `start`."""

from __future__ import annotations

from .. import rounds, store
from . import api, daily, digest, ledger, plan, post, start
from .build import Build, carry_out
from .ledger import ro
from .server import Server


def setup(args) -> int:
    slug, game = store.pick(args.game)
    with ledger.only_one(slug):
        words = plan.load(slug, game)
        code = carry_out(Build(Server(slug, game), words, preview=args.preview, bring_back=True))
    print(f"The list: {plan.path(slug)}\nNEXT: {ro(slug, 'setup' if args.preview else 'start')}")
    return code


def pause(args) -> int:
    slug, game = store.pick(args.game)
    api.refuse_keys(args.why)
    ledger.pause(slug, args.why)
    print(f"PAUSED: {game.get('name') or slug}. Nothing is posted or changed on its server until the person asks to go "
          f"on. Then: {ro(slug, 'resume')}")
    return 0


def resume(args) -> int:
    rounds.refuse_in_round("ending a pause")
    slug, game = store.pick(args.game)
    print(f"{'GOING ON again' if ledger.resume(slug) else 'It was not paused'}: {game.get('name') or slug}.")
    return 0


def status(args) -> int:
    slug, game = store.pick(args.game)
    link, state, rows = game.get("discord") or {}, ledger.state_of(slug), ledger.actions(slug)
    results = {row["of"]: row["result"] for row in rows if "of" in row}
    done = [row for row in rows if "kinds" in row]
    print(f"Game: {game.get('name') or slug}\nConnected: {'yes' if store.has_key('discord') else 'no'}"
          f"{', but the key no longer works' if api.key_refused() else ''}\nServer: {link.get('server', 'none yet')}\n"
          f"Invite link: {link.get('invite') or 'none'}\nPaused: {'yes' if ledger.paused(slug) else 'no'}\n"
          f"Community: {'on' if state.get('community') else 'off'}\nMay read the chat: "
          f"{'yes' if link.get('read_chat') else 'no'}\nLast daily run: {state.get('ran', 'never')}\n"
          f"Changes in the last 24 hours: {sum(ledger.age(row) < ledger.DAY for row in done)}")
    for row in done[-8:]:
        print(f"- {row.get('at')} {row.get('what')}: {results.get(row.get('id'), 'not sure')}")
    return 0


VERBS = {
    "start": (start.run, "see where things stand and do the next step"),
    "setup": (setup, "add what my-games/<game>/discord/server.json lists and the server lacks"),
    "run": (daily.run, "the daily pass: finish, start a chat, cheer, sum up"),
    "post": (post.post, "one announcement, or one answer"),
    "digest": (digest.command, "what players asked for, what is broken, open questions"),
    "moderate": (post.moderate, "delete one message, or time one person out"),
    "status": (status, "what is linked and what was done lately"),
    "pause": (pause, "stop everything on the server at once"),
    "resume": (resume, "go on again. Only when the person asks for it"),
}


def add_args(parser) -> None:
    verbs = parser.add_subparsers(dest="verb", metavar="what")
    made = {}
    for verb, (_, about) in VERBS.items():
        made[verb] = verbs.add_parser(verb, help=about, description=about[0].upper() + about[1:] + ".")
        made[verb].add_argument("--game", metavar="NAME", help="which game; leave out for the one you worked on last")
    made["start"].add_argument("--server", metavar="NAME", help="which server, when the bot is in more than one")
    made["setup"].add_argument("--preview", action="store_true", help="only say what would be added")
    made["post"].add_argument("--channel", required=True, metavar="NAME")
    made["post"].add_argument("--text-file", required=True, metavar="FILE", help="the words, 2000 characters at most")
    made["post"].add_argument("--image", metavar="FILE")
    made["post"].add_argument("--ping", metavar="ROLE", help="one role people picked themselves, twice a day at most")
    made["post"].add_argument("--reply", metavar="NUMBER", help="answer this message, so people see what it is about")
    made["digest"].add_argument("--reading", choices=("yes", "no"), help="the person's answer: may the chat be read?")
    act = made["moderate"]
    act.add_argument("action", choices=("delete", "timeout"))
    act.add_argument("--message", default="", metavar="LINK", help="link of the message, or its number with --channel")
    act.add_argument("--channel", metavar="NAME")
    act.add_argument("--member", metavar="NUMBER", help="for a time-out without a message")
    act.add_argument("--minutes", type=int, default=10, help="length of the time-out, a week at most; 0 ends one")
    act.add_argument("--reason", required=True, help="why, in one plain sentence. The server's owner can read it")
    act.add_argument("--no-copy", action="store_true", help="delete it even if the bot cannot keep what it said")
    made["pause"].add_argument("--why", default="the person asked for it")


def run(args) -> int:
    if not args.verb:
        args.verb, args.game, args.server = "start", None, None
    return VERBS[args.verb][0](args)
