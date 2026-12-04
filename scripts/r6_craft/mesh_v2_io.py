"""Pure-Python Roblox binary FileMesh `version 2.00\\n` reader, validator, and exporter.

Supports both standard 36-byte vertices (pos, normal, uv, tangent) and
40-byte vertices (with RGBA uint8 vertex colors), while preserving UV
coordinates, normals, and vertex colors and enforcing Roblox's <= 20,000
triangle budget.
"""

from __future__ import annotations

import argparse
import json
import math
import struct
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Sequence

MAX_ROBLOX_TRIS = 20_000
HEADER_MAGIC = b"version 2.00\n"
HEADER_STRUCT = struct.Struct("<HBBII")  # header_size, vert_size, face_size, num_verts, num_faces
VERT36_STRUCT = struct.Struct("<8f4b")   # px, py, pz, nx, ny, nz, tu, tv, tx, ty, tz, ts
VERT40_STRUCT = struct.Struct("<8f4b4B") # + r, g, b, a (0..255)
FACE12_STRUCT = struct.Struct("<3I")

Vec3 = tuple[float, float, float]
Vec2 = tuple[float, float]
Tangent4 = tuple[int, int, int, int]
Color4 = tuple[int, int, int, int]
Tri = tuple[int, int, int]


@dataclass
class MeshV2:
    """In-memory representation of a Roblox FileMesh version 2.00 asset."""

    verts: list[Vec3]
    normals: list[Vec3]
    uvs: list[Vec2]
    faces: list[Tri]
    tangents: list[Tangent4] = field(default_factory=list)
    colors: list[Color4] | None = None
    vertex_size: int = 36

    def __post_init__(self) -> None:
        n = len(self.verts)
        if len(self.normals) != n:
            raise ValueError(f"normals length {len(self.normals)} != verts length {n}")
        if len(self.uvs) != n:
            raise ValueError(f"uvs length {len(self.uvs)} != verts length {n}")
        if not self.tangents:
            self.tangents = [(127, 0, 0, 127)] * n
        elif len(self.tangents) != n:
            raise ValueError(f"tangents length {len(self.tangents)} != verts length {n}")
        if self.colors is not None:
            if len(self.colors) != n:
                raise ValueError(f"colors length {len(self.colors)} != verts length {n}")
            if self.vertex_size < 40:
                self.vertex_size = 40


def _clamp_s8(v: float) -> int:
    return max(-127, min(127, int(round(v))))


def _clamp_u8(v: int | float) -> int:
    return max(0, min(255, int(round(v))))


def _normalize3(nx: float, ny: float, nz: float) -> Vec3:
    length = math.sqrt(nx * nx + ny * ny + nz * nz)
    if length <= 1e-8 or not math.isfinite(length):
        return (0.0, 1.0, 0.0)
    return (nx / length, ny / length, nz / length)


def read_mesh_v2(path: str | Path) -> MeshV2:
    """Parse a Roblox binary FileMesh version 2.00 file."""
    p = Path(path)
    data = p.read_bytes()
    if not data.startswith(HEADER_MAGIC):
        first_nl = data.find(b"\n")
        found = data[:first_nl] if first_nl != -1 else data[:24]
        raise ValueError(f"{p}: expected {HEADER_MAGIC!r}, got {found!r}")

    off = len(HEADER_MAGIC)
    if len(data) < off + HEADER_STRUCT.size:
        raise ValueError(f"{p}: truncated FileMesh v2 header")

    hdr_sz, v_sz, f_sz, n_verts, n_faces = HEADER_STRUCT.unpack_from(data, off)
    if hdr_sz < HEADER_STRUCT.size:
        raise ValueError(f"{p}: invalid header size {hdr_sz}")
    if v_sz not in (36, 40):
        raise ValueError(f"{p}: unsupported vertex stride {v_sz} (expected 36 or 40)")
    if f_sz != FACE12_STRUCT.size:
        raise ValueError(f"{p}: unsupported face stride {f_sz} (expected 12)")

    v_start = off + hdr_sz
    f_start = v_start + n_verts * v_sz
    expected_len = f_start + n_faces * f_sz
    if len(data) < expected_len:
        raise ValueError(f"{p}: truncated payload ({len(data)} < {expected_len})")

    verts: list[Vec3] = []
    normals: list[Vec3] = []
    uvs: list[Vec2] = []
    tangents: list[Tangent4] = []
    colors: list[Color4] | None = [] if v_sz == 40 else None

    for i in range(n_verts):
        v_off = v_start + i * v_sz
        if v_sz == 40:
            px, py, pz, nx, ny, nz, tu, tv, tx, ty, tz, ts, cr, cg, cb, ca = VERT40_STRUCT.unpack_from(data, v_off)
            assert colors is not None
            colors.append((cr, cg, cb, ca))
        else:
            px, py, pz, nx, ny, nz, tu, tv, tx, ty, tz, ts = VERT36_STRUCT.unpack_from(data, v_off)
        verts.append((px, py, pz))
        normals.append((nx, ny, nz))
        uvs.append((tu, tv))
        tangents.append((tx, ty, tz, ts))

    faces: list[Tri] = []
    for fi in range(n_faces):
        i0, i1, i2 = FACE12_STRUCT.unpack_from(data, f_start + fi * f_sz)
        faces.append((i0, i1, i2))

    return MeshV2(
        verts=verts,
        normals=normals,
        uvs=uvs,
        faces=faces,
        tangents=tangents,
        colors=colors,
        vertex_size=v_sz,
    )


def write_mesh_v2(
    mesh: MeshV2,
    path: str | Path,
    *,
    max_tris: int = MAX_ROBLOX_TRIS,
    include_colors: bool | None = None,
) -> tuple[int, int]:
    """Write a MeshV2 to disk in Roblox binary FileMesh version 2.00 format."""
    n_verts = len(mesh.verts)
    n_faces = len(mesh.faces)
    if n_verts == 0 or n_faces == 0:
        raise ValueError("Cannot write an empty MeshV2 (0 verts or 0 faces)")
    if n_faces > max_tris:
        raise ValueError(f"Triangle count {n_faces} exceeds Roblox limit {max_tris}")

    use_colors = (mesh.colors is not None) if include_colors is None else include_colors
    v_sz = 40 if use_colors else 36

    verts_blob = bytearray(n_verts * v_sz)
    for i in range(n_verts):
        px, py, pz = mesh.verts[i]
        nx, ny, nz = _normalize3(*mesh.normals[i])
        tu, tv = mesh.uvs[i]
        tx, ty, tz, ts = mesh.tangents[i] if i < len(mesh.tangents) else (127, 0, 0, 127)
        if use_colors:
            cr, cg, cb, ca = (
                mesh.colors[i] if mesh.colors is not None and i < len(mesh.colors) else (255, 255, 255, 255)
            )
            VERT40_STRUCT.pack_into(
                verts_blob,
                i * v_sz,
                float(px),
                float(py),
                float(pz),
                float(nx),
                float(ny),
                float(nz),
                float(tu),
                float(tv),
                _clamp_s8(tx),
                _clamp_s8(ty),
                _clamp_s8(tz),
                _clamp_s8(ts),
                _clamp_u8(cr),
                _clamp_u8(cg),
                _clamp_u8(cb),
                _clamp_u8(ca),
            )
        else:
            VERT36_STRUCT.pack_into(
                verts_blob,
                i * v_sz,
                float(px),
                float(py),
                float(pz),
                float(nx),
                float(ny),
                float(nz),
                float(tu),
                float(tv),
                _clamp_s8(tx),
                _clamp_s8(ty),
                _clamp_s8(tz),
                _clamp_s8(ts),
            )

    faces_blob = bytearray(n_faces * FACE12_STRUCT.size)
    for fi, (i0, i1, i2) in enumerate(mesh.faces):
        if i0 >= n_verts or i1 >= n_verts or i2 >= n_verts or i0 < 0 or i1 < 0 or i2 < 0:
            raise ValueError(f"Face {fi} references out-of-range vertex ({i0}, {i1}, {i2}) for {n_verts} verts")
        FACE12_STRUCT.pack_into(faces_blob, fi * FACE12_STRUCT.size, i0, i1, i2)

    out_path = Path(path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    header = HEADER_MAGIC + HEADER_STRUCT.pack(HEADER_STRUCT.size, v_sz, FACE12_STRUCT.size, n_verts, n_faces)
    out_path.write_bytes(header + bytes(verts_blob) + bytes(faces_blob))
    return n_verts, n_faces


def mesh_stats(mesh: MeshV2) -> dict[str, Any]:
    """Compute geometric bounds and attribute summaries for a MeshV2."""
    if not mesh.verts:
        return {
            "vert_count": 0,
            "face_count": 0,
            "bounds_min": [0.0, 0.0, 0.0],
            "bounds_max": [0.0, 0.0, 0.0],
            "bounds_size": [0.0, 0.0, 0.0],
            "has_uvs": False,
            "has_normals": False,
            "has_colors": False,
            "vertex_size": mesh.vertex_size,
        }

    xs = [v[0] for v in mesh.verts]
    ys = [v[1] for v in mesh.verts]
    zs = [v[2] for v in mesh.verts]
    bmin = [min(xs), min(ys), min(zs)]
    bmax = [max(xs), max(ys), max(zs)]
    bsize = [bmax[0] - bmin[0], bmax[1] - bmin[1], bmax[2] - bmin[2]]

    has_uvs = any(abs(u) > 1e-6 or abs(v) > 1e-6 for u, v in mesh.uvs)
    has_normals = any(math.sqrt(nx * nx + ny * ny + nz * nz) > 0.1 for nx, ny, nz in mesh.normals)

    return {
        "vert_count": len(mesh.verts),
        "face_count": len(mesh.faces),
        "bounds_min": [round(x, 5) for x in bmin],
        "bounds_max": [round(x, 5) for x in bmax],
        "bounds_size": [round(x, 5) for x in bsize],
        "has_uvs": has_uvs,
        "has_normals": has_normals,
        "has_colors": mesh.colors is not None,
        "vertex_size": mesh.vertex_size,
    }


def validate_mesh_v2(
    target: str | Path | MeshV2,
    *,
    max_tris: int = MAX_ROBLOX_TRIS,
    require_uvs: bool = True,
) -> dict[str, Any]:
    """Validate a Roblox FileMesh v2.00 file or MeshV2 object against craft & engine constraints."""
    errors: list[str] = []
    mesh: MeshV2 | None = None
    if isinstance(target, MeshV2):
        mesh = target
    else:
        try:
            mesh = read_mesh_v2(target)
        except Exception as exc:
            return {"ok": False, "errors": [str(exc)], "stats": {}}

    stats = mesh_stats(mesh)
    nv = len(mesh.verts)
    nf = len(mesh.faces)

    if nv == 0:
        errors.append("mesh has zero vertices")
    if nf == 0:
        errors.append("mesh has zero faces")
    if nf > max_tris:
        errors.append(f"face_count {nf} exceeds cap {max_tris}")

    for idx, (x, y, z) in enumerate(mesh.verts):
        if not (math.isfinite(x) and math.isfinite(y) and math.isfinite(z)):
            errors.append(f"non-finite vertex position at index {idx}")
            break

    for idx, (nx, ny, nz) in enumerate(mesh.normals):
        if not (math.isfinite(nx) and math.isfinite(ny) and math.isfinite(nz)):
            errors.append(f"non-finite normal at index {idx}")
            break

    for idx, (u, v) in enumerate(mesh.uvs):
        if not (math.isfinite(u) and math.isfinite(v)):
            errors.append(f"non-finite UV at index {idx}")
            break

    for fi, (i0, i1, i2) in enumerate(mesh.faces):
        if i0 >= nv or i1 >= nv or i2 >= nv or i0 < 0 or i1 < 0 or i2 < 0:
            errors.append(f"out-of-bounds face index at face {fi}: {(i0, i1, i2)}")
            break

    if nv > 0 and max(stats["bounds_size"]) <= 1e-5:
        errors.append("mesh has degenerate zero bounding box")
    if require_uvs and not stats["has_uvs"]:
        errors.append("mesh has no non-zero UV coordinates")

    return {"ok": len(errors) == 0, "errors": errors, "stats": stats}


def from_blender_object(
    ob: Any,
    *,
    apply_world_transform: bool = True,
    preserve_vertex_colors: bool = True,
    stud_scale: float = 1.0,
) -> MeshV2:
    """Convert a Blender MESH object (Z-up, -Y forward) to Y-up (-Z forward) MeshV2.

    Args:
        ob: Blender object of type 'MESH'.
        apply_world_transform: Whether to bake ob.matrix_world into vertices.
        preserve_vertex_colors: Whether to read active color attribute into 40B vertex colors.
        stud_scale: Multiplier applied to Blender coordinates (e.g. 1.0/0.36 to convert meters to studs).
    """
    import bmesh
    import bpy

    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(ob.evaluated_get(dg))
    if apply_world_transform:
        me.transform(ob.matrix_world)

    if any(len(p.vertices) != 3 for p in me.polygons):
        bm = bmesh.new()
        bm.from_mesh(me)
        bmesh.ops.triangulate(bm, faces=bm.faces[:])
        bm.to_mesh(me)
        bm.free()
    me.calc_loop_triangles()

    uv_layer = me.uv_layers.active.data if me.uv_layers.active else None
    corner_normals = me.corner_normals if hasattr(me, "corner_normals") and len(me.corner_normals) == len(me.loops) else None

    color_attr = None
    color_domain = None
    if preserve_vertex_colors and hasattr(me, "color_attributes") and me.color_attributes.active_color:
        ca = me.color_attributes.active_color
        if ca.domain in ("CORNER", "POINT"):
            color_attr = ca.data
            color_domain = ca.domain

    verts: list[Vec3] = []
    normals: list[Vec3] = []
    uvs: list[Vec2] = []
    tangents: list[Tangent4] = []
    colors: list[Color4] | None = [] if color_attr is not None else None
    faces: list[Tri] = []
    vert_map: dict[tuple[Any, ...], int] = {}

    for tri in me.loop_triangles:
        f_idx: list[int] = []
        nrm_f = tri.normal
        for k in range(3):
            li = tri.loops[k]
            vi = tri.vertices[k]
            co = me.vertices[vi].co
            if corner_normals is not None:
                vno = corner_normals[li].vector
            else:
                vno = me.vertices[vi].normal if tri.use_smooth else nrm_f

            # Blender Z-up (-Y forward) -> Roblox Y-up (-Z forward): (x, z, -y)
            px = float(co.x) * stud_scale
            py = float(co.z) * stud_scale
            pz = float(-co.y) * stud_scale
            nx, ny, nz = _normalize3(float(vno.x), float(vno.z), float(-vno.y))

            if uv_layer is not None:
                uv = uv_layer[li].uv
                tu, tv = float(uv.x), float(1.0 - uv.y)
            else:
                tu, tv = 0.0, 0.0

            col: Color4 | None = None
            if color_attr is not None:
                c_idx = li if color_domain == "CORNER" else vi
                rgba = color_attr[c_idx].color
                col = (
                    _clamp_u8(rgba[0] * 255.0),
                    _clamp_u8(rgba[1] * 255.0),
                    _clamp_u8(rgba[2] * 255.0),
                    _clamp_u8(rgba[3] * 255.0),
                )

            key = (
                round(px, 5),
                round(py, 5),
                round(pz, 5),
                round(nx, 4),
                round(ny, 4),
                round(nz, 4),
                round(tu, 5),
                round(tv, 5),
                col,
            )
            idx = vert_map.get(key)
            if idx is None:
                idx = len(verts)
                vert_map[key] = idx
                verts.append((px, py, pz))
                normals.append((nx, ny, nz))
                uvs.append((tu, tv))
                tangents.append((127, 0, 0, 127))
                if colors is not None and col is not None:
                    colors.append(col)
            f_idx.append(idx)
        faces.append((f_idx[0], f_idx[1], f_idx[2]))

    bpy.data.meshes.remove(me)
    return MeshV2(
        verts=verts,
        normals=normals,
        uvs=uvs,
        faces=faces,
        tangents=tangents,
        colors=colors,
        vertex_size=40 if colors is not None else 36,
    )


def export_blender_object(
    ob: Any,
    path: str | Path,
    *,
    max_tris: int = MAX_ROBLOX_TRIS,
    apply_world_transform: bool = True,
    preserve_vertex_colors: bool = True,
    stud_scale: float = 1.0,
) -> tuple[int, int]:
    """Convert and export a Blender MESH object directly to Roblox .mesh v2.00."""
    mesh = from_blender_object(
        ob,
        apply_world_transform=apply_world_transform,
        preserve_vertex_colors=preserve_vertex_colors,
        stud_scale=stud_scale,
    )
    return write_mesh_v2(mesh, path, max_tris=max_tris)


def _cli(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Roblox FileMesh version 2.00 reader/validator")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_val = sub.add_parser("validate", help="Validate one or more .mesh files")
    p_val.add_argument("paths", nargs="+", help="Path(s) to .mesh files")
    p_val.add_argument("--max-tris", type=int, default=MAX_ROBLOX_TRIS)
    p_val.add_argument("--allow-no-uv", action="store_true")

    p_info = sub.add_parser("info", help="Print stats for a .mesh file")
    p_info.add_argument("path", help="Path to .mesh file")

    args = parser.parse_args(argv)
    if args.cmd == "info":
        m = read_mesh_v2(args.path)
        print(json.dumps(mesh_stats(m), indent=2))
        return 0

    all_ok = True
    results: dict[str, Any] = {}
    for p in args.paths:
        res = validate_mesh_v2(p, max_tris=args.max_tris, require_uvs=not args.allow_no_uv)
        results[p] = res
        if not res["ok"]:
            all_ok = False
    print(json.dumps(results, indent=2))
    return 0 if all_ok else 1


if __name__ == "__main__":
    raise SystemExit(_cli(sys.argv[1:]))
