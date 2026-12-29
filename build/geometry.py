"""Saucer Academy alien: parametric geometry (glTF axes: +x = character's left, +y up, +z forward; metres).

All landmark numbers come from measuring Lewis's A-pose sheets at 1046 px per metre (ground at y=1331 px, centre
line x=512 px); see characters/academy-alien/DESIGN.md. The references are only measured and looked at, never
fed to any generator.
"""
import numpy as np
from lib.mesh import (Part, merge, loft, latlong, warp, ellipsoid, ring_along, tube, catmull, resample, norm,
                      smoothstep, orient_outward, closest_on_curve, grid_faces, TILE)

LODS = {
    "high":   dict(hu=112, hv=84, M=32, Ms=14, ear=18, eye=40, lid=26, ant=12, ring=56),
    "medium": dict(hu=72, hv=56, M=20, Ms=10, ear=12, eye=24, lid=16, ant=8, ring=36),
    "low":    dict(hu=44, hv=34, M=12, Ms=6, ear=8, eye=14, lid=10, ant=6, ring=20),
}

# ---------------------------------------------------------------- landmarks
HEAD_C = np.array([0.0, 0.755, -0.02])
HEAD_R = np.array([0.265, 0.24, 0.25])
PHI_M = np.radians(-12.3)     # mouth line latitude
MOUTH_HALF = 0.050            # closed mouth half width (m)
EYE_PHI = np.radians(10.5)
EYE_THETA = np.radians(28.5)
EYE_R = 0.20                  # eye sphere radius (shallow cap)
EYE_DISC = 0.079              # visible eye-white radius
IRIS_R = 0.060
SUIT = 0.010                  # suit thickness over the body

SK = {  # joint positions
    "hips": (0, 0.245, 0.0), "spine": (0, 0.305, 0.0), "chest": (0, 0.39, 0.0), "neck": (0, 0.505, -0.008),
    "head": (0, 0.56, -0.015), "jaw": (0, 0.722, -0.035),
    "leftShoulder": (0.05, 0.468, 0.0), "leftUpperArm": (0.142, 0.482, 0.0), "leftLowerArm": (0.219, 0.428, 0.004),
    "leftHand": (0.292, 0.376, 0.008),
    "leftUpperLeg": (0.096, 0.238, 0.004), "leftLowerLeg": (0.098, 0.128, 0.008), "leftFoot": (0.10, 0.062, 0.0),
    "leftToes": (0.10, 0.03, 0.085),
}


def sym(name):
    return name.replace("left", "right").replace("Left", "Right").replace("_L", "_R")


def mirror_pts(P):
    P = np.array(P, float).copy(); P[..., 0] *= -1; return P


# ---------------------------------------------------------------- head surface
def head_radius(D):
    D = norm(np.asarray(D, float))
    r = 1.0 / np.sqrt((D[:, 0] / HEAD_R[0]) ** 2 + (D[:, 1] / HEAD_R[1]) ** 2 + (D[:, 2] / HEAD_R[2]) ** 2)
    def bump(dirv, amp, w):
        dv = norm(np.asarray(dirv, float))
        return amp * np.exp(-(1 - D @ dv) / (w * w / 2))
    r = r + bump([0, np.sin(PHI_M - 0.04), np.cos(PHI_M - 0.04)], 0.020, 0.36)       # muzzle
    r = r + bump([0, np.sin(np.radians(-1.5)), np.cos(np.radians(-1.5))], 0.0075, 0.075)  # button nose
    for s in (-1, 1):
        r = r + bump([s * np.sin(0.62) * np.cos(-0.3), np.sin(-0.3), np.cos(0.62) * np.cos(-0.3)], 0.007, 0.34)  # cheeks
    r = r - 0.035 * smoothstep(-0.55, -0.98, D[:, 1])   # soften the underside toward the neck
    return r


def head_point(D):
    D = norm(np.asarray(D, float))
    return HEAD_C + D * head_radius(D)[:, None]


def head_inside(P, margin=0.0):
    d = np.asarray(P, float) - HEAD_C
    L = np.linalg.norm(d, axis=1)
    return L < head_radius(d / np.maximum(L[:, None], 1e-9)) - margin


def head_normal(D, eps=1e-3):
    D = norm(np.asarray(D, float))
    t1 = norm(np.cross(D, [0, 1, 0]) + 1e-9)
    t2 = norm(np.cross(D, t1))
    p0 = head_point(D); p1 = head_point(D + eps * t1); p2 = head_point(D + eps * t2)
    n = norm(np.cross(p1 - p0, p2 - p0))
    n[np.einsum("ij,ij->i", n, D) < 0] *= -1
    return n


def sph(theta, phi):
    return np.array([np.cos(phi) * np.sin(theta), np.sin(phi), np.cos(phi) * np.cos(theta)])


# ---------------------------------------------------------------- head with mouth
def build_head(L):
    NU, NV = L["hu"], L["hv"]
    ud = lambda x: 1 + 2.4 * np.exp(-(((x - 0.5) * 2 * np.pi) / 0.5) ** 2)
    vd = lambda x: 1 + 2.2 * np.exp(-((((x - 0.5) * np.pi) - PHI_M) / 0.16) ** 2) + 0.9 * np.exp(-((((x - 0.5) * np.pi) - EYE_PHI) / 0.3) ** 2)
    u = warp(ud, NU); v = warp(vd, NV)
    th = (u - 0.5) * 2 * np.pi; ph = (v - 0.5) * np.pi
    rm = int(np.argmin(np.abs(ph - PHI_M)))
    ph[rm] = PHI_M  # snap the mouth row
    v[rm] = PHI_M / np.pi + 0.5
    thc = np.arcsin(MOUTH_HALF / (HEAD_R[0] * np.cos(PHI_M)))
    c0 = int(np.argmin(np.abs(th + thc))); c1 = int(np.argmin(np.abs(th - thc)))
    TH, PH = np.meshgrid(th, ph)
    D = np.stack([np.cos(PH) * np.sin(TH), np.sin(PH), np.cos(PH) * np.cos(TH)], -1).reshape(-1, 3)
    V = head_point(D)
    R, C = NV + 1, NU + 1
    idx = lambda r, c: r * C + c
    # resting mouth line: tiny upturn at the corners
    for r in range(R):
        for c in range(C):
            t = th[c] / thc
            fall = np.exp(-((ph[r] - PHI_M) / 0.09) ** 2) * np.exp(-(max(abs(t) - 1, 0) / 0.6) ** 2)
            if abs(th[c]) < thc * 2.2:
                V[idx(r, c), 1] += 0.0035 * min(t * t, 1.4) * fall
    UV = np.stack(np.meshgrid(u, v), -1).reshape(-1, 2)
    weld = np.arange(R * C).reshape(R, C); weld[:, NU] = weld[:, 0]; weld[0, :] = weld[0, 0]; weld[NV, :] = weld[NV, 0]
    weld = weld.reshape(-1)
    V = list(V); UV = list(UV); weld = list(weld)
    side = [0.0] * (R * C); tag = [""] * (R * C)
    # lower-lip duplicates
    low = {}
    for c in range(c0 + 1, c1):
        low[c] = len(V)
        V.append(V[idx(rm, c)].copy()); UV.append(UV[idx(rm, c)].copy()); weld.append(max(weld) + 1)
        side.append(-1.0); tag.append("lip")
    for c in range(c0 + 1, c1):
        side[idx(rm, c)] = 1.0; tag[idx(rm, c)] = "lip"
    tag[idx(rm, c0)] = "corner"; tag[idx(rm, c1)] = "corner"
    F = []
    for r in range(R - 1):
        for c in range(C - 1):
            a, b, d, e = idx(r, c), idx(r, c + 1), idx(r + 1, c), idx(r + 1, c + 1)
            if r + 1 == rm:
                if c in low: d = low[c]
                if c + 1 in low: e = low[c + 1]
            F += [[a, e, b], [a, d, e]]
    # lip tunnel into the mouth
    loop = [idx(rm, c0)] + [idx(rm, c) for c in range(c0 + 1, c1)] + [idx(rm, c1)] + [low[c] for c in range(c1 - 1, c0, -1)]
    loop_side = [0.0] + [1.0] * (c1 - c0 - 1) + [0.0] + [-1.0] * (c1 - c0 - 1)
    depth = [0.0, 0.006, 0.014, 0.026]
    gap = [0.0, 0.0022, 0.0055, 0.009]
    rings = [loop]
    for k in range(1, len(depth)):
        ring = []
        for i, vi in enumerate(loop):
            p = np.array(V[vi], float)
            q = p.copy()
            q[2] -= depth[k]
            q[0] *= (1 - 0.07 * k)
            q[1] += gap[k] * loop_side[i] * (1 - abs(p[0]) / (MOUTH_HALF * 1.15)) ** 0.5 if abs(p[0]) < MOUTH_HALF * 1.15 else 0
            ring.append(len(V)); V.append(q); UV.append(np.array(UV[vi], float)); weld.append(max(weld) + 1)
            side.append(loop_side[i] if loop_side[i] != 0 else 0.0); tag.append("tunnel%d" % k)
        rings.append(ring)
    nloop = len(loop)
    tf = []
    for k in range(1, len(rings)):
        for i in range(nloop):
            a, b = rings[k - 1][i], rings[k - 1][(i + 1) % nloop]
            d, e = rings[k][i], rings[k][(i + 1) % nloop]
            tf += [[a, b, e], [a, e, d]]
    V = np.array(V); UV = np.array(UV)
    # orient tunnel so it faces the mouth interior: an upper-lip tunnel face should face down
    t0 = np.array(tf[2]); fn = np.cross(V[t0[1]] - V[t0[0]], V[t0[2]] - V[t0[0]])
    tf = np.array(tf)
    if fn[1] > 0:
        tf = tf[:, ::-1]
    F = np.array(F)
    mats = ["head"] * len(F) + ["mouth"] * len(tf)
    p = Part("head", V, np.vstack([F, tf]), UV, np.array(mats, dtype=object), np.array(weld))
    # drop pole degenerates
    w = p.weld
    good = (w[p.F[:, 0]] != w[p.F[:, 1]]) & (w[p.F[:, 1]] != w[p.F[:, 2]]) & (w[p.F[:, 0]] != w[p.F[:, 2]])
    p.F = p.F[good]; p.mat = p.mat[good]
    p.side = np.array(side); p.tag = np.array(tag, dtype=object)
    # side for the rest of the head skin: below the mouth line in front = jaw side
    dd = norm(V - HEAD_C)
    below = (dd[:, 1] < np.sin(PHI_M)) & (p.side == 0) & np.array([not t.startswith("tunnel") for t in p.tag])
    p.side[below] = -1.0
    p.side[(p.side == 0) & np.array([t == "" for t in p.tag])] = 1.0
    p.UV1 = tile_uv_sphere(V)
    p.attrs["mouth_row"] = np.zeros(len(V))
    info = dict(rm=rm, c0=c0, c1=c1, thc=thc, mouth_y=float(head_point([sph(0, PHI_M)])[0, 1]),
                mouth_z=float(head_point([sph(0, PHI_M)])[0, 2]))
    return p, info


def tile_uv_sphere(V):
    d = norm(V - HEAD_C)
    th = np.arctan2(d[:, 0], d[:, 2]); ph = np.arcsin(np.clip(d[:, 1], -1, 1))
    return np.stack([th * 0.25 / TILE, ph * 0.25 / TILE], 1) * 1.0


# ---------------------------------------------------------------- ears
def build_ear(L, side=1):
    n = L["ear"]
    base = np.array([0.205, 0.705, -0.045]); mid = np.array([0.30, 0.742, -0.062]); tip = np.array([0.362, 0.785, -0.085])
    P = catmull([base, (base + mid) / 2 + [0, -0.004, 0], mid, tip], n)
    K = len(P)
    s = np.linspace(0, 1, K)
    w = 0.060 * (1 - s ** 1.6) + 0.002          # blade half-width
    th = 0.017 * (1 - s) + 0.003                 # half-thickness
    blade_n = norm(np.array([0.55, 0.0, 0.83]))   # bowl faces out and forward
    T = norm(np.gradient(P, axis=0))
    Wd = norm(np.cross(blade_n, T))
    Nb = norm(np.cross(T, Wd))
    M = max(8, n)
    a = np.linspace(0, 2 * np.pi, M, endpoint=False)
    V = []; mat_v = []
    for k in range(K):
        bowl = 0.016 * np.sin(np.pi * min(s[k] / 0.85, 1.0)) ** 0.8
        for ai in a:
            ca, sa = np.cos(ai), np.sin(ai)
            y = th[k] * sa
            if sa > 0:  # front: dish inward
                y = th[k] * sa - bowl * (1 - ca * ca) ** 1.2
            x = w[k] * ca
            V.append(P[k] + x * Wd[k] + y * Nb[k])
            mat_v.append(sa > 0.15 and abs(ca) < 0.8 and 0.08 < s[k] < 0.9)
    V = np.array(V); mat_v = np.array(mat_v)
    # close the tip
    tipi = len(V); V = np.vstack([V, P[-1] + T[-1] * 0.004])
    F = list(grid_faces(K, M, closed_cols=True))
    for c in range(M):
        F.append([(K - 1) * M + c, (K - 1) * M + (c + 1) % M, tipi])
    F = np.array(F)
    fm = np.array(["innerear" if mat_v[f].sum() >= 2 else "skin" for f in F[:, :3]], dtype=object)
    UV = np.stack([np.tile(a / (2 * np.pi), K).tolist() + [0.5], np.repeat(s, M).tolist() + [1.0]], 1) * [0.4 / TILE, 0.2 / TILE]
    p = Part("ear", V, F, UV, fm)
    orient_outward(p, lambda fc: closest_on_curve(fc, P))
    p.attrs["s"] = np.append(np.repeat(s, M), 1.0)
    p.tag[:] = "ear"
    p.side[:] = 1.0
    if side < 0:
        p.V[:, 0] *= -1; p.flip()
    p.UV1 = p.UV.copy()
    return p, P if side > 0 else mirror_pts(P)


# ---------------------------------------------------------------- eyes
def eye_frame(side):
    E = head_point([sph(side * EYE_THETA, EYE_PHI)])[0]
    n = head_normal([sph(side * EYE_THETA, EYE_PHI)])[0]
    f = norm(0.72 * n + 0.28 * np.array([0, 0, 1.0]))
    s_ = norm(np.cross([0, 1.0, 0], f))  # points to character's left (+x) when f ~ +z
    u_ = norm(np.cross(f, s_))
    # depth so the sphere meets the head in a circle of radius EYE_DISC
    best = None
    for d in np.linspace(EYE_R - 0.06, EYE_R + 0.01, 141):
        O = E - f * d
        ang = np.arcsin(min(EYE_DISC / EYE_R, 0.99))
        dirs = [np.cos(ang) * f + np.sin(ang) * (np.cos(t) * s_ + np.sin(t) * u_) for t in np.linspace(0, 2 * np.pi, 24, endpoint=False)]
        pts = O + EYE_R * np.array(dirs)
        ins = head_inside(pts).mean()
        if best is None or abs(ins - 0.5) < abs(best[1] - 0.5):
            best = (d, ins)
    O = E - f * best[0]
    return dict(E=E, f=f, s=s_, u=u_, O=O)


def eye_dir(fr, w, p):
    """Direction from eye centre for yaw w (toward s) and pitch p (toward u)."""
    return (np.cos(p) * np.cos(w))[..., None] * fr["f"] + (np.cos(p) * np.sin(w))[..., None] * fr["s"] + np.sin(p)[..., None] * fr["u"]


def opening_edge(fr, ws, upper=True):
    """Pitch of the eye opening boundary (sphere meets head skin) for each yaw."""
    out = []
    for w in ws:
        ps = np.linspace(0, 1.2, 241) * (1 if upper else -1)
        pts = fr["O"] + EYE_R * eye_dir(fr, np.full_like(ps, w), ps)
        ins = head_inside(pts)
        k = np.argmax(ins) if ins.any() else len(ps) - 1
        out.append(ps[k])
    return np.array(out)


def build_eye(L, side):
    fr = eye_frame(side)
    n = L["eye"]
    # sclera cap (polar angle up to 52 deg) as a lat-long patch around f
    pol = np.linspace(0, np.radians(52), n // 2 + 1); az = np.linspace(0, 2 * np.pi, n + 1)
    PO, AZ = np.meshgrid(pol, az, indexing="ij")
    dirs = np.cos(PO)[..., None] * fr["f"] + np.sin(PO)[..., None] * (np.cos(AZ)[..., None] * fr["s"] + np.sin(AZ)[..., None] * fr["u"])
    V = fr["O"] + EYE_R * dirs.reshape(-1, 3)
    F = grid_faces(len(pol), len(az), flip=True)
    weld = np.arange(len(V)).reshape(len(pol), len(az)); weld[:, -1] = weld[:, 0]; weld[0, :] = weld[0, 0]
    UV = np.stack([AZ.reshape(-1) / (2 * np.pi), PO.reshape(-1)], 1)
    scl = Part("sclera", V, F, UV, "sclera", weld.reshape(-1))
    orient_outward(scl, lambda fc: np.broadcast_to(fr["O"], fc.shape))
    good = (scl.weld[scl.F[:, 0]] != scl.weld[scl.F[:, 1]]) & (scl.weld[scl.F[:, 1]] != scl.weld[scl.F[:, 2]]) & (scl.weld[scl.F[:, 0]] != scl.weld[scl.F[:, 2]])
    scl.F = scl.F[good]; scl.mat = scl.mat[good]
    # iris patch (alpha texture), cornea dome
    bi = np.arcsin(IRIS_R / EYE_R)
    def cap(name, rad, ang_max, mat, bulge=0.0, nr=None):
        nr = nr or max(4, n // 4)
        pol = np.linspace(0, ang_max, nr + 1); az = np.linspace(0, 2 * np.pi, n + 1)
        PO, AZ = np.meshgrid(pol, az, indexing="ij")
        dirs = np.cos(PO)[..., None] * fr["f"] + np.sin(PO)[..., None] * (np.cos(AZ)[..., None] * fr["s"] + np.sin(AZ)[..., None] * fr["u"])
        rr = rad + bulge * np.cos(np.pi / 2 * PO / ang_max) ** 2
        V = fr["O"] + rr[..., None] * dirs
        V = V.reshape(-1, 3)
        F = grid_faces(len(pol), len(az), flip=True)
        weld = np.arange(len(V)).reshape(len(pol), len(az)); weld[:, -1] = weld[:, 0]; weld[0, :] = weld[0, 0]
        # front projection UV, image x -> s (to viewer's right is -s for the left eye... keep image upright)
        loc = V - fr["O"]
        uu = 0.5 + (loc @ (-fr["s"] if side > 0 else -fr["s"])) / (2 * EYE_R * np.sin(ang_max)) * 1.0
        vv = 0.5 + (loc @ fr["u"]) / (2 * EYE_R * np.sin(ang_max))
        p = Part(name, V, F, np.stack([uu, 1 - vv], 1), mat, weld.reshape(-1))
        orient_outward(p, lambda fc: np.broadcast_to(fr["O"], fc.shape))
        good = (p.weld[p.F[:, 0]] != p.weld[p.F[:, 1]]) & (p.weld[p.F[:, 1]] != p.weld[p.F[:, 2]]) & (p.weld[p.F[:, 0]] != p.weld[p.F[:, 2]])
        p.F = p.F[good]; p.mat = p.mat[good]
        return p
    iris = cap("iris", EYE_R + 0.0012, bi, "iris")
    cornea = cap("cornea", EYE_R + 0.0016, bi * 1.12, "cornea", bulge=0.0045)
    eye = merge("eye", [scl, iris, cornea])
    eye.side[:] = 1.0; eye.tag[:] = "eye"
    eye.attrs["eyeside"] = np.full(eye.n, float(side))
    return eye, fr


def build_highlights(L, fr, side):
    parts = []
    for (w, p, r) in [(-0.16, 0.20, 0.017), (0.15, -0.13, 0.0075)]:
        d = eye_dir(fr, np.array(w * side * 1.0), np.array(p))
        c = fr["O"] + (EYE_R + 0.0075) * d
        t1 = norm(np.cross(d, fr["u"])); t2 = norm(np.cross(t1, d))
        M = max(8, L["eye"] // 2)
        a = np.linspace(0, 2 * np.pi, M, endpoint=False)
        V = np.vstack([c, c + r * (np.outer(np.cos(a), t1) + np.outer(np.sin(a), t2)) - 0.0012 * d])
        F = np.array([[0, 1 + (i + 1) % M, 1 + i] for i in range(M)])
        q = Part("hl", V, F, np.zeros((len(V), 2)) + 0.5, "highlight")
        orient_outward(q, lambda fc: np.broadcast_to(fr["O"], fc.shape))
        parts.append(q)
    h = merge("highlights", parts); h.side[:] = 1.0; h.tag[:] = "highlight"
    h.attrs["eyeside"] = np.full(h.n, float(side))
    return h


LID_OFF = 0.0035
RIM = [(0.0, 0.0, 0.0), (0.016, 0.0055, 1), (0.04, 0.0068, 1), (0.068, 0.0045, 1), (0.10, 0.0018, 0)]  # (pitch offset rad, radial lift, lash)


def lid_rows(fr, ws, edge, top, upper, thick):
    """Pitch and radius for each lid row (rows from the edge to the top)."""
    rows = []
    sgn = 1 if upper else -1
    for (dp, lift, lash) in (RIM if upper else [(0, 0, 0), (0.02, 0.0025, 0), (0.05, 0.0015, 0)]):
        rows.append((edge + sgn * dp * thick, LID_OFF + lift * thick, lash))
    last = rows[-1][0]
    nrest = 6
    for i in range(1, nrest + 1):
        t = i / nrest
        rows.append((last + (top - last) * t, LID_OFF + 0.0015 * (1 - t), 0))
    return rows


def build_lids(L, fr, side):
    nw = L["lid"]
    ws = np.linspace(-1, 1, nw + 1)
    b_up = opening_edge(fr, [0.0], True)[0]
    wmax = 1.35 * abs(b_up)
    ws = ws * wmax
    eu = opening_edge(fr, ws, True); el = opening_edge(fr, ws, False)
    # rest edges follow the opening; keep them smooth and slightly inside it
    eu = np.maximum(eu, -0.02); el = np.minimum(el, 0.02)
    lash_w = 1.0 - 0.45 * np.abs(ws / wmax) ** 1.5
    parts = []
    for upper in (True, False):
        edge = eu if upper else el
        top = (abs(b_up) + np.radians(26)) if upper else -(abs(b_up) + np.radians(22))
        # closed edge (blink): both lids meet a little below the centre
        bo = np.clip(1 - (ws / (wmax / 1.35)) ** 2, 0, 1) ** 0.5
        close = -0.22 * abs(b_up) * bo
        V = []; Vc = []; lash = []; rowt = []
        rowsets = [lid_rows(fr, None, edge[i], top, upper, lash_w[i] if upper else 1.0) for i in range(len(ws))]
        rowsetc = [lid_rows(fr, None, close[i] - (0.0 if upper else 0.012), top, upper, lash_w[i] if upper else 1.0) for i in range(len(ws))]
        NR = len(rowsets[0])
        for r in range(NR):
            for i, w in enumerate(ws):
                p, rad, la = rowsets[i][r]
                pc, radc, _ = rowsetc[i][r]
                t = r / (NR - 1)
                V.append(fr["O"] + (EYE_R + rad) * eye_dir(fr, np.array(w), np.array(p)))
                # closed: lifted off the eye so linear blending never sinks into it
                lift = (0.0105 if upper else 0.006) * (1 - t) ** 1.5 * bo[i]
                Vc.append(fr["O"] + (EYE_R + radc + lift) * eye_dir(fr, np.array(w), np.array(pc)))
                lash.append(la); rowt.append(t)
        V = np.array(V); Vc = np.array(Vc)
        F = grid_faces(NR, len(ws))
        lash = np.array(lash)
        fm = np.array(["lash" if lash[f].sum() >= 2 else "skin" for f in F], dtype=object)
        UV = np.stack([np.tile(ws, NR) * 0.1 / TILE, np.repeat(np.arange(NR), len(ws)) * 0.004 / TILE], 1)
        q = Part("lid_up" if upper else "lid_lo", V, F, UV, fm)
        orient_outward(q, lambda fc: np.broadcast_to(fr["O"], fc.shape))
        q.attrs["closed"] = Vc  # stored as (n,3) via attrs trick below
        q.attrs["rowt"] = np.array(rowt)
        q.attrs["upper"] = np.full(len(V), 1.0 if upper else 0.0)
        q.attrs["eyeside"] = np.full(len(V), float(side))
        q.side[:] = 1.0; q.tag[:] = "lid"
        q.UV1 = q.UV.copy()
        parts.append(q)
    return parts


# ---------------------------------------------------------------- brows
def build_brow(L, side):
    n = max(6, L["Ms"])
    pts = []
    for t in np.linspace(-1, 1, n):
        th = side * (np.radians(25.5) + t * np.radians(9.5))
        ph = np.radians(52.0) + np.radians(3.0) * (1 - t * t) - np.radians(2.2) * t * side * side * (1 if t > 0 else 0.3)
        pts.append(head_point([sph(th, ph)])[0])
    pts = np.array(pts)
    nrm = head_normal(pts - HEAD_C)
    s = np.linspace(-1, 1, n)
    wdt = 0.0085 * (1 - 0.45 * np.abs(s) ** 2.5)
    hgt = 0.0045 * (1 - 0.3 * np.abs(s) ** 2)
    P = pts + nrm * 0.0012
    M = max(8, L["Ms"])
    T = norm(np.gradient(P, axis=0))
    Bn = norm(np.cross(nrm, T))
    a = np.linspace(0, 2 * np.pi, M, endpoint=False)
    V = []
    for k in range(n):
        for ai in a:
            V.append(P[k] + wdt[k] * np.cos(ai) * Bn[k] + hgt[k] * max(np.sin(ai), -0.2) * nrm[k])
    V = np.array(V)
    F = list(grid_faces(n, M, closed_cols=True))
    c0 = len(V); c1 = len(V) + 1
    V = np.vstack([V, P[0] - T[0] * 0.006, P[-1] + T[-1] * 0.006])
    for c in range(M):
        F.append([c0, (c + 1) % M, c]); F.append([c1, (n - 1) * M + c, (n - 1) * M + (c + 1) % M])
    p = Part("brow", V, np.array(F), np.zeros((len(V), 2)), "brow")
    orient_outward(p, lambda fc: closest_on_curve(fc, P))
    p.side[:] = 1.0; p.tag[:] = "brow"
    p.attrs["eyeside"] = np.full(p.n, float(side))
    return p


# ---------------------------------------------------------------- mouth interior
def build_mouth(L, info):
    my, mz = info["mouth_y"], info["mouth_z"]
    M = L["Ms"] * 2
    # cavity: inward-facing bag behind the lips, clamped inside the head skin
    cav = ellipsoid("cavity", (0, my - 0.012, mz - 0.062), (0.075, 0.048, 0.058), M, M // 2 + 2, "mouth")
    cav.flip()
    for it in range(30):
        bad = ~head_inside(cav.V, 0.006)
        if not bad.any():
            break
        c = np.array([0, my - 0.012, mz - 0.062])
        cav.V[bad] = c + (cav.V[bad] - c) * 0.97
    cav.side = np.where(cav.V[:, 1] < my - 0.004, -1.0, 1.0)
    cav.tag[:] = "cavity"
    # upper teeth: a rounded arc bar just behind the upper lip
    n = max(8, L["Ms"] + 2)
    tt = np.linspace(-1, 1, n)
    hw = MOUTH_HALF * 0.78
    arc = np.stack([tt * hw, np.full(n, my + 0.0035), mz - 0.017 - 0.024 * tt ** 2], 1)
    teeth = loft("teeth", arc, 0.0065, 0.0035, max(8, L["Ms"]), "tooth", N_hint=(0, 1, 0), exp=3.0, cap0=2, cap1=2)
    orient_outward(teeth, lambda fc: closest_on_curve(fc, arc))
    teeth.side[:] = 1.0; teeth.tag[:] = "teeth"
    # tongue: soft blob resting on the floor of the mouth, tip near the lower lip
    tg = ellipsoid("tongue", (0, my - 0.021, mz - 0.044), (0.036, 0.011, 0.034), max(12, M), max(8, M // 2), "tongue")
    v = tg.V - np.array([0, my - 0.021, mz - 0.044])
    tg.V[:, 1] += -0.004 * (v[:, 0] / 0.036) ** 2 + 0.003 * (v[:, 2] / 0.034)   # cupped and tipped up
    tg.V[:, 1] -= 0.0025 * np.exp(-(v[:, 0] / 0.006) ** 2) * (v[:, 1] > 0)     # median groove
    tg.side[:] = -1.0; tg.tag[:] = "tongue"
    for part in (cav, teeth, tg):
        part.UV1 = part.UV.copy()
    return cav, teeth, tg


# ---------------------------------------------------------------- antennae
def antenna_path(side=1):
    pts = np.array([[0.090, 0.958, -0.032], [0.100, 0.995, -0.032], [0.115, 1.045, -0.034], [0.142, 1.088, -0.036],
                    [0.178, 1.113, -0.038], [0.200, 1.118, -0.04]])
    if side < 0:
        pts = mirror_pts(pts)
    return pts


ANT_BALL = (np.array([0.212, 1.118, -0.04]), 0.038)


def build_antenna(L, side):
    P = catmull(antenna_path(side), L["ant"] + 4)
    K = len(P); s = np.linspace(0, 1, K)
    r = 0.0165 - 0.0045 * s
    stem = loft("stem", P, r, r, L["Ms"], "skin", N_hint=(0, 0, 1), cap0=0, cap1=0)
    orient_outward(stem, lambda fc: closest_on_curve(fc, P))
    stem.attrs["s"] = stem.attrs["k"] / (K - 1)
    c, rb = ANT_BALL
    c = c.copy(); c[0] *= side
    ball = ellipsoid("ball", c, (rb, rb, rb), L["Ms"] + 4, L["Ms"] // 2 + 4, "skin")
    ball.attrs["s"] = np.full(ball.n, 1.0)
    a = merge("antenna", [stem, ball])
    a.side[:] = 1.0; a.tag[:] = "antenna"
    a.UV1 = a.UV.copy()
    return a, P


# ---------------------------------------------------------------- body (lofts); suit = same lofts + SUIT
TORSO = [  # y, half-width, half-depth, z-centre
    (0.165, 0.060, 0.050, 0.006), (0.185, 0.135, 0.105, 0.008), (0.215, 0.163, 0.127, 0.010), (0.26, 0.173, 0.138, 0.012),
    (0.31, 0.176, 0.145, 0.016), (0.36, 0.172, 0.143, 0.016), (0.41, 0.161, 0.134, 0.012), (0.455, 0.146, 0.123, 0.006),
    (0.49, 0.124, 0.108, 0.0), (0.518, 0.092, 0.084, -0.006), (0.545, 0.066, 0.062, -0.01), (0.60, 0.058, 0.056, -0.014),
]


def torso_section(y):
    T = np.array(TORSO)
    return np.interp(y, T[:, 0], T[:, 1]), np.interp(y, T[:, 0], T[:, 2]), np.interp(y, T[:, 0], T[:, 3])


def torso_point(y, ang, extra=0.0, e=2.4):
    """Point on the (suit) torso surface at height y and angle ang (0 = +x, pi/2 = +z front)."""
    rx, rz, cz = torso_section(y)
    c, s = np.cos(ang), np.sin(ang)
    cx = np.sign(c) * np.abs(c) ** (2 / e); sz = np.sign(s) * np.abs(s) ** (2 / e)
    return np.stack([(rx + extra) * cx, np.broadcast_to(y, np.shape(cx)), cz + (rz + extra) * sz], -1)


def build_torso(L, extra, name, mat):
    T = np.array(TORSO)
    ys = np.interp(np.linspace(0, 1, 14 + (6 if L["M"] > 20 else 0)), np.linspace(0, 1, len(T)), T[:, 0])
    P = np.stack([np.zeros_like(ys), ys, np.array([torso_section(y)[2] for y in ys])], 1)
    rx = np.array([torso_section(y)[0] for y in ys]) + extra
    rz = np.array([torso_section(y)[1] for y in ys]) + extra
    p = loft(name, P, rx, rz, L["M"], mat, N_hint=(1, 0, 0), exp=2.4, cap0=3, cap_round=0.6)
    orient_outward(p, lambda fc: np.stack([np.zeros(len(fc)), fc[:, 1], np.zeros(len(fc))], 1))
    p.attrs["region"] = np.zeros(p.n)
    return p


ARM_PTS = np.array([[0.085, 0.488, 0.0], [0.142, 0.482, 0.0], [0.219, 0.428, 0.004], [0.282, 0.381, 0.008], [0.300, 0.369, 0.008]])
ARM_R = np.array([0.050, 0.046, 0.041, 0.037, 0.034])


def build_arm(L, extra, name, mat, side=1, sleeve=True):
    P = resample(catmull(ARM_PTS, 30), 10 + (6 if L["M"] > 20 else 0))
    t = np.linspace(0, 1, len(P))
    r = np.interp(t, np.linspace(0, 1, len(ARM_R)), ARM_R) + extra
    p = loft(name, P, r, r * 0.95, L["M"], mat, N_hint=(0, 0, 1), cap0=2, cap1=0 if sleeve else 2)
    orient_outward(p, lambda fc: closest_on_curve(fc, P))
    p.attrs["region"] = np.ones(p.n)
    if side < 0:
        p.V[:, 0] *= -1; p.flip()
    return p, P if side > 0 else mirror_pts(P)


LEG_PTS = np.array([[0.094, 0.27, 0.004], [0.096, 0.238, 0.004], [0.098, 0.128, 0.008], [0.10, 0.075, 0.006], [0.10, 0.05, 0.004]])


def build_leg(L, extra, name, mat, side=1):
    P = resample(LEG_PTS, 9 + (5 if L["M"] > 20 else 0))
    t = np.linspace(0, 1, len(P))
    r = (0.079 - 0.006 * t) + extra
    p = loft(name, P, r, r * 0.98, L["M"], mat, N_hint=(0, 0, 1), cap1=2)
    orient_outward(p, lambda fc: closest_on_curve(fc, P))
    p.attrs["region"] = np.full(p.n, 2.0)
    if side < 0:
        p.V[:, 0] *= -1; p.flip()
    return p, P if side > 0 else mirror_pts(P)


BOOT = [  # y, half-width, half-length, z-centre
    (0.000, 0.084, 0.108, 0.010), (0.010, 0.097, 0.121, 0.010), (0.032, 0.099, 0.122, 0.010), (0.052, 0.095, 0.112, 0.004),
    (0.070, 0.089, 0.094, -0.004), (0.085, 0.086, 0.087, -0.006), (0.100, 0.085, 0.085, -0.004),
]


def build_boot(L, side=1):
    B = np.array(BOOT)
    ys = np.interp(np.linspace(0, 1, 9 + (4 if L["M"] > 20 else 0)), np.linspace(0, 1, len(B)), B[:, 0])
    P = np.stack([np.full_like(ys, 0.10), ys, np.interp(ys, B[:, 0], B[:, 3])], 1)
    rx = np.interp(ys, B[:, 0], B[:, 1]); rz = np.interp(ys, B[:, 0], B[:, 2])
    def ring_fn(kk, a, ri, nr):  # toe fuller than heel
        s = np.sin(a)
        return np.ones_like(a), np.where(s > 0, 1.0, 0.86) * np.ones_like(a)
    p = loft("boot", P, rx, rz, L["M"], "boot", N_hint=(1, 0, 0), exp=2.3, cap0=3, cap_round=0.12, ring_fn=ring_fn)
    p.V[:, 1] = np.maximum(p.V[:, 1], 0.0)
    orient_outward(p, lambda fc: np.stack([np.full(len(fc), 0.10), np.clip(fc[:, 1], 0.02, 0.09), np.zeros(len(fc))], 1))
    fy = p.V[p.F].mean(1)[:, 1]
    p.mat = np.where(fy < 0.0075, "sole", "boot").astype(object)
    p.attrs["region"] = np.full(p.n, 3.0)
    if side < 0:
        p.V[:, 0] *= -1; p.flip()
    return p


HAND = dict(wrist=np.array([0.293, 0.374, 0.008]), palm=np.array([0.338, 0.356, 0.012]))


def hand_axes():
    x = norm(np.array([0.93, -0.33, 0.0]))     # along the hand, out from the wrist
    z = np.array([0, 0, 1.0])                   # palm faces forward
    y = norm(np.cross(z, x))                    # thumb side (up)
    return x, y, z


FINGERS = {  # name: (base offset along x, along y, length, radius, angle deg in palm plane)
    "Index": (0.030, 0.019, 0.046, 0.0135, 4), "Middle": (0.033, 0.000, 0.050, 0.0138, -4), "Little": (0.028, -0.019, 0.041, 0.0128, -13),
}
THUMB = (0.004, 0.026, 0.040, 0.0135, 62)


def finger_path(name, side=1):
    x, y, z = hand_axes()
    bx, by, ln, r, ang = THUMB if name == "Thumb" else FINGERS[name]
    a = np.radians(ang)
    d = np.cos(a) * x + np.sin(a) * y
    b = HAND["palm"] + bx * x + by * y
    pts = np.array([b - d * 0.012, b + d * ln * 0.45, b + d * ln])
    if name != "Thumb":
        pts[2] -= z * 0.006 * 0  # straight, relaxed
    return pts if side > 0 else mirror_pts(pts), r


def build_hand(L, side=1):
    x, y, z = hand_axes()
    n = L["Ms"] + 4
    palm = ellipsoid("palm", (0, 0, 0), (0.040, 0.036, 0.019), n, n // 2 + 2, "skin")
    R = np.stack([x, y, z], 1)
    palm.V = palm.V @ R.T + HAND["palm"]
    parts = [palm]
    palm.attrs["finger"] = np.zeros(palm.n); palm.attrs["s"] = np.zeros(palm.n)
    for i, nm in enumerate(["Thumb", "Index", "Middle", "Little"]):
        P, r = finger_path(nm, 1)
        Pp = catmull(P, 6)
        tb = tube("f_" + nm, Pp, np.linspace(r, r * 0.92, len(Pp)), L["Ms"], "skin", ncap=3)
        tb.attrs["finger"] = np.full(tb.n, float(i + 1))
        # parameter along the finger for weights
        d = norm(P[-1] - P[0]); s = ((tb.V - P[0]) @ d) / np.linalg.norm(P[-1] - P[0])
        tb.attrs["s"] = s
        parts.append(tb)
    h = merge("hand", parts)
    h.attrs["region"] = np.full(h.n, 4.0)
    if side < 0:
        h.V[:, 0] *= -1; h.flip()
    return h


# ---------------------------------------------------------------- suit trim
def build_collar(L):
    a = np.linspace(0, 2 * np.pi, L["ring"], endpoint=False)
    C = np.stack([0.148 * np.cos(a), np.full_like(a, 0.538) - 0.006 * np.sin(a), -0.006 + 0.138 * np.sin(a)], 1)
    p = ring_along("collar", C, 0.019, 0.021, L["Ms"], "trim", up=(0, 1, 0))
    return p


def build_belt(L):
    a = np.linspace(0, 2 * np.pi, L["ring"], endpoint=False)
    C = torso_point(0.336, a, SUIT + 0.006)
    belt = ring_along("belt", C, 0.009, 0.019, L["Ms"], "trim", up=(0, 1, 0))
    # buckle: gold ring + glowing centre facing forward
    front = torso_point(0.336, np.pi / 2, SUIT + 0.016)
    ca = np.linspace(0, 2 * np.pi, L["ring"] // 2, endpoint=False)
    Cr = front + np.stack([0.034 * np.cos(ca), 0.034 * np.sin(ca), np.zeros_like(ca)], 1)
    ring = ring_along("buckle_ring", Cr, 0.008, 0.0085, L["Ms"], "gold", up=(0, 0, 1))
    disc = ellipsoid("buckle_disc", front + [0, 0, -0.004], (0.027, 0.027, 0.011), L["Ms"] + 6, L["Ms"] // 2 + 4, "beacon")
    return belt, merge("buckle", [ring, disc])


def build_emblem(L):
    y = 0.462
    front = torso_point(y, np.pi / 2, SUIT + 0.006)
    ca = np.linspace(0, 2 * np.pi, L["ring"] // 2, endpoint=False)
    tilt = norm(np.array([0, 0.25, 1.0]))  # chest leans back a little
    u = np.array([1.0, 0, 0]); v = norm(np.cross(tilt, u))
    Cr = front + 0.034 * (np.outer(np.cos(ca), u) + np.outer(np.sin(ca), v))
    ring = ring_along("emblem_ring", Cr, 0.0085, 0.009, L["Ms"], "trim", up=tilt)
    disc = ellipsoid("emblem_disc", (0, 0, 0), (0.028, 0.028, 0.008), L["Ms"] + 6, L["Ms"] // 2 + 4, "boot")
    R = np.stack([u, v, tilt], 1)
    disc.V = disc.V @ R.T + front - tilt * 0.002
    return merge("emblem", [ring, disc])


def build_cuff(L, side=1):
    P = resample(catmull(ARM_PTS, 30), 40)
    k = 33
    c = P[k]; t = norm(P[k + 1] - P[k - 1])
    u = norm(np.cross(t, [0, 0, 1.0])); v = norm(np.cross(t, u))
    a = np.linspace(0, 2 * np.pi, L["ring"] // 2, endpoint=False)
    rr = 0.037 + SUIT + 0.006
    C = c + rr * (np.outer(np.cos(a), u) + np.outer(np.sin(a), v))
    p = ring_along("cuff", C, 0.0095, 0.0135, L["Ms"], "trim", up=t)
    if side < 0:
        p.V[:, 0] *= -1; p.flip()
    return p


def build_knee(L, side=1):
    a = np.linspace(0, 2 * np.pi, L["ring"] // 2, endpoint=False)
    c = np.array([0.099, 0.114, 0.006])
    rr = 0.0765 + SUIT + 0.004
    C = c + np.stack([rr * np.cos(a), np.zeros_like(a), rr * np.sin(a)], 1)
    p = ring_along("knee", C, 0.012, 0.0165, L["Ms"], "trim", up=(0, 1, 0))
    if side < 0:
        p.V[:, 0] *= -1; p.flip()
    return p


def suit_surface_point(p, extra):
    """Project a point roughly onto the suit torso surface (radially from the torso axis at its height)."""
    y = p[1]
    rx, rz, cz = torso_section(y)
    ang = np.arctan2((p[2] - cz) / (rz + extra), p[0] / (rx + extra))
    return torso_point(y, ang, extra)


def build_piping(L):
    parts = []
    ex = SUIT + 0.002
    for s in (1, -1):
        # chest curves: from under the collar, bowing out, into the belt
        ctrl = [(s * 0.105, 0.47), (s * 0.118, 0.425), (s * 0.110, 0.385), (s * 0.088, 0.352)]
        pts = []
        for (x, y) in ctrl:
            rx, rz, cz = torso_section(y)
            ang = np.arccos(np.clip(x / (rx + ex), -1, 1))
            pts.append(torso_point(y, ang, ex))
        P = catmull(pts, 3 * L["ant"])
        P = np.array([suit_surface_point(q, ex) for q in P])
        parts.append(tube("pipe_chest", P, 0.0048, max(6, L["Ms"] // 2), "trim", ncap=2))
        # lower V: from the belt's side down and in toward the crotch
        ctrl = [(s * 0.158, 0.318), (s * 0.120, 0.272), (s * 0.072, 0.235), (s * 0.030, 0.205)]
        pts = []
        for (x, y) in ctrl:
            rx, rz, cz = torso_section(y)
            ang = np.arccos(np.clip(x / (rx + ex), -1, 1))
            pts.append(torso_point(y, ang, ex))
        P = catmull(pts, 3 * L["ant"])
        P = np.array([suit_surface_point(q, ex) for q in P])
        parts.append(tube("pipe_hip", P, 0.0048, max(6, L["Ms"] // 2), "trim", ncap=2))
        # armhole ring around the sleeve root
        A = resample(catmull(ARM_PTS, 30), 40)
        k = 5
        c = A[k]; t = norm(A[k + 1] - A[k - 1])
        u = norm(np.cross(t, [0, 0, 1.0])); v = norm(np.cross(t, u))
        a = np.linspace(0, 2 * np.pi, L["ring"] // 2, endpoint=False)
        r0 = 0.0465 + SUIT + 0.003
        C = c + r0 * (np.outer(np.cos(a), u) + np.outer(np.sin(a), v))
        ring = ring_along("armhole", C, 0.0045, 0.0055, max(6, L["Ms"] // 2), "trim", up=t)
        if s < 0:
            ring.V[:, 0] *= -1; ring.flip()
        parts.append(ring)
    return merge("piping", parts)
