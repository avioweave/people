"""Linear blend skinning in numpy for rig checks (identity rest rotations, joints J)."""
import numpy as np
import rig


def quat(axis, deg):
    a = np.asarray(axis, np.float64); a = a / np.linalg.norm(a)
    h = np.radians(deg) / 2
    return np.array([*(a * np.sin(h)), np.cos(h)])


def qmul(a, b):
    x1, y1, z1, w1 = a; x2, y2, z2, w2 = b
    return np.array([w1 * x2 + x1 * w2 + y1 * z2 - z1 * y2, w1 * y2 - x1 * z2 + y1 * w2 + z1 * x2,
                     w1 * z2 + x1 * y2 - y1 * x2 + z1 * w2, w1 * w2 - x1 * x2 - y1 * y2 - z1 * z2])


def qmat(q):
    x, y, z, w = q
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                     [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                     [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])


def world(J, rot, trans=None):
    """Global 4x4 per bone. rot: {bone: quat xyzw} local; trans: {bone: local offset added to rest}."""
    G = {}
    for n in rig.NAMES:
        p = rig.PARENT[n]
        M = np.eye(4)
        M[:3, :3] = qmat(rot.get(n, [0, 0, 0, 1]))
        off = J[n] - (J[p] if p else 0)
        if trans and n in trans:
            off = off + trans[n]
        M[:3, 3] = off
        G[n] = (G[p] @ M) if p else M
    return G


def skin(P, Wt, J, G):
    out = np.zeros_like(P)
    for k, n in enumerate(rig.NAMES):
        w = Wt[:, k]
        if not w.any():
            continue
        S = G[n].copy(); S[:3, 3] = S[:3, 3] - S[:3, :3] @ J[n]
        out += w[:, None] * (P @ S[:3, :3].T + S[:3, 3])
    return out
