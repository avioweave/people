"""Merge always-together parts, rig, skin and animate the human GLBs (called from build.py, numpy only + Blender for
bone heat on the High body)."""
import copy, os, tempfile
import numpy as np
import rig, skin, clips

HEAD_ONLY = ('Lashes', 'Brows', 'Teeth', 'Tongue', 'hair_bun_low', 'hair_short_curly', 'headset_boom')
# parts merged into one mesh per level of detail (they are always shown together): saves 10 draw calls a person
MERGE = {'Sclera': ['Sclera.L', 'Sclera.R'], 'Iris': ['Iris.L', 'Iris.R'], 'Cornea': ['Cornea.L', 'Cornea.R'],
         'Pupil': ['Pupil.L', 'Pupil.R'], 'Lashes': ['Lashes.L', 'Lashes.R'], 'Brows': ['Brows.L', 'Brows.R'],
         'Teeth': ['TeethUpper', 'TeethLower'], 'Body': ['Body', 'OralCavity']}


def node_index(g, name):
    for i, n in enumerate(g.g['nodes']):
        if n.get('name') == name:
            return i
    raise KeyError(name)


def read_prim(g, p, T):
    attrs = {k: g.acc(a).astype(np.float32) for k, a in p['attributes'].items()}
    attrs['POSITION'] = attrs['POSITION'] + np.asarray(T, np.float32)
    I = g.acc(p['indices']).astype(np.uint32)
    return attrs, I


def write_mesh(g, name, groups, names, extras=None):
    """groups: [(material, attrs, I, targets{name: {POSITION, NORMAL}})] -> new mesh index."""
    prims = []
    for mat, attrs, I, tg in groups:
        n = len(attrs['POSITION'])
        pa = {}
        for k, v in attrs.items():
            pa[k] = g.add_acc(np.ascontiguousarray(v.astype(np.float32)))
        p = {'attributes': pa, 'indices': g.add_acc(I.astype(np.uint32 if n > 65535 else np.uint16), target=34963), 'material': mat}
        p['targets'] = []
        for nm in names:
            t = tg.get(nm, {})
            pos = t.get('POSITION'); nor = t.get('NORMAL')
            p['targets'].append({'POSITION': g.add_acc(pos if pos is not None else np.zeros((n, 3), np.float32)),
                                 'NORMAL': g.add_acc(nor if nor is not None else np.zeros((n, 3), np.float32))})
        prims.append(p)
    me = {'name': name, 'primitives': prims, 'extras': {'targetNames': list(names)}, 'weights': [0.0] * len(names)}
    g.g['meshes'].append(me)
    return len(g.g['meshes']) - 1


def merge_parts(g, merge=MERGE, order=None):
    """Join meshes that are always shown together (left+right eye layers, lashes, brows, both teeth, the oral cavity
    into the body). Primitives with the same material and attributes are concatenated."""
    for new, parts in merge.items():
        present = [p for p in parts if any(n.get('name') == p for n in g.g['nodes'])]
        if len(present) < 2:
            continue
        names = []
        for p in present:
            for nm in g.g['meshes'][g.g['nodes'][node_index(g, p)]['mesh']].get('extras', {}).get('targetNames', []):
                if nm not in names:
                    names.append(nm)
        if order:
            names = [n for n in order if n in names] + [n for n in names if n not in order]
        groups = {}   # (material, attribute keys) -> [attrs, I, targets]
        for p in present:
            nd = g.g['nodes'][node_index(g, p)]
            me = g.g['meshes'][nd['mesh']]
            tn = me.get('extras', {}).get('targetNames', [])
            for pr in me['primitives']:
                attrs, I = read_prim(g, pr, nd.get('translation', [0, 0, 0]))
                tg = {}
                for k, t in enumerate(pr.get('targets', [])):
                    tg[tn[k]] = {kind: g.acc(a).astype(np.float32) for kind, a in t.items()}
                key = (pr.get('material'), tuple(sorted(attrs)))
                if key not in groups:
                    groups[key] = [attrs, I, {nm: tg.get(nm, {}) for nm in names}, len(attrs['POSITION'])]
                    for nm in names:
                        for kind in ('POSITION', 'NORMAL'):
                            groups[key][2][nm].setdefault(kind, np.zeros((len(attrs['POSITION']), 3), np.float32))
                    continue
                G = groups[key]
                off = len(G[0]['POSITION'])
                for k in G[0]:
                    G[0][k] = np.concatenate([G[0][k], attrs[k]])
                G[1] = np.concatenate([G[1], I + off])
                n = len(attrs['POSITION'])
                for nm in names:
                    for kind in ('POSITION', 'NORMAL'):
                        add = tg.get(nm, {}).get(kind)
                        G[2][nm][kind] = np.concatenate([G[2][nm][kind], add if add is not None else np.zeros((n, 3), np.float32)])
        mi = write_mesh(g, new, [(k[0], v[0], v[1], v[2]) for k, v in groups.items()], names)
        first = node_index(g, present[0])
        nd = g.g['nodes'][first]
        nd['mesh'] = mi; nd['name'] = new; nd.pop('translation', None)
        nd.setdefault('extras', {})['part'] = new
        for p in present[1:]:
            i = node_index(g, p)
            g.g['scenes'][0]['nodes'].remove(i)
            g.g['nodes'][i] = {'name': '_removed_' + p}
    # also join same-material primitives inside one mesh (the bun's two hair parts, the vest's three mesh panels)
    for ni in list(g.g['scenes'][0]['nodes']):
        nd = g.g['nodes'][ni]
        if 'mesh' not in nd:
            continue
        me = g.g['meshes'][nd['mesh']]
        mats = [p.get('material') for p in me['primitives']]
        if len(set(mats)) == len(mats):
            continue
        tn = me.get('extras', {}).get('targetNames', [])
        groups = {}
        for pr in me['primitives']:
            attrs, I = read_prim(g, pr, nd.get('translation', [0, 0, 0]))
            tg = {tn[k]: {kind: g.acc(a).astype(np.float32) for kind, a in t.items()} for k, t in enumerate(pr.get('targets', []))}
            key = (pr.get('material'), tuple(sorted(attrs)))
            if key not in groups:
                groups[key] = [attrs, I, tg]; continue
            G = groups[key]; off = len(G[0]['POSITION'])
            for k in G[0]:
                G[0][k] = np.concatenate([G[0][k], attrs[k]])
            G[1] = np.concatenate([G[1], I + off])
            for nm in tn:
                for kind in G[2][nm]:
                    G[2][nm][kind] = np.concatenate([G[2][nm][kind], tg[nm][kind]])
        nd['mesh'] = write_mesh(g, me['name'], [(k[0], v[0], v[1], v[2]) for k, v in groups.items()], tn)
        nd.pop('translation', None)


# ---------------------------------------------------------------------------------------------- rig model (High)
class RigModel:
    """Joints, per-shape-key joint offsets and body weights, computed once on the High body."""

    def __init__(self, g, eye_offsets, log=print):
        ni = node_index(g, 'Body')
        me = g.g['meshes'][g.g['nodes'][ni]['mesh']]
        self.key_names = me['extras']['targetNames']
        p = me['primitives'][0]
        P = g.acc(p['attributes']['POSITION']).astype(np.float64)
        I = g.acc(p['indices']).astype(np.int64).reshape(-1, 3)
        m = rig.Mesh(P, I)
        self.mesh = m
        R, land, regions = rig.find_joints(m, log)
        # eye centers (the eye layers' node origin before merging) and their offsets per shape key
        e = g.g['nodes'][node_index(g, 'Sclera.L')]['translation']
        eyes = {'leftEye': e, 'rightEye': [-e[0], e[1], e[2]]}
        self.J = rig.joints_from(R, m.W, eyes)
        self.tipJ = {k: v @ m.W for k, v in land['tips'].items()}
        # per-key joint offsets: the same regressors applied to each key's welded deltas
        self.offsets = {}
        for k, t in enumerate(p['targets']):
            D = g.acc(t['POSITION']).astype(np.float64)[m.first]
            name = self.key_names[k]
            o = {}
            for j in rig.NAMES:
                if j in ('leftEye', 'rightEye'):
                    v = eye_offsets.get(name)
                    d = np.array([v[0] * (1 if j == 'leftEye' else -1), v[1], v[2]]) if v else np.zeros(3)
                elif R.get(j) is None:
                    d = np.zeros(3)
                else:
                    d = R[j] @ D
                if np.abs(d).max() > 2e-5:
                    o[j] = d
            # midline joints stay on the midline
            for j in ('hips', 'spine', 'chest', 'upperChest', 'neck', 'head', 'bellyJiggle'):
                if j in o:
                    o[j][0] = 0.0
            if o:
                self.offsets[name] = o
        # body weights: Blender bone heat on the welded skin, then tidy, smooth, soft tissue, normalize
        F = m.inv[I]
        F = F[(F[:, 0] != F[:, 1]) & (F[:, 1] != F[:, 2]) & (F[:, 0] != F[:, 2])]
        with tempfile.TemporaryDirectory(dir=os.environ.get('TMPDIR')) as work:
            Wt = skin.bone_heat(m.W, F, self.J, self.tipJ, work)
        Wt = skin.fill_missing(Wt, m.E)
        Wt = skin.normalize(Wt)
        Wt = skin.tidy(Wt, m.W, self.J)
        Wt = skin.smooth(Wt, m.E, 2)
        Wt = skin.carve_jiggle(Wt, m.W, self.J, skin.regions)
        self.Ww = skin.normalize(Wt)                 # welded body weights
        self.F = F
        # welded vertex normals (for weight transfer)
        fn = np.cross(m.W[F[:, 1]] - m.W[F[:, 0]], m.W[F[:, 2]] - m.W[F[:, 0]])
        N = np.zeros_like(m.W)
        for c in range(3):
            np.add.at(N, F[:, c], fn)
        self.Nw = N / np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-12)
        log(f'  rig: {len(rig.NAMES)} joints, body {len(m.W)} welded vertices weighted, offsets for {len(self.offsets)} shape keys')


def transfer(model, V, N, k=8):
    """Weights for arbitrary vertices from the High body: k nearest body vertices, normal-aware inverse distance."""
    W, Nw, Ww = model.mesh.W, model.Nw, model.Ww
    out = np.zeros((len(V), Ww.shape[1]))
    Nn = N / np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-12) if N is not None else None
    for s in range(0, len(V), 1024):
        v = V[s:s + 1024]
        d2 = ((v[:, None, :] - W[None]) ** 2).sum(-1)
        idx = np.argpartition(d2, k, axis=1)[:, :k]
        dd = np.sqrt(np.take_along_axis(d2, idx, 1))
        w = 1.0 / (dd + 0.004) ** 2
        if Nn is not None:
            agree = np.einsum('ij,ikj->ik', Nn[s:s + 1024], Nw[idx])
            w = w * np.clip(0.25 + 0.75 * agree, 0.02, 1)
        w /= w.sum(1, keepdims=True)
        out[s:s + 1024] = np.einsum('ik,ikj->ij', w, Ww[idx])
    return out


def weld_edges(P, I):
    key = np.round(P / 1e-5).astype(np.int64)
    _, inv = np.unique(key, axis=0, return_inverse=True)
    inv = inv.reshape(-1)
    T = inv[I.reshape(-1, 3)]
    E = np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]])
    E = E[E[:, 0] != E[:, 1]]
    return inv, np.unique(np.sort(E, 1), axis=0)


def smooth_on(Wv, P, I, iters):
    if iters <= 0:
        return Wv
    inv, E = weld_edges(P, I)
    n = inv.max() + 1
    Wg = np.zeros((n, Wv.shape[1])); cnt = np.zeros(n)
    np.add.at(Wg, inv, Wv); np.add.at(cnt, inv, 1)
    Wg /= cnt[:, None]
    Wg = skin.smooth(Wg, E, iters)
    return Wg[inv]


def one_bone(n, bone):
    w = np.zeros((n, len(rig.NAMES))); w[:, rig.NAMES.index(bone)] = 1; return w


def part_weights(model, part, attrs, I):
    P = attrs['POSITION'].astype(np.float64); N = attrs.get('NORMAL')
    n = len(P)
    if part in ('Sclera', 'Iris', 'Cornea', 'Pupil'):
        w = np.zeros((n, len(rig.NAMES)))
        w[P[:, 0] >= 0, rig.NAMES.index('leftEye')] = 1
        w[P[:, 0] < 0, rig.NAMES.index('rightEye')] = 1
        return w
    if part.startswith(HEAD_ONLY) or part in ('Tongue',):
        return one_bone(n, 'head')
    w = transfer(model, P, N)
    if part == 'Body':
        return w
    if part.startswith(('beard', 'FreckleDetail')):
        return skin.normalize(w)
    # garments: smooth over the garment itself so seams and buttons move together
    iters = {'epaulettes_captain': 12, 'belt_dress': 6, 'belt_work': 6, 'tie_navy': 4}.get(part, 3)
    return smooth_on(w, P, I, iters)


def body_skin_weights(model, g, pr):
    """The High body's own skin primitive gets its welded weights back exactly; anything else transfers."""
    P = g.acc(pr['attributes']['POSITION']).astype(np.float64)
    if len(P) == len(model.mesh.P) and np.allclose(P, model.mesh.P):
        return model.Ww[model.mesh.inv]
    return None


# ---------------------------------------------------------------------------------------------- writing the skin
def add_raw(g, arr, ct, typ, normalized=False, target=34962):
    arr = np.ascontiguousarray(arr)
    bv = g.add_view(arr.tobytes(), target)
    h = {'bufferView': bv, 'componentType': ct, 'count': int(arr.shape[0]), 'type': typ}
    if normalized:
        h['normalized'] = True
    g.g['accessors'].append(h)
    return len(g.g['accessors']) - 1


def quantize_weights(Wv):
    """Top 4 influences as uint8 joints + uint8 normalized weights summing exactly to 255."""
    idx = np.argsort(-Wv, axis=1)[:, :4]
    w = np.take_along_axis(Wv, idx, 1)
    w = w / np.maximum(w.sum(1, keepdims=True), 1e-12)
    q = np.round(w * 255).astype(np.int32)
    q[:, 0] += 255 - q.sum(1)
    idx = np.where(q > 0, idx, 0)
    return idx.astype(np.uint8), q.astype(np.uint8)


def apply_skin(g, model, lod, log=print):
    names = rig.NAMES
    J = model.J
    # joint nodes
    base = len(g.g['nodes'])
    jn = {}
    for k, n in enumerate(names):
        p = rig.PARENT[n]
        t = J[n] - (J[p] if p else 0)
        g.g['nodes'].append({'name': n, 'translation': [round(float(x), 6) for x in t]})
        jn[n] = base + k
    for n in names:
        p = rig.PARENT[n]
        if p:
            g.g['nodes'][jn[p]].setdefault('children', []).append(jn[n])
    ibm = np.zeros((len(names), 16), np.float32)
    for k, n in enumerate(names):
        M = np.eye(4); M[:3, 3] = -J[n]
        ibm[k] = M.T.reshape(-1)       # column-major
    ibm_acc = add_raw(g, ibm, 5126, 'MAT4', target=None)
    g.g['skins'] = [{'name': 'Human', 'joints': [jn[n] for n in names], 'skeleton': jn['root'], 'inverseBindMatrices': ibm_acc}]
    scene = g.g['scenes'][0]
    scene['nodes'] = [jn['root']] + [i for i in scene['nodes']]
    stats = {}
    for ni in scene['nodes'][1:]:
        nd = g.g['nodes'][ni]
        if 'mesh' not in nd:
            continue
        part = nd.get('extras', {}).get('part', nd['name'])
        T = nd.pop('translation', None)
        me = g.g['meshes'][nd['mesh']]
        for pr in me['primitives']:
            if T is not None and any(T):
                P = g.acc(pr['attributes']['POSITION']) + np.asarray(T, np.float32)
                pr['attributes']['POSITION'] = g.add_acc(P.astype(np.float32))
            Wv = body_skin_weights(model, g, pr) if part == 'Body' else None
            if Wv is None:
                attrs = {'POSITION': g.acc(pr['attributes']['POSITION']), 'NORMAL': g.acc(pr['attributes']['NORMAL'])}
                Wv = part_weights(model, part, attrs, g.acc(pr['indices']).astype(np.int64))
            ji, wq = quantize_weights(Wv)
            pr['attributes']['JOINTS_0'] = add_raw(g, ji, 5121, 'VEC4')
            pr['attributes']['WEIGHTS_0'] = add_raw(g, wq, 5121, 'VEC4', normalized=True)
            stats[part] = stats.get(part, 0) + len(ji)
        nd['skin'] = 0
    log(f'  {lod}: skinned {len(stats)} meshes, {sum(stats.values()):,} vertices')
    return jn


def rig_extras(model):
    r5 = lambda v: [round(float(x), 5) for x in v]
    return {
        'joints': rig.NAMES, 'parents': [rig.PARENT[n] for n in rig.NAMES],
        'rest': {n: r5(model.J[n]) for n in rig.NAMES},
        'offsets': {k: {j: r5(d) for j, d in o.items()} for k, o in model.offsets.items()},
        'jiggle': [{'joint': n, 'parent': p, 'region': r} for n, p, r in rig.JIGGLE],
        'humanoid': [n for n in rig.NAMES if n != 'root' and 'Jiggle' not in n],
    }
