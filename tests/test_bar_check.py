import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "bar_check.py"


def make_clip(folder: Path, positions: list[int], colour=(255, 60, 40), bg=(60, 200, 60), border_noise=False) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    for i, x in enumerate(positions):
        im = Image.new("RGB", (320, 180), bg)
        draw = ImageDraw.Draw(im)
        # Ground & sky bands for realistic sightline separation
        draw.rectangle([0, 0, 320, 58], fill=(90, 180, 250))
        draw.rectangle([0, 58, 320, 120], fill=(150, 95, 50))
        draw.rectangle([x, 68, x + 60, 128], fill=colour)
        if border_noise:
            for y in range(0, 180, 4):
                draw.line([0, y, 4, y], fill=(255, 255, 255))
                draw.line([315, y, 319, y], fill=(0, 0, 0))
        im.save(folder / f"{i:03}.png")
    return folder


def make_fake_opencode(folder: Path, probe_text: str, rubric_json: str) -> Path:
    script = folder / "fake_opencode.py"
    script.write_text(
        "#!/usr/bin/env python3\n"
        "import sys\n"
        "prompt = sys.argv[-1]\n"
        f"if 'BAR' in prompt: print({probe_text!r})\n"
        f"else: print({rubric_json!r})\n"
    )
    script.chmod(script.stat().st_mode | stat.S_IEXEC)
    return script


class BarCheckV2Tests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="test-bar-"))
        self.ref = make_clip(self.tmp / "ref", [20 + 10 * i for i in range(20)])

    def run_check(self, ref: Path, ours: Path, extra_args: list[str] | None = None, env_extra: dict | None = None):
        out_sheet = self.tmp / "bar_compare_sheet.png"
        cmd = [sys.executable, str(SCRIPT), str(ref), str(ours), "-o", str(out_sheet)]
        if extra_args:
            cmd.extend(extra_args)
        env = os.environ.copy()
        if env_extra:
            env.update(env_extra)
        r = subprocess.run(cmd, capture_output=True, text=True, env=env)
        report = json.loads(r.stdout) if r.stdout.strip().startswith("{") else {}
        return r, report, out_sheet

    def test_identical_motion_passes_all_deterministic_dimensions(self):
        ours = make_clip(self.tmp / "same", [20 + 10 * i for i in range(20)])
        r, report, sheet = self.run_check(self.ref, ours)
        self.assertEqual(r.returncode, 0, report)
        self.assertEqual(report["gaps"], [])
        self.assertTrue(report["overall_passed"])
        self.assertFalse(report["production_bar_certified"])
        self.assertTrue(sheet.is_file())
        self.assertTrue((self.tmp / "bar_report.json").is_file())
        dims = report["dimensions"]
        for key in ("look_ssim_palette", "motion_optical_flow", "ui_layout_readability", "map_sightline_depth", "cold_judge_rubric", "strict_exit_gate"):
            self.assertIn(key, dims)
        self.assertGreaterEqual(dims["look_ssim_palette"]["ssim"], 0.99)
        self.assertGreaterEqual(dims["motion_optical_flow"]["score"], 8.0)

    def test_choppy_motion_fails_with_stutter(self):
        ours = make_clip(self.tmp / "choppy", [20 + 40 * (i // 4) for i in range(20)])
        r, report, _ = self.run_check(self.ref, ours)
        self.assertEqual(r.returncode, 1)
        self.assertTrue(any("stutter" in g for g in report["gaps"]), report["gaps"])

    def test_dull_colour_fails_saturation(self):
        flat = Image.new("RGB", (320, 180), (90, 90, 90))
        flat.save(self.tmp / "grey.png")
        ref_still = self.tmp / "ref_still.png"
        Image.open(self.ref / "000.png").save(ref_still)
        r, report, _ = self.run_check(ref_still, self.tmp / "grey.png")
        self.assertEqual(r.returncode, 1)
        self.assertTrue(any("saturation" in g for g in report["gaps"]), report["gaps"])
        self.assertFalse(report["dimensions"]["motion_optical_flow"]["applicable"])

    def test_hud_border_clipping_and_empty_void_detected(self):
        ref_still = self.tmp / "ref_still.png"
        Image.open(self.ref / "000.png").save(ref_still)
        bad = make_clip(self.tmp / "bad_ui", [120], colour=(110, 110, 110), bg=(115, 115, 115), border_noise=True)
        bad_img = Image.new("RGB", (320, 180), (120, 120, 120))
        d = ImageDraw.Draw(bad_img)
        for y in range(0, 180, 2):
            d.line([0, y, 2, y], fill=(255, 255, 255))
            d.line([317, y, 319, y], fill=(255, 255, 255))
        bad_path = self.tmp / "bad_still.png"
        bad_img.save(bad_path)
        r, report, _ = self.run_check(ref_still, bad_path)
        self.assertEqual(r.returncode, 1)
        self.assertFalse(report["dimensions"]["ui_layout_readability"]["passed"])
        self.assertFalse(report["dimensions"]["map_sightline_depth"]["passed"])

    def test_require_grade_without_grade_fails(self):
        ours = make_clip(self.tmp / "same2", [20 + 10 * i for i in range(20)])
        r, report, _ = self.run_check(self.ref, ours, extra_args=["--require-grade"])
        self.assertEqual(r.returncode, 1)
        self.assertFalse(report["overall_passed"])

    def test_cold_judge_fail_closed_on_sub8_score_even_with_pass_verdict(self):
        ours = make_clip(self.tmp / "same3", [20 + 10 * i for i in range(20)])
        fake = make_fake_opencode(
            self.tmp,
            '{"bar": 7394}',
            json.dumps({
                "scores": {
                    "look_palette": 8.5,
                    "motion_feel": 7.9,
                    "ui_layout_readability": 8.2,
                    "map_sightline_depth": 8.4,
                    "overall_bar_parity": 8.1,
                },
                "player_noticeable_gaps": [],
                "verdict": "PASS",
            }),
        )
        r, report, _ = self.run_check(self.ref, ours, extra_args=["--grade", "fake/model"], env_extra={"BAR_CHECK_OPENCODE": str(fake)})
        self.assertEqual(r.returncode, 1)
        self.assertFalse(report["dimensions"]["cold_judge_rubric"]["passed"])
        self.assertFalse(report["production_bar_certified"])

    def test_cold_judge_fail_closed_on_player_gap_even_if_scores_high(self):
        ours = make_clip(self.tmp / "same4", [20 + 10 * i for i in range(20)])
        fake = make_fake_opencode(
            self.tmp,
            '{"bar": 7394}',
            json.dumps({
                "scores": {
                    "look_palette": 9.0,
                    "motion_feel": 9.0,
                    "ui_layout_readability": 8.5,
                    "map_sightline_depth": 8.5,
                    "overall_bar_parity": 8.8,
                },
                "player_noticeable_gaps": ["Top-right button clips off edge"],
                "verdict": "PASS",
            }),
        )
        r, report, _ = self.run_check(self.ref, ours, extra_args=["--grade", "fake/model"], env_extra={"BAR_CHECK_OPENCODE": str(fake)})
        self.assertEqual(r.returncode, 1)
        self.assertFalse(report["dimensions"]["cold_judge_rubric"]["passed"])

    def test_cold_judge_passes_when_probe_and_all_scores_above_8_and_zero_gaps(self):
        ours = make_clip(self.tmp / "same5", [20 + 10 * i for i in range(20)])
        fake = make_fake_opencode(
            self.tmp,
            '{"bar": 7394}',
            json.dumps({
                "scores": {
                    "look_palette": 8.8,
                    "motion_feel": 9.1,
                    "ui_layout_readability": 8.6,
                    "map_sightline_depth": 8.7,
                    "overall_bar_parity": 8.8,
                },
                "player_noticeable_gaps": [],
                "verdict": "PASS",
            }),
        )
        r, report, _ = self.run_check(self.ref, ours, extra_args=["--grade", "fake/model"], env_extra={"BAR_CHECK_OPENCODE": str(fake)})
        self.assertEqual(r.returncode, 0, report)
        self.assertTrue(report["dimensions"]["cold_judge_rubric"]["passed"])
        self.assertTrue(report["production_bar_certified"])

    def still_judge(self, scores):
        """A judge that answers like a real one: it cannot score motion on two single pictures."""
        prompt_log = self.tmp / "still_prompt.txt"
        fake = self.tmp / "fake_still.py"
        fake.write_text(
            "#!/usr/bin/env python3\n"
            "import sys\n"
            "prompt = sys.argv[-1]\n"
            "if 'BAR' in prompt: print('{\"bar\": 7394}')\n"
            "else:\n"
            f"    open({str(prompt_log)!r}, 'w').write(prompt)\n"
            f"    print({json.dumps({'scores': scores, 'player_noticeable_gaps': [], 'verdict': 'PASS'})!r})\n"
        )
        fake.chmod(fake.stat().st_mode | stat.S_IEXEC)
        still, same = self.tmp / "desktop.png", self.tmp / "reference.png"
        Image.open(self.ref / "000.png").save(still)
        same.write_bytes(still.read_bytes() + b"")
        _, report, _ = self.run_check(same, still, extra_args=["--grade", "fake/model"],
                                      env_extra={"BAR_CHECK_OPENCODE": str(fake)})
        return report, prompt_log.read_text()

    def test_a_still_is_not_failed_for_having_no_motion(self):
        report, prompt = self.still_judge({"look_palette": 9.0, "motion_feel": 0.0, "ui_layout_readability": 9.0,
                                           "map_sightline_depth": 8.5, "overall_bar_parity": 9.0})
        self.assertTrue(report["production_bar_certified"], report)
        self.assertNotIn("motion_feel", report["dimensions"]["cold_judge_rubric"]["scores"])
        self.assertNotIn('"motion_feel": <0-10', prompt)

    def test_a_still_with_no_3d_world_has_no_map_score_but_every_other_bar_holds(self):
        report, _ = self.still_judge({"look_palette": 9.0, "ui_layout_readability": 9.0,
                                      "map_sightline_depth": None, "overall_bar_parity": 9.0})
        self.assertTrue(report["production_bar_certified"], report)
        report, _ = self.still_judge({"look_palette": 9.0, "ui_layout_readability": None,
                                      "map_sightline_depth": None, "overall_bar_parity": 9.0})
        self.assertFalse(report["production_bar_certified"], "only the map may be absent")

    def test_a_still_with_a_low_map_score_still_fails(self):
        report, _ = self.still_judge({"look_palette": 9.0, "ui_layout_readability": 9.0,
                                      "map_sightline_depth": 0.0, "overall_bar_parity": 9.0})
        self.assertFalse(report["production_bar_certified"])

    def test_video_still_needs_a_motion_and_a_map_score(self):
        ours = make_clip(self.tmp / "video", [20 + 10 * i for i in range(20)])
        for missing in ("motion_feel", "map_sightline_depth"):
            scores = {k: 9.0 for k in ("look_palette", "motion_feel", "ui_layout_readability",
                                       "map_sightline_depth", "overall_bar_parity")}
            scores[missing] = None
            fake = make_fake_opencode(self.tmp, '{"bar": 7394}', json.dumps(
                {"scores": scores, "player_noticeable_gaps": [], "verdict": "PASS"}))
            _, report, _ = self.run_check(self.ref, ours, extra_args=["--grade", "fake/model"],
                                          env_extra={"BAR_CHECK_OPENCODE": str(fake)})
            self.assertFalse(report["production_bar_certified"], missing)

    def test_cold_judge_probe_failure_blocks_pass(self):
        ours = make_clip(self.tmp / "same6", [20 + 10 * i for i in range(20)])
        fake = make_fake_opencode(self.tmp, '{"bar": 1111}', '{"verdict": "PASS"}')
        r, report, _ = self.run_check(self.ref, ours, extra_args=["--grade", "fake/model"], env_extra={"BAR_CHECK_OPENCODE": str(fake)})
        self.assertEqual(r.returncode, 1)
        self.assertEqual(report["dimensions"]["cold_judge_rubric"]["status"], "failed_probe")

    def test_sprite_grid_bleed_fails_bar_check(self):
        im = Image.new("RGBA", (256, 192), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        for r in range(3):
            for c in range(4):
                d.rectangle([c * 64 + 16, r * 64 + 16, c * 64 + 48, r * 64 + 48], fill=(200, 80, 120, 255))
        # Bleed across cell 6->7 seam
        d.rectangle([2 * 64 - 2, 64 + 20, 2 * 64 + 2, 64 + 40], fill=(255, 200, 40, 255))
        p = self.tmp / "bleed_sheet.png"
        im.save(p)
        r, report, _ = self.run_check(p, p, extra_args=["--sprite-grid", "4", "3"])
        self.assertEqual(r.returncode, 1)
        self.assertFalse(report["dimensions"]["sprite_cell_bleed"]["passed"])
        self.assertTrue(any("bleed=" in g for g in report["gaps"]), report["gaps"])

    def test_skip_palette_passes_unique_theme_while_keeping_motion_ui_map_strict(self):
        # Distinct warm obsidian/amber cave theme vs cool daylight reference
        ours = make_clip(
            self.tmp / "unique_cave_theme",
            [20 + 10 * i for i in range(20)],
            colour=(255, 160, 20),
            bg=(28, 22, 34),
        )
        # Strict default without --skip-palette detects palette/brightness divergence
        r_strict, rep_strict, _ = self.run_check(self.ref, ours)
        self.assertEqual(r_strict.returncode, 1)
        # With --skip-palette, look_ssim_palette is intentionally skipped while motion/UI/map pass cleanly
        r_dyn, rep_dyn, _ = self.run_check(self.ref, ours, extra_args=["--skip-palette"])
        self.assertEqual(r_dyn.returncode, 0, rep_dyn)
        self.assertTrue(rep_dyn["ignore_palette"])
        self.assertFalse(rep_dyn["dimensions"]["look_ssim_palette"]["applicable"])
        self.assertIsNone(rep_dyn["dimensions"]["look_ssim_palette"]["score"])
        self.assertTrue(rep_dyn["dimensions"]["motion_optical_flow"]["passed"])
        self.assertTrue(rep_dyn["dimensions"]["ui_layout_readability"]["passed"])
        self.assertTrue(rep_dyn["dimensions"]["map_sightline_depth"]["passed"])

    def test_contract_dimensions_and_unique_theme_cold_judge_prompt(self):
        ours = make_clip(self.tmp / "contract_theme", [20 + 10 * i for i in range(20)], colour=(240, 120, 40), bg=(30, 24, 38))
        contract = self.tmp / "bar_contract.json"
        contract.write_text(json.dumps({"ignore_palette": True, "dimensions": ["motion", "ui", "map", "judge"]}))
        # Fake opencode records prompt so we verify unique-theme judge instructions are sent
        prompt_log = self.tmp / "judge_prompt.txt"
        fake = self.tmp / "fake_opencode_capture.py"
        fake.write_text(
            "#!/usr/bin/env python3\n"
            "import json, sys\n"
            "prompt = sys.argv[-1]\n"
            "if 'BAR' in prompt: print(json.dumps({'bar': 7394}))\n"
            "else:\n"
            f"  open({str(prompt_log)!r}, 'w').write(prompt)\n"
            "  print(json.dumps({'scores': {'look_palette': 8.9, 'motion_feel': 8.8, 'ui_layout_readability': 8.7, 'map_sightline_depth': 8.6, 'overall_bar_parity': 8.8}, 'player_noticeable_gaps': [], 'verdict': 'PASS'}))\n"
        )
        fake.chmod(fake.stat().st_mode | stat.S_IEXEC)
        r, rep, _ = self.run_check(
            self.ref,
            ours,
            extra_args=["--contract", str(contract), "--grade", "fake/model"],
            env_extra={"BAR_CHECK_OPENCODE": str(fake)},
        )
        self.assertEqual(r.returncode, 0, rep)
        self.assertTrue(rep["production_bar_certified"])
        logged_prompt = prompt_log.read_text()
        self.assertIn("ignore_palette=true", logged_prompt)
        self.assertIn("40-60% calm readable negative space", logged_prompt)
        self.assertIn(">= 36 stud clear run lane", logged_prompt)
        self.assertIn("calm_negative_space_ratio", rep["dimensions"]["map_sightline_depth"]["ours"])

    def test_viewport_edge_fx_clipping_fails_ui_dimension(self):
        ref_still = self.tmp / "ref_still.png"
        Image.open(self.ref / "000.png").save(ref_still)
        ours_clip = Image.open(ref_still).copy()
        d = ImageDraw.Draw(ours_clip)
        # Bright saturated aura cut off right along the entire right viewport edge
        d.rectangle([315, 10, 319, 170], fill=(255, 40, 220))
        ours_p = self.tmp / "fx_clip.png"
        ours_clip.save(ours_p)
        r, report, _ = self.run_check(ref_still, ours_p)
        self.assertEqual(r.returncode, 1)
        self.assertFalse(report["dimensions"]["ui_layout_readability"]["passed"])
        self.assertTrue(any("viewport-edge FX clipping" in g for g in report["gaps"]), report["gaps"])


if __name__ == "__main__":
    unittest.main()
