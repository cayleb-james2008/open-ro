#!/usr/bin/env python3
"""Gate tests: clean sprites pass, planted bad assets fail for the
stated reason. Run: python3 -m pytest -q tests/test_pixel_grid_gate.py"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
GATE = os.path.join(HERE, os.pardir, 'scripts', 'pixel_grid_gate.py')
COLORS = [(20, 20, 20, 255), (200, 40, 40, 255), (40, 200, 90, 255), (240, 220, 60, 255)]


def make_sprite(path, blocks=10, scale=1, extra_colors=0, semi=False):
    im = Image.new('RGBA', (blocks * scale, blocks * scale), (0, 0, 0, 0))
    px = im.load()
    for y in range(blocks):
        for x in range(blocks):
            c = COLORS[(x + y) % len(COLORS)]
            for dy in range(scale):
                for dx in range(scale):
                    px[x * scale + dx, y * scale + dy] = c
    for i in range(extra_colors):
        px[i % blocks, 0] = (i * 37 % 256, i * 91 % 256, i * 53 % 256, 255)
    if semi:
        px[0, 0] = (200, 40, 40, 128)
    im.save(path)
    return im


class GateTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        os.makedirs(os.path.join(self.root, 'assets'))
        manifest = {
            'defaults': {'expected_scale': 1, 'max_colors': 8, 'max_side': 1024},
            'rules': [
                {'name': 'up4', 'glob': 'assets/up4/*.png', 'expected_scale': 4, 'max_colors': 8},
            ],
        }
        with open(os.path.join(self.root, 'manifest.json'), 'w') as f:
            json.dump(manifest, f)

    def tearDown(self):
        self.tmp.cleanup()

    def run_gate(self):
        out = os.path.join(self.root, 'report.json')
        proc = subprocess.run([sys.executable, GATE, '--root', self.root,
                               '--manifest', os.path.join(self.root, 'manifest.json'),
                               '--json', out], capture_output=True, text=True)
        report = {}
        if os.path.exists(out):
            with open(out) as f:
                report = json.load(f)
        return proc.returncode, proc.stdout + proc.stderr, report

    def reasons_for(self, report, rel):
        for f in report.get('failures', []):
            if f['path'].endswith(rel):
                return f['reasons']
        return []

    def test_clean_1x_passes(self):
        make_sprite(os.path.join(self.root, 'assets/clean.png'))
        code, out, _ = self.run_gate()
        self.assertEqual(code, 0, out)

    def test_clean_4x_passes_at_expected_4(self):
        os.makedirs(os.path.join(self.root, 'assets/up4'))
        make_sprite(os.path.join(self.root, 'assets/up4/clean4.png'), scale=4)
        code, out, _ = self.run_gate()
        self.assertEqual(code, 0, out)

    def test_planted_bad_assets_fail(self):
        a = os.path.join(self.root, 'assets')
        make_sprite(os.path.join(a, 'good.png'))
        make_sprite(os.path.join(a, 'bad_semi.png'), semi=True)
        make_sprite(os.path.join(a, 'bad_colors.png'), extra_colors=12)
        make_sprite(os.path.join(a, 'bad_scale.png'), scale=4)  # 4x blocks, expected 1
        im = make_sprite(os.path.join(a, 'bad_mixed.png'), scale=4)
        im.resize((150, 150), Image.NEAREST).save(os.path.join(a, 'bad_mixed.png'))  # fractional
        Image.new('RGBA', (1025, 8), COLORS[1]).save(os.path.join(a, 'bad_side.png'))
        code, out, report = self.run_gate()
        self.assertEqual(code, 1, out)
        all_reasons = {f['path']: f['reasons'] for f in report['failures']}
        flat = ' '.join(r for rs in all_reasons.values() for r in rs)
        for token in ('semi_alpha', 'too_many_colors', 'scale_mismatch', 'side_over_limit'):
            self.assertIn(token, flat, flat)
        self.assertTrue(any('mixed_or_fractional' in r or 'scale_mismatch' in r
                            for r in all_reasons.get('assets/bad_mixed.png', [])), all_reasons)
        self.assertNotIn('assets/good.png', all_reasons)


if __name__ == '__main__':
    unittest.main()
