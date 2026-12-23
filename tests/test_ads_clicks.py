"""The steps a person follows for ads. The link for the key has to ask for exactly what the key is checked for."""

from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from openro import clicks  # noqa: E402
from openro.ads import roblox  # noqa: E402


class Steps(unittest.TestCase):
    def test_the_link_for_the_key_asks_for_exactly_what_is_needed(self):
        text = " ".join(clicks.steps("roblox-ads")["do"])
        link = next(hit[2] for hit in clicks.MARKUP.finditer(text) if "prefill" in (hit[2] or ""))
        asked = parse_qs(urlsplit(link).query)
        rows = [re.fullmatch(r"([\w.]+)::([a-z,]+)", one) for one in asked["scope"]]
        self.assertEqual(asked["prefill"], ["1"])
        self.assertEqual({f"{row[1]}:{can}" for row in rows for can in row[2].split(",")}, set(roblox.NEEDED))

    def test_a_key_never_goes_into_the_chat(self):
        found = clicks.steps("roblox-ads")
        self.assertTrue(found["box"])
        self.assertIn("never into the chat", found["do"][-1])
        for name in ("roblox-credit", "share-links", "tiktok-profile", "tiktok-video"):
            self.assertNotIn("box", clicks.steps(name), "nothing is pasted for this one")

    def test_nothing_is_paid_before_the_person_said_yes(self):
        self.assertNotIn("**Buy**", " ".join(clicks.steps("roblox-ads")["do"]))
        first, *others = clicks.steps("roblox-credit")["do"]
        self.assertIn("First say yes to the plan", first)
        self.assertIn("**Buy**", " ".join(others))

    def test_videos_are_posted_and_never_become_paid_ads(self):
        """TikTok's own site for ads is somewhere else. Nothing here leads there."""
        self.assertNotIn("ads.tiktok", clicks.FILE.read_text(encoding="utf-8"))
        self.assertIn("**Your brand**", " ".join(clicks.steps("tiktok-video")["do"]))


if __name__ == "__main__":
    unittest.main()
