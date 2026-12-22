#!/usr/bin/env python3
"""The stats report as short text and as one self-contained HTML page (roblox_art_stats.py)."""
import base64
import io
from html import escape
from pathlib import Path

import roblox_art_data as data_
import roblox_art_hints as hints
import roblox_art_math as math_
import roblox_web

HOLES = [
    "Roblox said on 23 Oct 2026 that some phone views and plays are missing from the Home numbers.",
    "Roblox picks who sees each Home picture and shows the stronger ones more, so this is not a fair coin-flip test.",
    "A game update, an ad campaign or an event in the middle moves the Home numbers.",
    "A view is one showing, not one person, so luck plays a somewhat bigger part than the ranges show.",
    "Ads: Roblox's data gives views and clicks for each picture. A click is not a play, and plays per ad are not "
    "in it; Ads Manager's own page shows them.",
    "An ad that shows the game's video in place of the picture is still counted under the picture.",
]
PLACES = {"home": ("HOME", "Roblox's Home page: shown, then played", "played"),
          "ads": ("ADS", "sponsored ads: shown, then clicked", "clicked")}


def numbers(row: dict, hit: str) -> str:
    if not row["shown"]:
        return ""
    low, high = row["interval"]
    text = f"shown {row['shown']}  {hit} {row['hits']}  rate {row['rate']:.2%} (likely {low:.1%} to {high:.1%})"
    if row["against"] is not None and not row["yardstick"]:
        text += f"  {round(row['against'], 4) + 0.0:+.0%} against the yardsticks"
    return text


def extras(report: dict, place: str, row: dict) -> str:
    found = []
    if place == "home" and row["minutes"] is not None:
        found.append(f"a play lasted {row['minutes']:.1f} minutes on average")
    if place == "home" and report["segments"].get(row["picture"]):
        found.append("Roblox says it wins with: " + ", ".join(report["segments"][row["picture"]]))
    if place == "ads" and row["spend"]:
        found.append(f"spent ${row['spend']:.2f}")
    if row["yardstick"] and place == "home":
        found.append("yardstick")
    return "; ".join(found)


def todo(report: dict) -> list:
    out = []
    for place, (title, *_) in PLACES.items():
        by = {}
        for row in report[place]:
            if row["shown"]:
                by.setdefault(row["action"], []).append(hints.label(report["traits"], row["picture"]))
        out += [f"{title.title()}, {action}: {', '.join(names)}" for action, names in by.items()]
    return (out or ["Nothing to keep or swap out yet."]) + report["advice"]


def hint_lines(report: dict) -> list:
    out = []
    for place, (title, *_) in PLACES.items():
        out += [f"{title.title()}: {hints.line(h)}" for h in report["hints"][place]]
    return out or ["No hint yet: it takes two pictures on each side of a trait, each with "
                   f"{math_.MIN_VIEWS} views, and a gap bigger than luck would give."]


def head(report: dict) -> list:
    out = [f"Numbers up to {report['last']}; newer days are saved but not counted yet. "
           f"Last save: {report['saved'] or 'never'}."]
    if report["empty"]:
        out.append("No numbers yet. Waiting for: the game to be public, the pictures to be in Roblox's Home test or "
                   "in an ad campaign, and then a few days for the first day to be counted.")
    return out + [f"Last save had a gap. {line}" for line in report["problems"]]


def unmatched(report: dict) -> list:
    out = []
    for (src, label), (shown, _) in sorted(report["unmatched"].items()):
        how = ("Name it with: roblox_art_stats.py name <listing.json> <asset id> <picture file>"
               if label.startswith("asset ") else
               "Which picture it shows is read with ad.campaign:read; the next save with that key matches it.")
        out.append(f"{PLACES[src][0].title()}: {label} is not matched to a picture (shown {shown}). {how}")
    return out


def text(report: dict) -> str:
    out = [f"Which store picture works: {report['game']}", *head(report)]
    for place, (title, what, hit) in PLACES.items():
        out += ["", f"== {title} ({what})"]
        for position, row in enumerate(report[place], 1):
            parts = [f"{position:>2}. {hints.label(report['traits'], row['picture']):<34} {numbers(row, hit)}".rstrip(),
                     row["verdict"], row["action"], extras(report, place, row)]
            out.append(" | ".join(p for p in parts if p))
    out += unmatched(report)
    out += ["", "== WHAT THE TRAITS SAY", *hint_lines(report), "", "== WHAT TO DO", *todo(report),
            "", "== ROUNDS", *report["rounds"]]
    if report["icons"]:
        out += ["", "== ICONS (worn whole days, judged by roblox_art_test.py)", report["icons"].rstrip()]
    else:
        out += ["", "== ICONS", "Roblox counts nothing per icon. The day-by-day icon rotation has no numbers yet."]
    out += ["", "== KNOWN HOLES", *(f"- {hole}" for hole in HOLES)]
    return "\n".join(out) + "\n"


def embedded(path: Path, width: int = 240) -> str:
    """The picture as a data URI, made small when Pillow is there."""
    raw, kind = path.read_bytes(), roblox_web.MIME.get(path.suffix.lower(), "image/png")
    try:
        from PIL import Image

        picture = Image.open(io.BytesIO(raw)).convert("RGB")
        picture.thumbnail((width, width))
        small = io.BytesIO()
        picture.save(small, "JPEG", quality=78)
        raw, kind = small.getvalue(), "image/jpeg"
    except (ImportError, OSError):
        pass  # no Pillow, or a picture it cannot read: embed it as it is
    return f"data:{kind};base64,{base64.b64encode(raw).decode()}"


STYLE = """body{font:15px/1.45 system-ui,sans-serif;margin:0 auto;max-width:960px;padding:16px;color:#1b1b1f;
background:#fff}h1{font-size:22px}h2{font-size:17px;margin-top:28px}ol{list-style:none;padding:0}
li.p{display:flex;gap:12px;padding:10px 0;border-top:1px solid #d9d9de;align-items:flex-start}
li.p img{width:160px;flex:none;border-radius:6px}.v{font-weight:600}.good{color:#11662f}.bad{color:#9b1c1c}
.note{color:#55555e}pre{overflow-x:auto}@media(max-width:560px){li.p img{width:110px}}
@media(prefers-color-scheme:dark){body{background:#17171a;color:#ececf1}li.p{border-color:#38383f}
.good{color:#6fd391}.bad{color:#ff9d9d}.note{color:#a9a9b3}}"""


def page(report: dict, listing: Path) -> str:
    images = {p: embedded(listing.parent / p) for p in report["traits"]}
    items = lambda lines: "".join(f"<li>{escape(line)}</li>" for line in lines)  # noqa: E731
    out = ["<!doctype html><html lang=en><meta charset=utf-8>",
           "<meta name=viewport content='width=device-width,initial-scale=1'>",
           f"<title>Which picture works: {escape(report['game'])}</title><style>{STYLE}</style><body>",
           f"<h1>Which store picture works: {escape(report['game'])}</h1>",
           *(f"<p>{escape(line)}</p>" for line in head(report)),
           f"<h2>What to do</h2><ul>{items(todo(report))}</ul>"]
    for place, (title, what, hit) in PLACES.items():
        out.append(f"<h2>{title.title()}</h2><p class=note>{escape(what.capitalize())}. Best first.</p><ol>")
        for row in report[place]:
            picture = row["picture"]
            tone = {"keep": "good", "not known yet": "note"}.get(row["action"], "bad")
            said = [numbers(row, hit), extras(report, place, row)]
            out.append(f"<li class=p><img src='{images[picture]}' alt='{escape(data_.name(picture), True)}'><div>"
                       f"<b>{escape(hints.label(report['traits'], picture))}</b>"
                       f"<div class='v {tone}'>{escape(row['verdict'])} &middot; {escape(row['action'])}</div>"
                       + "".join(f"<div>{escape(line)}</div>" for line in said if line)
                       + f"<div class=note>{escape(data_.name(picture))}: "
                         f"{escape(hints.describe(report['traits'][picture]))}</div></div></li>")
        out.append("</ol>")
    out.append("".join(f"<p class=note>{escape(line)}</p>" for line in unmatched(report)))
    out.append(f"<h2>What the traits say</h2><ul>{items(hint_lines(report))}</ul>")
    out.append(f"<h2>Home test rounds</h2><ul>{items(report['rounds'])}</ul><h2>Icons</h2>")
    for picture, row in report["traits"].items():
        if row["surface"] == "icon":
            out.append(f"<img src='{images[picture]}' width=96 height=96 alt='{escape(data_.name(picture), True)}'> ")
    out.append(f"<pre>{escape(report['icons'])}</pre>" if report["icons"] else
               "<p>Roblox counts nothing per icon. The day-by-day icon rotation has no numbers yet.</p>")
    out.append(f"<h2>Known holes in these numbers</h2><ul>{items(HOLES)}</ul></body></html>")
    return "\n".join(out)
