#!/usr/bin/env python3
"""Live-capture probe: screen pixels per art pixel, region by region.

For each named box in a capture it reports the integer block scale, the FFT
period and the most common run lengths, then says whether every box shares
one pixel size (exit 0) or not (exit 1). Pick boxes with real detail; a flat
sky gives a meaningless number.

Usage:
  python3 scripts/pixel_screen_probe.py CAPTURE.png --regions boxes.json [--json]
boxes.json: {"name": [x0, y0, x1, y1], ...}
"""
import argparse
import json
import sys
from collections import Counter

import numpy as np
from PIL import Image

FIT_TOLERANCE = 0.005


def runs(crop):
    c = Counter()
    for row in crop:
        diff = np.any(np.abs(np.diff(row, axis=0)) > 10, axis=1)
        edges = np.flatnonzero(diff)
        for L in np.diff(edges):
            if 1 <= L <= 12:
                c[int(L)] += 1
    tot = sum(c.values()) or 1
    return {k: round(v / tot, 2) for k, v in c.most_common(5)}


def fft_period(crop):
    d = np.abs(np.diff(crop, axis=1)).sum(axis=2).sum(axis=0).astype(float)
    x = d - d.mean()
    f = np.abs(np.fft.rfft(x, n=8 * len(x)))
    n = 8 * len(x)
    lo, hi = int(n / 9), int(n / 1.5)
    k = lo + int(np.argmax(f[lo:hi]))
    return round(n / k, 2), round(float(f[k] / (f[lo:hi].mean() + 1e-9)), 1)


def axis_detected_scale(profile, length):
    total = profile.sum()
    if total < 10 or length < 4:
        return None
    positions = np.arange(1, len(profile) + 1)
    best = 1
    for s in range(2, 17):
        if length // s < 2:
            break
        worst = min(1.0 - profile[(positions - off) % s == 0].sum() / total for off in range(s))
        if worst <= FIT_TOLERANCE:
            best = s
    return best


def region_report(name, crop):
    diff_x = np.any(np.abs(np.diff(crop.astype(int), axis=1)) > 10, axis=2).sum(axis=0).astype(float)
    diff_y = np.any(np.abs(np.diff(crop.astype(int), axis=0)) > 10, axis=2).sum(axis=1).astype(float)
    ffx, _ = fft_period(crop)
    return {
        'region': name,
        'size': [int(crop.shape[1]), int(crop.shape[0])],
        'detected_scale_x': axis_detected_scale(diff_x, crop.shape[1]),
        'detected_scale_y': axis_detected_scale(diff_y, crop.shape[0]),
        'fft_period_x': ffx,
        'runs': runs(crop),
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('capture')
    ap.add_argument('--json', action='store_true')
    ap.add_argument('--regions', required=True, help='JSON file {name:[x0,y0,x1,y1]}')
    args = ap.parse_args(argv)
    with open(args.regions) as f:
        boxes = {k: tuple(v) for k, v in json.load(f).items()}
    im = np.array(Image.open(args.capture).convert('RGB')).astype(int)
    reports = []
    for name, (x0, y0, x1, y1) in boxes.items():
        x0, y0 = max(0, x0), max(0, y0)
        x1, y1 = min(im.shape[1], x1), min(im.shape[0], y1)
        if x1 - x0 < 8 or y1 - y0 < 8:
            continue
        reports.append(region_report(name, im[y0:y1, x0:x1]))
    # Effective pixel size: integer block scale when blocks are clean,
    # otherwise the FFT period (soft/non-integer stretch).
    for r in reports:
        r['effective_pixel_size'] = r['detected_scale_x'] if (r['detected_scale_x'] or 1) > 1 else r['fft_period_x']
    effs = [r['effective_pixel_size'] for r in reports if r['effective_pixel_size']]
    mixed = bool(effs) and (max(effs) - min(effs) > 0.5)
    verdict = ('MIXED pixel sizes across regions: effective sizes %s' % [round(e, 2) for e in effs]) if mixed else \
        ('ONE pixel size across regions: effective ~%s' % (round(effs[0], 2) if effs else '?'))
    if args.json:
        print(json.dumps({'regions': reports, 'verdict': verdict}, indent=1))
    else:
        for r in reports:
            print('%s scale_x=%s scale_y=%s fft_x=%s effective=%s runs=%s' % (
                r['region'], r['detected_scale_x'], r['detected_scale_y'],
                r['fft_period_x'], r['effective_pixel_size'], r['runs']))
        print(verdict)
    return 1 if mixed else 0


if __name__ == '__main__':
    sys.exit(main())
