"""The launch checklist and listing writer, against a stand-in Roblox held in memory: nothing is ever sent out."""
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import roblox_listing as listing  # noqa: E402

PNG = b"\x89PNG\r\n\x1a\nimage-"


class Roblox:
    """Both routes' `request`, with the answers the real endpoints gave on 16 Dec 2026 as its shapes."""

    def __init__(self):
        self.writes, self.uploaded = [], 0
        self.rated, self.private = False, True
        self.place = {"name": "Forge", "description": "", "maxPlayerCount": 50}
        self.config = {"isStudioAccessToApisAllowed": False, "genre": "All"}
        self.asset = {"previews": []}
        self.links, self.passes = [], []

    def request(self, method, host, path, body=None, fields=None, files=None):
        route = path.split("?")[0]
        if method != "GET":
            self.writes.append((method, host, path, body, fields, sorted(files or {})))
        if route == "/v1/universes/5/activation-eligibility":
            return {"isEligible": self.rated, "maturityRated": self.rated, "isUserEligibleForPublicPublish": True,
                    "remainingPublicPublishCount": 5, "allowedAudiences": [1]}
        if route == "/v1/universes/5":
            return {"id": 5, "rootPlaceId": 50, "privacyType": "Private" if self.private else "Public",
                    "creatorType": "Group", "creatorTargetId": 77, **self.place}
        if route == "/v1/universes/5/configuration":
            return dict(self.config)
        if route == "/v2/universes/5/configuration":
            if "studioAccessToApisAllowed" in body:
                self.config["isStudioAccessToApisAllowed"] = body["studioAccessToApisAllowed"]
            return {}
        if route == "/v2/places/50":
            if method == "PATCH":
                self.place.update(body)
            return dict(self.place)
        if route == "/v1/games/5/social-links/list":
            return {"data": self.links}
        if route == "/v2/games/5/media":
            return {"data": [{"assetType": "Image"}] * len(self.asset["previews"])}
        if route.endswith("/game-passes/creator"):
            return {"gamePasses": self.passes, "nextPageToken": ""}
        if route.endswith("/developer-products/creator"):
            return {"developerProducts": [], "nextPageToken": None}
        if route == "/assets/v1/assets" and method == "POST":
            self.uploaded += 1
            return {"path": f"operations/{self.uploaded}"}
        if route.startswith("/assets/v1/operations/"):
            return {"done": True, "response": {"assetId": str(900 + int(route.rsplit('/', 1)[1])),
                                               "moderationResult": {"moderationState": "Approved"}}}
        if route == "/assets/v1/assets/50":
            if method == "PATCH":
                sent = fields["request"]
                self.asset.update({k: v for k, v in sent.items() if k != "assetId"})
            return dict(self.asset)
        if route == "/cloud/v2/universes/5":
            self.links = [{"type": "Discord", "url": body["discordSocialLink"]["uri"]}]
            return {}
        if route == "/v1/universes/5/activate":
            self.private = False
            return {}
        raise AssertionError(f"unexpected {method} {host} {path}")


class ListingTest(unittest.TestCase):
    def setUp(self):
        self.roblox = Roblox()
        self.dir = Path(tempfile.mkdtemp())
        for name in ("icon.png", "a.png", "b.png"):
            (self.dir / name).write_bytes(PNG + name.encode())
        self.file = self.dir / "listing.json"
        self.write({})

    def write(self, extra):
        data = {"universeId": 5, "name": "Smith Sim", "description": "Forge swords. Join our community server.",
                "serverSize": 12, "studioApiAccess": True, "icon": "icon.png",
                "thumbnails": [{"file": "a.png", "alt": "forge"}, {"file": "b.png"}],
                "socialLink": {"title": "Community Server", "url": "https://discord.gg/abc"}} | extra
        self.file.write_text(json.dumps(data))

    def tool(self, *args, code=0):
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(out):
            try:
                got = listing.main(list(args), session=lambda url, job: job(self.roblox),
                                   keyed=lambda universe, path: self.roblox)
            except SystemExit as stop:
                got = stop.code
                if not isinstance(got, int):
                    print(got)
                    got = 1
        self.assertEqual(got, code, out.getvalue())
        return out.getvalue()

    def test_status_names_what_blocks_the_launch(self):
        text = self.tool("status", "5", code=1)
        self.assertIn("[ ] maturity questionnaire answered", text)
        self.assertIn("[ ] Studio API access", text)
        self.assertEqual(self.roblox.writes, [])
        self.roblox.rated = True
        self.assertIn("[x] maturity questionnaire answered", self.tool("status", "5"))

    def test_plan_reads_only_and_apply_needs_yes(self):
        text = self.tool("plan", str(self.file))
        self.assertIn("serverSize: 50 -> 12", text)
        self.assertIn("thumbnails: 0 on Roblox -> 2", text)
        self.tool("apply", str(self.file), code=2)
        self.assertEqual(self.roblox.writes, [])

    def test_apply_sets_everything_once(self):
        self.tool("apply", str(self.file), "--yes", "--universe-key", "k")
        self.assertEqual(self.roblox.place, {"name": "Smith Sim", "description": "Forge swords. Join our community server.",
                                             "maxPlayerCount": 12})
        self.assertTrue(self.roblox.config["isStudioAccessToApisAllowed"])
        self.assertEqual(self.roblox.asset["icon"], "assets/901")
        self.assertEqual(self.roblox.asset["previews"], [{"asset": "assets/902", "altText": "forge"},
                                                         {"asset": "assets/903"}])
        self.assertEqual(self.roblox.links[0]["url"], "https://discord.gg/abc")
        upload = next(w for w in self.roblox.writes if w[2] == "/assets/v1/assets")
        self.assertEqual(upload[4]["request"]["creationContext"], {"creator": {"groupId": "77"},
                                                                   "assetPrivacy": "OpenUse"})
        self.roblox.writes = []
        self.assertIn("nothing to change", self.tool("apply", str(self.file), "--yes", "--universe-key", "k"))
        self.assertEqual(self.roblox.writes, [])
        self.assertEqual(self.roblox.uploaded, 3)

    def test_without_a_universe_key_the_social_link_is_left_to_a_person(self):
        text = self.tool("apply", str(self.file), "--yes")
        self.assertIn("by hand", text)
        self.assertEqual(self.roblox.links, [])

    def test_only_limits_what_is_written(self):
        self.tool("apply", str(self.file), "--yes", "--only", "serverSize")
        self.assertEqual([w[3] for w in self.roblox.writes], [{"maxPlayerCount": 12}])

    def test_public_waits_for_yes_and_for_roblox(self):
        self.tool("public", "5", code=2)
        self.assertIn("questionnaire", self.tool("public", "5", "--yes", code=1))
        self.assertEqual(self.roblox.writes, [])
        self.roblox.rated = True
        self.assertIn("Public", self.tool("public", "5", "--yes"))
        self.assertEqual([w[2] for w in self.roblox.writes], ["/v1/universes/5/activate"])

    def test_the_word_roblox_hashes_is_flagged(self):
        self.write({"description": "Join our Discord"})
        self.assertIn("####", self.tool("plan", str(self.file)))


if __name__ == "__main__":
    unittest.main()
