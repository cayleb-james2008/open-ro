"""The half of the pretend Roblox that holds games: their settings, versions, pages and pictures. The rules it keeps are
in Roblox's pages on assets, universes, icons and thumbnails. See test_roblox_standin.py."""

from __future__ import annotations

import datetime as dt
import json

KEY = "pretend-key-" + "Zq7" * 40
ME, FRIENDS, STRANGERS = 4242, 31, 32  # the person, a group where they may edit games, and one where they may not
TEMPLATE = b"Roblox's own Baseplate"  # what a new game holds before anything is published
DEVICES = {"desktopEnabled": True, "mobileEnabled": True, "tabletEnabled": True, "consoleEnabled": False,
           "vrEnabled": False}


class No(Exception):
    """Roblox says no: a status and a body."""

    def __init__(self, status: int, body):
        super().__init__(status)
        self.status, self.body = status, body


def wrong(words: str) -> No:
    return No(400, {"code": "INVALID_ARGUMENT", "message": words})


def where(one: dict, name: str = "pageToken") -> int:
    """Where the next page starts. Only a mark it gave out itself is one."""
    mark = one["query"].get(name, ["0"])[0]
    if not mark.isdigit():
        raise wrong(f"Bad {name}.")
    return int(mark)


def moment(minutes_ago: float = 0) -> str:
    then = dt.datetime.now(dt.timezone.utc) - dt.timedelta(minutes=minutes_ago)
    return f"{then:%Y-%m-%dT%H:%M:%S}.123456789Z"


class Games:
    def open_games(self) -> None:
        self.games, self.assets = {}, {}
        self.robux, self.fee, self.adult, self.open_in_studio = 100, 0, True, False
        self.upload_error, self.picture_error, self.saves_only, self.verdict = "", "", False, "Reviewing"
        self.newest_first = True  # no page of Roblox says which end of the versions comes first

    # ------------------------------------------------------------ setting the scene

    def add_game(self, public=False, name="Baseplate", owner=ME, group=0, minutes_ago=300_000) -> int:
        game, place = self.new_number(), self.new_number()
        self.games[game] = {"place": place, "displayName": name, "description": "", "serverSize": 30, "versions": [],
                            "createTime": moment(minutes_ago), "visibility": "PUBLIC" if public else "PRIVATE",
                            "icon": "", "previews": [], "servers": [], **DEVICES,
                            **({"group": f"groups/{group}"} if group else {"user": f"users/{owner}"})}
        return game

    def add_version(self, game: dict, data: bytes, published=True, minutes_ago: float = 0) -> int:
        """What somebody did in Studio, or what an upload ends in."""
        number = max((row["number"] for row in game["versions"]), default=0) + 1
        game["versions"].append({"number": number, "published": published, "data": data, "made": moment(minutes_ago)})
        return number

    def game(self, number: int) -> dict:
        if number not in self.games:
            raise No(404, {"code": "NOT_FOUND", "message": "Universe not found."})
        return self.games[number]

    def mine(self, game: dict) -> dict:
        """Only who may edit a game can change it or see its versions."""
        if game.get("user") != f"users/{ME}" and game.get("group") != f"groups/{FRIENDS}":
            raise No(403, {"code": "PERMISSION_DENIED", "message": "The user may not edit this."})
        return game

    def of_place(self, place: int) -> dict:
        return self.mine(next((game for game in self.games.values() if game["place"] == place), None) or self.game(-1))

    # ------------------------------------------------------------ the game

    def templates(self, one):
        return 200, {"data": [{"gameTemplateType": "Generic", "universe": {"name": name, "rootPlaceId": number}}
                              for name, number in (("Racing", 901), ("Baseplate", 900))]}

    def create(self, one):
        if one["body"]["templatePlaceId"] not in (900, 901):
            raise No(400, {"errors": [{"code": 5, "message": "Invalid template"}]})
        number = self.add_game(public=one["body"]["isPublish"], minutes_ago=0)
        self.add_version(self.games[number], TEMPLATE)
        return 200, {"universeId": number, "rootPlaceId": self.games[number]["place"]}

    def read_game(self, one, number):
        game = self.game(number)
        shown = ("displayName", "description", "visibility", "user", "group", "createTime", *DEVICES)
        return 200, {"path": f"universes/{number}", "rootPlace": f"universes/{number}/places/{game['place']}",
                     **{name: game[name] for name in shown if name in game},
                     **({"discordSocialLink": game["link"]} if game.get("link") else {})}

    def change_game(self, one, number):
        game, mask = self.mine(self.game(number)), one["query"]["updateMask"][0].split(",")
        if set(mask) - {"discordSocialLink", *DEVICES}:
            raise AssertionError(f"the tests know of no reason to change {mask}")
        if "discordSocialLink" in mask:
            if not self.adult:
                raise No(403, {"code": "PERMISSION_DENIED", "message": "User is not eligible for social links."})
            game["link"] = one["body"]["discordSocialLink"]
        game.update({name: one["body"][name] for name in mask if name in DEVICES})
        return self.read_game(one, number)

    def read_place(self, one, number, place):
        game = self.game(number)
        return 200, {"root": True, **{name: game[name] for name in ("displayName", "description", "serverSize")}}

    def change_place(self, one, number, place):
        if self.open_in_studio:
            raise No(409, {"code": "ABORTED", "message": "The place is open in Team Create."})
        game = self.mine(self.game(number))
        for name in one["query"]["updateMask"][0].split(","):
            value = one["body"][name]
            game[name] = value.replace("badword", "#######") if isinstance(value, str) else value
        return self.read_place(one, number, place)

    # ------------------------------------------------------------ versions

    def change_asset(self, one, place):
        game, about = self.of_place(place), json.loads(one["form"]["request"])
        if "updateMask" in one["query"]:
            self.allowed(one, "asset:write", place)
            return 200, self.change_pictures(game, about, one["query"]["updateMask"][0].split(","))
        self.allowed(one, "universe:publish", place)
        data, kind = one["form"]["fileContent"], one["kinds"]["fileContent"]
        if not (str(about["assetId"]) == str(place) and about["assetType"] == "Place" and about["published"] is True):
            raise wrong("Not a place that is to be published.")
        if kind != ("application/octet-stream" if data.startswith(b"<roblox!") else "application/xml"):
            raise wrong(f"The file is not {kind}.")
        if self.upload_error:
            return 200, self.job({"error": {"code": "INVALID_ARGUMENT", "message": self.upload_error}})
        version = self.add_version(game, data, published=not self.saves_only)
        return 200, self.job({"response": {"path": f"assets/{place}", "revisionId": str(version),
                                           "isPublished": not self.saves_only}})

    def list_versions(self, one, place):
        query, game = one["query"], self.of_place(place)
        if query.get("filter", ["published == true"]) != ["published == true"]:
            raise wrong("Bad filter.")
        if not 1 <= int(query.get("maxPageSize", ["8"])[0]) <= 50:
            raise wrong("Bad page size.")
        found = [row for row in game["versions"] if row["published"] or "filter" not in query]
        found, at = found[::-1] if self.newest_first else found, where(one)
        shown = [{"path": f"assets/{place}/versions/{row['number']}", "createTime": row["made"],
                  **({"published": True} if row["published"] else {})} for row in found[at:at + 3]]
        return 200, {"assetVersions": shown, **({"nextPageToken": str(at + 3)} if found[at + 3:] else {})}

    # ------------------------------------------------------------ servers

    def play(self, game: dict, *versions: int) -> None:
        """People are playing: one server for each of these versions."""
        game["servers"] = [{"version": number, "closes in": None} for number in versions]

    def restart_servers(self, one, number):
        """It leaves the servers that run the newest version alone, unless it is told to close every one."""
        game, body = self.mine(self.game(number)), one["body"]
        wait = body.get("bleedOffDurationMinutes", 0) if body.get("bleedOffServers") else 0
        if body.get("bleedOffServers") and not 1 <= wait <= 60:
            raise wrong("bleed_off_duration_minutes must be between 1 and 60.")
        if set(body.get("placeIds", [])) - {game["place"]}:
            raise wrong("A place is not part of this universe.")
        newest = max((row["number"] for row in game["versions"] if row["published"]), default=0)
        for server in game["servers"]:
            if body.get("closeAllVersions") or server["version"] != newest:
                server["closes in"] = wait
        return 200, {}

    # ------------------------------------------------------------ pictures

    def read_asset(self, one, place):
        game = self.of_place(place)
        return 200, {name: game[name] for name in one["query"]["readMask"][0].split(",") if game[name]}

    def change_pictures(self, game: dict, about: dict, mask: list[str]) -> dict:
        """Takes a moment, and only counts when it is done."""
        owner = {"groupId": game["group"][7:]} if "group" in game else {"userId": str(ME)}
        for path in [about["icon"]] if "icon" in about else [row.get("asset") for row in about["previews"]]:
            made = self.assets.get(str(path))
            if not made or made["owner"] != owner or made["privacy"] != "OpenUse":
                raise wrong("The image is not there, not open for use, or somebody else's.")
        if len(about.get("previews", [])) > 10:
            raise wrong("Too many previews.")
        if self.picture_error:
            return self.job({"error": {"code": "INVALID_ARGUMENT", "message": self.picture_error}}, waits=0)
        return self.job({"response": {"assetId": str(game["place"])}},
                        lambda: game.update({name: about[name] for name in mask}), waits=1)

    def add_picture(self, one):
        about = json.loads(one["form"]["request"])
        owner = about["creationContext"]["creator"]
        if about["assetType"] != "Image" or owner not in ({"userId": str(ME)}, {"groupId": str(FRIENDS)}):
            raise wrong("Not an image of yours.")
        if self.fee > about["creationContext"].get("expectedPrice", self.fee):
            raise wrong("The price is higher than expected.")
        self.robux -= self.fee
        number = self.new_number()
        self.assets[f"assets/{number}"] = {"data": one["form"]["fileContent"], "name": about["displayName"],
                                           "owner": owner, "privacy": about["creationContext"].get("assetPrivacy")}
        return 200, self.job({"response": {"assetId": str(number),
                                           "moderationResult": {"moderationState": self.verdict}}})