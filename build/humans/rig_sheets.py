#!/usr/bin/env python3
"""Rig check sheets for the human body (numpy + Pillow, no browser): joints over the body (front, side), dominant
bone per triangle, soft-tissue weights, and test poses skinned on the CPU. Read the sheets before trusting a rig change.

usage: python3 build/humans/rig_sheets.py [dist/human.glb] [--out .tmp/rig]
"""
import argparse, os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from glb import GLB  # noqa: E402
import rig, lbs  # noqa: E402
from softrender import render, sheet  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument('glb', nargs='?', default='dist/human.glb'); ap.add_argument('--out', default='.tmp/rig')
a = ap.parse_args()
os.makedirs(a.out, exist_ok=True)
g = GLB(a.glb)
names = [g.g['nodes'][j]['name'] for j in g.g['skins'][0]['joints']]
assert names == rig.NAMES, 'joint order differs from build/humans/rig.py'
J = {n: np.array(v) for n, v in g.g['asset']['extras']['avioweaveHumans']['rig']['rest'].items()}
body = next(n for n in g.g['nodes'] if n.get('name') == 'Body')
p = g.g['meshes'][body['mesh']]['primitives'][0]
P = g.acc(p['attributes']['POSITION']).astype(np.float64)
I = g.acc(p['indices']).astype(np.int64).reshape(-1, 3)
ji = g.acc(p['attributes']['JOINTS_0']).astype(int)
wq = g.acc(p['attributes']['WEIGHTS_0'])
Wt = np.zeros((len(P), len(names)))
for k in range(4):
    np.add.at(Wt, (np.arange(len(P)), ji[:, k]), wq[:, k])
bones = [(J[rig.PARENT[k]], J[k]) for k in rig.NAMES if rig.PARENT[k] and rig.PARENT[k] != 'root']
skin = [(P, I, (200, 170, 150))]
sheet([render(skin, 'front', joints=J, bones=bones), render(skin, 'side', joints=J, bones=bones)], f'{a.out}/joints.png')
pal = np.random.default_rng(3).integers(60, 255, (len(names), 3))
dom = Wt.argmax(1)[I[:, 0]]
meshes = [(P, I[dom == b], tuple(int(c) for c in pal[b])) for b in np.unique(dom)]
sheet([render(meshes, v) for v in ('front', 'side', 'back')], f'{a.out}/weights.png')
jw = Wt[:, [names.index(n) for n, _, _ in rig.JIGGLE]].sum(1)[I].mean(1)
lv = np.minimum((jw * 6).astype(int), 5)
meshes = [(P, I[lv == k], (60 + k * 38, 80, 255 - k * 35)) for k in range(6)]
sheet([render(meshes, v) for v in ('front', 'side', 'back')], f'{a.out}/jiggle-weights.png')
Q = lbs.quat
poses = {
    'arms': {'leftUpperArm': Q([0, 0, 1], 60), 'rightUpperArm': Q([0, 0, 1], 20), 'leftLowerArm': Q([0, 1, 0], -90), 'rightLowerArm': Q([1, 0, 0], -100)},
    'legs': {'leftUpperLeg': Q([1, 0, 0], -90), 'leftLowerLeg': Q([1, 0, 0], 100), 'rightUpperLeg': Q([1, 0, 0], 30), 'spine': Q([1, 0, 0], 20), 'head': Q([0, 1, 0], 40)},
    'fist': {f'left{f}{s}': Q([0, 0, 1], -60) for f in rig.FINGERS[1:] for s in ('Proximal', 'Intermediate', 'Distal')},
}
ims = []
for rot in poses.values():
    V = lbs.skin(P, Wt, J, lbs.world(J, rot))
    ims += [render([(V, I, (200, 170, 150))], v, size=(500, 900)) for v in ('front', 'side')]
sheet(ims, f'{a.out}/poses.png')
print('wrote', ', '.join(f'{a.out}/{f}.png' for f in ('joints', 'weights', 'jiggle-weights', 'poses')))
