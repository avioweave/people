"""Parametric mesh helpers (numpy): lofts, sweeps, rings, lat-long solids. glTF axes: +x = character's left,
+y = up, +z = forward. Every generator returns a Part with quads split into triangles, tile UVs in world units,
and weld ids so UV-seam duplicates share smooth normals."""
import numpy as np

TILE = 0.25  # metres per UV unit for every tiled material, so grain matches across neighbouring parts


def norm(v, axis=-1):
    n = np.linalg.norm(v, axis=axis, keepdims=True)
    return v / np.maximum(n, 1e-12)


class Part:
    def __init__(self, name, V, F, UV, mat, weld=None, UV1=None):
        self.name = name
        self.V = np.asarray(V, np.float64)
        self.F = np.asarray(F, np.int64).reshape(-1, 3)
        self.UV = np.asarray(UV, np.float64)
        self.UV1 = None if UV1 is None else np.asarray(UV1, np.float64)
        n = len(self.V)
        self.weld = np.arange(n) if weld is None else np.asarray(weld)
        self.mat = np.array([mat] * len(self.F), dtype=object) if isinstance(mat, str) else np.asarray(mat, dtype=object)
        self.W = None        # (n, NB) weights, filled by the rig
        self.side = np.zeros(n)  # +1 upper lip side, -1 lower (jaw) side, 0 not set
        self.tag = np.array([""] * n, dtype=object)
        self.attrs = {}

    @property
    def n(self):
        return len(self.V)

    def copy(self, name=None):
        p = Part(name or self.name, self.V.copy(), self.F.copy(), self.UV.copy(), self.mat.copy(), self.weld.copy(),
                 None if self.UV1 is None else self.UV1.copy())
        p.side = self.side.copy(); p.tag = self.tag.copy()
        p.attrs = {k: v.copy() for k, v in self.attrs.items()}
        if self.W is not None:
            p.W = self.W.copy()
        return p

    def flip(self):
        self.F = self.F[:, ::-1].copy()
        return self


def merge(name, parts):
    Vs, Fs, UVs, UV1s, mats, welds, sides, tags = [], [], [], [], [], [], [], []
    attrs = {}
    off = 0; woff = 0
    has_uv1 = any(p.UV1 is not None for p in parts)
    for p in parts:
        Vs.append(p.V); Fs.append(p.F + off); UVs.append(p.UV); mats.append(p.mat)
        UV1s.append(p.UV1 if p.UV1 is not None else p.UV)
        welds.append(p.weld + woff); sides.append(p.side); tags.append(p.tag)
        off += p.n; woff += int(p.weld.max()) + 1 if p.n else 0
    m = Part(name, np.vstack(Vs), np.vstack(Fs), np.vstack(UVs), np.concatenate(mats), np.concatenate(welds),
             np.vstack(UV1s) if has_uv1 else None)
    m.side = np.concatenate(sides); m.tag = np.concatenate(tags)
    if all(p.W is not None for p in parts):
        m.W = np.vstack([p.W for p in parts])
    keys = set().union(*[p.attrs.keys() for p in parts])
    for k in keys:
        m.attrs[k] = np.concatenate([p.attrs.get(k, np.zeros(p.n)) for p in parts])
    return m


def grid_faces(rows, cols, closed_cols=False, offset=0, flip=False):
    """Quads over a rows x cols vertex grid (row-major). closed_cols wraps the last column to the first."""
    F = []
    cmax = cols if closed_cols else cols - 1
    for r in range(rows - 1):
        for c in range(cmax):
            a = offset + r * cols + c
            b = offset + r * cols + (c + 1) % cols
            d = offset + (r + 1) * cols + c
            e = offset + (r + 1) * cols + (c + 1) % cols
            if flip:
                F += [[a, b, e], [a, e, d]]
            else:
                F += [[a, e, b], [a, d, e]]
    return np.array(F, np.int64).reshape(-1, 3)


def smooth_normals(V, F, weld):
    fn = np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]])
    acc = np.zeros((int(weld.max()) + 1, 3))
    for k in range(3):
        np.add.at(acc, weld[F[:, k]], fn)
    return norm(acc[weld])


def orient_outward(part, center_fn=None):
    """Flip faces if most face normals point toward the given centre (default: part centroid)."""
    V, F = part.V, part.F
    fn = np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]])
    fc = V[F].mean(1)
    c = center_fn(fc) if center_fn else V.mean(0)
    if np.sum(np.einsum("ij,ij->i", fn, fc - c)) < 0:
        part.flip()
    return part


def frames_along(P, up_hint=(0, 0, 1)):
    """Rotation-minimising frames (T, N, B) along a polyline."""
    P = np.asarray(P, float)
    T = np.gradient(P, axis=0)
    T = norm(T)
    up = np.array(up_hint, float)
    N = np.zeros_like(P); B = np.zeros_like(P)
    n0 = up - T[0] * np.dot(up, T[0])
    if np.linalg.norm(n0) < 1e-6:
        n0 = np.cross(T[0], [1, 0, 0])
    N[0] = norm(n0)
    for k in range(1, len(P)):
        n = N[k - 1] - T[k] * np.dot(N[k - 1], T[k])
        N[k] = norm(n)
    B = np.cross(T, N)
    return T, N, B


def superellipse(a, e):
    c, s = np.cos(a), np.sin(a)
    return np.sign(c) * np.abs(c) ** (2 / e), np.sign(s) * np.abs(s) ** (2 / e)


def loft(name, P, rx, ry, M, mat, N_hint=(0, 0, 1), exp=2.0, cap0=0, cap1=0, cap_round=1.0, shift=None, ring_fn=None):
    """Tube along polyline P with elliptical (super-elliptic) sections rx/ry (along N/B). cap0/cap1 = number of
    rounding rings closing the start/end into a pole. shift: per-ring (dx_N, dy_B) section-centre offsets.
    ring_fn(k, a) -> (rx_scale, ry_scale) optional per-angle shaping."""
    P = np.asarray(P, float); K = len(P)
    rx = np.broadcast_to(np.asarray(rx, float), (K,)).copy(); ry = np.broadcast_to(np.asarray(ry, float), (K,)).copy()
    T, N, B = frames_along(P, N_hint)
    exp = np.broadcast_to(np.asarray(exp, float), (K,))
    rings = []  # (center, T, N, B, rx, ry, exp, k-index-float)
    for k in range(K):
        c = P[k].copy()
        if shift is not None:
            c = c + shift[k][0] * N[k] + shift[k][1] * B[k]
        rings.append((c, T[k], N[k], B[k], rx[k], ry[k], exp[k], k))
    def capring(i, sgn, ncap):
        out = []
        c, t, n, b, ax, ay, e, kk = rings[i]
        depth = cap_round * max(ax, ay) * 0.0 + cap_round * min(ax, ay)
        for q in range(1, ncap + 1):
            ang = q / ncap * np.pi / 2
            s = np.cos(ang)
            out.append((c + sgn * t * depth * np.sin(ang), t, n, b, ax * s, ay * s, e, kk))
        return out
    if cap0:
        rings = capring(0, -1, cap0)[::-1] + rings
    if cap1:
        rings = rings + capring(len(rings) - 1, +1, cap1)
    a = np.linspace(0, 2 * np.pi, M, endpoint=False)
    V = []; UV = []
    L = 0.0; prev = None
    circ = np.mean([np.pi * (r[4] + r[5]) for r in rings if r[4] > 0]) or 1.0
    for ri, (c, t, n, b, ax, ay, e, kk) in enumerate(rings):
        if prev is not None:
            L += np.linalg.norm(c - prev)
        prev = c
        cx, sy = superellipse(a, e)
        sx = np.ones(M); syy = np.ones(M)
        if ring_fn is not None:
            sx, syy = ring_fn(kk, a, ri, len(rings))
        pts = c + np.outer(ax * cx * sx, n) + np.outer(ay * sy * syy, b)
        V.append(np.vstack([pts, pts[:1]]))
        u = np.linspace(0, circ / TILE, M + 1)
        UV.append(np.stack([u, np.full(M + 1, L / TILE)], 1))
    R = len(rings)
    V = np.vstack(V); UV = np.vstack(UV)
    F = grid_faces(R, M + 1, closed_cols=False)
    weld = np.arange(len(V)).reshape(R, M + 1)
    weld[:, M] = weld[:, 0]
    weld = weld.reshape(-1)
    # collapse degenerate pole rings to one weld id
    if cap0:
        weld[:M + 1] = weld[0]
    if cap1:
        weld[(R - 1) * (M + 1):] = weld[(R - 1) * (M + 1)]
    p = Part(name, V, F, UV, mat, weld)
    p.attrs["ring"] = np.repeat(np.arange(R, dtype=float), M + 1)
    p.attrs["ang"] = np.tile(np.append(a, 2 * np.pi), R)
    p.attrs["rings"] = np.full(len(V), R, float)
    # path parameter of each ring (index into P), for weights
    kidx = np.array([r[7] for r in rings], float)
    p.attrs["k"] = np.repeat(kidx, M + 1)
    return p


def latlong(name, fn, NU, NV, mat, center=(0, 0, 0), u_density=None, v_density=None):
    """Closed solid from r(theta, phi) direction function: fn(dirs)->points. Poles on +-y.
    Returns grid with duplicated seam column; theta around y (0 = +z forward), phi from -pi/2 (bottom) to +pi/2."""
    u = np.linspace(0, 1, NU + 1)
    v = np.linspace(0, 1, NV + 1)
    if u_density is not None:
        u = warp(u_density, NU)
    if v_density is not None:
        v = warp(v_density, NV)
    th = (u - 0.5) * 2 * np.pi      # -pi..pi, 0 at front
    ph = (v - 0.5) * np.pi
    TH, PH = np.meshgrid(th, ph)     # rows = phi, cols = theta
    D = np.stack([np.cos(PH) * np.sin(TH), np.sin(PH), np.cos(PH) * np.cos(TH)], -1)
    P = fn(D.reshape(-1, 3), TH.reshape(-1), PH.reshape(-1))
    V = P + np.asarray(center)
    F = grid_faces(NV + 1, NU + 1, closed_cols=False)
    weld = np.arange(len(V)).reshape(NV + 1, NU + 1)
    weld[:, NU] = weld[:, 0]
    weld[0, :] = weld[0, 0]
    weld[NV, :] = weld[NV, 0]
    UV = np.stack(np.meshgrid(u, v), -1).reshape(-1, 2)
    p = Part(name, V, F, UV, mat, weld.reshape(-1))
    # drop degenerate triangles at poles
    good = (p.weld[p.F[:, 0]] != p.weld[p.F[:, 1]]) & (p.weld[p.F[:, 1]] != p.weld[p.F[:, 2]]) & (p.weld[p.F[:, 0]] != p.weld[p.F[:, 2]])
    p.F = p.F[good]
    p.attrs["theta"] = TH.reshape(-1); p.attrs["phi"] = PH.reshape(-1)
    p.attrs["row"] = np.repeat(np.arange(NV + 1, dtype=float), NU + 1)
    p.attrs["col"] = np.tile(np.arange(NU + 1, dtype=float), NV + 1)
    return p


def warp(density, N):
    """Non-uniform 0..1 samples whose spacing ~ 1/density(x) (density: callable on 0..1)."""
    x = np.linspace(0, 1, 4001)
    d = density(x)
    cdf = np.concatenate([[0], np.cumsum((d[1:] + d[:-1]) / 2)])
    cdf /= cdf[-1]
    return np.interp(np.linspace(0, 1, N + 1), cdf, x)


def ellipsoid(name, c, r, NU, NV, mat, exp=2.0):
    r = np.asarray(r, float)
    def fn(D, th, ph):
        x, y, z = D[:, 0], D[:, 1], D[:, 2]
        if exp != 2.0:
            e = 2 / exp
            x = np.sign(x) * np.abs(x) ** e; y = np.sign(y) * np.abs(y) ** e; z = np.sign(z) * np.abs(z) ** e
        return np.stack([x, y, z], 1) * r
    p = latlong(name, fn, NU, NV, mat, c)
    p.UV = p.UV * np.array([2 * np.pi * r.mean() / TILE, np.pi * r.mean() / TILE])
    return p


def ring_along(name, C, w, h, M, mat, up=None, closed=True):
    """Tube swept around a CLOSED curve C (K,3). Section is an ellipse: w along the curve's outward normal (in the
    curve plane), h along 'up' (default: curve plane normal). Used for collar, cuffs, knee rings, belt."""
    C = np.asarray(C, float); K = len(C)
    ctr = C.mean(0)
    T = norm(np.roll(C, -1, 0) - np.roll(C, 1, 0))
    if up is None:
        # plane normal
        nrm = np.cross(C[K // 4] - ctr, C[0] - ctr)
        up = norm(nrm)
    up = np.broadcast_to(np.asarray(up, float), (K, 3))
    Nout = norm(np.cross(T, up))
    # make Nout point away from centre
    if np.sum(np.einsum("ij,ij->i", Nout, C - ctr)) < 0:
        Nout = -Nout
    Up = norm(np.cross(Nout, T))
    if np.sum(np.einsum("ij,ij->i", Up, up)) < 0:
        Up = -Up
    a = np.linspace(0, 2 * np.pi, M, endpoint=False)
    w = np.broadcast_to(np.asarray(w, float), (K,)); h = np.broadcast_to(np.asarray(h, float), (K,))
    V = []
    for k in range(K):
        V.append(C[k] + np.outer(w[k] * np.cos(a), Nout[k]) + np.outer(h[k] * np.sin(a), Up[k]))
    V = np.vstack(V)
    # duplicate for seams: simple approach, closed both ways (no UV seam duplication => UV wraps imperfectly)
    Ks = K + 1 if closed else K
    Vg = np.vstack([V.reshape(K, M, 3), V.reshape(K, M, 3)[:1]]) if closed else V.reshape(K, M, 3)
    Vg = np.concatenate([Vg, Vg[:, :1]], 1)  # seam column
    Lc = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(np.vstack([C, C[:1]]), axis=0), axis=1))])
    if not closed:
        Lc = Lc[:K]
    circ = np.pi * (np.mean(w) + np.mean(h))
    UV = np.stack(np.meshgrid(np.linspace(0, circ / TILE, M + 1), Lc / TILE), -1).reshape(-1, 2)
    F = grid_faces(Ks, M + 1)
    weld = np.arange(Ks * (M + 1)).reshape(Ks, M + 1)
    weld[:, M] = weld[:, 0]
    if closed:
        weld[K, :] = weld[0, :]
    p = Part(name, Vg.reshape(-1, 3), F, UV, mat, weld.reshape(-1))
    orient_outward(p, lambda fc: closest_on_curve(fc, C))
    return p


def closest_on_curve(X, C):
    d = np.linalg.norm(X[:, None, :] - C[None, :, :], axis=2)
    return C[np.argmin(d, 1)]


def tube(name, P, r, M, mat, caps=True, ncap=3, up=(0, 0, 1)):
    """Round tube along an open polyline with hemispherical caps."""
    r = np.broadcast_to(np.asarray(r, float), (len(P),))
    p = loft(name, P, r, r, M, mat, N_hint=up, cap0=ncap if caps else 0, cap1=ncap if caps else 0)
    orient_outward(p, lambda fc: closest_on_curve(fc, np.asarray(P, float)))
    return p


def bezier(ctrl, n):
    ctrl = np.asarray(ctrl, float)
    t = np.linspace(0, 1, n)[:, None]
    while len(ctrl) > 1:
        ctrl = np.stack([(1 - t) * ctrl[i] + t * ctrl[i + 1] for i in range(len(ctrl) - 1)], 0) if ctrl.ndim == 2 else \
            np.stack([(1 - t) * ctrl[i] + t * ctrl[i + 1] for i in range(len(ctrl) - 1)], 0)
        ctrl = ctrl if ctrl.ndim == 3 else ctrl
        if ctrl.ndim == 3 and ctrl.shape[0] == 1:
            return ctrl[0]
    return ctrl[0]


def catmull(points, n):
    """Uniform Catmull-Rom through points, n samples total."""
    P = np.asarray(points, float)
    P = np.vstack([2 * P[0] - P[1], P, 2 * P[-1] - P[-2]])
    segs = len(P) - 3
    out = []
    for i in range(n):
        t = i / (n - 1) * segs
        k = min(int(t), segs - 1); u = t - k
        p0, p1, p2, p3 = P[k:k + 4]
        out.append(0.5 * ((2 * p1) + (-p0 + p2) * u + (2 * p0 - 5 * p1 + 4 * p2 - p3) * u * u + (-p0 + 3 * p1 - 3 * p2 + p3) * u ** 3))
    return np.array(out)


def resample(P, n):
    P = np.asarray(P, float)
    L = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))])
    s = np.linspace(0, L[-1], n)
    return np.stack([np.interp(s, L, P[:, i]) for i in range(3)], 1)


def smoothstep(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0, 1)
    return t * t * (3 - 2 * t)
