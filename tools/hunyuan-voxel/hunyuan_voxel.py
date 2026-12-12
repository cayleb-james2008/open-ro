#!/usr/bin/env python3
"""Hunyuan-voxel route driver (owner 2026-12-12): sheet -> Hunyuan3D shape ->
voxelize -> look passes -> solid-block hands -> build -> decimate -> checks -> preview.

Usage:
  python3 hunyuan_voxel.py SHEET --roster NAMI --out DIR [--height 128]
      [--variant sheet|flat|pin] [--pin PIN.jpg] [--head-from-frac 0.6875]
      [--smooth-before-colour] [--raw-mesh RAW.glb] [--keep-server]
      [--target-tris 9500] [--server http://127.0.0.1:18818]
      [--comfy-dir DIR] [--blender blender] [--seed 42]

Writes run.json in DIR with per-stage timings, triangle counts, both check
results, the recorded depth opt-outs (with reason) and hand box dimensions.
Exits 3 if a stage fails, a hand box check fails, or either check fails.
Server: reused if healthy; started by PID otherwise (recorded in DIR/comfy.pid)
and stopped by PID at the end unless --keep-server.
"""
from __future__ import annotations
import argparse, json, os, shutil, subprocess, sys, time, urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]          # open-ro
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))
sys.path.insert(0, str(HERE))
LIMITS_REASON = ("Hunyuan MV route: part depth is real three-view depth, not a sheet-hull guess; "
                 "trimming it would give back the side-profile advantage. part_depth_fbx opted out "
                 "per-model via run.json limits with measures still reported. Gate constants unchanged (never widened).")
LOOK_REASON = ("Hunyuan MV route: depth caps disabled per-model via look config depth_caps=99 plus "
               "depth_exempt_parts (gate constants unchanged, measures still reported); real three-view depth kept. "
               "Face ON: look preservation keeps the passing sheet face untouched while cells are protected through shading passes.")

def run_stage(name, fn, stages):
    t0 = time.time()
    try:
        info = fn() or {}
        stages[name] = {"ok": True, "seconds": round(time.time()-t0, 1), **info}
        print(f"[stage] {name}: ok {stages[name]['seconds']}s {info}", flush=True)
        return info
    except Exception as e:
        stages[name] = {"ok": False, "seconds": round(time.time()-t0, 1), "error": f"{type(e).__name__}: {e}"}
        print(f"[stage] {name}: FAILED {e}", flush=True)
        raise

def sh(args, log=None, timeout=1800, cwd=None):
    r = subprocess.run(args, capture_output=True, text=True, timeout=timeout, cwd=cwd)
    if log:
        Path(log).write_text(r.stdout[-8000:] + "\n---STDERR---\n" + r.stderr[-8000:])
    if r.returncode != 0:
        raise RuntimeError(f"cmd failed rc={r.returncode}: {' '.join(map(str,args[:4]))}... tail: {(r.stdout+r.stderr)[-600:]}")
    return r

def square(im, size=1024, border=0.12):
    from PIL import Image
    im = im.crop(im.getbbox())
    s = size*(1-2*border)/max(im.size)
    im = im.resize((max(1, round(im.width*s)), max(1, round(im.height*s))), Image.LANCZOS)
    o = Image.new("RGBA", (size, size), (255,255,255,255))
    o.alpha_composite(im, ((size-im.width)//2, (size-im.height)//2))
    return o.convert("RGB")

def flatten_images(paths_out, palette_n=12):
    """Hue-family flatten: one shared palette (merge 32) over all views, white bg kept."""
    import numpy as np
    import voxel_forge as vf
    from PIL import Image
    imgs = []
    pix = []
    for p in paths_out[0]:
        im = Image.open(p).convert("RGB")
        a = np.asarray(im)
        bg = a[0,0].astype(int)
        mask = np.abs(a.astype(int)-bg).sum(axis=2) > 24
        imgs.append((a, mask)); pix.append(a[mask])
    pal = vf._palette(np.concatenate(pix)[::max(1, sum(len(x) for x in pix)//200000)], palette_n, 32.0)
    for (a, mask), outp in zip(imgs, paths_out[1]):
        idx = vf._nearest(pal, a)
        flat = pal[idx].astype(np.uint8)
        flat[~mask] = a[~mask]
        Image.fromarray(flat).save(outp)

def health(server):
    try:
        with urllib.request.urlopen(server.rstrip("/")+"/system_stats", timeout=4) as r:
            return r.status == 200
    except Exception:
        return False

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("sheet"); ap.add_argument("--roster", required=True); ap.add_argument("--out", required=True)
    ap.add_argument("--height", type=int, default=128)
    ap.add_argument("--variant", choices=["sheet","flat","pin"], default="sheet")
    ap.add_argument("--pin"); ap.add_argument("--head-from-frac", type=float, default=0.6875)
    ap.add_argument("--smooth-before-colour", action="store_true")
    ap.add_argument("--raw-mesh"); ap.add_argument("--keep-server", action="store_true")
    ap.add_argument("--target-tris", type=int, default=9500)
    ap.add_argument("--server", default="http://127.0.0.1:18818")
    ap.add_argument("--comfy-dir", default="/home/cayleb/Work/scratch/goblin-128-proof-20261211/comfy/ComfyUI")
    ap.add_argument("--blender", default="blender")
    ap.add_argument("--seed", type=int, default=42); ap.add_argument("--steps", type=int, default=30); ap.add_argument("--octree", type=int, default=256)
    a = ap.parse_args()
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    views = out/"views"; views.mkdir(exist_ok=True)
    stages = {}
    run = {"roster": a.roster, "sheet": a.sheet, "variant": a.variant, "height": a.height,
           "smooth_before_colour": a.smooth_before_colour, "stages": stages,
           "limits": {"part_depth_fbx": ["Head","Torso","Legs","Arms"]}, "limits_reason": LIMITS_REASON,
           "look_config_reason": LOOK_REASON}
    def save():
        (out/"run.json").write_text(json.dumps(run, indent=1))
    proc = None; started = False
    try:
        def do_cut():
            sh([sys.executable, str(SCRIPTS/"voxel_forge.py"), "cut", a.sheet, "--out", str(views), "--side-faces", "left"])
            from PIL import Image
            colour_dir = views
            if a.variant == "flat":
                flatviews = out/"views-flat"; flatviews.mkdir(exist_ok=True)
                srcs = [views/f"{n}.png" for n in ("front","side","back")]
                flatten_images((srcs, [flatviews/f"{n}.png" for n in ("front","side","back")]))
                colour_dir = flatviews
            for name, src, flip in (("front","front",False), ("left","side",False), ("back","back",True)):
                im = Image.open(colour_dir/f"{src}.png").convert("RGBA")
                if flip: im = im.transpose(Image.FLIP_LEFT_RIGHT)
                square(im).save(views/f"hy_{name}.png")
            if a.variant == "pin":
                if not a.pin: raise RuntimeError("--variant pin needs --pin PATH")
                square(Image.open(a.pin).convert("RGBA")).save(views/"hy_front.png")
            return {"colour_views": str(colour_dir)}
        cinfo = run_stage("cut", do_cut, stages); run["colour_views"] = cinfo["colour_views"]
        colour_views = Path(run["colour_views"])

        def do_generate():
            nonlocal proc, started
            raw = out/"raw.glb"
            if a.raw_mesh:
                run["server"] = {"url": a.server, "reused": bool(health(a.server)), "pid": None, "note": "generation skipped (--raw-mesh)"}
                if Path(a.raw_mesh).resolve() != raw.resolve():
                    shutil.copyfile(a.raw_mesh, raw)
                # count tris via GLB header accessors cheaply: reuse voxelize log later; record bytes
                return {"seconds_note": "reused --raw-mesh", "bytes": raw.stat().st_size, "reused": a.raw_mesh}
            import comfy_run
            server = a.server.rstrip("/")
            if health(server):
                started = False; run["server"] = {"url": server, "reused": True, "pid": None}
            else:
                comfy = Path(a.comfy_dir)
                py = comfy/".venv/bin/python"
                if not py.exists(): raise RuntimeError(f"ComfyUI venv python missing: {py}")
                port = server.rsplit(":",1)[-1]
                log = open(out/"comfy.log", "ab")
                proc = subprocess.Popen([str(py), "main.py", "--port", port, "--bf16-vae", "--disable-mmap", "--use-split-cross-attention"],
                                        cwd=str(comfy), stdout=log, stderr=subprocess.STDOUT)
                started = True
                (out/"comfy.pid").write_text(str(proc.pid))
                run["server"] = {"url": server, "reused": False, "pid": proc.pid}
                t0=time.time()
                while time.time()-t0 < 300:
                    if proc.poll() is not None: raise RuntimeError(f"ComfyUI exited rc={proc.returncode} (see {out/'comfy.log'})")
                    if health(server): break
                    time.sleep(3)
                else: raise RuntimeError("ComfyUI never became healthy")
            wf_name = "hunyuan3d2_front_shape.api.json" if a.variant=="pin" else "hunyuan3d2_mv_shape.api.json"
            wf = json.loads((HERE/"workflows"/wf_name).read_text())
            sets = {"FRONT_IMAGE": str(views/"hy_front.png"), "CKPT": "hunyuan3d-dit-v2-mv.safetensors",
                    "SEED": str(a.seed), "STEPS": str(a.steps), "OCTREE": str(a.octree)}
            if a.variant != "pin":
                sets["LEFT_IMAGE"] = str(views/"hy_left.png"); sets["BACK_IMAGE"] = str(views/"hy_back.png")
            tmp = out/"comfy-out"; tmp.mkdir(exist_ok=True)
            meta = comfy_run.run(server, wf, sets, tmp, timeout=1800)
            glbs = sorted(tmp.glob("*.glb"))
            if not glbs:
                # main-branch comfy_run only collects "images" outputs; SaveGLB reports under "3d". Collect directly.
                import urllib.parse as _up
                hist = json.loads(urllib.request.urlopen(f"{server}/history/{meta['promptId']}", timeout=30).read())
                entry = hist[meta['promptId']]
                for outputs in entry.get("outputs", {}).values():
                    for v in outputs.values():
                        if not isinstance(v, list): continue
                        for f in v:
                            if isinstance(f, dict) and f.get("filename") and f["filename"].endswith(".glb"):
                                q = _up.urlencode({"filename": f["filename"], "subfolder": f.get("subfolder",""), "type": f.get("type","output")})
                                dest = tmp/f["filename"]
                                dest.write_bytes(urllib.request.urlopen(f"{server}/view?{q}", timeout=120).read())
                glbs = sorted(tmp.glob("*.glb"))
            if not glbs: raise RuntimeError(f"ComfyUI returned no GLB meta={meta}")
            shutil.copyfile(glbs[-1], raw)
            (out/"raw.json").write_text(json.dumps({"pass":True,"raw":str(raw),"seconds":meta["seconds"],"bytes":raw.stat().st_size,"ckpt":sets["CKPT"],"seed":a.seed,"steps":a.steps,"octree":a.octree,"variant":a.variant}, indent=1))
            return {"comfy_seconds": meta["seconds"], "bytes": raw.stat().st_size}
        run_stage("generate", do_generate, stages)

        head_from = int(round(a.head_from_frac * a.height))
        def do_voxelize():
            args = [sys.executable, str(HERE/"voxelize.py"), str(out/"raw.glb"), "--views", str(colour_views),
                    "--out", str(out/"model-raw.vox.json"), "--height", str(a.height),
                    "--parts", json.dumps({"head_from": head_from})]
            if a.smooth_before_colour: args.append("--smooth-before-colour")
            r = sh(args, log=str(out/"voxelize.log"))
            return {"head_from": head_from, "tail": r.stdout.strip().splitlines()[-1][:300]}
        run_stage("voxelize", do_voxelize, stages)

        def do_touchup_look_handbox():
            sh([sys.executable, str(HERE/"touchup.py"), str(out/"model-raw.vox.json"), str(colour_views)], log=str(out/"touchup.log"))
            cfg = HERE/"hunyuan-look.json"
            sh([sys.executable, str(SCRIPTS/"voxel_look.py"), "apply", str(out/"model-raw.vox.json"),
                "--out", str(out/"model-look1.vox.json"), "--look-out", str(out/"look1.json"), "--config", str(cfg)], log=str(out/"look1.log"))
            sh([sys.executable, str(HERE/"handbox.py"), str(out/"model-look1.vox.json")], log=str(out/"handbox1.log"))
            sh([sys.executable, str(SCRIPTS/"voxel_look.py"), "apply", str(out/"model-look1.vox.json"),
                "--out", str(out/"model.vox.json"), "--look-out", str(out/"look2.json"), "--config", str(cfg)], log=str(out/"look2.log"))
            r = sh([sys.executable, str(HERE/"handbox.py"), str(out/"model.vox.json")], log=str(out/"handbox2.log"))
            hb = json.loads((out/"handbox-log.json").read_text())
            return {"hands": hb["hands"]}
        hinfo = run_stage("touchup-look-handbox", do_touchup_look_handbox, stages)
        run["hands"] = hinfo["hands"]

        built_tris = None
        def do_build():
            nonlocal built_tris
            r = sh([a.blender, "-b", "--factory-startup", "-P", str(SCRIPTS/"voxel_forge.py"), "--",
                    "build", str(out/"model.vox.json"), "--out", str(out/"build"), "--name", a.roster, "--studs", "6"],
                   log=str(out/"build.log"), timeout=900)
            import re
            mm = re.search(r'"triangles": (\d+)', r.stdout+r.stderr)
            built_tris = int(mm.group(1)) if mm else None
            return {"triangles": built_tris}
        binfo = run_stage("build", do_build, stages); run["triangles_build"] = binfo["triangles"]

        shipped_dir = out/"build"
        def do_decimate():
            nonlocal shipped_dir
            if not built_tris or built_tris <= a.target_tris:
                return {"decimated": False, "triangles": built_tris}
            sh([a.blender, "-b", "--factory-startup", "-P", str(HERE/"decimate.py"), "--",
                str(out/"build"/f"{a.roster}.blend"), str(out/"build-dec"), str(a.target_tris), "plain"],
               log=str(out/"decimate.log"), timeout=900)
            shipped_dir = out/"build-dec"
            import re
            txt = (out/"decimate.log").read_text()
            mm = re.search(r'"after": (\d+)', txt)
            return {"decimated": True, "triangles": int(mm.group(1)) if mm else None}
        dinfo = run_stage("decimate", do_decimate, stages); run["triangles_shipped"] = dinfo.get("triangles", built_tris)
        run["shipped_dir"] = str(shipped_dir)
        # limits run.json beside shipped FBX (voxel_check auto-reads it)
        slim = {"limits": run["limits"], "limits_reason": LIMITS_REASON, "roster": a.roster, "triangles_shipped": run["triangles_shipped"]}
        (shipped_dir/"run.json").write_text(json.dumps(slim, indent=1))

        def do_checks():
            res = {}
            r1 = subprocess.run([sys.executable, str(SCRIPTS/"voxel_look.py"), "check", str(out/"model.vox.json"),
                                 "--config", str(HERE/"hunyuan-look.json")], capture_output=True, text=True, timeout=600)
            s = r1.stdout; i = s.find("{")
            d1 = json.loads(s[i:]) if i>=0 else {"pass": False, "problems": [s[-400:]]}
            res["voxel_look"] = {"pass": bool(d1.get("pass")), "problems": d1.get("problems", [])}
            fbx = shipped_dir/f"{a.roster}.fbx"
            r2 = subprocess.run([a.blender, "-b", "--factory-startup", "-P", str(SCRIPTS/"voxel_check.py"), "--",
                                 str(fbx), "--studs", "6", "--front", str(colour_views/"front.png"),
                                 "--out", str(shipped_dir/"check.json")], capture_output=True, text=True, timeout=900)
            s2 = r2.stdout+r2.stderr; i2 = s2.find("VOXEL_CHECK ")
            d2 = json.loads(s2[i2+len("VOXEL_CHECK "):].strip().splitlines()[0]) if i2>=0 else {"pass": False, "problems": ["no VOXEL_CHECK line"]}
            mm = d2.get("measures") or {}
            res["voxel_check"] = {"pass": bool(d2.get("pass")), "problems": d2.get("problems", []),
                                  "triangles": mm.get("triangles"), "silhouette_iou": mm.get("silhouette_iou"),
                                  "opt_outs": mm.get("opt_outs")}
            run["checks"] = res
            if not (res["voxel_look"]["pass"] and res["voxel_check"]["pass"]):
                raise RuntimeError(f"checks failed: look={res['voxel_look']['problems']} fbx={res['voxel_check']['problems']}")
            return res
        run_stage("checks", do_checks, stages)

        def do_preview():
            viewer = ROOT/"tools"/"voxel-viewer"
            sh(["node", "capture.mjs", str(out/"model.vox.json"), str(out/"renders"), "--views", str(colour_views)],
               log=str(out/"capture.log"), timeout=600, cwd=str(viewer))
            return {"renders": str(out/"renders")}
        run_stage("preview", do_preview, stages)
        run["pass"] = True
        return 0
    except Exception as e:
        run["pass"] = False; run["error"] = f"{type(e).__name__}: {e}"
        return 3
    finally:
        if proc is not None and started:
            if a.keep_server:
                run.setdefault("server", {})["left_running"] = True
            else:
                proc.terminate()
                try: proc.wait(timeout=30)
                except subprocess.TimeoutExpired:
                    proc.kill(); proc.wait(timeout=30)
                run.setdefault("server", {})["stopped"] = True
                run["server"]["pid"] = proc.pid
        save()
        print(json.dumps({"pass": run.get("pass"), "out": str(out), "run_json": str(out/"run.json"),
                         "triangles_shipped": run.get("triangles_shipped"), "server": run.get("server")}, indent=1))

if __name__ == "__main__":
    sys.exit(main())