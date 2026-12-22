#!/usr/bin/env python3
"""One save of everything Roblox says about a game's store pictures, into roblox_art_store.py. Reads only.

Roblox keeps the Home numbers 30 days, so every run asks for the last 29 whole days again: a missed day, a week
off and a day Roblox restates all come out the same. A part a key may not read is named and the rest is kept.
"""
import contextlib
import datetime as dt
import http.client
import io
import urllib.parse

import roblox_analytics
import roblox_art_store as store
import roblox_art_test as art
import roblox_web

DAYS = 29
HOME = {"ThumbnailImpressions": "ThumbnailAsset", "ThumbnailQualifiedPlays": "ThumbnailAsset",
        "ThumbnailQualifiedPTR": "ThumbnailAsset", "ThumbnailL7QualifiedPTR": "ThumbnailAsset",
        "ThumbnailAverageSessionLengthMinutes": "ThumbnailAsset", "ThumbnailWinningSegments": "ThumbnailAsset"}
ADS = ("SponsoredAdsImpressions", "SponsoredAdsClicks", "SponsoredAdsSpendUsd")
SPLITS = {"ads": [], "ads_age": ["AgeGroup"], "ads_platform": ["Platform"]}
# what a picture is judged on: (views, plays or clicks)
COUNTED = {"home": ("ThumbnailImpressions", "ThumbnailQualifiedPlays"),
           "ads": ("SponsoredAdsImpressions", "SponsoredAdsClicks")}
ANALYTICS, ADS_READ, THUMBS = "universe.analytics:read", "ad.campaign:read", "universe.thumbnail:read"


class Problems(list):
    """One plain line per thing that was not saved, each said once."""

    def add(self, what: str, permission: str, error: BaseException) -> None:
        status = getattr(error, "status", None)
        text = str(getattr(error, "code", error))
        if status in (401, 403) or "-> 401 " in text or "-> 403 " in text:
            why = f"the key lacks {permission} for this game"
        elif text == "75":
            why = "Roblox's rate limit; the next run takes it again"
        elif isinstance(error, FileNotFoundError):
            why = f"there is no key file; make one with roblox_art_key.py ({permission})"
        else:
            why = " ".join(text.split())[:200]
        line = f"{what} not saved: {why}."
        if line not in self:
            self.append(line)


FAILURES = (SystemExit, OSError, ValueError, KeyError, http.client.HTTPException)


def web(universe: int, game: str, host_path: str) -> dict:
    """GET with the game's own key first, then the shared ones, as roblox_analytics does."""
    refused = None
    for key_path in roblox_analytics.key_paths(universe, game):
        try:
            return roblox_web.Key(universe, key_path).request("GET", "apis", host_path)
        except roblox_web.Refused as error:
            if error.status not in (401, 403):
                raise
            refused = error
        except FileNotFoundError as error:
            refused = refused or error
    raise refused


def pages(universe: int, game: str, path: str, field: str) -> list:
    rows, token = [], ""
    for _ in range(50):
        join = "&" if "?" in path else "?"
        reply = web(universe, game, path + (f"{join}pageToken={urllib.parse.quote(token)}" if token else ""))
        rows += reply.get(field) or []
        if not (token := reply.get("nextPageToken") or ""):
            break
    return rows


def numbers(universe: int, game: str, times: dict, problems: Problems) -> tuple[dict, set]:
    """({(source, day, picture id): {metric: value}}, the (source, metric) pairs Roblox answered)."""
    fresh, answered = {}, set()
    asks = [("home", metric, [dimension], "Home numbers") for metric, dimension in HOME.items()]
    asks += [(src, metric, ["AdId", *extra], "Ad numbers by age and platform" if extra else "Ad numbers")
             for src, extra in SPLITS.items() for metric in ADS]
    for src, metric, breakdown, what in asks:
        if len(breakdown) > 1 and ("ads", metric) not in answered:
            continue  # refused already, and said
        body = {"metric": metric, "granularity": "OneDay", "breakdown": breakdown, **times}
        try:
            series = roblox_analytics.query(universe, "metrics", body, game)
        except FAILURES as error:
            problems.add(what, ANALYTICS, error)
            continue
        answered.add((src, metric))
        for one in series:
            labels = {b["dimension"]: str(b["value"]).rsplit("/", 1)[-1] for b in one.get("breakdowns", [])}
            if breakdown[0] not in labels:
                continue
            who = "|".join(labels.get(name, "?") for name in breakdown)
            for point in one.get("dataPoints", []):
                value = point.get("stringValues") if metric == "ThumbnailWinningSegments" else point.get("value")
                fresh.setdefault((src, point["time"][:10], who), {})[metric] = value
    return fresh, answered


def with_zeroes(fresh: dict, answered: set, old: dict) -> dict:
    """Roblox sends no point for a day nobody played or clicked. That is a zero only when the question was
    answered and no number was ever seen; a failed question leaves the day without one, and it is not counted."""
    for (src, day, who), metrics in fresh.items():
        if src not in COUNTED:
            continue
        shown, hits = COUNTED[src]
        if metrics.get(shown) is not None and hits not in metrics and (src, hits) in answered \
                and hits not in old.get((src, day, who), {}):
            metrics[hits] = 0
    return {key: {name: v for name, v in metrics.items() if v is not None} for key, metrics in fresh.items()}


def ad_pictures(universe: int, game: str, rows: list, at: str, problems: Problems) -> list:
    """Which picture each ad shows, and Roblox's name for pictures we have no id for."""
    known = {(r["ad"], r["asset"]) for r in rows if r["kind"] == "ad"}
    named = {r["asset"] for r in rows if r["kind"] == "asset"}
    lines = []
    try:
        for campaign in pages(universe, game, f"/ads-management/v1/campaigns?targetUniverseIds={universe}",
                              "campaigns"):
            for ad in pages(universe, game, f"/ads-management/v1/campaigns/{campaign['id']}/ads", "ads"):
                asset = str(ad.get("creativeAssetId") or "")
                if asset and (ad["id"], asset) not in known:
                    lines.append({"kind": "ad", "ad": ad["id"], "asset": asset, "campaign": campaign["id"],
                                  "name": campaign.get("name", ""), "at": at})
    except FAILURES as error:
        problems.add("Which picture each ad shows", ADS_READ, error)
    # every ad picture still without a name, not only the new ones: the last try may have failed
    for asset in sorted(({line["asset"] for line in lines} | {asset for _, asset in known}) - named):
        try:
            name = web(universe, game, f"/ads-management/v1/creatives/{asset}").get("assetName")
        except FAILURES:
            continue  # a group's picture, or not readable: it stays unmatched and the report says so
        if name:
            lines.append({"kind": "asset", "asset": asset, "name": name, "at": at})
    return lines


def home_test(universe: int, game: str, rows: list, at: str, problems: Problems) -> list:
    """Which pictures Roblox's Home test runs now, as homepage thumbnail ids."""
    try:
        configs = web(universe, game, art.PERSONAL.format(universe) + "/personalization?status=Active")
    except FAILURES as error:
        problems.add("Which pictures Home is testing", THUMBS, error)
        return []
    active = sorted(t["homepageThumbnailId"] for c in (configs.get("personalizedConfigs") or [])[:1]
                    for t in c.get("thumbnails", []) if t.get("personalizedThumbnailStatus", "Active") == "Active")
    last = store.latest(rows, "active")
    if last and last["ids"] == active or not last and not active:
        return []
    return [{"kind": "active", "ids": active, "at": at}]


def icons(listing, data: dict, now: dt.datetime, lag: int, problems: Problems) -> list:
    """What roblox_art_test says about the icon rotation, kept as its own text. Only once a rotation ran."""
    said = io.StringIO()
    try:
        if not data.get("iconTest") or not art.icon_events(art.read_log(listing)):
            return []
        with contextlib.redirect_stdout(said):
            art.icon_results(listing, data, now.date(), type("Args", (), {"lag": lag, "sources": "chart"}))
    except FAILURES as error:
        problems.add("Icon numbers", ANALYTICS, error)
        return []
    return [{"kind": "icons", "text": said.getvalue(), "at": now.isoformat(timespec="seconds")}]


def save(listing, data: dict, now: dt.datetime) -> list:
    """Store what Roblox has; returns the problem lines."""
    universe, game = data["universeId"], listing.resolve().parent.name
    at = now.isoformat(timespec="seconds")
    times = art.window([now.date() - DAYS * art.DAY, now.date() - art.DAY])
    rows, problems = store.read(universe), Problems()
    fresh = with_zeroes(*numbers(universe, game, times, problems), store.merged(rows))
    lines = store.changed(rows, fresh, at)
    lines += ad_pictures(universe, game, rows, at, problems)
    lines += home_test(universe, game, rows, at, problems)
    last = store.latest(rows, "icons")
    lines += [row for row in icons(listing, data, now, 2, problems) if not last or row["text"] != last["text"]]
    store.append(universe, lines + [{"kind": "run", "at": at, "problems": list(problems)}])
    return list(problems)
