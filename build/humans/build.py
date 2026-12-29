#!/usr/bin/env python3
"""Build the shared human GLBs (dist/human.glb, human-medium.glb, human-low.glb) from the r5F Pilot/Worker files.

The Pilot ("captain") and Worker ("crew") exports share ONE body (identical body primitives, the same 84 morph names on
the body, hair and every garment). This script merges them into one wardrobe file per level of detail:

- the shared body, eyes, lashes, brows and mouth parts once (from the Pilot file);
- every garment and hair piece from both files, each as its own node (the two belts become belt_dress / belt_work);
- morph targets re-encoded as sparse, normalized int16 (positions) / int8 (normals) deltas (KHR_mesh_quantization,
  read natively by three.js GLTFLoader, no extra decoder);
- recolorable base-color tiles (skin, iris, hair, beard, shirt, polo, tie, trousers, vest) turned into neutral gray
  detail tiles, with their mean linear value stored so the runtime can tint them to any color;
- for every garment, the body vertices it covers (ray test at both the Pilot and the Worker recipe), so the runtime
  can hide skin under whatever is worn (a body triangle is hidden only when all three corners are covered).

usage: python3 build/humans/build.py <r5f-out-dir> [--out dist]
Needs numpy and Pillow, plus Blender 4.5 (through build/bl.sh) for the body's bone-heat weights. The r5F source
files are private; the outputs are what the repo ships. Since 0.3.0 the build also rigs, skins and animates the humans
(rig.py, skin.py, rigbuild.py, clips.py).
"""
import argparse, base64, copy, io, json, os, sys
import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(__file__))
from glb import GLB  # noqa: E402
import rigbuild, clips  # noqa: E402

CREW_ITEMS = {  # node name in crew*.glb -> node name in the merged file
    'polo_navy': 'polo_navy', 'vest_hivis': 'vest_hivis', 'trousers_cargo_navy': 'trousers_cargo_navy',
    'belt': 'belt_work', 'boots_work': 'boots_work', 'hair_short_curly': 'hair_short_curly',
    'beard_full_short': 'beard_full_short',
}
RENAME_PILOT = {'belt': 'belt_dress'}
# garments that hide the skin they cover (hair, beard and headset never hide skin: the fades are see-through)
COVERING = ['shirt_short_sleeve_white', 'polo_navy', 'trousers_navy', 'trousers_cargo_navy', 'vest_hivis',
            'shoes_black', 'boots_work']
RECOLOR = ['Pilot_Skin', 'Pilot_Iris', 'Pilot_Hair', 'Crew_Hair', 'Crew_Beard', 'Pilot_Shirt', 'Crew_Polo', 'Pilot_Tie',
           'Pilot_Uniform', 'Crew_Uniform', 'Crew_YellowMesh']
LODS = {'high': '', 'medium': '-medium', 'low': '-low'}


def srgb_to_lin(c):
    c = np.asarray(c, np.float64) / 255.0
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def lin_to_srgb(c):
    c = np.clip(np.asarray(c, np.float64), 0, 1)
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * c ** (1 / 2.4) - 0.055) * 255


class Merger:
    """Copy meshes (with accessors, materials, textures, images, samplers) from one GLB into another."""

    def __init__(self, dst, src):
        self.d, self.s = dst, src
        self.mat, self.tex, self.img, self.smp = {}, {}, {}, {}

    def acc(self, i):
        h = copy.deepcopy(self.s.g['accessors'][i])
        if 'bufferView' in h:
            v = self.s.g['bufferViews'][h['bufferView']]
            h['bufferView'] = self.d.add_view(self.s.view(h['bufferView']), v.get('target'))
            if 'byteStride' in v:
                self.d.g['bufferViews'][-1]['byteStride'] = v['byteStride']
        if 'sparse' in h:
            for k in ('indices', 'values'):
                h['sparse'][k]['bufferView'] = self.d.add_view(self.s.view(h['sparse'][k]['bufferView']))
        self.d.g['accessors'].append(h)
        return len(self.d.g['accessors']) - 1

    def image(self, i):
        if i not in self.img:
            im = copy.deepcopy(self.s.g['images'][i])
            im['bufferView'] = self.d.add_view(self.s.view(im['bufferView']))
            self.d.g.setdefault('images', []).append(im)
            self.img[i] = len(self.d.g['images']) - 1
        return self.img[i]

    def sampler(self, i):
        if i not in self.smp:
            self.d.g.setdefault('samplers', []).append(copy.deepcopy(self.s.g['samplers'][i]))
            self.smp[i] = len(self.d.g['samplers']) - 1
        return self.smp[i]

    def texture(self, i):
        if i not in self.tex:
            t = copy.deepcopy(self.s.g['textures'][i])
            if 'source' in t:
                t['source'] = self.image(t['source'])
            if 'sampler' in t:
                t['sampler'] = self.sampler(t['sampler'])
            self.d.g.setdefault('textures', []).append(t)
            self.tex[i] = len(self.d.g['textures']) - 1
        return self.tex[i]

    def material(self, i):
        if i not in self.mat:
            m = copy.deepcopy(self.s.g['materials'][i])

            def fix(o):
                for k, v in list(o.items()):
                    if isinstance(v, dict):
                        if 'index' in v and k.endswith('Texture'):
                            v['index'] = self.texture(v['index'])
                        fix(v)
            fix(m)
            self.d.g['materials'].append(m)
            self.mat[i] = len(self.d.g['materials']) - 1
        return self.mat[i]

    def mesh_node(self, src_node, new_name):
        nd = copy.deepcopy(self.s.g['nodes'][src_node])
        me = copy.deepcopy(self.s.g['meshes'][nd['mesh']])
        for p in me['primitives']:
            p['attributes'] = {k: self.acc(a) for k, a in p['attributes'].items()}
            if 'indices' in p:
                p['indices'] = self.acc(p['indices'])
            if 'material' in p:
                p['material'] = self.material(p['material'])
            p['targets'] = [{k: self.acc(a) for k, a in t.items()} for t in p.get('targets', [])]
        me['name'] = new_name
        self.d.g['meshes'].append(me)
        nd['mesh'] = len(self.d.g['meshes']) - 1
        nd['name'] = new_name
        nd.setdefault('extras', {})['part'] = new_name
        self.d.g['nodes'].append(nd)
        ni = len(self.d.g['nodes']) - 1
        self.d.g['scenes'][0]['nodes'].append(ni)
        return ni


def quantize_morphs(g):
    """Rewrite every morph-target accessor as sparse normalized int16 (POSITION) / int8 (NORMAL)."""
    stats = {'targets': 0, 'maxPos': 0.0, 'maxNrm': 0.0}
    raw = {}  # decode every target accessor first: the sources share all-zero accessors between targets and kinds
    for me in g.g['meshes']:
        for p in me['primitives']:
            for t in p.get('targets', []):
                for kind, a in t.items():
                    if a not in raw:
                        raw[a] = (g.acc(a).astype(np.float64), g.g['accessors'][a]['count'])
    made = {}
    for me in g.g['meshes']:
        for p in me['primitives']:
            for t in p.get('targets', []):
                for kind, a in list(t.items()):
                    if (a, kind) in made:
                        t[kind] = made[(a, kind)]; continue
                    d, count = raw[a]
                    h = {'count': count}
                    nz = np.nonzero(np.abs(d).max(1) > (1e-6 if kind == 'POSITION' else 1e-3))[0]
                    if kind == 'POSITION':
                        stats['maxPos'] = max(stats['maxPos'], float(np.abs(d).max()))
                        assert np.abs(d).max() < 1.0, 'position delta >= 1 m cannot be stored as normalized int16'
                        q = np.round(d[nz] * 32767).astype(np.int16); ct = 5122
                        mn = np.round(d * 32767).min(0); mx = np.round(d * 32767).max(0)
                    else:
                        stats['maxNrm'] = max(stats['maxNrm'], float(np.abs(d).max()))
                        mn = mx = None
                        if np.abs(d).max() > 0.99:
                            # strong normal turns (curled fingers) don't fit normalized int8: keep these floats
                            q = d[nz].astype(np.float32); ct = 5126
                        else:
                            q = np.round(d[nz] * 127).astype(np.int8); ct = 5120
                    nh = {'componentType': ct, 'count': h['count'], 'type': 'VEC3'}
                    if ct != 5126:
                        nh['normalized'] = True
                    if mn is not None:
                        nh['min'] = [int(x) for x in mn]; nh['max'] = [int(x) for x in mx]
                    if len(nz):
                        it = np.uint16 if h['count'] < 65536 else np.uint32
                        nh['sparse'] = {'count': int(len(nz)),
                                        'indices': {'bufferView': g.add_view(nz.astype(it).tobytes()), 'componentType': 5123 if it == np.uint16 else 5125},
                                        'values': {'bufferView': g.add_view(q.tobytes())}}
                    g.g['accessors'].append(nh)
                    made[(a, kind)] = t[kind] = len(g.g['accessors']) - 1
                    stats['targets'] += 1
    for k in ('extensionsUsed', 'extensionsRequired'):
        s = set(g.g.get(k, [])); s.add('KHR_mesh_quantization'); g.g[k] = sorted(s)
    return stats


def bake_hand_relax(g, key='body_hand_relax'):
    """Bake the relaxed-hand shape into the base. Its morph normals blend badly in real time (blotchy gray patches on
    the curled fingers, already in the source files), so the curled hand becomes the rest shape with freshly computed,
    welded normals, and the key itself becomes empty. Every preset used it at 1 anyway."""
    n = 0
    for me in g.g['meshes']:
        names = me.get('extras', {}).get('targetNames', [])
        if key not in names:
            continue
        k = names.index(key)
        for p in me['primitives']:
            t = p['targets'][k]
            d = g.acc(t['POSITION']).astype(np.float64)
            moved = np.abs(d).max(1) > 1e-7
            if not moved.any():
                continue
            P = g.acc(p['attributes']['POSITION']).astype(np.float64) + d
            N = g.acc(p['attributes']['NORMAL']).astype(np.float64)
            I = g.acc(p['indices']).astype(np.int64).reshape(-1, 3)
            fn = np.cross(P[I[:, 1]] - P[I[:, 0]], P[I[:, 2]] - P[I[:, 0]])
            acc = np.zeros_like(P)
            for c in range(3):
                np.add.at(acc, I[:, c], fn)
            # weld: vertices split along UV seams share one normal
            keyp = np.round(P / 1e-5).astype(np.int64)
            _, inv = np.unique(keyp, axis=0, return_inverse=True)
            inv = inv.reshape(-1)
            wsum = np.zeros((inv.max() + 1, 3)); np.add.at(wsum, inv, acc)
            nn = wsum[inv]; nn /= np.maximum(np.linalg.norm(nn, axis=1, keepdims=True), 1e-12)
            # only the moved vertices and their ring get new normals
            N[moved] = nn[moved]
            g.set_acc(p['attributes']['POSITION'], P.astype(np.float32))
            g.set_acc(p['attributes']['NORMAL'], N.astype(np.float32))
            zero = np.zeros_like(d, np.float32)
            t['POSITION'] = g.add_acc(zero)
            if 'NORMAL' in t:
                t['NORMAL'] = g.add_acc(zero)
            n += int(moved.sum())
    return n


def lengthen_hem(g, node='shirt_short_sleeve_white', drop=0.035, band=0.07):
    """The Pilot's shirt was shortened to the Pilot's raised belt; over the Worker's lower cargo trousers it left a
    strip of skin. Lower its hem by `drop` (fading out over `band` above the hem) so it overlaps every trouser."""
    _, nd = node_by_name(g, node)
    me = g.g['meshes'][nd['mesh']]
    lo = min(float(g.acc(p['attributes']['POSITION'])[:, 1].min()) for p in me['primitives'])
    for p in me['primitives']:
        P = g.acc(p['attributes']['POSITION']).astype(np.float64)
        f = np.clip(1 - (P[:, 1] - lo) / band, 0, 1)
        if not f.any():
            continue
        P[:, 1] -= drop * f ** 1.5
        g.set_acc(p['attributes']['POSITION'], P.astype(np.float32))


def prune_accessors(g):
    """Drop accessors nothing references (GLB.save then drops their buffer views)."""
    used = []
    def mark(a):
        if a not in remap:
            remap[a] = len(used); used.append(g.g['accessors'][a])
        return remap[a]
    remap = {}
    for me in g.g['meshes']:
        for p in me['primitives']:
            p['attributes'] = {k: mark(a) for k, a in p['attributes'].items()}
            if 'indices' in p:
                p['indices'] = mark(p['indices'])
            if 'targets' in p:
                p['targets'] = [{k: mark(a) for k, a in t.items()} for t in p['targets']]
    for sk in g.g.get('skins', []):
        sk['inverseBindMatrices'] = mark(sk['inverseBindMatrices'])
    for an in g.g.get('animations', []):
        for sm in an['samplers']:
            sm['input'] = mark(sm['input']); sm['output'] = mark(sm['output'])
    g.g['accessors'] = used
    # textures and images no material uses any more (the colored tiles the gray detail replaced)
    tex_remap, texs, img_remap, imgs = {}, [], {}, []
    def fix(o):
        for k, v in o.items():
            if isinstance(v, dict):
                if 'index' in v and k.endswith('Texture'):
                    if v['index'] not in tex_remap:
                        t = dict(g.g['textures'][v['index']])
                        if t['source'] not in img_remap:
                            img_remap[t['source']] = len(imgs); imgs.append(g.g['images'][t['source']])
                        t['source'] = img_remap[t['source']]
                        tex_remap[v['index']] = len(texs); texs.append(t)
                    v['index'] = tex_remap[v['index']]
                fix(v)
    for m in g.g['materials']:
        fix(m)
    if 'textures' in g.g:
        g.g['textures'] = texs; g.g['images'] = imgs


def gray_detail(g, mat_names):
    """Replace recolorable base-color tiles with neutral gray detail; return {material: linear mean}."""
    means = {}
    for m in g.g['materials']:
        if m['name'] not in mat_names:
            continue
        pbr = m.get('pbrMetallicRoughness', {})
        if 'baseColorTexture' not in pbr:
            # flat colors (Low has no textures): the factor is the color, the detail mean is 1
            means.setdefault(m['name'], 1.0)
            continue
        ti = pbr['baseColorTexture']['index']
        tex = g.g['textures'][ti]
        im = g.g['images'][tex['source']]
        img = Image.open(io.BytesIO(g.view(im['bufferView']))).convert('RGB')
        lin = srgb_to_lin(np.asarray(img, np.float64))
        lum = lin @ np.array([0.2126, 0.7152, 0.0722])
        # stretch so the tile's mean sits at mid-gray (keeps the grain, drops the hue)
        lum = lum / max(lum.mean(), 1e-4) * 0.5
        out = Image.fromarray(np.clip(lin_to_srgb(lum), 0, 255).astype(np.uint8), 'L')
        b = io.BytesIO(); out.save(b, 'JPEG', quality=90)
        # a new image + texture (another material may still use the colored original)
        g.g['images'].append({'bufferView': g.add_view(b.getvalue()), 'mimeType': 'image/jpeg', 'name': m['name'] + '_Detail'})
        nt = copy.deepcopy(tex); nt['source'] = len(g.g['images']) - 1
        g.g['textures'].append(nt)
        pbr['baseColorTexture']['index'] = len(g.g['textures']) - 1
        pbr['baseColorFactor'] = [1, 1, 1, pbr.get('baseColorFactor', [1, 1, 1, 1])[3]]
        means[m['name']] = float(srgb_to_lin(np.asarray(out, np.float64)).mean())
    return means


def node_by_name(g, name):
    for i, n in enumerate(g.g['nodes']):
        if n.get('name') == name:
            return i, n
    raise KeyError(name)


def evaluate(g, name, sliders):
    ni, nd = node_by_name(g, name)
    me = g.g['meshes'][nd['mesh']]
    names = me.get('extras', {}).get('targetNames', [])
    w = [float(sliders.get(k, 0)) for k in names]
    t = np.array(nd.get('translation', [0, 0, 0]))
    return [(P + t, N, I, mat) for P, N, I, mat in g.evaluate(nd['mesh'], w)]


def ray_hits(O, D, tris, tmax):
    """For each ray (O[i], D[i]) True if it hits any triangle at 0 < t < tmax[i] (Moller-Trumbore, chunked)."""
    hit = np.zeros(len(O), bool)
    v0, v1, v2 = tris[:, 0], tris[:, 1], tris[:, 2]
    e1, e2 = v1 - v0, v2 - v0
    for s in range(0, len(O), 256):
        o = O[s:s + 256, None, :]; d = D[s:s + 256, None, :]
        p = np.cross(d, e2[None])
        det = (e1[None] * p).sum(-1)
        ok = np.abs(det) > 1e-12
        inv = np.where(ok, 1.0 / np.where(ok, det, 1), 0)
        tv = o - v0[None]
        u = (tv * p).sum(-1) * inv
        q = np.cross(tv, e1[None])
        v = (d * q).sum(-1) * inv
        t = (e2[None] * q).sum(-1) * inv
        h = ok & (u >= 0) & (v >= 0) & (u + v <= 1) & (t > 0) & (t < tmax[s:s + 256, None])
        hit[s:s + 256] = h.any(1)
    return hit


def body_cover(g, item, recipes, inside=0.03, outside=0.07):
    """Body (primitive 0) vertices covered by `item` at every recipe: a ray from 3 cm inside the skin along the
    normal meets the garment within 7 cm of the skin."""
    covered = None
    for sl in recipes:
        P, N, I, _ = evaluate(g, 'Body', sl)[0]
        N = N / np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-9)
        tris = np.concatenate([Pg[Ig] for Pg, _, Ig, _ in evaluate(g, item, sl)])
        O = P - N * inside
        c = ray_hits(O, N, tris, np.full(len(P), inside + outside))
        covered = c if covered is None else covered & c
    return covered


def b64bits(mask):
    return base64.b64encode(np.packbits(mask.astype(np.uint8), bitorder='little').tobytes()).decode()


def compact_nodes(g):
    """Drop the nodes merge_parts emptied and renumber every node reference."""
    keep = [i for i, n in enumerate(g.g['nodes']) if not n.get('name', '').startswith('_removed_')]
    remap = {o: k for k, o in enumerate(keep)}
    g.g['nodes'] = [g.g['nodes'][i] for i in keep]
    for n in g.g['nodes']:
        if 'children' in n:
            n['children'] = [remap[c] for c in n['children']]
    for sc in g.g['scenes']:
        sc['nodes'] = [remap[i] for i in sc['nodes']]
    for sk in g.g.get('skins', []):
        sk['joints'] = [remap[i] for i in sk['joints']]; sk['skeleton'] = remap[sk['skeleton']]
    for an in g.g.get('animations', []):
        for ch in an['channels']:
            ch['target']['node'] = remap[ch['target']['node']]
    # meshes merge_parts replaced
    used = sorted({n['mesh'] for n in g.g['nodes'] if 'mesh' in n})
    mremap = {o: k for k, o in enumerate(used)}
    g.g['meshes'] = [g.g['meshes'][i] for i in used]
    for n in g.g['nodes']:
        if 'mesh' in n:
            n['mesh'] = mremap[n['mesh']]


def build(src, out, lod, recipes, model=None):
    suf = LODS[lod]
    pil = GLB(os.path.join(src, f'captain{suf}.glb'))
    crew = GLB(os.path.join(src, f'crew{suf}.glb'))
    for old, new in RENAME_PILOT.items():
        ni, nd = node_by_name(pil, old)
        nd['name'] = new; nd.setdefault('extras', {})['part'] = new
        pil.g['meshes'][nd['mesh']]['name'] = new
    m = Merger(pil, crew)
    for old, new in CREW_ITEMS.items():
        m.mesh_node(node_by_name(crew, old)[0], new)
    # every mesh starts at all-zero weights (the runtime sets the look); extras.part = the node's own name
    # (three.js strips '.' from object names, so 'Sclera.L' stays findable through userData.part)
    for me in pil.g['meshes']:
        if 'weights' in me:
            me['weights'] = [0.0] * len(me['weights'])
    for nd in pil.g['nodes']:
        if 'mesh' in nd:
            nd.setdefault('extras', {})['part'] = nd['name']
    print(f'  {lod}: relaxed hands baked into the base ({bake_hand_relax(pil)} vertices)')
    lengthen_hem(pil)
    cover = {}
    for item in COVERING:
        c = body_cover(pil, item, recipes)
        cover[item] = b64bits(c)
        print(f'  {lod}: {item} covers {int(c.sum())} body vertices', flush=True)
    eye_offsets = scene_extras_of(pil).get('eyeOffsets', {})
    if model is None:
        model = rigbuild.RigModel(pil, eye_offsets, log=lambda m: print(f'  {lod}:{m}', flush=True))
    order = pil.g['meshes'][node_by_name(pil, 'Body')[1]['mesh']]['extras']['targetNames']
    rigbuild.merge_parts(pil, order=order)
    jn = rigbuild.apply_skin(pil, model, lod)
    clip_names = clips.add_animations(pil, jn, model.J, rigbuild.add_raw)
    compact_nodes(pil)
    means = gray_detail(pil, RECOLOR)
    qs = quantize_morphs(pil)
    prune_accessors(pil)
    scene_extras = pil.g['scenes'][0].get('extras', {})
    nbody = len(pil.acc(pil.g['meshes'][node_by_name(pil, 'Body')[1]['mesh']]['primitives'][0]['attributes']['POSITION']))
    pil.g['asset'] = {'version': '2.0', 'generator': 'AvioWeave People build/humans/build.py (r5F shared base)',
                      'copyright': '2026 Lewis Moten (MIT)',
                      'extras': {'avioweaveHumans': {'lod': lod, 'revision': scene_extras.get('revision'),
                                                     'eyeOffsets': scene_extras.get('eyeOffsets', {}),
                                                     'bodyVertices': nbody, 'cover': cover, 'detailMean': means,
                                                     'rig': rigbuild.rig_extras(model), 'clips': clip_names,
                                                     'sitHipsY': clips.SIT_HIPS_Y}}}
    path = os.path.join(out, f'human{suf}.glb')
    pil.save(path)
    tris = sum(len(pil.acc(p['indices'])) // 3 for me in pil.g['meshes'] for p in me['primitives'])
    print(f'{path}: {os.path.getsize(path):,} bytes, {tris:,} triangles in the whole wardrobe, morph targets {qs}')
    return model


def scene_extras_of(g):
    return g.g['scenes'][0].get('extras', {})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('src'); ap.add_argument('--out', default='dist'); ap.add_argument('--lod', nargs='*', default=list(LODS))
    a = ap.parse_args()
    recipes = [json.load(open(os.path.join(a.src, f)))['sliders'] for f in ('captain.json', 'crew.json')]
    model = None
    for lod in sorted(set(a.lod) | {'high'}, key=list(LODS).index):   # High first: the rig is computed on the High body
        model = build(a.src, a.out, lod, recipes, model)


if __name__ == '__main__':
    main()
