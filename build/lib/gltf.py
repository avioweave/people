"""Minimal glTF 2.0 (GLB) writer for skinned, morphing characters.

Plain numpy, no dependencies beyond numpy. Writes:
- a node tree (joints with translation-only rest transforms, so every joint frame is world-aligned)
- skinned meshes with several primitives (one per material) sharing one morph-target list
- morph targets as sparse accessors when that is smaller, or as all-zero accessors (no bufferView) when unused
- materials, textures (PNG/JPEG/WebP via EXT_texture_webp), samplers
- animations (rotation / translation channels, LINEAR)
"""
import json
import struct
import numpy as np

FLOAT, UBYTE, USHORT, UINT = 5126, 5121, 5123, 5125
ARRAY_BUFFER, ELEMENT_ARRAY_BUFFER = 34962, 34963


class GLB:
    def __init__(self, generator="avioweave-people build"):
        self.j = {"asset": {"version": "2.0", "generator": generator}, "scene": 0, "scenes": [{"nodes": []}],
                  "nodes": [], "meshes": [], "accessors": [], "bufferViews": [], "buffers": [],
                  "materials": [], "textures": [], "images": [], "samplers": [], "skins": [], "animations": []}
        self.bin = bytearray()
        self.ext_used = set()
        self.ext_required = set()

    # ---- buffers
    def _view(self, data: bytes, target=None, stride=None):
        while len(self.bin) % 4:
            self.bin.append(0)
        off = len(self.bin)
        self.bin += data
        v = {"buffer": 0, "byteOffset": off, "byteLength": len(data)}
        if target:
            v["target"] = target
        if stride:
            v["byteStride"] = stride
        self.j["bufferViews"].append(v)
        return len(self.j["bufferViews"]) - 1

    def accessor(self, arr, ctype=FLOAT, atype=None, target=None, minmax=False, normalized=False):
        arr = np.ascontiguousarray(arr)
        n = arr.shape[0]
        comps = 1 if arr.ndim == 1 else arr.shape[1]
        atype = atype or {1: "SCALAR", 2: "VEC2", 3: "VEC3", 4: "VEC4", 16: "MAT4"}[comps]
        dt = {FLOAT: np.float32, UBYTE: np.uint8, USHORT: np.uint16, UINT: np.uint32}[ctype]
        data = arr.astype(dt).tobytes()
        bv = self._view(data, target)
        a = {"bufferView": bv, "componentType": ctype, "count": int(n), "type": atype}
        if normalized:
            a["normalized"] = True
        if minmax:
            a2 = arr.reshape(n, -1)
            a["min"] = [float(x) for x in a2.min(0)]
            a["max"] = [float(x) for x in a2.max(0)]
        self.j["accessors"].append(a)
        return len(self.j["accessors"]) - 1

    def morph_accessor(self, delta, eps=1e-6):
        """POSITION/NORMAL morph delta: zero accessor, sparse, or dense, whichever is smallest."""
        delta = np.asarray(delta, np.float32)
        n = delta.shape[0]
        nz = np.where(np.abs(delta).max(1) > eps)[0]
        a = {"componentType": FLOAT, "count": int(n), "type": "VEC3"}
        if len(nz) == 0:
            a["min"] = [0.0, 0.0, 0.0]
            a["max"] = [0.0, 0.0, 0.0]
            self.j["accessors"].append(a)
            return len(self.j["accessors"]) - 1
        full = delta.copy()
        full[np.abs(full).max(1) <= eps] = 0
        a["min"] = [float(x) for x in full.min(0)]
        a["max"] = [float(x) for x in full.max(0)]
        if len(nz) * 16 < n * 12 * 0.9:
            ict = USHORT if n < 65536 else UINT
            ib = self._view(nz.astype(np.uint16 if ict == USHORT else np.uint32).tobytes())
            vb = self._view(full[nz].tobytes())
            a["sparse"] = {"count": int(len(nz)), "indices": {"bufferView": ib, "componentType": ict},
                           "values": {"bufferView": vb}}
        else:
            a["bufferView"] = self._view(full.tobytes(), ARRAY_BUFFER)
        self.j["accessors"].append(a)
        return len(self.j["accessors"]) - 1

    # ---- scene
    def node(self, name, translation=None, rotation=None, scale=None, children=None, **kw):
        n = {"name": name}
        if translation is not None and np.any(np.abs(translation) > 0):
            n["translation"] = [float(x) for x in translation]
        if rotation is not None:
            n["rotation"] = [float(x) for x in rotation]
        if scale is not None:
            n["scale"] = [float(x) for x in scale]
        if children:
            n["children"] = list(children)
        n.update(kw)
        self.j["nodes"].append(n)
        return len(self.j["nodes"]) - 1

    def add_child(self, parent, child):
        self.j["nodes"][parent].setdefault("children", []).append(child)

    def image(self, data: bytes, mime, name):
        bv = self._view(data)
        self.j["images"].append({"bufferView": bv, "mimeType": mime, "name": name})
        return len(self.j["images"]) - 1

    def texture(self, image_index, mime, sampler=0, name=None):
        if not self.j["samplers"]:
            self.j["samplers"].append({"magFilter": 9729, "minFilter": 9987, "wrapS": 10497, "wrapT": 10497})
        t = {"sampler": sampler}
        if mime == "image/webp":
            t["extensions"] = {"EXT_texture_webp": {"source": image_index}}
            self.ext_used.add("EXT_texture_webp")
            self.ext_required.add("EXT_texture_webp")
        else:
            t["source"] = image_index
        if name:
            t["name"] = name
        self.j["textures"].append(t)
        return len(self.j["textures"]) - 1

    def material(self, m):
        self.j["materials"].append(m)
        for e in m.get("extensions", {}):
            self.ext_used.add(e)
        return len(self.j["materials"]) - 1

    def finish(self, path):
        j = self.j
        for k in ["textures", "images", "samplers", "skins", "animations", "materials"]:
            if not j[k]:
                del j[k]
        if self.ext_used:
            j["extensionsUsed"] = sorted(self.ext_used)
        if self.ext_required:
            j["extensionsRequired"] = sorted(self.ext_required)
        while len(self.bin) % 4:
            self.bin.append(0)
        j["buffers"] = [{"byteLength": len(self.bin)}]
        js = json.dumps(j, separators=(",", ":")).encode()
        while len(js) % 4:
            js += b" "
        out = struct.pack("<III", 0x46546C67, 2, 12 + 8 + len(js) + 8 + len(self.bin))
        out += struct.pack("<II", len(js), 0x4E4F534A) + js
        out += struct.pack("<II", len(self.bin), 0x004E4942) + bytes(self.bin)
        with open(path, "wb") as f:
            f.write(out)
        return len(out)


def read_glb(path):
    b = open(path, "rb").read()
    jl = struct.unpack_from("<I", b, 12)[0]
    j = json.loads(b[20:20 + jl])
    off = 20 + jl
    bl = struct.unpack_from("<I", b, off)[0]
    return j, b[off + 8: off + 8 + bl]
