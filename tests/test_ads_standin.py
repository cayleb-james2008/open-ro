"""A pretend Roblox ads service. Shapes, limits and refusals are from Roblox's own pages, December 2026.

It also watches the money rule from outside: `uncovered` lists every request that could have cost more than what was set
aside at the moment it arrived.
"""

from __future__ import annotations

import datetime as dt
import re
import uuid

from openro.ads import money
from test_ads_door import No
from test_ads_standin_numbers import Numbers

KEY = "pretend-ads-key-" + "Qx9" * 30
SCOPES = {"ad.campaign": ["read", "write"], "ad.billing": ["read"], "universe.analytics": ["read"]}
ZONE = dt.timezone(dt.timedelta(hours=-8))  # of the ads account
FIELDS = {"autoReloadAdCreditEnabled", "billingAccountId", "budget", "creativeAssetIds", "idempotencyKey", "name", "objective",
          "paymentType", "schedule", "targetUniverseId", "targeting", "video"}


def no(status: int, message: str, reason: str = "", field: str = "", link: str = "") -> No:
    code = {400: "INVALID_ARGUMENT", 403: "PERMISSION_DENIED", 404: "NOT_FOUND", 409: "ABORTED"}.get(status, "X")
    return No(status, {"status": status, "title": "No", "detail": message, "errors": [
        {"code": code, "message": message, **({"reason": reason} if reason else {}), **({"field": field} if field else {}),
         **({"actionUrl": link} if link else {})}]})


def moment(when: dt.datetime) -> str:
    return f"{when.astimezone(dt.timezone.utc):%Y-%m-%dT%H:%M:%SZ}"


class RobloxAds(Numbers):
    def __init__(self):
        super().__init__()
        self.scopes, self.key_state = {name: list(can) for name, can in SCOPES.items()}, {"enabled": True, "expired": False}
        self.game, self.public, self.words = "777", True, "Squeeze lemons, sell lemonade and grow your island. " * 3
        self.second_game = "888"  # of the same person
        self.page, self.library, self.owner_ok, self.blocked = ["11", "12", "13"], [], True, ""
        self.account = {"id": str(uuid.uuid4()), "displayName": "Mine", "status": "ACTIVE", "type": "SELF_SERVICE",
                        "creator": {"userId": "4242"}}
        self.credit, self.has_account, self.least, self.say_least = 100_000_000, True, 5_000_000, True
        self.campaigns, self.ads, self.keys, self.uncovered, self.change_new, self.in_progress = {}, {}, {}, [], None, set()
        self.made = []  # (cents, days) of every campaign, as it was asked for
        self.advice, self.review, self.closed = ["5000000", "10000000", "20000000"], "APPROVED", False

    # ------------------------------------------------ what a test sets up
    @property
    def only(self) -> dict:
        assert len(self.campaigns) == 1, f"{len(self.campaigns)} campaigns"
        return next(iter(self.campaigns.values()))

    def only_first(self) -> dict:
        return next(iter(self.campaigns.values()))

    def can_cost(self) -> list[tuple]:
        """(mark, cents) of every campaign that has not ended, so a click could make it cost something."""
        return [(row["name"].rsplit(" ", 1)[-1], int(row["budget"]["amountMicros"]) // 10_000)
                for number, row in self.campaigns.items()
                if not {"CANCELLED", "COMPLETED"} & set(self.show(number).get("deliveryStatusReasons") or [])]

    def is_theirs(self, game) -> bool:
        return self.owner_ok and game in (self.game, self.second_game)

    def by_hand(self, on: bool) -> None:
        """Somebody pauses or goes on with everything on Roblox's own page."""
        for mark, _ in self.can_cost():
            next(row for row in self.campaigns.values() if row["name"].endswith(mark))["status"] = "ACTIVE" if on else "PAUSED"

    def costs(self, number: str) -> bool:
        return self.show(number)["deliveryStatus"] == "SERVING"

    def budget(self, number: str) -> int:
        return int(self.campaigns[number]["budget"]["amountMicros"]) // 10_000

    # ------------------------------------------------ requests
    def work_out(self, one: dict):
        if one["path"].startswith("/games-host/"):
            if one["path"].endswith("/media"):
                return 200, {"data": [{"assetTypeId": 1, "assetType": "Image", "imageId": int(number), "approved": True}
                                      for number in self.page] + [{"assetType": "YouTubeVideo", "imageId": None}]}
            return 200, {"data": [{"id": int(self.game), "name": "Lemon Island", "description": self.words}]}
        if one["path"].endswith("/introspect"):
            if one["body"]["apiKey"] != KEY:
                raise No(400, {"code": "INVALID_ARGUMENT", "message": "Bad key"})
            return 200, {"name": "ads", "authorizedUserId": 4242, **self.key_state,
                         "scopes": [{"name": name, "operations": can} for name, can in self.scopes.items()]}
        for method, pattern, scope, run in ROUTES:
            hit = re.fullmatch(pattern, one["path"])
            if method == one["method"] and hit:
                if one["headers"].get("x-api-key") != KEY or not self.key_state["enabled"] or self.key_state["expired"]:
                    raise No(401, {"errors": [{"code": 0, "message": "Invalid API Key"}]})
                name, _, can = scope.partition(":")
                if scope and can not in self.scopes.get(name, ()):
                    raise No(403, {"errors": [{"code": 0, "message": "The key does not have the scope."}]})
                return run(self, one, *hit.groups())
        raise No(404, {"errors": [{"code": 0, "message": "NotFound"}]})

    def universe(self, one, number):
        return 200, {"path": f"universes/{number}", "visibility": "PUBLIC" if self.public else "PRIVATE"}

    def types(self) -> list[str]:
        return [] if self.closed else ["CREDIT_CARD"] + (["ADS_CREDIT"] if self.credit >= self.least else [])

    def options(self, one):
        game = one["query"]["universeId"][0]
        if not self.is_theirs(game):
            raise no(403, "You can't advertise this experience.", "UNIVERSE_NOT_ADVERTISABLE")
        details = [{"code": "BLOCKED", "message": self.blocked, "remediation": "Read the rules."}] if self.blocked else []
        return 200, {
            "eligibility": {"universeId": game, "eligible": not details, **({"reasons": ["BLOCKED"], "details": details}
                                                                                 if details else {})},
            "objectiveOptions": [{"objective": "PLAYS", "available": True, "supportsTargeting": True, "audienceTypes": []}],
            "billingAccounts": [{**self.account, "paymentTypes": self.types(), "paymentStatus": "DISABLED" if self.closed else "READY"}]
            if self.has_account else [],
            "budgetConstraints": [{"budgetType": kind, "minimumAmountMicros": str(self.least), "maximumDurationInDays": 3650}
                                  for kind in ("DAILY", "LIFETIME")] if self.say_least else [],
            "creativeRequirements": {"minimumCount": 1, "maximumCount": 25, "acceptedAssetTypes": ["IMAGE"]}}

    def billing(self, one, number):
        if number != self.account["id"]:
            raise no(404, "Not found.")
        return 200, {**self.account, "adCreditBalanceMicros": str(self.credit), "supportedPaymentTypes": self.types(),
                     "timeZone": "America/Los_Angeles"}

    def creatives(self, one):
        return 200, {"creatives": self.library}

    def recommend(self, one):
        self.context(one["body"], {"campaignContext"})
        return 200, {"budgetOptionsMicros": self.advice, "budgetType": "DAILY", "durationOptionsInDays": [7, 14],
                     "recommendedBudgetMicros": self.advice[len(self.advice) // 2] if self.advice else "0"}

    def estimate(self, one):
        self.context(one["body"], {"campaignContext", "forecastInput", "forecastScope"})
        total, scope = int(one["body"]["forecastInput"]["budget"]["amountMicroUsd"]), one["body"]["forecastScope"]
        if scope["budgetType"] != "LIFETIME" or scope["durationInDays"] < 1:
            raise no(400, "Bad scope.")
        return 200, {"predicted": "OUTCOME", "outcome": {"outcomeType": "PLAYS", "lifetimeValueRange": {
            "lowerBound": total // 400_000, "upperBound": total // 150_000}}}

    def context(self, body: dict, fields: set) -> None:
        asks = body.get("campaignContext") or {}
        if set(body) != fields or set(asks) != {"objective", "targetUniverseId"} or not self.is_theirs(asks["targetUniverseId"]):
            raise no(400, "Unknown field.", "UNKNOWN_FIELD")

    # ------------------------------------------------ campaigns
    def problem(self, body: dict) -> No | None:
        budget, plan = body.get("budget") or {}, body.get("schedule") or {}
        days = plan.get("durationInDays")
        if set(body) - FIELDS or set(budget) - {"type", "amountMicros"} or set(plan) - {"startTime", "durationInDays"}:
            return no(400, "Unknown field.", "UNKNOWN_FIELD")
        if not isinstance(budget.get("amountMicros"), str) or not budget["amountMicros"].isdigit() or type(days) is not int:
            return no(400, "A number has to be written as text.")
        uuid.UUID(body["idempotencyKey"])
        amount = int(budget["amountMicros"])
        if budget["type"] == "LIFETIME" and days < 1:
            return no(400, "A lifetime budget needs an end date.")
        daily = amount // days if budget["type"] == "LIFETIME" else amount
        if daily < self.least:
            return no(400, f"budget.amountMicros must be at least {self.least * days}.", "BELOW_MINIMUM", "budget.amountMicros")
        if dt.datetime.fromisoformat(plan["startTime"].replace("Z", "+00:00")) < self.now():
            return no(400, "schedule.startTime must not be in the past.", "INVALID_VALUE", "schedule.startTime")
        if body["paymentType"] == "ADS_CREDIT" and self.credit < daily:
            return no(400, "Not enough ad credit.", "INSUFFICIENT_AD_CREDIT", "budget.amountMicros",
                      "https://create.roblox.com/advertise/billing")
        if not self.is_theirs(body["targetUniverseId"]) or self.blocked:
            return no(403, "You can't advertise this experience.", "UNIVERSE_NOT_ADVERTISABLE")
        if not set(body["creativeAssetIds"]) <= {*self.page, *(row["assetId"] for row in self.library)}:
            return no(400, "Unknown picture.", field="creativeAssetIds")
        return None

    def validate(self, one):
        found = self.problem(one["body"])
        return 200, {"valid": not found, "errors": found.body["errors"] if found else [], "warnings": [],
                     "resolvedBillingAccountId": self.account["id"]}

    def create(self, one):
        body, key = one["body"], one["body"].get("idempotencyKey")
        if key in self.in_progress:
            raise no(429, "The first request is still in progress.")
        if key in self.keys and self.now() - self.keys[key][1] < dt.timedelta(hours=24):
            return 200, self.show(self.keys[key][0])
        found = self.problem(body)
        if found:
            raise found
        number, start = str(uuid.uuid4()), dt.datetime.fromisoformat(body["schedule"]["startTime"].replace("Z", "+00:00"))
        last = (start.astimezone(ZONE) + dt.timedelta(days=body["schedule"]["durationInDays"])).replace(
            hour=0, minute=0, second=0, microsecond=0) - dt.timedelta(seconds=1)
        made = {name: value for name, value in body.items() if name != "idempotencyKey"}
        self.campaigns[number] = {**made, "id": number, "status": "ACTIVE", "createTime": moment(self.now()),
                                  "schedule": {**body["schedule"], "endTime": moment(last)}, **(self.change_new or {})}
        self.ads[number] = [{"id": f"ad-{self.new_number()}", "creativeAssetId": picture, "status": "ACTIVE",
                             "reviewStatus": self.review, "deliveryStatus": "SERVING"} for picture in body["creativeAssetIds"]]
        self.keys[key] = (number, self.now())
        self.made.append((int(body["budget"]["amountMicros"]) // 10_000, body["schedule"]["durationInDays"]))
        self.covered(self.campaigns[number])
        return 200, self.show(number)

    def covered(self, campaign: dict) -> None:
        """Was all of it set aside when the request arrived?"""
        mark = campaign["name"].rsplit(" ", 1)[-1]
        asked = int(campaign["budget"]["amountMicros"]) // 10_000
        if not self.change_new and (campaign["budget"]["type"] != "LIFETIME" or money.held(mark) < asked):
            self.uncovered.append(campaign["name"])

    def show(self, number: str) -> dict:
        row, now = self.campaigns[number], self.now()
        start, end = (dt.datetime.fromisoformat(row["schedule"][name].replace("Z", "+00:00")) if row["schedule"].get(name)
                      else None for name in ("startTime", "endTime"))
        reasons, state = [], "NOT_SERVING"
        if row["status"] == "CANCELLED":
            reasons = ["CANCELLED"]
        elif end and now > end:
            reasons = ["COMPLETED"]
        elif row["status"] == "PAUSED":
            reasons = ["PAUSED"]
        elif now < start:
            reasons = ["SCHEDULED"]
        elif self.review == "IN_REVIEW":
            state = "IN_REVIEW"
        elif self.review == "REJECTED":
            state, reasons = "REJECTED", ["CLICK_BAIT"]
        elif self.credit < 1_000_000:
            reasons = ["INSUFFICIENT_AD_CREDIT"]
        else:
            state, reasons = "SERVING", ["LEARNING"] if now - start < dt.timedelta(days=1) else []
        return {**row, "deliveryStatus": state, **({"deliveryStatusReasons": reasons} if reasons else {})}

    def listing(self, one):
        """Those for one game, or without a game those of the person's own account. Two at a time, with an empty page in the
        middle, because the real one may do that too."""
        games = one["query"].get("targetUniverseIds")
        if games and not all(self.is_theirs(game) for game in games):
            raise no(403, "You can't advertise this experience.", "UNIVERSE_NOT_ADVERTISABLE")
        if not games and not self.has_account:
            raise no(403, "Open an ads account first.", "BILLING_ACCOUNT_REQUIRED")
        numbers = [number for number, row in self.campaigns.items() if (row["targetUniverseId"] in games if games else
                                                                        row["billingAccountId"] == self.account["id"])]
        at = int(one["query"].get("pageToken", ["0"])[0])
        first = 2 * max(0, at - 1)
        rows, more = [] if at == 1 else numbers[first:first + 2], at == 0 or len(numbers) > max(2, first + 2)
        return 200, {"campaigns": [self.show(number) for number in rows], **({"nextPageToken": str(at + 1)} if more else {})}

    def known(self, number: str) -> dict:
        if number not in self.campaigns:
            raise no(404, "Campaign not found.")
        return self.campaigns[number]

    def one_campaign(self, one, number):
        row = self.known(number)
        if one["method"] == "PATCH":
            body = one["body"]
            if set(body) != {"status"} or body["status"] not in ("ACTIVE", "PAUSED", "CANCELLED"):
                raise no(400, "Unknown field.", "UNKNOWN_FIELD")
            over = {"CANCELLED", "COMPLETED"} & set(self.show(number).get("deliveryStatusReasons") or [])
            if over and not (row["status"] == body["status"] == "CANCELLED"):
                raise No(400, {"status": 400, "errors": [{"code": "FAILED_PRECONDITION", "message": "The campaign has ended."}]})
            row["status"] = body["status"]
            if body["status"] == "ACTIVE":
                self.covered(row)
        return 200, self.show(number)

    def ad_list(self, one, number):
        self.known(number)
        return 200, {"ads": self.ads[number]}

    def one_ad(self, one, number, ad):
        self.known(number)
        row = next((row for row in self.ads[number] if row["id"] == ad), None)
        if not row or set(one["body"]) != {"status"} or one["body"]["status"] not in ("ACTIVE", "PAUSED"):
            raise no(404 if not row else 400, "No.")
        row["status"] = one["body"]["status"]
        return 200, row


A, C, R = "/ads-management/v1", "/ads-management/v1/campaigns", RobloxAds
READ, WRITE, SEE = "ad.campaign:read", "ad.campaign:write", "universe.analytics:read"
ROUTES = [
    ("GET", r"/cloud/v2/universes/(\d+)", "", R.universe), ("GET", A + "/campaign-options", READ, R.options),
    ("GET", A + "/billing-accounts/([^/]+)", "ad.billing:read", R.billing), ("GET", A + "/creatives", READ, R.creatives),
    ("POST", A + "/billing-accounts/([^/]+)/ad-credit-conversions:preview", "ad.billing:read", R.price),
    ("POST", A + "/campaign-recommendations", READ, R.recommend), ("POST", A + "/performance-estimates", READ, R.estimate),
    ("POST", C + ":validate", WRITE, R.validate), ("POST", C, WRITE, R.create), ("GET", C, READ, R.listing),
    ("GET", C + "/([^/]+)", READ, R.one_campaign), ("PATCH", C + "/([^/]+)", WRITE, R.one_campaign),
    ("GET", C + "/([^/]+)/ads", READ, R.ad_list), ("PATCH", C + "/([^/]+)/ads/([^/]+)", WRITE, R.one_ad),
    ("POST", r"/analytics-query-api/v1/universes/(\d+)/metrics", SEE, R.metrics),
    ("GET", r"/analytics-query-api/v1/universes/(\d+)/operations/metrics/(\w+)", SEE, R.progress),
]
