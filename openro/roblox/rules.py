"""Roblox's rules for the words on a page and for selling luck, looked at before anything is sent.

What may be said about other sites: https://create.roblox.com/docs/production/promotion/social-media-links
What counts as luck: https://create.roblox.com/docs/production/monetization/paid-random-items
"""

from __future__ import annotations

import re

from .. import store

LINKS = "https://create.roblox.com/docs/production/promotion/social-media-links"
LUCK = "https://create.roblox.com/docs/production/monetization/paid-random-items"

DISCORD = re.compile(r"d[i1l!|][s5z]c[o0]rd|d[ ._-]i[ ._-]s[ ._-]c[ ._-]o[ ._-]r[ ._-]d", re.I)
ON_ROBLOX = re.compile(r"(?<![\w.-])(?:https?://)?(?:www\.)?roblox\.com(?:/\S*)?(?=\s|$)", re.I)
WRITTEN_OUT = re.compile(r"https?://\S+|www\.\S+|\S+@[\w-]+\.\w+|\b(?:[\w-]+\.)+[^\W\d_]{2,}/\S*", re.I)
# Without anything behind it, only endings that nearly always mean a site. A game may be called Lemon.io.
SHORT = re.compile(
    r"\b[\w-]+\.(?:com|net|org|gg|tv|me|co|ly|ai|xyz|app|link|shop|store|fun|info|site|online|club|website|page|world"
    r"|live|games?|pro|biz|dev|eu|uk|de|fr|es|it|nl|pl|br|ru|jp|kr|us|ca|au|COM|NET|ORG|GG)\b(?!-)")

CHANCE = re.compile(
    r"\b(?:random\w*|chances?|odds|probabilit\w*|luck\w*|unluck\w*|pity|rate[- ]?ups?|drops?|gambl\w*|bets?|betting"
    r"|m[iy]st[eéè]r(?:y|i|e)\w*|s[uo]rpr[ie]\w*|überrasch\w*|crates?|chests?|loot\w*|box(?:es)?|eggs?|hatch\w*"
    r"|capsules?|gacha\w*|spins?|spinners?|wheel|dice|(?:re-?)?rolls?|rou?let\w*|rulet\w*|raffles?|lott?er\w*|bingo"
    r"|jackpots?|prizes?|slot[- ]?machines?|scratch[- ]?(?:cards?|offs?|tickets?)|(?:card|booster)[- ]?packs?"
    r"|blind[- ]?bags?|summon\w*|refresh(?:es)?|re-?stocks?|fishing[- ]?rods?|al[eé]at[oó]i?r\w*|zuf[aä]ll\w*"
    r"|glück\w*|hasard|azar|suerte)\b", re.I)
IN_NAMES = re.compile(r"\b(?:cases?|draws?|sorte)\b", re.I)  # in a sentence these mean something else
REMINDER = ("If luck decides what this gives, if it changes somebody's luck, or if players can spend it on something "
            f"with luck in it, the game has to show every chance before they pay. The rules: {LUCK}")


def takes_a_link() -> bool:
    """Roblox takes a link to a community only from somebody of 16 or older."""
    return store.person().get("age") not in ("under-13", "13-15")


def safe(text: str, where: str) -> str:
    """A game's own words may not name other sites or lead there. Only the link field is for that."""
    rest = ON_ROBLOX.sub(" ", text)
    hit = DISCORD.search(text) or WRITTEN_OUT.search(rest) or SHORT.search(rest)
    if hit:
        raise store.Stop(
            f'The {where} says "{hit[0][:80]}". Roblox does not allow the names and addresses of other sites there: '
            f"{LINKS}\n" + ('Write "Join our community server. The link is on this page." instead, and put the link in its '
                             "own field: ./ro page set --discord LINK." if takes_a_link() else "Take it out.")
            + " If it is not an address at all, put a space behind the dot.")
    return text


def fair(name: str, words: str, shown: bool, same: bool) -> None:
    """Things decided by luck may only be sold when every chance is shown before paying."""
    hit = CHANCE.search(f"{name}\n{words}") or IN_NAMES.search(name)
    if hit and not shown and not same:
        raise store.Stop(
            f'"{hit[0]}" sounds like luck decides what the player gets. Roblox allows that only when every possible '
            "result and its exact chance in percent can be read in the game before paying, adding up to 100%. It also "
            "counts when players buy coins, keys or tickets first and spend those on luck, or pay for better luck. For "
            f"some players it is not allowed at all, and the game has to ask Roblox about each player first: {LUCK}\n"
            "Best for young players: sell the thing itself, so everyone knows what they get.\n"
            "If the buyer always gets the same thing, add --always-same. If the game already shows every chance and "
            "checks each player, add --odds-shown. Do not add either when it is not true: it breaks Roblox's rules, "
            "and players pay for something else than they think.")