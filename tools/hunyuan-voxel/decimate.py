# Blender: collapse-decimate built mesh to about TARGET tris, silhouette-weighted.
# usage: blender -b --factory-startup -P decimate2.py -- in.blend outdir target_tris [weighted|plain]
import bpy, json, sys
from pathlib import Path
from collections import defaultdict
argv = sys.argv[sys.argv.index("--")+1:]
src, outdir, target = argv[0], Path(argv[1]), int(argv[2])
weighted = len(argv) > 3 and argv[3] == "weighted"
outdir.mkdir(parents=True, exist_ok=True)
bpy.ops.wm.open_mainfile(filepath=src)
def tricount():
    return sum(sum(len(p.vertices)-2 for p in o.data.polygons) for o in bpy.context.scene.objects if o.type=='MESH')
before = tricount()
meshes = [o for o in bpy.context.scene.objects if o.type=='MESH']
ratio = target/max(before,1)
for o in meshes:
    bpy.context.view_layer.objects.active = o
    o.select_set(True)
    if weighted:
        me = o.data
        # voxel-grid rounded coords (metres per voxel unknown here; round to 0.01m cells ~ voxel pitch 0.013)
        pos = [v.co for v in me.vertices]
        key = lambda c: (round(c.x/0.0131), round(c.y/0.0131), round(c.z/0.0131))
        cols_xz = defaultdict(list); cols_yz = defaultdict(list)
        zs = [c.z for c in pos]; zmin, zmax = min(zs), max(zs)
        for i,c in enumerate(pos):
            kx,ky,kz = key(c)
            cols_xz[(kx,kz)].append(i); cols_yz[(ky,kz)].append(i)
        w = [1.0]*len(pos)
        for col in cols_xz.values():
            if len(col)>1:
                ys = sorted(col, key=lambda i: pos[i].y)
                for i in ys[:1]+ys[-1:]: w[i]=0.0
        for col in cols_yz.values():
            if len(col)>1:
                xs = sorted(col, key=lambda i: pos[i].x)
                for i in xs[:1]+xs[-1:]: w[i]=0.0
        for i,c in enumerate(pos):
            if c.z <= zmin+0.02 or c.z >= zmax-0.02: w[i]=0.0
        grp = o.vertex_groups.new(name="decw")
        for i,wi in enumerate(w): grp.add([i], wi, 'REPLACE')
    mod = o.modifiers.new("dec", 'DECIMATE')
    mod.decimate_type = 'COLLAPSE'; mod.ratio = min(1.0, ratio)
    if weighted: mod.vertex_group = "decw"
    try: mod.use_collapse_triangulate = True
    except Exception: pass
    bpy.ops.object.modifier_apply(modifier=mod.name)
after = tricount()
print("DECIMATE_DONE", json.dumps({"before":before,"after":after,"ratio":ratio,"weighted":weighted}))
for o in bpy.context.scene.objects: o.select_set(False)
sel = [o for o in bpy.context.scene.objects if o.type in ('MESH','ARMATURE')]
for o in sel: o.select_set(True)
name = meshes[0].name if meshes else "Model"
bpy.ops.export_scene.fbx(filepath=str(outdir/f"{name}.fbx"), use_selection=True,
                         object_types={"ARMATURE","MESH"}, add_leaf_bones=False, bake_anim=True,
                         bake_anim_use_all_actions=False, bake_anim_use_nla_strips=False,
                         bake_anim_force_startend_keying=True, bake_anim_simplify_factor=0.0,
                         path_mode="COPY", embed_textures=True, mesh_smooth_type="FACE",
                         axis_forward="-Z", axis_up="Y", global_scale=1.0, apply_scale_options="FBX_SCALE_ALL")
bpy.ops.export_scene.gltf(filepath=str(outdir/f"{name}.glb"), export_format="GLB", use_selection=True, export_animations=True)
bpy.ops.wm.save_as_mainfile(filepath=str(outdir/f"{name}.blend"))