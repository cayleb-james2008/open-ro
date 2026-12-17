#!/usr/bin/env python3
"""Sheet/hints -> rig hints glue: every accepted voxel figure gets a CreatureRig entry.

  python3 tools/vox_sheet_rig.py [--write]   merge generated hints into art/voxel-chars/rig.json, then run vox_rig.py --write

Sheet figures (art/voxel-chars/sheet-rig-hints.json, from the VOX lane tagging): fixed chibi joint
planes (tools/voxkit.A: boots 0-3, legs 3-9, belt 10-12, chest 12-23, neck 23-24, head 24-40) +
arms mode from the hints + regions from the tagged-group bounding boxes (Prop first, then Cape,
Tail, Wings, Hair). Hand-built figures keep any existing rig.json entry; otherwise hints are the
same planes with the arms mode detected from the grid (akimbo bulges past x=10 at mid-arm height).
Fix failures by tweaking hints here or in rig.json, never by redrawing figures.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))

RIG_JSON = ROOT / "art/voxel-chars/rig.json"
HINTS_JSON = ROOT / "art/voxel-chars/sheet-rig-hints.json"
ACCEPTED = ROOT / "art/voxel-chars/accepted.json"

# chibi planes (cells, right side; z centre 0.5 convention matches existing hints)
BASE = {"z": 0.5, "neck": 24, "waist": 12, "hip": [3.5, 10], "knee": [3.5, 6], "ankle": [3.5, 3]}
ARMS = {
    "akimbo": {"shoulder": [9, 22], "elbow": [11, 18], "wrist": [8.5, 13], "arm": [6, 14, 8, 24, -3, 4]},
    "down": {"shoulder": [8, 22], "elbow": [8.5, 17.5], "wrist": [10.5, 12.5], "arm": [6, 14, 8, 24, -3, 4]},
}
RIDES = {"Hair": "Head", "Cape": "UpperTorso", "Tail": "LowerTorso", "Wings": "UpperTorso", "PropR": "RightHand", "PropL": "LeftHand"}
REGION_ORDER = ["PropR", "PropL", "Cape", "Tail", "Wings", "Hair"]


def detect_arms(cid):
    import voxel_chars  # noqa: F401 (registers CHARS incl. sheets)
    from voxkit import CHARS
    g = CHARS[cid]()
    wide = 0
    for (x, y, z) in g.v:
        if 14 <= y <= 20 and abs(x) >= 6:
            wide = max(wide, abs(x))
    return "akimbo" if wide >= 10 else "down"


# Hand-built figures whose right fist is crossed to the centre (measured from their grids):
# the standard akimbo wrist plane leaves RightHand empty, so nudge wrist/elbow/box in per figure.
HAND_TWEAKS = {
    "invincible": {"wrist": [4.5, 12], "elbow": [10, 17], "arm": [2, 14, 7, 24, -4, 5]},
    "blindfold": {"wrist": [4.5, 12], "elbow": [10, 17], "arm": [2, 14, 7, 24, -4, 5]},
    "irongenius": {"wrist": [4.5, 12], "elbow": [10, 17], "arm": [1, 15, 7, 24, -4, 5]},
    "stormhammer": {"wrist": [5, 12], "elbow": [10.5, 17], "arm": [2, 15, 7, 24, -4, 5]},
    "grinningjester": {"wrist": [4.5, 12], "elbow": [10, 17], "arm": [1, 15, 7, 24, -4, 5]},
}


def hints_for(cid, sheet_hints, existing):
    if cid in sheet_hints:
        h = sheet_hints[cid]
        out = dict(BASE)
        out.update(ARMS[h.get("arms", "down")])
        regions = []
        for group in REGION_ORDER:
            box = (h.get("segments") or {}).get(group)
            if box:
                regions.append({"group": group, "box": box, "ride": RIDES[group]})
        if h.get("prop_side") and not regions:
            pass
        if regions:
            out["regions"] = regions
        out["anchors"] = {"Aura": [0, 20, 0]}
        if existing.get(cid, {}).get("limits"):
            out["limits"] = existing[cid]["limits"]  # measured seam-aware limits survive regeneration
        return out, "sheet"
    if cid in existing:
        out = dict(existing[cid])
        out.update(HAND_TWEAKS.get(cid, {}))
        return out, "existing-hand"
    out = dict(BASE)
    out.update(ARMS[detect_arms(cid)])
    out.update(HAND_TWEAKS.get(cid, {}))
    out["anchors"] = {"Aura": [0, 20, 0]}
    return out, "detected-hand"


def main(argv):
    accepted = json.loads(ACCEPTED.read_text())
    sheet_hints = json.loads(HINTS_JSON.read_text()) if HINTS_JSON.exists() else {}
    rig = json.loads(RIG_JSON.read_text()) if RIG_JSON.exists() else {}
    counts = {}
    for cid in accepted:
        if cid in rig and cid in sheet_hints:
            pass  # regenerate sheet entries below
        h, src = hints_for(cid, sheet_hints, rig)
        rig[cid] = h
        counts[src] = counts.get(src, 0) + 1
    RIG_JSON.write_text(json.dumps(rig, indent=1) + "\n")
    print("accepted:", len(accepted), counts, "rig.json entries:", len([k for k in rig if not k.startswith("_")]))
    if "--write" in argv:
        r = subprocess.run(["nice", "-n", "19", "python3", "tools/vox_rig.py", "--write"], cwd=ROOT, capture_output=True, text=True, timeout=1200)
        print(r.stdout[-2000:])
        if r.returncode != 0:
            print(r.stderr[-2000:], file=sys.stderr)
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))