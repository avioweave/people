"""Shared helpers for the Blender build stages (run inside Blender's Python).

Coordinates: the numpy side works in glTF axes (x = character's left, y up, z forward); Blender objects are created
in Blender axes (x, -z, y). g2b / b2g convert.
"""
import sys, os, json
import numpy as np
import bpy, bmesh
from mathutils import Vector, Matrix
from mathutils.bvhtree import BVHTree

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, HERE)


def g2b(P):
    P = np.asarray(P, float)
    return np.stack([P[..., 0], -P[..., 2], P[..., 1]], -1)


def b2g(P):
    P = np.asarray(P, float)
    return np.stack([P[..., 0], P[..., 2], -P[..., 1]], -1)


def obj_verts_g(o):
    M = np.array(o.matrix_world)
    V = np.array([v.co for v in o.data.vertices])
    V = (M[:3, :3] @ V.T).T + M[:3, 3]
    return b2g(V)


def set_verts_g(o, Vg):
    o.data.vertices.foreach_set("co", g2b(Vg).astype(np.float32).ravel())
    o.data.update()


def get_mat(name):
    return bpy.data.materials.get(name)


def part_to_object(part, mats, uv_names=("UVMap",), coll=None, quads=True, name=None):
    """Create a Blender mesh object from a numpy Part (welded by part.weld, per-loop UVs)."""
    weld = part.weld
    uniq, first, inv = np.unique(weld, return_index=True, return_inverse=True)
    V = part.V[first]
    F = inv[part.F]
    me = bpy.data.meshes.new(name or part.name)
    me.from_pydata(g2b(V).tolist(), [], F.tolist())
    me.update()
    # loop UVs from the original (unwelded) vertex of each face corner
    loop_src = part.F.reshape(-1)
    uvs = [part.UV] + ([part.UV1] if part.UV1 is not None and len(uv_names) > 1 else [])
    for nm, UV in zip(uv_names, uvs):
        layer = me.uv_layers.new(name=nm)
        layer.data.foreach_set("uv", UV[loop_src].astype(np.float32).ravel())
    # materials
    names = list(dict.fromkeys(part.mat.tolist()))
    for nmat in names:
        me.materials.append(mats[nmat] if isinstance(mats, dict) else get_mat(nmat))
    idx = np.array([names.index(m) for m in part.mat])
    me.polygons.foreach_set("material_index", idx)
    me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
    o = bpy.data.objects.new(name or part.name, me)
    (coll or bpy.context.scene.collection).objects.link(o)
    # per-vertex attributes (welded): side, tags, any numeric attrs
    for key, arr in [("side", part.side)] + list(part.attrs.items()):
        arr = np.asarray(arr)
        if arr.ndim != 1 or arr.dtype == object:
            continue
        at = me.attributes.new(name="a_" + key, type="FLOAT", domain="POINT")
        at.data.foreach_set("value", arr[first].astype(np.float32))
    tags = sorted(set(part.tag.tolist()))
    at = me.attributes.new(name="a_tagid", type="INT", domain="POINT")
    at.data.foreach_set("value", np.array([tags.index(t) for t in part.tag[first]], np.int32))
    o["tags"] = json.dumps(tags)
    if quads:
        bm = bmesh.new(); bm.from_mesh(me)
        bmesh.ops.join_triangles(bm, faces=bm.faces[:], angle_face_threshold=np.radians(40), angle_shape_threshold=np.radians(40),
                                 cmp_seam=False, cmp_sharp=False, cmp_uvs=True, cmp_materials=True)
        bm.to_mesh(me); bm.free()
    return o


def attr(o, key, default=0.0):
    a = o.data.attributes.get("a_" + key)
    n = len(o.data.vertices)
    if a is None:
        return np.full(n, default)
    out = np.zeros(n, np.float32 if a.data_type == "FLOAT" else np.int32)
    a.data.foreach_get("value", out)
    return out


def tags_of(o):
    names = json.loads(o.get("tags", "[]")) or [""]
    ids = attr(o, "tagid", 0).astype(int)
    return np.array(names, dtype=object)[ids]


def bvh_of(objs_faces):
    """BVH from a list of (V_g, T) in glTF coords (stored in Blender coords)."""
    Vs, Ts, off = [], [], 0
    for V, T in objs_faces:
        Vs.append(g2b(V)); Ts.append(np.asarray(T) + off); off += len(V)
    V = np.vstack(Vs); T = np.vstack(Ts)
    return BVHTree.FromPolygons([Vector(v) for v in V], T.tolist())


def ray_g(bvh, origin_g, dir_g, maxd=10.0):
    o = Vector(g2b(origin_g)); dvec = Vector(g2b(dir_g))
    loc, nrm, idx, dist = bvh.ray_cast(o, dvec.normalized(), maxd)
    if loc is None:
        return None, None
    return b2g(np.array(loc)), dist


def mesh_tris_g(o, mat_filter=None):
    me = o.data
    me.calc_loop_triangles()
    V = obj_verts_g(o)
    T = np.array([t.vertices[:] for t in me.loop_triangles])
    if mat_filter is not None:
        names = [s.material.name if s.material else "" for s in o.material_slots]
        TM = np.array([names[t.material_index] in mat_filter for t in me.loop_triangles])
        T = T[TM]
    return V, T


def join(objs, name):
    objs = [o for o in objs if o is not None]
    if not objs:
        return None
    ctx = bpy.context
    for o in ctx.selected_objects:
        o.select_set(False)
    for o in objs:
        o.select_set(True)
    ctx.view_layer.objects.active = objs[0]
    with ctx.temp_override(active_object=objs[0], selected_editable_objects=objs, selected_objects=objs):
        bpy.ops.object.join()
    o = objs[0]
    o.name = name; o.data.name = name
    return o


def apply_all_transforms():
    for o in list(bpy.data.objects):
        if o.parent is not None:
            mw = o.matrix_world.copy()
            o.parent = None
            o.matrix_world = mw
    for o in bpy.data.objects:
        if o.type == "MESH":
            o.data.transform(o.matrix_world)
            o.matrix_world = Matrix.Identity(4)


def save(path):
    bpy.ops.wm.save_as_mainfile(filepath=path, compress=True)
