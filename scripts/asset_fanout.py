#!/usr/bin/env python3
"""One fresh worker session per asset: build, draw, fix, then a different fresh session scores it.

    python3 scripts/asset_fanout.py batch.json --out ~/Work/scratch/<batch>
    batch.json: {"jobs": [{"id": "stall", "type": "model", "ask": "...", "refs": ["crop.png"]}]}

The job sheet for each type is skills/openro-quality/asset-jobs/jobs/<type>.md. Workers can only read
and write inside their own folder; code they write runs with no files and no network (bwrap).
"""
import argparse
import fcntl
import json
import math
import os
import re
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SHEETS = ROOT / "skills/openro-quality/asset-jobs/jobs"
MODEL = "opencode-go/deepseek-v4.1-flash#high"
MAX_BLOCKS = 2500
# A config of our own, so a worker gets no shell, web or outside folders whatever the owner's setup allows.
# Never allow "execute": it is a code runner that can start programs on the host.
WORKER_CONFIG = {"$schema": "https://opencode.ai/config.json", "permissions": [
    {"action": "*", "resource": "*", "effect": "deny"},
    *({"action": a, "resource": "*", "effect": "allow"} for a in ("read", "edit", "glob", "grep")),
    {"action": "external_directory", "resource": "*", "effect": "deny"}]}


def check_blocks(blocks):
    """Worker output is untrusted: only a bounded list of well-formed blocks goes to Blender or Roblox."""
    if not isinstance(blocks, list) or not 0 < len(blocks) <= MAX_BLOCKS:
        raise ValueError(f"want 1 to {MAX_BLOCKS} blocks")
    for b in blocks:
        if not (isinstance(b, list) and len(b) == 8
                and all(type(n) in (int, float) and math.isfinite(n) and abs(n) <= 500 for n in b[:6])
                and all(0.01 <= n <= 500 for n in b[3:6])
                and isinstance(b[6], str) and re.fullmatch(r"#[0-9a-fA-F]{6}", b[6]) and b[7] in ("s", "n")):
            raise ValueError(f"bad block: {str(b)[:80]}")
    return blocks


def run_sandboxed(script: Path, timeout=60) -> str:
    """Run worker-written Python with no home folder, no network and nothing writable but /tmp."""
    command = ["bwrap", "--unshare-all", "--die-with-parent", "--clearenv", "--ro-bind", "/usr", "/usr",
               "--symlink", "usr/lib", "/lib", "--symlink", "usr/lib64", "/lib64", "--symlink", "usr/bin", "/bin",
               "--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp", "--ro-bind", str(script), "/job.py",
               "prlimit", "--as=2000000000", f"--cpu={timeout}", "--fsize=2000000", "python3", "-I", "/job.py"]
    done = subprocess.run(command, capture_output=True, text=True, timeout=timeout + 5)
    if done.returncode:
        raise ValueError(done.stderr.strip()[-600:] or f"exit {done.returncode}")
    if len(done.stdout) > 1_000_000:
        raise ValueError("output too large")
    return done.stdout


def session(folder: Path, config_home: Path, prompt: str, files=(), model=MODEL, timeout=600):
    """One fresh worker session in `folder`. Its own private server, so our permissions are the ones used."""
    command = [os.environ.get("ASSET_FANOUT_OPENCODE", "opencode"), "run", "--auto", "--standalone", "-m", model,
               "--title", f"asset-{folder.name}"]
    for f in files:
        command += ["-f", str(f)]
    command += ["--", prompt]
    with open(folder / "worker.log", "a") as log:
        subprocess.run(command, cwd=folder, env=dict(os.environ, XDG_CONFIG_HOME=str(config_home)),
                       stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, timeout=timeout)


def build(folder: Path) -> int:
    """build.py -> blocks.json -> render.png. Returns the block count."""
    blocks = check_blocks(json.loads(run_sandboxed(folder / "build.py")))
    (folder / "blocks.json").write_text(json.dumps(blocks))
    done = subprocess.run(["blender", "-b", "--factory-startup", "-P", str(ROOT / "scripts/render_blocks.py"), "--",
                           str(folder / "blocks.json"), str(folder / "render.png")],
                          capture_output=True, text=True, timeout=600)
    if not (folder / "render.png").is_file():
        raise ValueError("render failed: " + (done.stdout + done.stderr)[-600:])
    return len(blocks)


def paint(folder: Path) -> int:
    """prompt.txt + the references -> render.png through the owner's image tool, one picture at a time."""
    prompt = " ".join((folder / "prompt.txt").read_text().split())[:2000]
    tool = os.environ.get("ASSET_FANOUT_IMAGEGEN",
                          str(Path.home() / ".agents/skills/chatgpt-image-gen/chatgpt-imagegen"))
    refs = [a for r in sorted(folder.glob("ref*")) for a in ("--ref-image", str(r))]
    shot = folder / "render.png"
    shot.unlink(missing_ok=True)
    (Path.home() / ".cache").mkdir(exist_ok=True)
    with open(Path.home() / ".cache/asset-fanout-imagegen.lock", "w") as lock:  # one browser for everything
        fcntl.flock(lock, fcntl.LOCK_EX)
        done = subprocess.run([tool, *(["--mode", "edit", *refs] if refs else []), "--submit-method", "keyboard-button",
                               "-o", str(shot), "--json", "--", prompt], capture_output=True, text=True, timeout=900)
    staged = Path(f"{shot}.pending-angle.png")  # a character picture waits for review: the judge is that look
    if not shot.is_file() and staged.is_file():
        shutil.copy(staged, shot)
    if not shot.is_file():
        raise ValueError("no picture: " + (done.stdout + done.stderr)[-400:])
    return 0


def puppet(folder: Path) -> int:
    """character.json -> code-drawn clips and render.png. The file is data only; nothing in it runs."""
    out = folder / "puppet"
    shutil.rmtree(out, ignore_errors=True)
    (folder / "render.png").unlink(missing_ok=True)
    done = subprocess.run([sys.executable, str(ROOT / "scripts/code_sprites.py"), str(folder / "character.json"),
                           "--out", str(out)], capture_output=True, text=True, timeout=240)
    if done.returncode:
        raise ValueError((done.stderr or done.stdout).strip()[-600:])
    shutil.copy(out / "key.png", folder / "render.png")
    return 0


# How each job type is drawn, and what its worker writes. Types without a drawer run in Studio.
DRAWN = {"model": ("build.py", build), "map": ("build.py", build),
         "icon": ("prompt.txt", paint), "thumbnail": ("prompt.txt", paint),
         "sprite": ("character.json", puppet)}
EXAMPLES = {"sprite": {"sprite.base.example.json": "code-sprites/bases/chibi.json",
                        "sprite.character.example.json": "code-sprites/characters/cursed_vessel.json"}}
SECONDS = {"sprite": 1200}  # a whole character is a long file; other jobs keep the 600 s default


def judge(folder: Path, config_home: Path, ask: str, refs, render: Path, model=MODEL) -> dict:
    """A session that never saw the build compares the reference with the render."""
    judge_dir = folder / "judge"
    shutil.rmtree(judge_dir, ignore_errors=True)
    judge_dir.mkdir(parents=True)
    copies = [shutil.copy(r, judge_dir / f"reference{i}{Path(r).suffix}") for i, r in enumerate(refs)]
    shot = shutil.copy(render, judge_dir / "candidate.png")
    session(judge_dir, config_home, (
        f"You are a strict art reviewer. The reference picture(s) show the target look. candidate.png is an attempt at: {ask}\n"
        "Score how close the candidate comes to the reference in shape, detail, colour and charm, 0 to 10. "
        "10 means a player could not tell them apart in style and quality; 5 means recognisable but plain. "
        'Write verdict.json as {"score": <number>, "gaps": ["most visible gap", "..."]} with at most 4 short gaps.'),
        files=[*copies, shot], model=model, timeout=300)
    verdict = json.loads((judge_dir / "verdict.json").read_text())
    return {"score": float(verdict["score"]), "gaps": [str(g)[:200] for g in verdict.get("gaps", [])][:4]}


def run_job(job: dict, out: Path, config_home: Path, rounds: int, model: str) -> dict:
    folder = out / job["id"]
    folder.mkdir(parents=True)
    refs = [shutil.copy(r, folder / f"ref{i}{Path(r).suffix}") for i, r in enumerate(job["refs"])]
    sheet = (SHEETS / f"{job['type']}.md").read_text()
    (folder / "brief.md").write_text(f"{sheet}\n## Your asset\n\n{job['ask']}\n")
    for name, source in EXAMPLES.get(job["type"], {}).items():  # worked examples the sheet points at
        shutil.copy(ROOT / "skills/openro-quality" / source, folder / name)
    result = {"id": job["id"], "type": job["type"], "score": None, "blocks": 0, "gaps": [], "error": ""}
    started = time.monotonic()
    written, draw = DRAWN.get(job["type"], (None, None))
    prompt = f"Read brief.md and the attached reference, then write {written or 'the file the brief names'}."
    files = list(refs)
    try:
        for round_no in range(rounds if draw else 1):
            session(folder, config_home, prompt, files=files, model=model, timeout=SECONDS.get(job["type"], 600))
            if not draw:
                break
            try:
                result["blocks"], result["error"] = draw(folder), ""
            except (ValueError, OSError, subprocess.TimeoutExpired) as error:
                result["error"] = str(error)[-400:]
                prompt = f"Read brief.md and {written}. Using it failed:\n{result['error']}\nFix {written}."
                continue
            prompt = (f"Read brief.md and {written}. render.png is what your {written} draws now. "
                      f"Compare it with the reference, name to yourself the three biggest differences, and fix {written}.")
            files = [*refs, folder / "render.png"]
        if not draw:
            result["files"] = sorted(p.name for p in folder.glob("*.luau"))
            if not result["files"]:
                result["error"] = "the worker wrote no .luau file"
        if (folder / "render.png").is_file():
            result["render"] = str(folder / "render.png")
            result.update(judge(folder, config_home, job["ask"], refs, folder / "render.png", model))
    except (subprocess.TimeoutExpired, OSError, ValueError, KeyError) as error:
        result["error"] = f"{type(error).__name__}: {error}"[-400:]
    result["seconds"] = round(time.monotonic() - started)
    return result


def run_batch(batch: dict, out: Path, rounds=3, workers=6, model=MODEL) -> list:
    jobs = batch["jobs"]
    ids = [j["id"] for j in jobs]
    if len(set(ids)) != len(ids) or not all(re.fullmatch(r"[A-Za-z0-9_-]{1,60}", i) for i in ids):
        raise ValueError("job ids must be unique plain names")
    missing = [j["type"] for j in jobs if not (SHEETS / f"{j['type']}.md").is_file()]
    if missing:
        raise ValueError(f"no job sheet for: {missing}")
    out = Path(out).resolve()
    config_home = out / ".worker-config"
    (config_home / "opencode").mkdir(parents=True)
    (config_home / "opencode/opencode.json").write_text(json.dumps(WORKER_CONFIG))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        results = list(pool.map(lambda j: run_job(j, out, config_home, rounds, model), jobs))
    (out / "results.json").write_text(json.dumps(results, indent=1))
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("batch", type=Path)
    parser.add_argument("--out", type=Path, required=True, help="a new folder for this batch")
    parser.add_argument("--rounds", type=int, default=3)
    parser.add_argument("--workers", type=int, default=6)
    parser.add_argument("--model", default=MODEL)
    args = parser.parse_args()
    batch = json.loads(args.batch.read_text())
    for job in batch["jobs"]:
        job["refs"] = [str((args.batch.parent / r).resolve()) for r in job["refs"]]
    for r in run_batch(batch, args.out, args.rounds, args.workers, args.model):
        print(f"{r['id']:20} score={r['score']} blocks={r['blocks']} {r.get('seconds')}s {r['error'][:120]}")
    sys.exit(0)


if __name__ == "__main__":
    main()
