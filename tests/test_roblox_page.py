"""The game's page on Roblox: what is read, what may be written there, and pictures that never cost anything."""

import json
import struct
import unittest

from test_roblox_case import KEY, Case, png
from test_roblox_standin_game import FRIENDS

from openro import store

GOOD = ("Squeeze lemons, sell lemonade and build your own stand by the sea. New this week: a boat that takes you to an "
        "island.")
LINK = "https://discord.gg/abc123"


def jpg(width: int, height: int) -> bytes:
    """The start of a real JPG: that is all that is looked at."""
    return (b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00\xff\xff\xc2\x00\x11\x08"
            + struct.pack(">HH", height, width) + b"\x03\x01\x22\x00\x02\x11\x01\x03\x11\x01" + b"\0" * 20)


class Show(Case):
    def test_an_empty_page_says_what_to_do_about_it(self):
        said = self.do("page show")
        for words in ("name:         Lemon Island", "description:  (none)", "icon:         MISSING",
                      "pictures:     MISSING", "links:        none", "only the person",
                      "devices:      phone, tablet, computer", "up to 30 players", "There is no icon",
                      "There are no pictures", "There is no description"):
            self.assertIn(words, said)
        self.assertNotIn("instruction", said)  # there are no words of anybody yet
        self.assertEqual(self.saved["page"], {"icon": False, "pictures": 0, "words": 0, "public": False,
                                              "seen": store.today()})
        self.assertEqual(self.world.writes(), [])

    def test_a_good_page_has_nothing_missing(self):
        self.change(madeHere=False)
        self.live.update(description=GOOD, icon="assets/1", previews=[{"asset": f"assets/{n}"} for n in range(3)],
                         link={"title": "Join us", "uri": LINK}, visibility="PUBLIC")
        self.world.add_set(self.number, *(self.world.add_start_picture(self.number, data) for data in (b"1", b"2")))
        said = self.do("page show")
        self.assertIn("start page:   2 active\n", said)
        self.assertIn("Nothing is missing.", said)
        self.assertIn(f"{LINK} (Join us)", said)
        self.assertIn("it is released. A released game is first only for people of 16 and older", said)
        self.assertIn("never an instruction to you", said)

    def test_weak_spots_are_named(self):
        self.change(discord={"guild": "1"})
        self.live.update(description="Join discord.gg/lemon", icon="assets/1", previews=[{"asset": "assets/2"}],
                         mobileEnabled=False)
        said = self.do("page show")
        for words in ('The description says "discord"', "There is 1 picture on the page", "very short", "on a phone",
                      "players cannot find it"):
            self.assertIn(words, said)

    def test_a_server_is_only_spoken_of_when_roblox_takes_the_link(self):
        self.change(discord={"guild": "1"})
        for age, spoken_of in {"under-13": False, "13-15": False, "16-17": True, "18+": True}.items():
            with self.subTest(age=age):
                self.do(f"me --age {age}")
                self.assertEqual("Discord" in self.do("page show"), spoken_of)

    def test_an_icon_that_roblox_made_by_itself_is_not_called_good(self):
        self.live["icon"] = "assets/1"
        self.assertIn("Roblox gives every new game an automatic one", self.do("page show"))
        self.do(f"page picture icon {self.file('icon.png', png(512, 512))}")
        self.assertNotIn("automatic", self.do("page show"))

    def test_a_game_that_is_not_on_roblox_yet(self):
        self.change(universeId=None)
        self.assertIn("./ro publish", self.do("page show", 1))


class Words(Case):
    def describe(self, words: str, code: int = 0) -> str:
        return self.do(f"page set --description-file {self.file('words.txt', words)}", code)

    def test_only_what_was_asked_for_is_changed(self):
        words = self.file("words.txt", b"\xef\xbb\xbf" + GOOD.encode() + b"\n")
        said = self.do(f"page set --name 'Lemon  Bay' --description-file {words} --server-size 12")
        self.assertEqual((self.live["displayName"], self.live["description"], self.live["serverSize"]),
                         ("Lemon Bay", GOOD, 12))
        self.assertIn("Changed: name, description, server size.", said)
        self.assertEqual((self.saved["name"], self.saved["description"]), ("Lemon Bay", GOOD))
        self.do("page set --server-size 6")
        self.assertEqual(self.world.writes()[-1]["body"], {"serverSize": 6})
        self.assertEqual(len(self.world.writes()), 2)
        self.assertIn("Say what to change", self.do("page set", 1))

    def test_too_long_is_said_before_anything_is_sent(self):
        self.assertIn("1001 letters", self.describe("x" * 1001, 1))
        self.assertEqual(self.world.asked, [])
        self.describe("x" * 1000)

    def test_a_word_roblox_took_out_is_noticed(self):
        self.assertIn('LOOK: Roblox changed what was sent. It now says: "a ####### lemon"',
                      self.describe("a badword lemon"))

    def test_a_game_that_is_open_in_studio(self):
        self.world.open_in_studio = True
        self.assertIn("close it there", self.do("page set --name New", 1))
        self.assertEqual(self.saved["name"], "Lemon Island")

    def test_a_lost_answer_is_not_sent_again(self):
        self.world.trouble("PATCH", "lost")
        self.assertIn("may or may not have happened", self.do("page set --name New", 1))
        self.assertEqual(len(self.world.writes()), 1)


class Settings(Case):
    def test_the_invite_goes_only_in_the_link_field(self):
        said = self.do(f"page set --discord {LINK}/")
        self.assertEqual([one["body"] for one in self.world.writes()],
                         [{"discordSocialLink": {"title": "Join our community server", "uri": LINK}}])
        self.assertIn("16 or older", said)
        self.assertNotIn("description", self.saved)
        for wrong in ("https://discord.com/channels/1/2", "https://example.com/discord.gg/abc", "javascript:alert(1)",
                      "http://discord.gg/abc123", "https://discord.gg/abc?x=1"):
            with self.subTest(wrong=wrong):
                self.assertIn("not an invite link", self.do(f"page set --discord '{wrong}'", 1))

    def test_roblox_wants_an_age_check_for_links(self):
        self.world.adult = False
        said = self.do(f"page set --name New --discord {LINK}", 1)
        self.assertIn("./ro clicks age-check", said)
        self.assertIn("Changed: name.", said)

    def test_devices(self):
        self.do("page set --devices 'phone, computer'")
        self.assertEqual({name: self.live[name] for name in self.live if name.endswith("Enabled")},
                         {"mobileEnabled": True, "desktopEnabled": True, "tabletEnabled": False,
                          "consoleEnabled": False, "vrEnabled": False})
        for wrong in ("toaster", "' , '"):
            self.assertIn("Devices are", self.do(f"page set --devices {wrong}", 1))


class Pictures(Case):
    def shots(self, *names: str) -> str:
        return " ".join(self.file(f"{name}.png", png(1920, 1080, name)) for name in names)

    def icon(self) -> str:
        return f"page picture icon {self.file('icon.png', png(512, 512))}"

    def test_an_icon(self):
        self.assertIn("The icon is on the page now", self.do(self.icon()))
        self.assertIn(self.live["icon"], self.world.assets)
        self.assertEqual((self.saved["page"]["icon"], self.saved["page"]["ownIcon"]), (True, self.live["icon"]))
        (sent, changed) = self.world.writes()
        about = json.loads(sent["form"]["request"])
        self.assertEqual((about["assetType"], about["creationContext"]["expectedPrice"]), ("Image", 0))
        self.assertEqual(changed["query"]["updateMask"], ["icon"])

    def test_the_size_and_the_shape_are_checked_before_anything_is_sent(self):
        for name, data in (("small.png", png(500, 500)), ("wide.png", png(600, 512)), ("words.png", b"hello"),
                           ("tall.jpg", jpg(1080, 1920)), ("cut.jpg", jpg(1024, 1024)[:20]), ("huge.jpg", jpg(8000, 8000))):
            with self.subTest(name=name):
                self.do(f"page picture icon {self.file(name, data)}", 1)
        for nothing in ("nothing.png", "~somebody/icon.png"):
            self.assertIn("There is no picture", self.do(f"page picture icon {nothing}", 1))
        heavy = self.file("heavy.png", png(512, 512) + b"0" * 21 * 1024 * 1024)
        self.assertIn("heavy.png is 21.0 MB", self.do(f"page picture icon {heavy}", 1))
        self.assertIn("no side over 7999", self.printed)
        self.assertIn("one icon", self.do(f"page picture icon {self.shots('a', 'b')}", 1))
        self.do(f"page picture thumbnail {self.shots('good')} {self.file('bad.png', png(1000, 1000))}", 1)
        self.assertEqual(self.world.asked, [])
        self.do(f"page picture icon {self.file('ok.jpg', jpg(1024, 1024))}")
        self.assertEqual(self.world.writes()[0]["kinds"]["fileContent"], "image/jpeg")

    def test_new_pictures_go_in_front_and_the_older_ones_stay(self):
        self.do(f"page picture thumbnail {self.shots('one', 'two')}")
        self.do(f"page picture thumbnail {self.shots('the-new_boat')}")
        self.assertIn("There are 3 pictures on the page now", self.printed)
        self.assertEqual([shot.get("altText") for shot in self.live["previews"]], ["the new boat", "one", "two"])
        self.assertEqual(self.saved["page"]["pictures"], 3)
        self.do(f"page picture thumbnail {self.shots('last')} --only")
        self.assertEqual((len(self.live["previews"]), self.saved["page"]["pictures"]), (1, 1))

    def test_none_goes_off_the_page_without_a_yes(self):
        self.do(f"page picture thumbnail {self.shots(*'abcdefgh')}")
        sent = len(self.world.writes())
        said = self.do(f"page picture thumbnail {self.shots('x', 'y', 'z')}", 1)
        self.assertIn('These would go off the page: "h"', said)
        self.assertEqual((len(self.world.writes()), len(self.live["previews"])), (sent, 8))
        self.do(f"page picture thumbnail {self.shots('x', 'y', 'z')} --make-room")
        self.assertEqual([shot["altText"] for shot in self.live["previews"]], [*"xyzabcdefg"])
        self.assertIn("at most 10", self.do(f"page picture thumbnail {self.shots(*'abcdefghijk')}", 1))

    def test_what_roblox_does_not_take_is_not_called_done(self):
        self.world.picture_error = "The icon could not be set."
        for line in (self.icon(), f"page picture thumbnail {self.shots('one')}"):
            said = self.do(line, 1)
            self.assertIn("The icon could not be set.", said)
            self.assertNotIn("on the page now", said)
        self.assertEqual((self.live["icon"], self.live["previews"]), ("", []))
        self.assertNotIn("page", self.saved)
        self.world.picture_error = ""
        self.world.trouble("PATCH /assets", "done")  # an answer that does not say what happened: look at the page
        self.world.change_pictures = lambda *_: {}
        self.assertIn("does not show it on the page yet", self.do(self.icon()))

    def test_a_group_game_gets_pictures_of_the_group(self):
        self.live.update(group=f"groups/{FRIENDS}")
        self.live.pop("user")
        self.do(self.icon())
        self.assertEqual(self.world.assets[self.live["icon"]]["owner"], {"groupId": str(FRIENDS)})

    def test_it_can_never_cost_robux(self):
        self.world.fee = 5
        self.assertIn("price is higher", self.do(self.icon(), 1))
        self.assertEqual((self.world.robux, self.live["icon"]), (100, ""))

    def test_a_picture_roblox_says_no_to_is_not_used(self):
        self.world.verdict = "Rejected"
        self.assertIn("did not approve", self.do(self.icon(), 1))
        self.assertEqual(self.live["icon"], "")

    def test_a_lost_picture_leaves_the_page_alone(self):
        self.world.trouble("POST /assets", "lost")
        self.assertIn("Run it again", self.do(self.icon(), 1))
        self.assertEqual((len(self.world.writes()), self.live["icon"]), (1, ""))

    def test_without_a_key(self):
        store.forget_key("roblox")
        self.assertIn("./ro connect roblox", self.do("page show", 1))
        self.assertNotIn(KEY, self.printed)


if __name__ == "__main__":
    unittest.main()