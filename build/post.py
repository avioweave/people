"""Post-process a Blender-exported academy-alien GLB (system python: numpy + PIL).

usage: python3 build/post.py in.glb out.glb [--lod high|medium|low]
- morph targets: drops float noise (position < 0.02 mm, normal < 0.03), keeps normal morphs only on the head,
  re-packs as sparse accessors, leaves all-zero targets without a bufferView (valid glTF, zero bytes)
- the baked face texture is replaced with a WebP made straight from the build's PNG (alpha = blush mask)
- suit sheen toned down (white sheen read as grey-blue fabric in three.js), catchlights unlit
- VRMC_springBone: antennae (3 stalk joints + ball tip, lively, each side a little different) and ears (subtle)
- anchor nodes: seat (sit contact under the hips), handSocket_L/R (palm centre), headTop, lookTarget
- asset.extras.academyAlien: bone map, shape-key groups, anchors, colours, spring settings
"""
import sys, os, json, struct, io
import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from lib.gltf import read_glb

args = sys.argv[1:]
src, dst = args[0], args[1]
lod = args[args.index("--lod") + 1] if "--lod" in args else "high"
J, B = read_glb(src)
B = bytes(B)
TMP = os.path.join(REPO, ".tmp")
SHAPES = json.load(open(os.path.join(TMP, "shapes.json")))
SKEL = json.load(open(os.path.join(TMP, "skeleton.json")))
CHAR = json.load(open(os.path.join(REPO, "characters", "academy-alien", "springs.json")))

NT = {5126: np.float32, 5123: np.uint16, 5125: np.uint32, 5121: np.uint8, 5122: np.int16, 5120: np.int8}
NC = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}


def view_bytes(i):
    bv = J["bufferViews"][i]
    o = bv.get("byteOffset", 0)
    return B[o:o + bv["byteLength"]]


def read_acc(i):
    a = J["accessors"][i]
    n, c = a["count"], NC[a["type"]]
    dt = NT[a["componentType"]]
    if "bufferView" in a:
        bv = J["bufferViews"][a["bufferView"]]
        stride = bv.get("byteStride", 0)
        raw = view_bytes(a["bufferView"])
        off = a.get("byteOffset", 0)
        if stride and stride != c * np.dtype(dt).itemsize:
            arr = np.stack([np.frombuffer(raw, dt, c, off + k * stride) for k in range(n)])
        else:
            arr = np.frombuffer(raw, dt, n * c, off).reshape(n, c).copy()
    else:
        arr = np.zeros((n, c), dt)
    if "sparse" in a:
        sp = a["sparse"]
        idx = np.frombuffer(view_bytes(sp["indices"]["bufferView"]), NT[sp["indices"]["componentType"]], sp["count"], sp["indices"].get("byteOffset", 0))
        val = np.frombuffer(view_bytes(sp["values"]["bufferView"]), dt, sp["count"] * c, sp["values"].get("byteOffset", 0)).reshape(-1, c)
        arr = arr.copy(); arr[idx] = val
    return arr


new_views = []   # (bytes, target) appended after the kept views


def add_view(data, target=None):
    new_views.append((data, target))
    return ("new", len(new_views) - 1)


def morph_acc(delta, eps, soft=0.0):
    delta = np.asarray(delta, np.float32).copy()
    n = len(delta)
    mag = np.abs(delta).max(1)
    if soft > 0:   # fade small deltas out instead of cutting them (a hard cut leaves a visible shading seam)
        delta *= np.clip((mag - eps) / soft, 0, 1)[:, None]
    delta[mag < eps] = 0
    nz = np.where(mag >= eps)[0]
    a = {"componentType": 5126, "count": int(n), "type": "VEC3"}
    if len(nz) == 0:
        a["min"] = [0.0] * 3; a["max"] = [0.0] * 3
        return a
    a["min"] = [float(x) for x in delta.min(0)]; a["max"] = [float(x) for x in delta.max(0)]
    if len(nz) * 16 < n * 12 * 0.9:
        ict = 5123 if n < 65536 else 5125
        a["sparse"] = {"count": int(len(nz)), "indices": {"bufferView": add_view(nz.astype(np.uint16 if ict == 5123 else np.uint32).tobytes()), "componentType": ict},
                       "values": {"bufferView": add_view(delta[nz].tobytes())}}
    else:
        a["bufferView"] = add_view(delta.tobytes(), 34962)
    return a


# ---------------------------------------------------------------- the green body sits 4 mm inside the suit (no poke-through when posed)
for m in J["meshes"]:
    if m["name"] != "Body":
        continue
    for p in m["primitives"]:
        a = p["attributes"]["POSITION"]; n_ = p["attributes"].get("NORMAL")
        if n_ is None:
            continue
        P = read_acc(a).astype(np.float32).copy(); N = read_acc(n_).astype(np.float32)
        under = (np.abs(P[:, 0]) < 0.255) & (P[:, 1] < 0.47)
        P[under] -= N[under] * 0.004
        acc = dict(J["accessors"][a]); acc.pop("byteOffset", None); acc.pop("sparse", None)
        acc["bufferView"] = add_view(P.tobytes(), 34962); acc["min"] = P.min(0).tolist(); acc["max"] = P.max(0).tolist()
        J["accessors"].append(acc); p["attributes"]["POSITION"] = len(J["accessors"]) - 1
        print("body inset", int(under.sum()), "verts")

# ---------------------------------------------------------------- morph targets
# Normal morphs are recomputed from the morphed geometry (v0.1.1): the same area-weighted normal is computed for the
# rest and for each target, and the target ships the difference. Untouched vertices get exactly zero, so there is
# no cut-off seam; moved skin (open mouth, cheeks, chin) shades like the sculpt instead of keeping rest normals.
NORMAL_MESHES = {"Head", "Eyes", "Irises", "Eyelids"}
NEPS = 0.012      # normal deltas smaller than this are dropped (under 0.7 degree: invisible)


def vertex_normals(Pall, Iall, key):
    fn = np.cross(Pall[Iall[:, 1]] - Pall[Iall[:, 0]], Pall[Iall[:, 2]] - Pall[Iall[:, 0]])
    acc = np.zeros((key.max() + 1, 3))
    for k in range(3):
        np.add.at(acc, key[Iall[:, k]], fn)
    n = acc[key]
    return n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)


before = len(B)
nbytes = 0
for m in J["meshes"]:
    prims = [p for p in m["primitives"] if "targets" in p]
    if not prims:
        continue
    nt_count = len(prims[0]["targets"])
    Ps = [read_acc(p["attributes"]["POSITION"]).astype(np.float64) for p in prims]
    Ds = [[read_acc(t["POSITION"]).astype(np.float64) for t in p["targets"]] for p in prims]
    want_n = m["name"] in NORMAL_MESHES
    if want_n:
        offs = np.cumsum([0] + [len(P) for P in Ps])
        Pall = np.vstack(Ps)
        Iall = np.vstack([read_acc(p["indices"]).reshape(-1, 3).astype(np.int64) + offs[k] for k, p in enumerate(prims)])
        Dall = [np.vstack([Ds[k][t] for k in range(len(prims))]) for t in range(nt_count)]
        # weld: same rest position AND same displacement in every target (upper/lower lips stay apart)
        sig = np.hstack([Pall] + [Pall + D for D in Dall])
        _, key = np.unique(np.round(sig, 6), axis=0, return_inverse=True)
        key = key.reshape(-1)
        N0 = vertex_normals(Pall, Iall, key)
    for k, p in enumerate(prims):
        nt = []
        for ti, t in enumerate(p["targets"]):
            out = {}
            pos = Ds[k][ti]
            J["accessors"].append(morph_acc(pos, 8e-5)); out["POSITION"] = len(J["accessors"]) - 1
            if want_n and np.abs(Dall[ti]).max() > 1e-4:
                Nt = vertex_normals(Pall + Dall[ti], Iall, key)
                dn = (Nt - N0)[offs[k]:offs[k + 1]]
                skip = (m["name"] == "Eyelids" and J["materials"][p["material"]]["name"] == "SA_Brow") or np.abs(Dall[ti]).max() < 0.009
                if not skip and np.abs(dn).max() >= NEPS:
                    J["accessors"].append(morph_acc(dn, NEPS)); out["NORMAL"] = len(J["accessors"]) - 1
                    nbytes += int((np.abs(dn).max(1) >= NEPS).sum()) * 14
            nt.append(out)
        p["targets"] = nt
print("normal morph bytes ~%.2f MB" % (nbytes / 1e6))

# ---------------------------------------------------------------- animations: physics owns antennae/ears; drop rest-pose channels
for an in J.get("animations", []):
    keep = []
    for ch in an["channels"]:
        node = J["nodes"][ch["target"]["node"]]
        nm = node.get("name", "")
        path = ch["target"]["path"]
        if nm.startswith("antenna_") or nm.startswith("ear_") or path == "scale":
            continue
        smp = an["samplers"][ch["sampler"]]
        vals = read_acc(smp["output"])
        rest = np.array(node.get("rotation", [0, 0, 0, 1]) if path == "rotation" else node.get("translation", [0, 0, 0]))
        if path == "rotation":
            dev = np.minimum(np.abs(vals - rest).max(1), np.abs(vals + rest).max(1)).max()
        else:
            dev = np.abs(vals - rest).max()
        if dev < 1e-4 or (path == "translation" and nm != "hips"):
            continue
        keep.append(ch)
    used_s = sorted({ch["sampler"] for ch in keep})
    smap = {o: n for n, o in enumerate(used_s)}
    an["samplers"] = [an["samplers"][o] for o in used_s]
    for ch in keep:
        ch["sampler"] = smap[ch["sampler"]]
    an["channels"] = keep

# ---------------------------------------------------------------- skin weights as normalized unsigned bytes (glTF core; exact sum 255)
for m in J["meshes"]:
    for p in m["primitives"]:
        a = p["attributes"].get("WEIGHTS_0")
        if a is None or J["accessors"][a]["componentType"] != 5126:
            continue
        W = read_acc(a).astype(np.float64)
        W = W / np.maximum(W.sum(1, keepdims=True), 1e-9)
        Q = np.floor(W * 255).astype(np.int32)
        rem = 255 - Q.sum(1)
        order = np.argsort(-(W * 255 - Q), 1)
        for k in range(4):
            add = (rem > k).astype(np.int32)
            np.add.at(Q, (np.arange(len(Q)), order[:, k]), add)
        J["accessors"].append({"bufferView": add_view(Q.astype(np.uint8).tobytes(), 34962), "componentType": 5121, "normalized": True,
                               "count": int(len(Q)), "type": "VEC4"})
        p["attributes"]["WEIGHTS_0"] = len(J["accessors"]) - 1

# ---------------------------------------------------------------- images: face texture straight from the PNG
for im in J["images"]:
    if im.get("name", "").startswith("face"):
        buf = io.BytesIO()
        Image.open(os.path.join(TMP, "tex", "face_2048.png")).convert("RGBA").save(buf, "WEBP", quality=90, method=6, exact=True)
        im["bufferView"] = add_view(buf.getvalue()); im["mimeType"] = "image/webp"
    elif lod != "high":
        # smaller tile maps on the lower levels
        data = view_bytes(im["bufferView"])
        img = Image.open(io.BytesIO(data))
        size = 512 if lod == "medium" else 256
        if img.width > size:
            img = img.resize((size, size), Image.LANCZOS)
            buf = io.BytesIO(); img.save(buf, "WEBP", quality=85, method=6)
            im["bufferView"] = add_view(buf.getvalue()); im["mimeType"] = "image/webp"

# ---------------------------------------------------------------- inner lip faces of the head's mouth slit: skin, not cavity
_mi = {m["name"]: i for i, m in enumerate(J["materials"])}
if "SA_Mouth" in _mi and "SA_Skin" in _mi:
    import copy
    lip = copy.deepcopy(J["materials"][_mi["SA_Skin"]]); lip["name"] = "SA_Lip"
    lip.setdefault("pbrMetallicRoughness", {})["baseColorFactor"] = [0.08, 0.015, 0.025, 1]   # inner lip: the closed-mouth slit and the lip roll
    lip["pbrMetallicRoughness"].pop("baseColorTexture", None)
    J["materials"].append(lip)
    for m in J["meshes"]:
        if m["name"].startswith("Head"):
            for pr in m["primitives"]:
                if pr.get("material") == _mi["SA_Mouth"]:
                    pr["material"] = len(J["materials"]) - 1

# ---------------------------------------------------------------- materials
for mat in J["materials"]:
    ex = mat.setdefault("extensions", {})
    if mat["name"] == "SA_Suit" and "KHR_materials_sheen" in ex:
        ex["KHR_materials_sheen"] = {"sheenColorFactor": [0.10, 0.13, 0.22], "sheenRoughnessFactor": 0.55}
    if mat["name"] == "SA_Highlight":
        ex["KHR_materials_unlit"] = {}
        mat["pbrMetallicRoughness"] = {"baseColorFactor": [1, 1, 1, 1], "metallicFactor": 0, "roughnessFactor": 1}
        mat.pop("emissiveFactor", None)
    if mat["name"] == "SA_Lip":        # matte: no sheen inside the closed-mouth slit
        mat["pbrMetallicRoughness"].pop("metallicRoughnessTexture", None)
        mat["pbrMetallicRoughness"]["roughnessFactor"] = 1.0; mat["pbrMetallicRoughness"]["metallicFactor"] = 0.0
        mat.pop("normalTexture", None)
    if mat["name"] == "SA_Mouth":      # warm dark pink-red cavity (Astra's open smile), never black
        mat["pbrMetallicRoughness"]["baseColorFactor"] = [0.20, 0.035, 0.05, 1]
        mat["pbrMetallicRoughness"]["roughnessFactor"] = 0.55
    if mat["name"] == "SA_Cornea":
        mat["pbrMetallicRoughness"]["baseColorFactor"] = [1, 1, 1, 0.06]
    if not ex:
        mat.pop("extensions")
used = set(J.get("extensionsUsed", []))
used.add("KHR_materials_unlit")

# ---------------------------------------------------------------- node helpers
names = {n.get("name"): i for i, n in enumerate(J["nodes"])}


def qmat(q):
    x, y, z, w = q
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                     [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                     [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])


def local(n):
    M = np.eye(4)
    if "matrix" in n:
        return np.array(n["matrix"]).reshape(4, 4).T
    M[:3, :3] = qmat(n.get("rotation", [0, 0, 0, 1])) * np.array(n.get("scale", [1, 1, 1]))
    M[:3, 3] = n.get("translation", [0, 0, 0])
    return M


parent = {}
for i, n in enumerate(J["nodes"]):
    for c in n.get("children", []):
        parent[c] = i


def world(i):
    M = local(J["nodes"][i])
    while i in parent:
        i = parent[i]
        M = local(J["nodes"][i]) @ M
    return M


def add_anchor(name, bone, pos_world):
    bi = names[bone]
    W = world(bi)
    p = np.linalg.inv(W) @ np.append(pos_world, 1)
    # cancel the bone's own rotation so the anchor's axes match the model's rest axes (y up, z forward)
    R = W[:3, :3] / np.linalg.norm(W[:3, :3], axis=0)
    q = rot_to_quat(R.T)
    J["nodes"].append({"name": name, "translation": [float(x) for x in p[:3]], "rotation": [float(x) for x in q]})
    J["nodes"][bi].setdefault("children", []).append(len(J["nodes"]) - 1)
    names[name] = len(J["nodes"]) - 1


def rot_to_quat(R):
    t = np.trace(R)
    if t > 0:
        s = np.sqrt(t + 1) * 2; w = 0.25 * s; x = (R[2, 1] - R[1, 2]) / s; y = (R[0, 2] - R[2, 0]) / s; z = (R[1, 0] - R[0, 1]) / s
    elif R[0, 0] > R[1, 1] and R[0, 0] > R[2, 2]:
        s = np.sqrt(1 + R[0, 0] - R[1, 1] - R[2, 2]) * 2; w = (R[2, 1] - R[1, 2]) / s; x = 0.25 * s; y = (R[0, 1] + R[1, 0]) / s; z = (R[0, 2] + R[2, 0]) / s
    elif R[1, 1] > R[2, 2]:
        s = np.sqrt(1 + R[1, 1] - R[0, 0] - R[2, 2]) * 2; w = (R[0, 2] - R[2, 0]) / s; x = (R[0, 1] + R[1, 0]) / s; y = 0.25 * s; z = (R[1, 2] + R[2, 1]) / s
    else:
        s = np.sqrt(1 + R[2, 2] - R[0, 0] - R[1, 1]) * 2; w = (R[1, 0] - R[0, 1]) / s; x = (R[0, 2] + R[2, 0]) / s; y = (R[1, 2] + R[2, 1]) / s; z = 0.25 * s
    q = np.array([x, y, z, w]); return q / np.linalg.norm(q)


HANDINFO = json.load(open(os.path.join(TMP, "hand_info.json")))
palm = np.array(HANDINFO["palm"])
add_anchor("seat", "hips", np.array([0.0, 0.175, -0.02]))
add_anchor("handSocket_L", "leftHand", palm + np.array([0, 0, 0.022]))
add_anchor("handSocket_R", "rightHand", palm * np.array([-1, 1, 1]) + np.array([0, 0, 0.022]))
add_anchor("headTop", "head", np.array([0.0, 0.915, 0.004]))
add_anchor("lookTarget", "head", np.array([0.0, 0.72, 0.6]))

# ---------------------------------------------------------------- spring bones (VRMC_springBone 1.0)
cols = []
for (bone, off, r) in CHAR["colliders"]:
    bi = names[bone]
    W = world(bi)
    o = np.linalg.inv(W) @ np.append(np.array(off), 1)
    cols.append({"node": bi, "shape": {"sphere": {"offset": [float(x) for x in o[:3]], "radius": r}}})
springs = []
for sp in CHAR["springs"]:
    joints = []
    for k, jn in enumerate(sp["joints"]):
        s = dict(sp["settings"][min(k, len(sp["settings"]) - 1)])
        joints.append({"node": names[jn], **s})
    springs.append({"name": sp["name"], "joints": joints, "colliderGroups": [] if sp.get("noColliders") else [0]})
J.setdefault("extensions", {})["VRMC_springBone"] = {"specVersion": "1.0", "colliders": cols,
                                                    "colliderGroups": [{"name": "head", "colliders": list(range(len(cols)))}], "springs": springs}
used.add("VRMC_springBone")
J["extensionsUsed"] = sorted(used)

# ---------------------------------------------------------------- extras
humanoid = {n: n for n in SKEL if not (n.startswith("ear_") or n.startswith("antenna_"))}
J["asset"]["extras"] = {"academyAlien": {
    "character": "academy-alien", "lod": lod, "height_m": 0.914, "facing": "+Z", "restPose": "A-pose (arms about 38 deg down)",
    "humanoid": humanoid, "shapes": SHAPES, "anchors": ["seat", "handSocket_L", "handSocket_R", "headTop", "lookTarget"],
    "faceTexture": {"material": "SA_SkinFace", "alpha": "blush mask", "blushStrength": 0.85,
                    "skin": "#9ee18b", "blush": "#ff7c6d"},
}}

# ---------------------------------------------------------------- repack the binary (drop unreferenced views)
refs = set()
def mark(v):
    if isinstance(v, int):
        refs.add(v)
for a in J["accessors"]:
    if "bufferView" in a: mark(a["bufferView"])
    if "sparse" in a:
        mark(a["sparse"]["indices"]["bufferView"]); mark(a["sparse"]["values"]["bufferView"])
for im in J["images"]:
    mark(im["bufferView"])
# drop accessors that are no longer referenced (old morph accessors)
used_acc = set()
for m in J["meshes"]:
    for p in m["primitives"]:
        used_acc.update(p["attributes"].values())
        if "indices" in p: used_acc.add(p["indices"])
        for t in p.get("targets", []): used_acc.update(t.values())
for s in J.get("skins", []):
    if "inverseBindMatrices" in s: used_acc.add(s["inverseBindMatrices"])
for an in J.get("animations", []):
    for smp in an["samplers"]:
        used_acc.add(smp["input"]); used_acc.add(smp["output"])
acc_map = {}
new_acc = []
for i, a in enumerate(J["accessors"]):
    if i in used_acc:
        acc_map[i] = len(new_acc); new_acc.append(a)
J["accessors"] = new_acc
for m in J["meshes"]:
    for p in m["primitives"]:
        p["attributes"] = {k: acc_map[v] for k, v in p["attributes"].items()}
        if "indices" in p: p["indices"] = acc_map[p["indices"]]
        if "targets" in p: p["targets"] = [{k: acc_map[v] for k, v in t.items()} for t in p["targets"]]
for s in J.get("skins", []):
    if "inverseBindMatrices" in s: s["inverseBindMatrices"] = acc_map[s["inverseBindMatrices"]]
for an in J.get("animations", []):
    for smp in an["samplers"]:
        smp["input"] = acc_map[smp["input"]]; smp["output"] = acc_map[smp["output"]]
refs = set()
for a in J["accessors"]:
    if "bufferView" in a: refs.add(a["bufferView"] if not isinstance(a["bufferView"], tuple) else a["bufferView"])
    if "sparse" in a:
        refs.add(a["sparse"]["indices"]["bufferView"]); refs.add(a["sparse"]["values"]["bufferView"])
for im in J["images"]:
    refs.add(im["bufferView"])
out = bytearray(); views = []; vmap = {}
def put(data, target=None, stride=None):
    while len(out) % 4: out.append(0)
    v = {"buffer": 0, "byteOffset": len(out), "byteLength": len(data)}
    if target: v["target"] = target
    if stride: v["byteStride"] = stride
    out.extend(data); views.append(v); return len(views) - 1
for i, bv in enumerate(J["bufferViews"]):
    if i in refs:
        vmap[i] = put(view_bytes(i), bv.get("target"), bv.get("byteStride"))
for k, (data, target) in enumerate(new_views):
    if ("new", k) in refs:
        vmap[("new", k)] = put(data, target)
def remap(v):
    return vmap[v]
for a in J["accessors"]:
    if "bufferView" in a: a["bufferView"] = remap(a["bufferView"])
    if "sparse" in a:
        a["sparse"]["indices"]["bufferView"] = remap(a["sparse"]["indices"]["bufferView"]); a["sparse"]["values"]["bufferView"] = remap(a["sparse"]["values"]["bufferView"])
for im in J["images"]:
    im["bufferView"] = remap(im["bufferView"])
J["bufferViews"] = views
while len(out) % 4: out.append(0)
J["buffers"] = [{"byteLength": len(out)}]
js = json.dumps(J, separators=(",", ":")).encode()
while len(js) % 4: js += b" "
glb = struct.pack("<III", 0x46546C67, 2, 12 + 8 + len(js) + 8 + len(out)) + struct.pack("<II", len(js), 0x4E4F534A) + js + struct.pack("<II", len(out), 0x004E4942) + bytes(out)
open(dst, "wb").write(glb)
print("post", src, "->", dst, "bin %.2f -> %.2f MB" % (before / 1e6, len(out) / 1e6), "total %.2f MB" % (len(glb) / 1e6))
