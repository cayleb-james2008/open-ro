#!/usr/bin/env python3
"""Would a new player understand each tap? A session that knows nothing about the game looks at the
screen before and after, and a second one marks its answers against what the game really did.

    python3 scripts/feel_gate.py moments.json --out ~/Work/scratch/<game>-feel
    moments.json: {"moments": [{"id": "ascend", "before": "a.png", "after": "b.png",
                   "truth": "Ascended to realm 2 and gained 40 shards. Next: spend shards in Upgrades."}]}

Exit 1 when any moment fails. See playbook/workflows/26-game-feel-gate.md.
"""
import argparse
import json
import random
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parent))
import asset_fanout as fan  # noqa: E402

ASKED = ("did", "got", "next")
READER = (
    "You have never seen this game and have read nothing about it. Look only at the attached pair.png: the screen "
    "just before the player tapped (left, BEFORE) and just after (right, AFTER). Answer only from what is drawn, "
    'and write "cannot tell" wherever the pictures do not say. Do not run code. Write answer.json '
    '{"did": "what just happened", "got": "what the player gained, lost or spent, with amounts", '
    '"next": "the one thing the player should do now"}.')
GRADER = (
    "A first-time player looked at the screen before and after a tap. Mark their answers against what the game "
    "really did. TRUTH: %s\nANSWERS: %s\n"
    'Write verdict.json {"did": bool, "got": bool, "next": bool}. true only when the answer is specific and agrees '
    'with the truth; "cannot tell", vague or wrong is false. "next" is true when it names a concrete thing to do '
    "that fits the truth.")


def pair(before: Path, after: Path, out: Path) -> Path:
    shots = [Image.open(p).convert("RGB") for p in (before, after)]
    shots = [s.resize((960, round(s.height * 960 / s.width))) for s in shots]
    sheet = Image.new("RGB", (1940, max(s.height for s in shots) + 50), "black")
    draw = ImageDraw.Draw(sheet)
    for i, (label, shot) in enumerate(zip(("BEFORE", "AFTER"), shots)):
        draw.text((i * 980 + 10, 8), label, fill="yellow", font=ImageFont.load_default(30))
        sheet.paste(shot, (i * 980, 50))
    sheet.save(out)
    return out


def worker(folder: Path, config_home: Path, prompt: str, name: str, model: str, files=()) -> dict:
    fan.session(folder, config_home, prompt, files=files, model=model, timeout=300)
    return json.loads((folder / name).read_text())


def can_see(out: Path, config_home: Path, model: str) -> bool:
    """A model that cannot see still answers, and its verdicts would be made up."""
    folder = out / "probe"
    folder.mkdir()
    number = random.randint(1000, 9999)
    image = Image.new("RGB", (400, 200), (30, 36, 52))
    ImageDraw.Draw(image).text((40, 70), f"GEMS {number}", fill="white", font=ImageFont.load_default(40))
    image.save(folder / "probe.png")
    try:
        said = worker(folder, config_home, 'Look only at the attached probe.png. Do not run code. Write answer.json '
                      '{"number": <the number after GEMS>}.', "answer.json", model, [folder / "probe.png"])
        return int(said["number"]) == number
    except Exception:  # noqa: BLE001 - no usable answer means it cannot see
        return False


def judge_moment(number: int, moment: dict, out: Path, config_home: Path, model: str) -> dict:
    result = {"id": moment["id"], "did": False, "got": False, "next": False, "answer": {}, "error": ""}
    try:
        # Numbered folders: a reader must not learn the answer from a name like "stage_failed".
        reader, grader = out / f"m{number}" / "a", out / f"m{number}" / "b"
        reader.mkdir(parents=True)
        grader.mkdir()
        picture = pair(moment["before"], moment["after"], reader / "pair.png")
        said = worker(reader, config_home, READER, "answer.json", model, [picture])
        result["answer"] = {k: str(said.get(k, "cannot tell"))[:300] for k in ASKED}
        marks = worker(grader, config_home, GRADER % (moment["truth"], json.dumps(result["answer"])),
                       "verdict.json", model)
        result.update({k: marks.get(k) is True for k in ASKED})
    except Exception as error:  # noqa: BLE001 - a moment that cannot be judged has not passed
        result["error"] = str(error)[-300:]
    result["passed"] = all(result[k] for k in ASKED)
    return result


def run(moments: list, out: Path, workers=4, model=fan.MODEL) -> list:
    ids = [m["id"] for m in moments]
    if not ids or len(set(ids)) != len(ids) or not all(re.fullmatch(r"[A-Za-z0-9_-]{1,60}", i) for i in ids):
        raise ValueError("moments need unique plain ids")
    missing = [str(m[k]) for m in moments for k in ("before", "after") if not Path(m[k]).is_file()]
    if missing:
        raise ValueError(f"no such picture: {missing}")
    out = Path(out).resolve()
    config_home = out / ".worker-config"
    (config_home / "opencode").mkdir(parents=True)
    (config_home / "opencode/opencode.json").write_text(json.dumps(fan.WORKER_CONFIG))
    if not can_see(out, config_home, model):
        raise ValueError(f"{model} could not read a test picture, so it cannot judge screens")
    with ThreadPoolExecutor(max_workers=workers) as pool:
        results = list(pool.map(lambda m: judge_moment(*m, out, config_home, model), enumerate(moments)))
    (out / "results.json").write_text(json.dumps(results, indent=1) + "\n")
    lines = ["| moment | what happened | what I got | what next | stranger's words |", "| --- | --- | --- | --- | --- |"]
    for r in results:
        words = r["error"] or " / ".join(r["answer"].get(k, "") for k in ASKED)
        lines.append("| {} | {} | {} |".format(
            r["id"], " | ".join("pass" if r[k] else "FAIL" for k in ASKED), " ".join(words.split()).replace("|", " ")))
    (out / "REPORT.md").write_text("\n".join(lines) + "\n")
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("moments", type=Path)
    parser.add_argument("--out", type=Path, required=True, help="a new folder for this run")
    parser.add_argument("--model", default=fan.MODEL)
    args = parser.parse_args()
    moments = json.loads(args.moments.read_text())["moments"]
    for m in moments:
        for k in ("before", "after"):
            m[k] = str((args.moments.parent / m[k]).resolve())
    results = run(moments, args.out, model=args.model)
    print((args.out.resolve() / "REPORT.md").read_text())
    sys.exit(0 if all(r["passed"] for r in results) else 1)


if __name__ == "__main__":
    main()
