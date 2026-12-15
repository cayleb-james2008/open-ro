import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "poster_dedupe_check.py"


class PosterDedupeCheckTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="test-poster-dedupe-"))
        self.reg = self.tmp / "used-thumbnail-posters.json"

    def run_cli(self, *args: str):
        r = subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True)
        return r, json.loads(r.stdout)

    def test_fresh_poster_records_then_reused_pin_or_hash_fails(self):
        p1 = self.tmp / "poster1.jpg"
        p1.write_bytes(b"fresh-poster-bytes-1")
        p2 = self.tmp / "poster2_same_bytes.jpg"
        p2.write_bytes(b"fresh-poster-bytes-1")
        p3 = self.tmp / "poster3_diff_bytes.jpg"
        p3.write_bytes(b"fresh-poster-bytes-3")

        r, rep = self.run_cli(
            "record",
            "--registry", str(self.reg),
            "--game", "uacg",
            "--thumbnail", "thumb_day3_rift.png",
            "--search-query", "movie poster",
            "--pin-url", "https://www.pinterest.com/pin/999000111222/",
            "--poster-file", str(p1),
            "--poster-name", "Neon Rain Poster",
        )
        self.assertEqual(r.returncode, 0, rep)
        self.assertTrue(rep["ok"])

        # Same pin URL must FAIL (exit 1) even with different bytes
        r_pin, rep_pin = self.run_cli(
            "check",
            "--registry", str(self.reg),
            "--search-query", "movie poster",
            "--pin-url", "https://www.pinterest.com/pin/999000111222/",
            "--poster-file", str(p3),
        )
        self.assertEqual(r_pin.returncode, 1)
        self.assertEqual(rep_pin["violations"][0]["reason"], "reused_pin_id_global")

        # Same sha256 image bytes must FAIL (exit 1) even with a new pin URL
        r_hash, rep_hash = self.run_cli(
            "check",
            "--registry", str(self.reg),
            "--search-query", "movie poster",
            "--pin-url", "https://www.pinterest.com/pin/888000111222/",
            "--poster-file", str(p2),
        )
        self.assertEqual(r_hash.returncode, 1)
        self.assertEqual(rep_hash["violations"][0]["reason"], "reused_poster_sha256_global")

        # Reused poster name must FAIL (exit 1)
        r_name, rep_name = self.run_cli(
            "check",
            "--registry", str(self.reg),
            "--search-query", "movie poster",
            "--pin-url", "https://www.pinterest.com/pin/777000111222/",
            "--poster-file", str(p3),
            "--poster-name", "neon rain poster",
        )
        self.assertEqual(r_name.returncode, 1)
        self.assertEqual(rep_name["violations"][0]["reason"], "reused_poster_name_global")

    def test_specific_movie_title_search_query_fails_closed(self):
        p1 = self.tmp / "fresh.jpg"
        p1.write_bytes(b"fresh-poster-bytes-99")
        r_bad, rep_bad = self.run_cli(
            "check",
            "--registry", str(self.reg),
            "--search-query", "john wick movie poster",
            "--pin-url", "https://www.pinterest.com/pin/555000111222/",
            "--poster-file", str(p1),
        )
        self.assertEqual(r_bad.returncode, 1)
        self.assertEqual(rep_bad["violations"][0]["reason"], "non_generic_pinterest_search_query")

        r_empty, rep_empty = self.run_cli(
            "check",
            "--registry", str(self.reg),
            "--pin-url", "https://www.pinterest.com/pin/555000111222/",
            "--poster-file", str(p1),
        )
        self.assertEqual(r_empty.returncode, 1)
        self.assertEqual(rep_empty["violations"][0]["reason"], "non_generic_pinterest_search_query")

    def test_intra_batch_duplicate_between_two_thumbnails_fails(self):
        p1 = self.tmp / "a.jpg"
        p1.write_bytes(b"poster-alpha")
        batch = self.tmp / "batch.json"
        batch.write_text(
            json.dumps(
                [
                    {"pin_url": "https://www.pinterest.com/pin/111111111111/", "poster_file": str(p1), "search_query": "movie poster", "game": "apx"},
                    {"pin_url": "https://www.pinterest.com/pin/111111111111/", "poster_file": str(p1), "search_query": "movie poster", "game": "apx"},
                ]
            ),
            encoding="utf-8",
        )
        r, rep = self.run_cli("check", "--registry", str(self.reg), "--batch-json", str(batch))
        self.assertEqual(r.returncode, 1)
        reasons = {v["reason"] for v in rep["violations"]}
        self.assertIn("duplicate_pin_id_in_batch", reasons)
        self.assertIn("duplicate_poster_sha256_in_batch", reasons)

    def test_live_vault_registry_blocks_john_wick_and_old_posters(self):
        live_reg = Path.home() / "Work" / "vault" / "references" / "used-thumbnail-posters.json"
        if not live_reg.is_file():
            self.skipTest("live vault registry not yet seeded")
        dummy = self.tmp / "dummy.jpg"
        dummy.write_bytes(b"new-bytes")
        r, rep = self.run_cli(
            "check",
            "--registry", str(live_reg),
            "--search-query", "movie poster",
            "--pin-url", "https://www.pinterest.com/pin/858498747765477505/",
            "--poster-file", str(dummy),
        )
        self.assertEqual(r.returncode, 1)
        self.assertEqual(rep["violations"][0]["reason"], "reused_pin_id_global")


if __name__ == "__main__":
    unittest.main()
