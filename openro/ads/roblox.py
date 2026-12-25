"""Every request to Roblox ads goes through `call`. What is not in ROUTES cannot be sent.

The money rule sits here, right in front of the service, so no command can forget it. A campaign can only be made with ad
credit bought before, one total that is already set aside in limits.py, and an end date. Afterwards it can be paused, go
on inside what is set aside, or end. There is no request that raises a budget or buys ad credit.
From Roblox's own pages (https://create.roblox.com/docs/cloud/guides/advertising, read 22 December 2026).
"""

from __future__ import annotations

import json
import re
import urllib.parse

from .. import store
from . import money, web
from .web import Refused, Unsure

HOSTS = {"apis": "https://apis.roblox.com", "games": "https://games.roblox.com"}  # the key is never sent to "games"
ADS, NUMBERS = "/ads-management/v1", "/analytics-query-api/v1/universes/{game}"
# name: (method, host, path, permission the key needs)
ROUTES = {
    "check key": ("POST", "apis", "/api-keys/v1/introspect", ""),
    "options": ("GET", "apis", ADS + "/campaign-options", "ad.campaign:read"),
    "account": ("GET", "apis", ADS + "/billing-accounts/{account}", "ad.billing:read"),
    "price of credit": ("POST", "apis", ADS + "/billing-accounts/{account}/ad-credit-conversions:preview", "ad.billing:read"),
    "pictures": ("GET", "apis", ADS + "/creatives", "ad.campaign:read"),
    "advice": ("POST", "apis", ADS + "/campaign-recommendations", "ad.campaign:read"),
    "estimate": ("POST", "apis", ADS + "/performance-estimates", "ad.campaign:read"),
    "try": ("POST", "apis", ADS + "/campaigns:validate", "ad.campaign:write"),
    "campaigns": ("GET", "apis", ADS + "/campaigns", "ad.campaign:read"),
    "campaign": ("GET", "apis", ADS + "/campaigns/{campaign}", "ad.campaign:read"),
    "ads": ("GET", "apis", ADS + "/campaigns/{campaign}/ads", "ad.campaign:read"),
    "numbers": ("POST", "apis", NUMBERS + "/metrics", "universe.analytics:read"),
    "numbers progress": ("GET", "apis", NUMBERS + "/operations/metrics/{job}", "universe.analytics:read"),
    "game": ("GET", "apis", "/cloud/v2/universes/{game}", ""),
    "page": ("GET", "games", "/v1/games", ""),
    "page pictures": ("GET", "games", "/v2/games/{game}/media", ""),
    "make": ("POST", "apis", ADS + "/campaigns", "ad.campaign:write"),
    "switch": ("PATCH", "apis", ADS + "/campaigns/{campaign}", "ad.campaign:write"),
    "switch ad": ("PATCH", "apis", ADS + "/campaigns/{campaign}/ads/{ad}", "ad.campaign:write"),
}
CHANGES = ("make", "switch", "switch ad")
NEEDED = {
    "ad.campaign:read": "see your campaigns",
    "ad.campaign:write": "make, pause and end campaigns",
    "ad.billing:read": "see how much ad credit is left and what more would cost",
    "universe.analytics:read": "see what the ads did",
}
SETTINGS = {"idempotencyKey", "name", "objective", "paymentType", "billingAccountId", "targetUniverseId",
            "creativeAssetIds", "budget", "schedule", "autoReloadAdCreditEnabled"}
OPTIONAL_SETTINGS = {"video"}
LONGEST = 90  # days one campaign may run
SHAPES = {"game": r"[1-9][0-9]{0,19}", "job": r"[A-Za-z0-9_=~-]{1,300}"}
KEY_SHAPE = re.compile(r"[\x21-\x7e]{20,3900}")
LINK = re.compile(r"https://([a-z0-9-]+\.)*roblox\.com/\S*")


def call(name: str, ids: dict | None = None, query: dict | None = None, body: dict | None = None, mark: str = "",
         total: int = 0) -> dict:
    """Send one request from ROUTES. `mark` and `total` (cents) say which money covers it; only changes need them.

    Every one of these may safely arrive twice: a repeated pause changes nothing, and Roblox knows a repeated new
    campaign by its idempotencyKey for 24 hours.
    """
    if name not in ROUTES:
        raise store.Stop(f"Open-Ro does not do that with Roblox ads: {name}.")
    method, host, path, permission = ROUTES[name]
    if name in CHANGES:
        _covered(name, body or {}, mark, total)
    secret = "" if host != "apis" else (body or {})["apiKey"] if name == "check key" else store.key("roblox-ads")
    if secret and not KEY_SHAPE.fullmatch(secret):
        raise store.Stop("The saved key for Roblox ads is damaged. Connect again: ./ro connect roblox-ads --again")
    headers = {"Accept": "application/json", **({"Content-Type": "application/json"} if body is not None else {}),
               **({"x-api-key": secret} if secret and name != "check key" else {})}
    address = HOSTS[host] + _fill(path, ids or {}) + ("?" + urllib.parse.urlencode(query, doseq=True) if query else "")
    data = None if body is None else json.dumps(body).encode("utf-8")
    status, raw, unsure = web.ask(method, address, headers, data)
    lost = "Roblox did not answer, so this may or may not have happened."
    if web.busy(status):
        if unsure and name in CHANGES:
            raise Unsure(lost)
        raise Refused("Roblox cannot be reached. Check the internet connection, then try again." if not status else
                      f"Roblox is too busy or has a problem right now (error {status}). Try again in a few minutes.", status)
    answer = web.read(raw)
    if status >= 300:
        if unsure and name in CHANGES:
            raise Unsure(lost)  # a no to a later try says nothing about the first one
        raise _no(status, answer or {}, permission, secret)
    if answer is None:
        raise Unsure(lost) if name in CHANGES else Refused("Roblox sent an answer that cannot be read. Try again later.")
    return answer


def _covered(name: str, body: dict, mark: str, total: int) -> None:
    """The money rule. A request that could cost more than what is set aside never leaves this computer."""
    if name == "switch ad" and body == {"status": "PAUSED"}:
        return
    if name == "switch" and body in ({"status": "PAUSED"}, {"status": "CANCELLED"}):
        return
    if name == "switch" and body == {"status": "ACTIVE"}:
        rules = {"the whole budget has to be set aside before it goes on": 0 < total <= money.held(mark)}
    elif name == "make":
        budget, days = body.get("budget") or {}, (body.get("schedule") or {}).get("durationInDays")
        keys = set(body)
        video = body.get("video")
        video_ok = video is None or (isinstance(video, dict) and video.get("creativeType") == "PREVIEW_VIDEO")
        rules = {
            "it has other settings than a campaign needs": SETTINGS <= keys <= (SETTINGS | OPTIONAL_SETTINGS) and video_ok,
            "ads are only paid with ad credit that was bought before": body.get("paymentType") == "ADS_CREDIT",
            "ad credit never tops itself up": body.get("autoReloadAdCreditEnabled") is False,
            "a campaign has one total for all its days": budget.get("type") == "LIFETIME",
            "a campaign has an end date": type(days) is int and 1 <= days <= LONGEST,
            "the whole budget has to be set aside first": 0 < money.from_micros(budget.get("amountMicros"))
            <= money.held(mark),
        }
    else:
        rules = {"a campaign can only be paused, go on or end": False}
    broken = [rule for rule, holds in rules.items() if not holds]
    if broken:
        raise Refused(f"Not sent, because of Open-Ro's money rule: {'; '.join(broken)}.")


def _fill(path: str, ids: dict) -> str:
    """Only numbers and names Roblox gave us can go into an address."""
    def put(hit):
        value = str(ids.get(hit[1], ""))
        if not re.fullmatch(SHAPES.get(hit[1], r"[A-Za-z0-9-]{1,80}"), value):
            raise store.Stop(f"The {hit[1]} number for Roblox ads is missing or wrong.")
        return value
    return re.sub(r"\{(\w+)\}", put, path)


def _no(status: int, answer: dict, permission: str, secret: str) -> Refused:
    """Roblox's own words, short, without the key, and with its link when a person has to do something there."""
    first = next((one for one in answer.get("errors") or [] if isinstance(one, dict)), None) or answer
    said = web.quote(f"{first.get('message') or answer.get('detail') or ''} {first.get('remediation') or ''}", secret)
    quote = f' Roblox said: "{said}"' if said else ""
    quote += fix_it(first.get("actionUrl"), secret)
    if status == 401:
        text = f"The key for Roblox ads does not work any more. Make a new one: ./ro connect roblox-ads --again.{quote}"
    elif status == 403:
        lack = f" The key may be missing the permission {permission} ({NEEDED[permission]})." if permission else ""
        text = f"Roblox did not allow this.{lack} See what it can do: ./ro connect roblox-ads --check.{quote}"
    else:
        text = f"Roblox did not accept this (error {status}), so nothing was changed.{quote}"
    return Refused(text, status, str(first.get("reason") or ""))


def fix_it(link, secret: str = "") -> str:
    """Where Roblox says the person can put it right. Never a link with a key in it."""
    link, secret = str(link or ""), secret or (store.key("roblox-ads") if store.has_key("roblox-ads") else "")
    return f" The person can fix it here: {link}" if LINK.fullmatch(link) and not (secret and secret in link) else ""


def pages(name: str, field: str, ids: dict | None = None, query: dict | None = None) -> list[dict]:
    """The whole list. Roblox may send an empty page while more is to come, so only its marker says when it ends."""
    found, query = [], dict(query or {})
    for _ in range(50):
        answer = call(name, ids, query)
        found += [one for one in answer.get(field) or [] if isinstance(one, dict)]
        if not answer.get("nextPageToken"):
            return found
        query["pageToken"] = answer["nextPageToken"]
    raise Refused("Roblox's list does not end. Try again later.")


def check_key(value: str) -> str:
    """For ./ro connect roblox-ads: says "Connected", or what is wrong with this key."""
    if not KEY_SHAPE.fullmatch(value or ""):
        raise store.Stop("That does not look like a Roblox key. Copy it again with the copy button, all of it.")
    try:
        found = call("check key", body={"apiKey": value})
    except Refused as no:
        if 400 <= no.status < 500 and no.status != 429:
            raise store.Stop("Roblox does not know this key. Copy it again, all of it, and paste it once more.") from None
        raise
    where = "https://create.roblox.com/dashboard/credentials"
    if found.get("expired"):
        raise store.Stop("This key has stopped working: its end date passed, or nobody used it for 60 days. Make a new one, "
                         f"or open it at {where}, remove the end date, and switch Enable Key off and on.")
    if not found.get("enabled"):
        raise store.Stop(f"This key is switched off. Open it at {where} and switch on Enable Key, or make a new one.")
    held = {f"{one.get('name')}:{can}" for one in found.get("scopes") or [] for can in one.get("operations") or []}
    missing = [f"{name} ({why})" for name, why in NEEDED.items() if name not in held]
    if missing:
        raise store.Stop(f"This key is missing {', '.join(missing)}. Open the key link in the steps again, it ticks "
                         "everything that is needed. Make a new key there and paste that one.")
    return f"Connected to Roblox ads with key {web.quote(found.get('name') or 'without a name', value)[:60]}."
