"""The one door to Roblox: what may go through it, where the key goes, and what happens when an answer gets lost."""

import datetime as dt
import json
import unittest
from unittest import mock

from test_roblox_case import KEY, Case
from test_roblox_standin import SCOPES

from openro import store
from openro.roblox import api, routes

HOSTS = dict(routes.HOSTS)  # the real addresses, before a test puts the pretend ones in
# Everything that can change something on Roblox. A new line in routes.py has to be added here by hand, on purpose.
CHANGES = {"make game", "change game", "change place", "publish", "restart old servers", "change pictures",
           "add picture", "add start picture", "choose start pictures", "change start pictures", "add pass",
           "change pass", "add product", "change product"}


class Door(Case):
    def game(self, **more):
        return {"game": self.number, "place": self.live["place"], **more}

    def test_only_what_is_in_the_list_can_be_sent(self):
        with self.assertRaises(store.Stop):
            api.call("delete game", self.game())
        self.assertEqual(self.world.asked, [])
        self.assertEqual({name for name, row in routes.ROUTES.items() if row[4] == routes.WRITE}, CHANGES)
        self.assertEqual({name for name, row in routes.ROUTES.items() if row[0] == "PATCH"},
                         {name for name in CHANGES if name.startswith("change") or name == "publish"}
                         - {"change start pictures"})
        for name, (method, host, path, permission, _) in routes.ROUTES.items():
            with self.subTest(name=name):
                self.assertIn(method, ("GET", "POST", "PATCH"))
                self.assertRegex(HOSTS[host], r"^https://(apis|develop|games)\.roblox\.com$")
                self.assertEqual(host == "apis", name not in ("starter places", "votes"))
                self.assertNotRegex(path, r"(?i)activate|configuration|audience|restriction|user|message|robux|transaction"
                                          r"|purchase|archive|datastore|memory|badge|ban")
                self.assertIn(permission, {"", *routes.NEEDED})
                if method == "PATCH" and name not in routes.FIELDS:
                    self.assertRegex(path, r"(/\{item\}|/assets/v1/assets/\{place\})$")  # one thing for sale, or a version

    def test_a_game_can_not_be_made_public_or_get_other_settings(self):
        for name, body in (("change game", {"visibility": "PUBLIC"}), ("change game", {"privateServerPriceRobux": 5}),
                           ("change game", {"mobileEnabled": True, "voiceChatEnabled": True}), ("change game", {}),
                           ("change place", {"templatePlace": "x"}), ("change pictures", {"state": "Archived"})):
            with self.subTest(body=body), self.assertRaises(store.Stop):
                api.call(name, self.game(), body=body)
        self.assertEqual(self.world.asked, [])
        api.call("make game", body={"templatePlaceId": 900, "isPublish": True})
        self.assertEqual([game["visibility"] for game in self.world.games.values()], ["PRIVATE", "PRIVATE"])
        self.assertFalse({field for fields in routes.FIELDS.values() for field in fields}
                         & {"visibility", "ageRating", "privateServerPriceRobux", "voiceChatEnabled"})

    def test_nothing_but_numbers_and_job_names_gets_into_an_address(self):
        for wrong in ("../../x", "1/activate", "1?a=b", "", None, "0", -1, "1 2", "1\r\nx: y"):
            with self.subTest(wrong=wrong), self.assertRaises(store.Stop):
                api.call("read game", {"game": wrong})
        for wrong in ("../assets/1", "a/b", "a?b", "a\nb", ""):
            with self.subTest(wrong=wrong), self.assertRaises(store.Stop):
                api.call("upload progress", {"job": wrong})
        self.assertEqual(self.world.asked, [])

    def test_the_key_goes_in_one_header_to_roblox_and_nowhere_else(self):
        self.world.votes_are_open = True
        api.call("read game", self.game())
        api.call("starter places")
        api.call("votes", query={"universeIds": self.number})
        self.assertEqual([KEY in json.dumps(one["headers"]) for one in self.world.asked], [True, False, False])
        self.assertEqual(self.world.asked[0]["headers"]["x-api-key"], KEY)

    def test_a_redirect_is_never_followed(self):
        self.world.trouble("GET /cloud", "moved")
        with self.assertRaises(api.Refused):
            api.call("read game", self.game())
        self.assertEqual(len(self.world.asked), 1)

    def test_an_error_that_repeats_the_key_does_not_show_it(self):
        for status in (400, 401, 403, 404, 409, 500):
            self.world.trouble("GET /cloud", status)
            if status == 500:
                [self.world.trouble("GET /cloud", status) for _ in range(3)]
            with self.subTest(status=status), self.assertRaises(api.Refused) as no:
                api.call("read game", self.game())
            self.assertNotIn(KEY, str(no.exception))
            self.assertEqual(no.exception.status, status)

    def test_a_damaged_key_file_is_not_shown_either(self):
        for damaged in ("short", KEY + "\nX-Other: 1", KEY + "é"):
            store.write_text(store.private_home() / "keys/roblox", damaged)
            with self.subTest(damaged=damaged[-9:]), self.assertRaises(store.Stop) as no:
                api.call("read game", self.game())
            self.assertNotIn(damaged[:12], str(no.exception))
        self.assertEqual(self.world.asked, [])
        store.save_key("roblox", KEY)

    def test_a_missing_permission_is_named(self):
        self.world.scopes["universe.place"] = set()
        with self.assertRaises(api.Refused) as no:
            api.call("change place", self.game(), body={"serverSize": 5})
        self.assertIn("universe.place:write", str(no.exception))

    def test_a_change_is_never_sent_twice_when_the_answer_is_lost(self):
        for what in ("lost", "dead", 408, 499, 500, 503, "junk"):
            before = len(self.world.asked)
            self.world.trouble("PATCH", what)
            with self.subTest(what=what), self.assertRaises(api.Unsure):
                api.call("change place", self.game(), body={"serverSize": 5})
            self.assertEqual(len(self.world.asked) - before, 1)

    def test_a_question_is_asked_again(self):
        for what in ("dead", 503, 499):
            self.world.trouble("GET", what)
        self.assertEqual(api.call("read game", self.game())["displayName"], "Lemon Island")
        self.assertEqual((len(self.world.asked), len(self.slept)), (4, 3))
        [self.world.trouble("GET", "dead") for _ in range(4)]
        with self.assertRaises(api.Refused):
            api.call("read game", self.game())

    def test_too_many_requests_waits_as_long_as_roblox_says_and_not_for_ever(self):
        self.world.trouble("PATCH", "wait 7")
        self.world.trouble("PATCH", "wait 9")
        api.call("change place", self.game(), body={"serverSize": 5})
        self.assertEqual(self.slept, [7, 9])
        self.world.trouble("PATCH", "wait 9000")
        with self.assertRaises(api.Refused) as no:
            api.call("change place", self.game(), body={"serverSize": 6})
        self.assertIn("9000 seconds", str(no.exception))
        self.assertEqual((self.slept, self.live["serverSize"]), ([7, 9], 5))
        [self.world.trouble("PATCH", "wait 50") for _ in range(3)]
        with self.assertRaises(api.Refused):  # each one is short enough, all of them together are not
            api.call("change place", self.game(), body={"serverSize": 6})
        self.assertEqual((self.slept, self.live["serverSize"]), ([7, 9, 50, 50], 5))

    def test_an_answer_without_a_key_does_not_blame_the_key(self):
        with self.assertRaises(api.Refused) as no:
            api.call("votes", query={"universeIds": self.number})
        self.assertIn("only shows this to people who are signed in", str(no.exception))
        self.assertNotIn("The key", str(no.exception))

    def test_too_big_has_a_way_out(self):
        self.world.trouble("PATCH", 413)
        with self.assertRaises(api.Refused) as no:
            api.call("change place", self.game(), body={"serverSize": 5})
        self.assertIn("click File, then Publish", str(no.exception))

    def test_no_connection_is_said_plainly(self):
        with mock.patch.dict(api.HOSTS, {"apis": "http://127.0.0.1:9"}), self.assertRaises(api.Refused) as no:
            api.call("change place", self.game(), body={"serverSize": 5})  # it never left, so this is a no, not a maybe
        self.assertIn("internet", str(no.exception))

    def test_words_with_odd_letters_arrive_as_they_are(self):
        words = 'Sell "lemonade" & more\r\n--open-ro-x\r\n🍋 é </b>'
        api.call("change place", self.game(), body={"description": words})
        self.assertEqual(self.live["description"], words)
        api.call("add pass", self.game(), form=[("name", words), ("description", words), ("isForSale", "true"), ("price", 5)])
        self.assertEqual(self.world.sold["pass"].popitem()[1]["name"], words)


class Key(Case):
    def refused(self, value=KEY) -> str:
        with self.assertRaises(store.Stop) as no:
            api.check_key(value)
        self.assertNotIn(value[:20], str(no.exception))
        return str(no.exception)

    def test_a_good_key(self):
        self.assertEqual(api.check_key(KEY), "Connected as key my key.")
        self.assertEqual(api.user_id(), "4242")

    def test_what_is_wrong_is_said_plainly(self):
        self.assertIn("did not accept this key", self.refused("another-key-" + "x" * 40))
        for why in ("The IP address is not in the allowed list.", "The API key was moderated.", "User is moderated."):
            for status in (401, 403):
                self.world.key_refused = (status, why)
                with self.subTest(why=why, status=status):
                    self.assertIn(f'It said: "{why}"', self.refused())
        self.world.key_refused = None
        self.assertIn("does not look like", self.refused("my password is long enough"))
        self.world.key_state = {"enabled": False, "expired": False}
        self.assertIn("switched off", self.refused())
        self.world.key_state = {"enabled": True, "expired": True}
        self.assertIn("stopped working", self.refused())

    def test_every_missing_permission_is_named(self):
        for name, can in SCOPES.items():
            for one in can:
                self.world.scopes = {**{key: set(rights) for key, rights in SCOPES.items()}, name: can - {one}}
                with self.subTest(name=name, one=one):
                    said = self.refused()
                    self.assertIn(f"{name}:{one}", said)
                    self.assertEqual(said.count("("), 1)

    def test_a_key_for_some_games_says_which(self):
        self.world.only = ["7001", "7009"]
        self.assertIn("It only works for game 7001 and 7009. For any other game, also a new one", api.check_key(KEY))
        self.world.only = ["7009"]
        with self.assertRaises(api.Refused) as no:
            api.call("change place", {"game": self.number, "place": self.live["place"]}, body={"serverSize": 5})
        self.assertIn("limited to other games", str(no.exception))

    def test_a_key_that_cannot_be_checked_is_not_called_wrong(self):
        [self.world.trouble("introspect", 503) for _ in range(4)]
        self.assertIn("problem right now", self.refused())

    def test_the_days_until_roblox_switches_it_off(self):
        self.assertIsNone(api.days_left())
        api.call("read game", {"game": self.number})
        self.assertEqual(api.days_left(), (60, "unused"))
        path = store.private_home() / "roblox-key.json"
        store.write_json(path, {"used": str(dt.date.today() - dt.timedelta(days=55))})
        self.assertEqual(api.days_left(), (5, "unused"))
        self.world.key_state["expirationTimeUtc"] = f"{dt.date.today() + dt.timedelta(days=3)}T12:00:00.000Z"
        api.check_key(KEY)
        self.assertEqual(api.days_left(), (3, "end date"))
        store.forget_key("roblox")
        self.assertIsNone(api.days_left())


if __name__ == "__main__":
    unittest.main()
