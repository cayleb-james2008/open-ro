"""Roblox's official blocky R15 base: BlockyCharacter.fbx from Roblox/creator-docs (CC BY 4.0, Roblox),
content/en-us/assets/avatar/dynamic-heads/reference-files/. Loaded with feet at z=0, facing -Y, 1 unit = 1 stud.
Render, fit and export characters on this, never a hand-built body (owner, 2026-12-16: "im sure you can find the
actual roblox character base model online instead of trying to hand craft it").
load_rig() -> (parts {UpperTorso: object, ...}, attachments {Hat: Vector, FaceFront: Vector, Neck: ..., BodyBack: ...})"""
import os
import urllib.request
import bpy
from mathutils import Matrix, Vector

URL = ('https://media.githubusercontent.com/media/Roblox/creator-docs/main/content/en-us/assets/avatar/dynamic-heads/'
       'reference-files/BlockyCharacter.fbx')
FBX = os.path.expanduser('~/.cache/openro/rig/BlockyCharacter.fbx')  # fetched once from Roblox's docs
FEET = 2.0  # the file stands with its feet at z = -2


def fetch():
    if not os.path.exists(FBX):
        os.makedirs(os.path.dirname(FBX), exist_ok=True)
        with urllib.request.urlopen(URL, timeout=60) as r:
            data = r.read()
        if not data.startswith(b'Kaydara FBX Binary'):
            raise RuntimeError('BlockyCharacter.fbx download is not an FBX file')
        with open(FBX, 'wb') as f:
            f.write(data)
    return FBX

def load_rig():
    before = set(bpy.data.objects)
    bpy.ops.import_scene.fbx(filepath=fetch())
    new = [o for o in bpy.data.objects if o not in before]
    bpy.context.view_layer.update()
    parts, atts, keep = {}, {}, set()
    for o in new:
        if o.type != 'MESH':
            continue
        world = [o.matrix_world @ v.co for v in o.data.vertices]
        if o.name.endswith('_Att'):
            atts[o.name[:-4]] = sum(world, Vector()) / len(world) + Vector((0, 0, FEET))
        elif o.name.endswith('_Geo'):
            parts[o.name[:-4]] = o
    for name, o in parts.items():
        mw = o.matrix_world.copy()
        o.parent = None
        for m in list(o.modifiers):
            o.modifiers.remove(m)
        o.data = o.data.copy()
        o.data.transform(mw)
        o.matrix_world = Matrix.Identity(4)
        o.data.transform(Matrix.Translation((0, 0, FEET)))
        o.name = 'rig_' + name
        keep.add(o)
    for o in new:
        if o not in keep:
            bpy.data.objects.remove(o)
    return parts, atts

def bounds(objs):
    pts = [o.matrix_world @ v.co for o in objs for v in o.data.vertices]
    lo = Vector([min(p[i] for p in pts) for i in range(3)])
    hi = Vector([max(p[i] for p in pts) for i in range(3)])
    return lo, hi