"""`openro ads`: Roblox ads, inside a limit the person set. With no word behind it, it shows what runs."""

from __future__ import annotations

from .. import limits, store
from ..roblox import state
from . import book, campaign, daily, flow, money, plan, ready

VERBS = {
    "ready": "what is still missing, who does it and how",
    "plan": "a suggested campaign and why. Costs and changes nothing",
    "start": "make the last plan run, or go on after a pause or a run that broke off",
    "check": "once a day: read the results, switch off what clearly does not work, give back what was not used",
    "pause": "stop spending now; it can go on later",
    "stop": "end it for good",
}
ALL_GAMES = ("check", "pause", "stop")  # without a name these look after every game


def add_args(parser) -> None:
    verbs = parser.add_subparsers(dest="verb", metavar="|".join(VERBS))
    for verb, what in VERBS.items():
        one = verbs.add_parser(verb, help=what, description=what[0].upper() + what[1:] + ".")
        one.add_argument("--game", metavar="NAME", help="which game; leave out for "
                         + ("all of them" if verb in ALL_GAMES else "the one of the last plan" if verb == "start" else
                            "the one you worked on last"))
        if verb in ("plan", "start"):
            same = "; can be left out, and has to be the same as in the plan" if verb == "start" else ""
            one.add_argument("--budget", metavar="DOLLARS", help="the most it may cost in total, all days together" + same)
            one.add_argument("--days", type=int, metavar="N", help="how many days it runs" + same)
            one.add_argument("--goal", choices=tuple(campaign.GOALS), help="plays (default) or long-plays" + same)


def run(args) -> int:
    if not args.verb:
        return overview()
    if args.verb in ALL_GAMES:
        return getattr(daily, args.verb)(_which(args.game) if args.game else None)
    slug, game = state.pick(args.game or (book.last_plan().get("slug") if args.verb == "start" else None))
    if args.verb == "ready":
        return ready.show(game.get("name") or slug, ready.look(slug, game))
    if args.verb == "plan":
        book.another_plan(slug)
    budget = None if args.budget is None else money.cents(args.budget.strip().lstrip("$"))
    if budget == 0:
        raise store.Stop("Give a budget above zero, or leave it out for a small first test.")
    raw_goal = getattr(args, "goal", None)
    goal = campaign.goal_code(raw_goal) if raw_goal else None
    if args.verb == "plan":
        return plan.show(slug, game, budget, args.days, goal or campaign.GOAL)
    return flow.start(slug, lambda: plan.row(slug, game, budget, args.days, goal), budget, args.days)


def _which(name: str) -> str:
    """Our own list first, so a folder that was moved or a broken file of another game never keeps a "stop" from working. And
    a folder that got a new name still holds the same game on Roblox."""
    slug = store.slugify(name)
    try:
        if book.rows(slug):
            return slug
    except store.Stop:  # the list is damaged. The verb says so, and looks for the ads by their name
        return slug
    slug, game = state.pick(name)
    return next((row["slug"] for row in book.rows() if row["universe"] == str(game.get("universeId"))), slug)


def overview() -> int:
    print(f"Money: {limits.summary()}")
    rows = book.rows()
    for row in rows:
        cost = f"cost {money.say(row['used'])}" if "used" in row else f"{money.say(row.get('seen', 0))} used so far"
        print(f"- {row['made'][:10]} {row['game']}: {row['state']}, {cost} of {money.say(row['total'])}")
    print("\nWhat they do now: ./ro ads check" if rows else
          "\nNo ads so far. What is needed for the first one: ./ro ads ready")
    return 0
