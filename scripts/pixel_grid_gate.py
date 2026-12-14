#!/usr/bin/env python3
"""Build gate: fail any asset that is off the one art grid.

Checks per asset (see manifest):
  - a side over the limit (default 1024 px)
  - semi-transparent pixels (alpha not 0/255)
  - more colours than the palette limit
  - pixel size != expected art scale (integer blocks at the wrong scale),
    or mixed / fractional pixel size (colour transitions inside the
    expected blocks, or a strong fractional FFT period)

Manifest JSON:
  {
    "defaults": {"expected_scale": 1, "max_colors": 256, "max_side": 1024,
                 "semi_alpha_tolerance_px": 0},
    "rules": [{"name": "heroes", "glob": "assets/ui/sprites/*.png",
               "expected_scale": 1, "max_colors": 128}]
  }
First matching rule wins; unmatched files use defaults. Globs are
relative to --root and use ** for recursion.

Usage:
  python3 scripts/pixel_grid_gate.py --root REPO --manifest manifest.json [--json out.json]
Exit: 0 = all pass, 1 = failures, 2 = usage / no assets.
"""
import argparse
import fnmatch
import glob
import json
import os
import sys
from collections import Counter

import numpy as np
from PIL import Image

MAX_SCALE_SEARCH = 16
FIT_TOLERANCE = 0.005  # max fraction of transitions allowed inside blocks


def transition_profiles(a):
    """a: HxWx4 normalised RGBA. Returns (px, py): per-boundary transition
    counts. px[b] counts rows where colour changes between x=b-1 and b."""
    diff_x = np.any(a[:, 1:] != a[:, :-1], axis=2).sum(axis=0).astype(float)
    diff_y = np.any(a[1:] != a[:-1], axis=2).sum(axis=1).astype(float)
    return diff_x, diff_y


def internal_fraction(profile, scale, offset):
    """Fraction of transitions NOT on grid lines offset+k*scale (1-based
    boundary positions). 0 = every block is uniform."""
    total = profile.sum()
    if total == 0:
        return 0.0
    positions = np.arange(1, len(profile) + 1)
    on_grid = profile[(positions - offset) % scale == 0].sum()
    return float(1.0 - on_grid / total)


def best_internal_fraction(profile, scale):
    if scale <= 1:
        return 0.0
    return min(internal_fraction(profile, scale, off) for off in range(scale))


def detected_scale(profile, length):
    """Largest integer cell size (<=16) whose blocks are ~uniform."""
    if length < 2 or profile.sum() < 10:
        return None
    best = 1
    for s in range(2, MAX_SCALE_SEARCH + 1):
        if length // s < 2:
            break
        if best_internal_fraction(profile, s) <= FIT_TOLERANCE:
            best = s
    return best


def fft_period(profile):
    """Dominant period of a transition profile; returns (period, strength)."""
    x = profile - profile.mean()
    if np.abs(x).max() == 0 or len(x) < 16:
        return 0.0, 0.0
    f = np.abs(np.fft.rfft(x))
    n = len(x)
    lo = max(2, int(n / 24))
    hi = min(len(f), int(n / 1.7))
    if hi <= lo:
        return 0.0, 0.0
    k = lo + int(np.argmax(f[lo:hi]))
    return round(n / k, 2), round(float(f[k] / (f[lo:hi].mean() + 1e-9)), 2)


def analyze(path):
    im = Image.open(path).convert('RGBA')
    a = np.array(im)
    alpha = a[..., 3]
    semi = int(((alpha > 0) & (alpha < 255)).sum())
    opaque = alpha > 127
    rgb = a[..., :3].copy()
    rgb[alpha == 0] = 0  # ignore RGB garbage under fully transparent pixels
    colors = int(len(np.unique(rgb[opaque], axis=0))) if opaque.any() else 0
    norm = np.concatenate([rgb, alpha[..., None]], axis=2)
    px, py = transition_profiles(norm)
    det_x = detected_scale(px, im.size[0])
    det_y = detected_scale(py, im.size[1])
    ffx = fft_period(px)
    ffy = fft_period(py)
    return {
        'size': list(im.size),
        'colors': colors,
        'semi_alpha_px': semi,
        'detected_scale': [det_x, det_y],
        'fft_period': {'x': ffx, 'y': ffy},
        'profiles': (px, py),
    }


def check_asset(path, rule, full_path=None):
    info = analyze(full_path or path)
    reasons = []
    w, h = info['size']
    if max(w, h) > rule['max_side']:
        reasons.append('side_over_limit(%dx%d>max%d)' % (w, h, rule['max_side']))
    if info['semi_alpha_px'] > rule['semi_alpha_tolerance_px']:
        reasons.append('semi_alpha(%dpx)' % info['semi_alpha_px'])
    if info['colors'] > rule['max_colors']:
        reasons.append('too_many_colors(%d>max%d)' % (info['colors'], rule['max_colors']))
    expected = rule['expected_scale']
    det_x, det_y = info['detected_scale']
    if det_x is not None and det_y is not None:
        if det_x != det_y:
            reasons.append('anisotropic_scale(detected=%dx%d)' % (det_x, det_y))
        elif det_x != expected:
            reasons.append('scale_mismatch(detected=%d,expected=%d)' % (det_x, expected))
    if expected > 1:
        px, py = info['profiles']
        worst = max(best_internal_fraction(px, expected), best_internal_fraction(py, expected))
        if worst > 0.01:
            reasons.append('mixed_or_fractional_grid(internal=%.3f at expected %dx)' % (worst, expected))
    for axis, (period, strength) in info['fft_period'].items():
        # Periods over 9px are picture structure (a character body, a
        # building), not a pixel grid; only 1.7-9px can be a fractional grid.
        if 1.7 <= period <= 9.0 and strength >= 4.0 and abs(period - round(period)) > 0.18:
            reasons.append('fractional_fft_period(%s=%.2f,strength=%.1f)' % (axis, period, strength))
    result = {k: v for k, v in info.items() if k != 'profiles'}
    result['path'] = path
    result['rule'] = rule.get('name', '(defaults)')
    result['reasons'] = reasons
    result['pass'] = not reasons
    return result


def load_manifest(path):
    with open(path) as f:
        m = json.load(f)
    defaults = {'expected_scale': 1, 'max_colors': 256, 'max_side': 1024,
                'semi_alpha_tolerance_px': 0}
    defaults.update(m.get('defaults', {}))
    rules = []
    for r in m.get('rules', []):
        rule = dict(defaults)
        rule.update(r)
        rules.append(rule)
    return defaults, rules


def rule_for(rel, defaults, rules):
    for rule in rules:
        if fnmatch.fnmatch(rel, rule['glob']) or fnmatch.fnmatch(rel, rule['glob'].replace('**/', '')):
            return rule
    return defaults


def folder_of(rel):
    parts = rel.split('/')[:-1]
    return '/'.join(parts[:3]) if parts else '(root)'


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--root', required=True, help='repo root the globs are relative to')
    ap.add_argument('--manifest', required=True)
    ap.add_argument('--json', dest='json_out', help='write full JSON report here')
    ap.add_argument('--list-failures', action='store_true', help='print every failing asset')
    ap.add_argument('--glob', action='append', dest='globs', help='scan glob relative to --root (repeatable; overrides manifest globs)')
    args = ap.parse_args(argv)
    defaults, rules = load_manifest(args.manifest)
    patterns = args.globs or list({*[r['glob'] for r in rules], '**/*.png'})
    files = set()
    for pat in patterns:
        for hit in glob.glob(os.path.join(args.root, pat), recursive=True):
            if hit.lower().endswith('.png'):
                files.add(os.path.relpath(hit, args.root))
    if not files:
        print('no assets matched manifest globs under %s' % args.root, file=sys.stderr)
        return 2
    results = []
    by_folder = Counter()
    fail_by_folder = Counter()
    for rel in sorted(files):
        res = check_asset(rel, rule_for(rel, defaults, rules), os.path.join(args.root, rel))
        results.append(res)
        folder = folder_of(rel)
        by_folder[folder] += 1
        if not res['pass']:
            fail_by_folder[folder] += 1
            if args.list_failures:
                print('FAIL %s  %s' % (rel, '; '.join(res['reasons'])))
    failures = [r for r in results if not r['pass']]
    print('checked %d assets, %d passed, %d failed' % (len(results), len(results) - len(failures), len(failures)))
    print('failures by folder:')
    for folder, n in fail_by_folder.most_common():
        print('  %s: %d/%d failed' % (folder, n, by_folder[folder]))
    reason_counts = Counter()
    for r in failures:
        for reason in r['reasons']:
            reason_counts[reason.split('(')[0]] += 1
    if reason_counts:
        print('reason counts: ' + ', '.join('%s=%d' % kv for kv in reason_counts.most_common()))
    if args.json_out:
        with open(args.json_out, 'w') as f:
            json.dump({'checked': len(results), 'failures': failures,
                       'by_folder': dict(fail_by_folder)}, f, indent=1)
    return 1 if failures else 0


if __name__ == '__main__':
    sys.exit(main())
