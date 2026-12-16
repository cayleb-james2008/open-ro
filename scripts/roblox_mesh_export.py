"""Blender -> Roblox mesh export (import from a Blender script: textured_principled, luminance, export).
FBX settings measured in Studio by MifBlender (mifsopo1/mifblender add-on, MIT, (c) 2026 Mifsopo):
1 Blender unit = 1 stud, Blender front -Y is Roblox front -Z, R = (-bx, bz, by), textures embedded so one upload
carries them. Also its colour-brightness floor: a colour map under 0.08 mean linear luminance reads near black in game."""
import bpy
import numpy as np

def textured_principled(o, image):
    m = bpy.data.materials.new(o.name + '_rbx'); m.use_nodes = True
    nt = m.node_tree
    bsdf = nt.nodes['Principled BSDF']; t = nt.nodes.new('ShaderNodeTexImage'); t.image = image
    nt.links.new(t.outputs['Color'], bsdf.inputs['Base Color'])
    bsdf.inputs['Roughness'].default_value = 1.0
    o.data.materials.clear(); o.data.materials.append(m)
    for p in o.data.polygons:
        p.material_index = 0

def luminance(o, image, limit=1024):
    """Mean linear luminance of the colour map over the texels the faces actually use (area weighted samples)."""
    me = o.data; me.calc_loop_triangles()
    if not me.uv_layers.active or image is None:
        return None
    w, h = image.size
    a = np.empty(w * h * 4, dtype=np.float32); image.pixels.foreach_get(a); a = a.reshape(h, w, 4)
    uv = me.uv_layers.active.data
    rng = np.random.default_rng(1)
    total, acc = 0.0, 0.0
    for t in me.loop_triangles:
        p = np.array([uv[l].uv[:] for l in t.loops]); r = rng.random((6, 2))
        r[r.sum(1) > 1] = 1 - r[r.sum(1) > 1]
        s = p[0] + r[:, :1] * (p[1] - p[0]) + r[:, 1:] * (p[2] - p[0])
        x = np.clip((s[:, 0] % 1) * (w - 1), 0, w - 1).astype(int); y = np.clip((s[:, 1] % 1) * (h - 1), 0, h - 1).astype(int)
        c = a[y, x, :3]
        lin = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
        acc += float((lin @ np.array([0.2126, 0.7152, 0.0722])).mean()) * t.area; total += t.area
    return round(acc / total, 4) if total else None

def export(path, objects):
    bpy.ops.object.select_all(action='DESELECT')
    for o in objects:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objects[0]
    bpy.ops.export_scene.fbx(filepath=path, use_selection=True, object_types={'MESH'}, axis_up='Y', axis_forward='-Z',
                             apply_unit_scale=True, apply_scale_options='FBX_SCALE_UNITS', bake_space_transform=True,
                             path_mode='COPY', embed_textures=True, use_tspace=True, mesh_smooth_type='FACE',
                             bake_anim=False, add_leaf_bones=False)
