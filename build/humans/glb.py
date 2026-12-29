"""Minimal GLB reader/writer for the AvioWeave People files (numpy only).

Keeps every JSON field as-is; new data is appended and the binary is repacked
so only referenced bufferViews survive.
"""
import json, struct
import numpy as np

CT = {5120: np.int8, 5121: np.uint8, 5122: np.int16, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}
NC = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4, 'MAT4': 16}


class GLB:
    def __init__(self, path):
        d = open(path, 'rb').read()
        assert d[:4] == b'glTF'
        n = struct.unpack_from('<I', d, 12)[0]
        self.g = json.loads(d[20:20 + n])
        off = 20 + n
        bl = struct.unpack_from('<I', d, off)[0]
        self.bin = bytearray(d[off + 8: off + 8 + bl])
        self.path = path

    # ---------- reading
    def view(self, i):
        v = self.g['bufferViews'][i]
        a = v.get('byteOffset', 0)
        return bytes(self.bin[a:a + v['byteLength']])

    def acc(self, i):
        h = self.g['accessors'][i]
        dt = CT[h['componentType']]
        nc = NC[h['type']]
        cnt = h['count']
        if 'bufferView' in h:
            v = self.g['bufferViews'][h['bufferView']]
            raw = self.view(h['bufferView'])
            st = v.get('byteStride')
            off = h.get('byteOffset', 0)
            isz = np.dtype(dt).itemsize * nc
            if st and st != isz:
                out = np.empty((cnt, nc), dt)
                for k in range(cnt):
                    out[k] = np.frombuffer(raw, dt, nc, off + k * st)
            else:
                out = np.frombuffer(raw, dt, cnt * nc, off).reshape(cnt, nc).copy()
        else:
            out = np.zeros((cnt, nc), dt)
        if 'sparse' in h:
            s = h['sparse']
            idx = np.frombuffer(self.view(s['indices']['bufferView']), CT[s['indices']['componentType']], s['count'], s['indices'].get('byteOffset', 0))
            val = np.frombuffer(self.view(s['values']['bufferView']), dt, s['count'] * nc, s['values'].get('byteOffset', 0)).reshape(-1, nc)
            out[idx.astype(np.int64)] = val
        if h.get('normalized'):
            out = out.astype(np.float32) / np.iinfo(dt).max
        return out if nc > 1 else out[:, 0]

    # ---------- writing
    def add_view(self, data, target=None):
        while len(self.bin) % 4:
            self.bin.append(0)
        v = {'buffer': 0, 'byteOffset': len(self.bin), 'byteLength': len(data)}
        if target:
            v['target'] = target
        self.bin += data
        self.g['bufferViews'].append(v)
        return len(self.g['bufferViews']) - 1

    def add_acc(self, arr, kind=None, target=34962):
        arr = np.ascontiguousarray(arr)
        if arr.dtype == np.float64:
            arr = arr.astype(np.float32)
        nc = 1 if arr.ndim == 1 else arr.shape[1]
        typ = kind or {1: 'SCALAR', 2: 'VEC2', 3: 'VEC3', 4: 'VEC4'}[nc]
        ct = {np.dtype(np.float32): 5126, np.dtype(np.uint32): 5125, np.dtype(np.uint16): 5123}[arr.dtype]
        bv = self.add_view(arr.tobytes(), target)
        h = {'bufferView': bv, 'componentType': ct, 'count': int(arr.shape[0]), 'type': typ}
        if ct == 5126:
            a2 = arr.reshape(arr.shape[0], -1)
            h['min'] = [float(x) for x in a2.min(0)]
            h['max'] = [float(x) for x in a2.max(0)]
        self.g['accessors'].append(h)
        return len(self.g['accessors']) - 1

    def set_acc(self, i, arr):
        """Replace accessor i's data (dense, same count/type)."""
        h = self.g['accessors'][i]
        arr = np.ascontiguousarray(arr.astype(CT[h['componentType']]))
        h.pop('sparse', None)
        h['bufferView'] = self.add_view(arr.tobytes(), 34962 if h['type'] != 'SCALAR' else 34963)
        h.pop('byteOffset', None)
        if h['componentType'] == 5126:
            a2 = arr.reshape(h['count'], -1)
            h['min'] = [float(x) for x in a2.min(0)]
            h['max'] = [float(x) for x in a2.max(0)]

    def save(self, path):
        g = self.g
        # repack: keep only referenced bufferViews
        used = set()
        for h in g['accessors']:
            if 'bufferView' in h:
                used.add(h['bufferView'])
            if 'sparse' in h:
                used.add(h['sparse']['indices']['bufferView']); used.add(h['sparse']['values']['bufferView'])
        for im in g.get('images', []):
            if 'bufferView' in im:
                used.add(im['bufferView'])
        order = sorted(used)
        remap = {}
        newbin = bytearray(); newviews = []
        for i in order:
            v = dict(g['bufferViews'][i])
            data = self.view(i)
            while len(newbin) % 4:
                newbin.append(0)
            v['byteOffset'] = len(newbin)
            newbin += data
            remap[i] = len(newviews); newviews.append(v)
        for h in g['accessors']:
            if 'bufferView' in h:
                h['bufferView'] = remap[h['bufferView']]
            if 'sparse' in h:
                for k in ('indices', 'values'):
                    h['sparse'][k]['bufferView'] = remap[h['sparse'][k]['bufferView']]
        for im in g.get('images', []):
            if 'bufferView' in im:
                im['bufferView'] = remap[im['bufferView']]
        g['bufferViews'] = newviews
        while len(newbin) % 4:
            newbin.append(0)
        g['buffers'] = [{'byteLength': len(newbin)}]
        self.bin = newbin
        js = json.dumps(g, separators=(',', ':')).encode()
        while len(js) % 4:
            js += b' '
        total = 12 + 8 + len(js) + 8 + len(newbin)
        out = struct.pack('<III', 0x46546C67, 2, total) + struct.pack('<II', len(js), 0x4E4F534A) + js + struct.pack('<II', len(newbin), 0x004E4942) + bytes(newbin)
        open(path, 'wb').write(out)

    # ---------- convenience
    def mesh_nodes(self):
        """[(node_index, mesh_index, name, translation)] for nodes in scene 0."""
        out = []
        for ni in self.g['scenes'][0]['nodes']:
            nd = self.g['nodes'][ni]
            if 'mesh' in nd:
                out.append((ni, nd['mesh'], self.g['meshes'][nd['mesh']]['name'], np.array(nd.get('translation', [0, 0, 0]), np.float64)))
        return out

    def evaluate(self, mi, weights=None, extra=None):
        """Per-primitive (positions, normals, indices, material) with morphs applied (mesh-local)."""
        m = self.g['meshes'][mi]
        w = m.get('weights', []) if weights is None else weights
        res = []
        for pr in m['primitives']:
            P = self.acc(pr['attributes']['POSITION']).astype(np.float64)
            N = self.acc(pr['attributes']['NORMAL']).astype(np.float64) if 'NORMAL' in pr['attributes'] else None
            for k, t in enumerate(pr.get('targets', [])):
                if k < len(w) and w[k]:
                    P = P + w[k] * self.acc(t['POSITION'])
                    if N is not None and 'NORMAL' in t:
                        N = N + w[k] * self.acc(t['NORMAL'])
            I = self.acc(pr['indices']).astype(np.int64).reshape(-1, 3)
            res.append((P, N, I, pr.get('material')))
        return res
