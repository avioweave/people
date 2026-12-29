"""Skin weights for the body (Blender bone heat + soft-tissue carving) and weight transfer to every other mesh."""
import os, subprocess, tempfile
import numpy as np
import rig

HERE = os.path.dirname(os.path.abspath(__file__))
BL = os.path.join(HERE, '..', 'bl.sh')
NO_HEAT = {'root', 'leftEye', 'rightEye'} | {n for n, _, _ in rig.JIGGLE}


def tails(J, tipJ):
    """A tail point per bone (for Blender's bone heat): the main child, the digit tip, or straight on."""
    main = {'hips': 'spine', 'spine': 'chest', 'chest': 'upperChest', 'upperChest': 'neck', 'neck': 'head'}
    out = {}
    for n in rig.NAMES:
        kids = [k for k in rig.NAMES if rig.PARENT[k] == n and k not in NO_HEAT]
        if n in main:
            out[n] = J[main[n]]
        elif n == 'head':
            out[n] = J[n] + np.array([0, 0.2, 0])
        elif n.endswith('Hand'):
            out[n] = J[n.replace('Hand', 'MiddleProximal')]
        elif n.endswith('Distal'):
            out[n] = tipJ[n.replace('Distal', '').replace('Thumb', 'Thumb')]
        elif n.endswith('Toes'):
            out[n] = J[n] + np.array([0, 0, 0.07])
        elif len(kids) == 1:
            out[n] = J[kids[0]]
        else:
            p = J[rig.PARENT[n]] if rig.PARENT[n] else J[n] - np.array([0, 0.1, 0])
            out[n] = J[n] + (J[n] - p) * 0.5
        if np.linalg.norm(out[n] - J[n]) < 1e-3:
            out[n] = J[n] + np.array([0, 0.02, 0])
    return out


def bone_heat(V, F, J, tipJ, work):
    names = [n for n in rig.NAMES if n not in NO_HEAT]
    T = tails(J, tipJ)
    par = []
    for n in names:
        p = rig.PARENT[n]
        while p in NO_HEAT:
            p = rig.PARENT[p]
        par.append(names.index(p) if p else -1)
    src = os.path.join(work, 'heat-in.npz'); dst = os.path.join(work, 'heat-out.npz')
    np.savez(src, V=V, F=F, names=np.array(names), heads=np.array([J[n] for n in names]),
             tails=np.array([T[n] for n in names]), parents=np.array(par))
    r = subprocess.run([BL, '--python', os.path.join(HERE, 'bl_weights.py'), '--', src, dst], capture_output=True, text=True)
    msg = [l for l in r.stdout.splitlines() if 'weights:' in l or 'Heat' in l or 'Error' in l]
    print('  blender:', '; '.join(msg))
    if r.returncode or not os.path.exists(dst):
        print(r.stdout[-3000:], r.stderr[-3000:]); raise SystemExit('bone heat failed')
    Wt = np.load(dst)['Wt']
    full = np.zeros((len(V), len(rig.NAMES)), np.float64)
    for k, n in enumerate(names):
        full[:, rig.NAMES.index(n)] = Wt[:, k]
    return full


def smooth(Wt, E, iters=3, keep=None, alpha=0.5):
    """Laplacian smoothing of weight rows over mesh edges E (welded)."""
    n = len(Wt)
    deg = np.zeros(n); np.add.at(deg, E[:, 0], 1); np.add.at(deg, E[:, 1], 1)
    for _ in range(iters):
        acc = np.zeros_like(Wt)
        np.add.at(acc, E[:, 0], Wt[E[:, 1]]); np.add.at(acc, E[:, 1], Wt[E[:, 0]])
        avg = acc / np.maximum(deg, 1)[:, None]
        new = (1 - alpha) * Wt + alpha * avg
        if keep is not None:
            new[keep] = Wt[keep]
        Wt = new
    return Wt


def fill_missing(Wt, E):
    """Vertices bone heat left empty take their neighbours' weights (flood fill)."""
    for _ in range(50):
        empty = Wt.sum(1) < 1e-6
        if not empty.any():
            break
        acc = np.zeros_like(Wt)
        np.add.at(acc, E[:, 0], Wt[E[:, 1]]); np.add.at(acc, E[:, 1], Wt[E[:, 0]])
        Wt[empty] = acc[empty]
    return Wt


def normalize(Wt, k=4):
    """Keep the k largest influences per vertex and normalize to 1."""
    out = np.zeros_like(Wt)
    idx = np.argsort(-Wt, axis=1)[:, :k]
    rows = np.arange(len(Wt))[:, None]
    out[rows, idx] = Wt[rows, idx]
    out[out < 0.01] = 0
    s = out.sum(1, keepdims=True)
    return out / np.where(s > 0, s, 1)


def tidy(Wt, V, J):
    """Bone heat lets the thighs reach up into the lower belly and the flank; above the hip joints, hand that
    weight to the pelvis (otherwise lifting a leg drags the belly)."""
    Wt = Wt.copy()
    hi = rig.NAMES.index('hips')
    for s in ('left', 'right'):
        k = rig.NAMES.index(s + 'UpperLeg')
        hj = J[s + 'UpperLeg']
        f = np.clip((V[:, 1] - (hj[1] + 0.02)) / 0.06, 0, 1)
        move = Wt[:, k] * f
        Wt[:, k] -= move; Wt[:, hi] += move
    return Wt


def falloff(d, r):
    """1 at d=0, smooth to 0 at d=r."""
    q = np.clip(d / r, 0, 1)
    return (1 - q * q) ** 2


def carve_jiggle(Wt, V, J, regions_fn):
    """Give each soft-tissue joint a share of its parent's weight inside a smooth region."""
    Wt = Wt.copy()
    for name, parent, region in rig.JIGGLE:
        f = regions_fn(name, region, V, J)
        pi, ji = rig.NAMES.index(parent), rig.NAMES.index(name)
        # take from the parent and, for the torso regions, from the neighbouring spine joints too
        donors = [pi]
        if region in ('belly',):
            donors += [rig.NAMES.index('hips'), rig.NAMES.index('chest')] + [rig.NAMES.index(s + 'UpperLeg') for s in ('left', 'right')]
        if region in ('chest',):
            donors += [rig.NAMES.index('chest'), rig.NAMES.index('spine')]
        if region in ('glute',):
            donors += [rig.NAMES.index('spine')] + [rig.NAMES.index(s + 'UpperLeg') for s in ('left', 'right')]
        for di in donors:
            take = Wt[:, di] * f
            Wt[:, di] -= take; Wt[:, ji] += take
    return Wt


def regions(name, region, V, J):
    """Soft-tissue region weights (0..1) per vertex: ellipsoids around the jiggle joint, side-limited."""
    c = J[name]
    d = V - c
    side = 1 if name.startswith('left') else (-1 if name.startswith('right') else 0)
    if region == 'belly':
        # front of the abdomen: wide, from below the ribs to the lower belly, front half only
        e = d / np.array([0.16, 0.15, 0.18])
        f = falloff(np.linalg.norm(e, axis=1), 1.0) * np.clip((V[:, 2] - (J['spine'][2] + 0.01)) / 0.05, 0, 1)
        return np.clip(f * 1.4, 0, 0.9)
    if region == 'chest':
        e = d / np.array([0.11, 0.11, 0.13])
        f = falloff(np.linalg.norm(e, axis=1), 1.0) * np.clip((V[:, 2] - J['upperChest'][2]) / 0.04, 0, 1)
        return np.clip(f * 1.4, 0, 0.85) * np.clip(side * V[:, 0] / 0.02, 0, 1)
    if region == 'glute':
        e = d / np.array([0.12, 0.13, 0.13])
        f = falloff(np.linalg.norm(e, axis=1), 1.0) * np.clip((J['hips'][2] - V[:, 2]) / 0.04, 0, 1)
        return np.clip(f * 1.4, 0, 0.85) * np.clip(side * V[:, 0] / 0.02, 0, 1)
    if region == 'thigh':
        up, kn = J[name.replace('ThighJiggle', 'UpperLeg')], J[name.replace('ThighJiggle', 'LowerLeg')]
        a = kn - up; L = np.linalg.norm(a); a /= L
        t = (V - up) @ a / L
        r = np.linalg.norm((V - up) - np.outer(t * L, a), axis=1)
        f = np.clip(np.minimum((t - 0.05) / 0.2, (0.85 - t) / 0.25), 0, 1) * (r < 0.14)
        return f * np.clip(side * V[:, 0] / 0.02, 0, 1) * 0.6
    if region == 'upperArm':
        sh, el = J[name.replace('UpperArmJiggle', 'UpperArm')], J[name.replace('UpperArmJiggle', 'LowerArm')]
        a = el - sh; L = np.linalg.norm(a); a /= L
        t = (V - sh) @ a / L
        f = np.clip(np.minimum((t - 0.15) / 0.2, (0.85 - t) / 0.2), 0, 1)
        return f * np.clip(side * V[:, 0] / 0.02, 0, 1) * 0.55
    raise KeyError(region)
