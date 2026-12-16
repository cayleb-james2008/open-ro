"""roblox_new_experience.py: the browser is the only stand-in; it answers the calls Creator Hub would."""
import json

import pytest

import roblox_new_experience as new

GROUP = 346985076


class Page:
    def __init__(self, existing=(), privacy="Private", who="Chrono_H3X"):
        self.calls, self.existing, self.privacy, self.who = [], list(existing), privacy, who

    def evaluate(self, script, arg):
        method, url, body = arg["method"], arg["url"], arg.get("body")
        self.calls.append((method, url, body))
        if url.endswith("/users/authenticated"):
            return {"status": 200 if self.who else 401, "data": {"name": self.who, "id": 1}}
        if "/groups/" in url and method == "GET":
            return {"status": 200, "data": {"data": self.existing, "nextPageCursor": None}}
        if "universes/create" in url:
            return {"status": 200, "data": {"universeId": 11, "rootPlaceId": 22}}
        if method == "PATCH":
            return {"status": 200, "data": {}}
        uid = int(url.rsplit("/", 1)[1])
        place = next((u["rootPlaceId"] for u in self.existing if u["id"] == uid), 22)
        return {"status": 200, "data": {"id": uid, "rootPlaceId": place, "privacyType": self.privacy,
                                        "creatorType": "Group", "creatorTargetId": GROUP}}


def test_creates_a_private_group_game_and_names_it():
    page = Page()
    got = new.ensure(page, "Steal and Smith", GROUP)
    assert got == {"universeId": 11, "placeId": 22, "created": True}
    posts = [c for c in page.calls if c[0] == "POST"]
    assert posts == [("POST", f"https://apis.roblox.com/universes/v1/universes/create?groupId={GROUP}",
                      {"templatePlaceId": new.BASEPLATE})]
    renames = {url for method, url, body in page.calls if method == "PATCH" and body == {"name": "Steal and Smith"}}
    assert renames == {"https://develop.roblox.com/v2/places/22",
                       "https://develop.roblox.com/v2/universes/11/configuration"}


def test_reuses_the_group_game_of_that_name_instead_of_making_another():
    page = Page(existing=[{"id": 5, "name": "steal and smith", "rootPlaceId": 6}])
    assert new.ensure(page, "Steal and Smith", GROUP) == {"universeId": 5, "placeId": 6, "created": False}
    assert not [c for c in page.calls if c[0] == "POST"]


@pytest.mark.parametrize("page,why", [(Page(who=None), "signed in"), (Page(privacy="Public"), "not private")])
def test_stops_when_signed_out_or_the_new_game_is_not_private(page, why):
    with pytest.raises(SystemExit, match=why):
        new.ensure(page, "Steal and Smith", GROUP)


def test_a_game_that_could_not_be_named_is_still_reported():
    class Half(Page):
        def evaluate(self, script, arg):
            if arg["method"] == "PATCH":
                return {"status": 500, "data": {"errors": ["busy"]}}
            return super().evaluate(script, arg)

    with pytest.raises(SystemExit, match=r"game 11 \(place 22\) was created"):
        new.ensure(Half(), "Steal and Smith", GROUP)


def test_maps_the_key_without_dropping_other_games(tmp_path):
    listed = tmp_path / "universes.json"
    listed.write_text(json.dumps({"1": "a"}))
    new.remember_key(listed, 11, "steal_key")
    assert json.loads(listed.read_text()) == {"1": "a", "11": "steal_key"}