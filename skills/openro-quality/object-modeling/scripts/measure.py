"""Measure and compare against a reference in a live Blender session: import the reference next to your piece and lock
it, horizontal sections (width and depth at each height), vertex floors, bounds, colors and side-by-side renders.

Live (Blender MCP):  import sys; sys.path.insert(0, r"<skill folder>/scripts"); import measure as M
Always measures in world coordinates; `cx` = X center where the object sits (to tell two side-by-side objects apart).
"""
import collections
import math

import bpy
from mathutils import Matrix, Vector


def import_reference(fbx, object_name, new_name, x=2.0, turn_z=0.0):
    """Imports an FBX, keeps only the requested object (no parent), turns it in Z (degrees, so the front faces -Y),
    puts its base on the floor at x and locks it against selection. Children (glass, lights) are deleted: import them
    separately if needed."""
    before = set(bpy.data.objects)
    bpy.ops.import_scene.fbx(filepath=fbx)
    new = [o for o in bpy.data.objects if o not in before]
    target = next(o for o in new if o.name.split(".")[0] == object_name)
    mw = target.matrix_world.copy()
    target.parent = None
    target.matrix_world = Matrix.Rotation(math.radians(turn_z), 4, "Z") @ mw
    for o in new:
        if o is not target:
            bpy.data.objects.remove(o, do_unlink=True)
    bpy.context.view_layer.update()
    vs = [target.matrix_world @ v.co for v in target.data.vertices]
    cx = (min(v.x for v in vs) + max(v.x for v in vs)) / 2
    cy = (min(v.y for v in vs) + max(v.y for v in vs)) / 2
    target.location += Vector((x - cx, -cy, -min(v.z for v in vs)))
    target.name = new_name
    target.hide_select = True
    return target


def _verts(name):
    o = bpy.data.objects[name]
    return o, [o.matrix_world @ v.co for v in o.data.vertices]


def bounds(name):
    """World box of the object: (width x, depth y, height z, minimum z)."""
    _, vs = _verts(name)
    return tuple(round(max(c) - min(c), 3) for c in zip(*vs)) + (round(min(v.z for v in vs), 3),)


def sections(name, values, cx=0.0, radius=1.0, axis="z"):
    """Cuts the object with planes. axis="z" (default): at each height z -> (z, width x, depth y, x offset from the
    center, y center). axis="x": on the plane x = cx + value (side profile, good for benches and chairs) -> (value,
    depth y, height z, y center, minimum z). radius = half the piece width + margin (keeps side-by-side pieces apart)."""
    o, vs = _verts(name)
    out = []
    for c in values:
        target = c if axis == "z" else cx + c
        pts = []
        for e in o.data.edges:
            a, b = vs[e.vertices[0]], vs[e.vertices[1]]
            ka, kb = (a.z, b.z) if axis == "z" else (a.x, b.x)
            if (ka - target) * (kb - target) < 0:
                p = a.lerp(b, (target - ka) / (kb - ka))
                if abs(p.x - cx) < radius:
                    pts.append(p)
        if not pts:
            continue
        xs, ys, zs = [p.x for p in pts], [p.y for p in pts], [p.z for p in pts]
        if axis == "z":
            out.append((round(c, 3), round(max(xs) - min(xs), 3), round(max(ys) - min(ys), 3),
                        round((max(xs) + min(xs)) / 2 - cx, 3), round((max(ys) + min(ys)) / 2, 3)))
        else:
            out.append((round(c, 3), round(max(ys) - min(ys), 3), round(max(zs) - min(zs), 3),
                        round((max(ys) + min(ys)) / 2, 3), round(min(zs), 3)))
    return out


def floors(name, zmin=-1e9, zmax=1e9, cx=None, radius=1.0, digits=3):
    """Heights holding vertices and how many at each: shows how the reference was built (rings, ledges, recesses)."""
    _, vs = _verts(name)
    c = collections.Counter(round(v.z, digits) for v in vs
                            if zmin <= v.z <= zmax and (cx is None or abs(v.x - cx) < radius))
    return sorted(c.items())


def compare(mine, ref, zs, cx_mine=0.0, cx_ref=2.0, radius=1.0, axis="z"):
    """Side-by-side table: cut | mine x ref | difference. axis="z" compares the width at each height (edges, waists,
    ledges); axis="x" compares the profile depth at each x position (relative to the center). `<--` marks > 1 cm."""
    a = {r[0]: r for r in sections(mine, zs, cx_mine, radius, axis)}
    b = {r[0]: r for r in sections(ref, zs, cx_ref, radius, axis)}
    print(f"{axis:>6} | {'mine':>6} {'ref':>6} | {'diff':>6}")
    for z in (round(z, 3) for z in zs):
        wa, wb = a.get(z, (0, 0))[1], b.get(z, (0, 0))[1]
        mark = "  <--" if abs(wa - wb) > 0.01 else ""
        print(f"{z:6.3f} | {wa:6.3f} {wb:6.3f} | {wa - wb:+6.3f}{mark}")


def _face_colors(o):
    """Color of each face (average of its corners) from the vertex color attribute, in sRGB 0-255."""
    me = o.data
    at = me.color_attributes.active_color or (me.color_attributes[0] if me.color_attributes else None)
    if at is None:
        return None
    out = []
    for p in me.polygons:
        if at.domain == "CORNER":
            cs = [at.data[i].color_srgb for i in p.loop_indices]
        else:
            cs = [at.data[me.loops[i].vertex_index].color_srgb for i in p.loop_indices]
        out.append(tuple(round(sum(c[k] for c in cs) / len(cs) * 255) for k in range(3)))
    return out


def colors(name, merge=12):
    """Reference colors: [(hex, face count, mean height)], to map each block to a material of your palette."""
    o = bpy.data.objects[name]
    cf = _face_colors(o)
    if cf is None:
        return [(m.name, len(o.data.polygons)) for m in o.data.materials]
    groups = {}
    for p, c in zip(o.data.polygons, cf):
        key = tuple(v // merge * merge for v in c)
        g = groups.setdefault(key, [c, 0, 0.0])
        g[1] += 1
        g[2] += (o.matrix_world @ p.center).z
    return sorted(((("#%02X%02X%02X" % tuple(g[0])), g[1], round(g[2] / g[1], 2)) for g in groups.values()),
                  key=lambda r: -r[1])


def colors_to_materials(name, merge=12):
    """Swaps the reference vertex colors for flat materials (one per color), so a MATERIAL render shows them."""
    o = bpy.data.objects[name]
    cf = _face_colors(o)
    if cf is None:
        return
    me = o.data
    me.materials.clear()
    index = {}
    for p, c in zip(me.polygons, cf):
        key = tuple(v // merge * merge for v in c)
        if key not in index:
            m = bpy.data.materials.new(f"Ref_{name}_{len(index)}")
            m.diffuse_color = (*[((v / 255 + 0.055) / 1.055) ** 2.4 for v in c], 1)
            me.materials.append(m)
            index[key] = len(index)
        p.material_index = index[key]


def render(path, target, distance=10.0, elevation=8.0, azimuth=0.0, lens=85, res=(1100, 1300), color="MATERIAL"):
    """Workbench render (material color + cavity) aiming at `target` (x, y, z). azimuth 0 = from the front (-Y).
    Long lens (85) and a far camera = no distortion, good to compare shapes. A reference painted with vertex colors
    renders gray in MATERIAL: run colors_to_materials(ref) first, or pass color="VERTEX"."""
    sc = bpy.context.scene
    cam = sc.camera
    if cam is None:
        cam = bpy.data.objects.new("Camera_Measure", bpy.data.cameras.new("Camera_Measure"))
        sc.collection.objects.link(cam)
        sc.camera = cam
    sc.render.engine = "BLENDER_WORKBENCH"
    sc.display.shading.light = "STUDIO"
    sc.display.shading.color_type = color
    sc.display.shading.show_cavity = True
    sc.render.resolution_x, sc.render.resolution_y = res
    target = Vector(target)
    el, az = math.radians(elevation), math.radians(azimuth)
    cam.location = target + Vector((math.sin(az) * math.cos(el), -math.cos(az) * math.cos(el), math.sin(el))) * distance
    cam.rotation_euler = (target - cam.location).to_track_quat("-Z", "Y").to_euler()
    cam.data.lens = lens
    sc.render.filepath = path
    bpy.ops.render.render(write_still=True)
    return path
