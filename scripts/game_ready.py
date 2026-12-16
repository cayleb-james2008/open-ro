"""Make a generated mesh game-ready on the CPU: one clean shell (voxel remesh), cut to a triangle budget, new UVs,
and the colour re-baked from the high-poly source (the detail-bake idea MifBlender uses; our own code).
Never Blender-decimate a raw image-to-3D mesh: it shreds. Verified: 139k -> 7,972 triangles in 12 s (2026-12-16).
blender -b --factory-startup -P scripts/game_ready.py -- IN.glb OUT.glb TRIS [TEXPX]"""
import bpy, bmesh, sys, os, math, time
from mathutils import Vector
a = sys.argv[sys.argv.index('--') + 1:]
src, out, budget = a[0], a[1], int(a[2]); px = int(a[3]) if len(a) > 3 else 1024
t0 = time.time()
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
bpy.ops.import_scene.gltf(filepath=src)
meshes = [o for o in sc.objects if o.type == 'MESH']
for o in meshes:
    mw = o.matrix_world.copy(); o.parent = None; o.matrix_world = mw
bpy.ops.object.select_all(action='DESELECT')
for o in meshes: o.select_set(True)
bpy.context.view_layer.objects.active = meshes[0]
if len(meshes) > 1: bpy.ops.object.join()
high = bpy.context.view_layer.objects.active; high.name = 'high'
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
# emission-only copy of the source colour, so the bake is exact colour with no lighting
img = None
for m in high.data.materials:
    nt = m.node_tree
    base = next((l.from_node for l in nt.links if l.to_socket.name == 'Base Color' and l.from_node.type == 'TEX_IMAGE'), None)
    base = base or next((n for n in nt.nodes if n.type == 'TEX_IMAGE'), None)
    img = base.image
    nt.nodes.clear()
    tx = nt.nodes.new('ShaderNodeTexImage'); tx.image = img
    em = nt.nodes.new('ShaderNodeEmission'); o_ = nt.nodes.new('ShaderNodeOutputMaterial')
    nt.links.new(tx.outputs['Color'], em.inputs['Color']); nt.links.new(em.outputs[0], o_.inputs[0])
pts = [v.co for v in high.data.vertices]
size = max(max(p[i] for p in pts) - min(p[i] for p in pts) for i in range(3))
low = high.copy(); low.data = high.data.copy(); low.name = 'low'; sc.collection.objects.link(low)
bpy.ops.object.select_all(action='DESELECT'); low.select_set(True); bpy.context.view_layer.objects.active = low
low.data.remesh_voxel_size = size / 180
bpy.ops.object.voxel_remesh()
n = sum(len(p.vertices) - 2 for p in low.data.polygons)
if n > budget:
    md = low.modifiers.new('dec', 'DECIMATE'); md.ratio = budget / n
    bpy.ops.object.modifier_apply(modifier='dec')
# drop tiny loose shells left by the generator
bm = bmesh.new(); bm.from_mesh(low.data); bm.verts.ensure_lookup_table()
seen, shells = set(), []
for v in bm.verts:
    if v.index in seen: continue
    stack, isl = [v], [v]; seen.add(v.index)
    while stack:
        for e in stack.pop().link_edges:
            for b in e.verts:
                if b.index not in seen:
                    seen.add(b.index); stack.append(b); isl.append(b)
    shells.append(isl)
total = len(bm.verts)
bmesh.ops.delete(bm, geom=[v for s in shells if len(s) < total * 0.005 for v in s], context='VERTS')
bm.to_mesh(low.data); bm.free()
for p in low.data.polygons: p.use_smooth = True
bpy.ops.object.mode_set(mode='EDIT'); bpy.ops.mesh.select_all(action='SELECT')
bpy.ops.uv.smart_project(angle_limit=math.radians(66), island_margin=0.003)
bpy.ops.object.mode_set(mode='OBJECT')
bake_img = bpy.data.images.new('bc', px, px, alpha=False)
mat = bpy.data.materials.new('low'); mat.use_nodes = True
tn = mat.node_tree.nodes.new('ShaderNodeTexImage'); tn.image = bake_img
mat.node_tree.nodes.active = tn
low.data.materials.clear(); low.data.materials.append(mat)
sc.render.engine = 'CYCLES'; sc.cycles.device = 'CPU'; sc.cycles.samples = 1
sc.render.threads_mode = 'FIXED'; sc.render.threads = 12
sc.render.bake.use_selected_to_active = True
sc.render.bake.cage_extrusion = size * 0.02
sc.render.bake.max_ray_distance = size * 0.05
sc.render.bake.margin = 8
bpy.ops.object.select_all(action='DESELECT'); high.select_set(True); low.select_set(True)
bpy.context.view_layer.objects.active = low
bpy.ops.object.bake(type='EMIT')
bsdf = mat.node_tree.nodes['Principled BSDF']; mat.node_tree.links.new(tn.outputs['Color'], bsdf.inputs['Base Color'])
bsdf.inputs['Roughness'].default_value = 0.9
bake_img.filepath_raw = os.path.splitext(out)[0] + '_bc.png'; bake_img.file_format = 'PNG'; bake_img.save(); bake_img.pack()
bpy.ops.object.select_all(action='DESELECT'); low.select_set(True)
bpy.ops.export_scene.gltf(filepath=out, use_selection=True, export_format='GLB')
print('GAME_READY', sum(len(p.vertices) - 2 for p in low.data.polygons), 'tris', round(time.time() - t0), 's')