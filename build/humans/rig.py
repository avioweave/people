"""Skeleton for the shared human body: VRM 1.0 humanoid joints + soft-tissue jiggle joints.

Every joint is a fixed linear combination of body vertices (a "joint regressor", chosen once on the base body with
all sliders at 0). Shape keys are linear, so each slider moves each joint by a fixed offset: the build stores those
per-shape-key joint offsets in the GLB and the runtime fits the skeleton to any slider mix with one multiply-add per
joint (see src/humans.js `_fitSkeleton`).
"""
import heapq
import numpy as np

# name, parent. Order = skin joint order. Left = character's left = +X; the character faces +Z.
TORSO = [('root', None), ('hips', 'root'), ('spine', 'hips'), ('chest', 'spine'), ('upperChest', 'chest'),
         ('neck', 'upperChest'), ('head', 'neck'), ('leftEye', 'head'), ('rightEye', 'head')]
FINGERS = ['Thumb', 'Index', 'Middle', 'Ring', 'Little']
SEGS = {'Thumb': ['Metacarpal', 'Proximal', 'Distal'], 'Index': ['Proximal', 'Intermediate', 'Distal']}


def side_bones(s):
    out = [(f'{s}Shoulder', 'upperChest'), (f'{s}UpperArm', f'{s}Shoulder'), (f'{s}LowerArm', f'{s}UpperArm'),
           (f'{s}Hand', f'{s}LowerArm')]
    for f in FINGERS:
        parent = f'{s}Hand'
        for seg in SEGS.get(f, SEGS['Index']):
            out.append((f'{s}{f}{seg}', parent)); parent = f'{s}{f}{seg}'
    out += [(f'{s}UpperLeg', 'hips'), (f'{s}LowerLeg', f'{s}UpperLeg'), (f'{s}Foot', f'{s}LowerLeg'),
            (f'{s}Toes', f'{s}Foot')]
    return out


# soft-tissue joints (not VRM humanoid bones): name, parent, region
JIGGLE = [('bellyJiggle', 'spine', 'belly'), ('leftChestJiggle', 'upperChest', 'chest'),
          ('rightChestJiggle', 'upperChest', 'chest'), ('leftGluteJiggle', 'hips', 'glute'),
          ('rightGluteJiggle', 'hips', 'glute'), ('leftThighJiggle', 'leftUpperLeg', 'thigh'),
          ('rightThighJiggle', 'rightUpperLeg', 'thigh'), ('leftUpperArmJiggle', 'leftUpperArm', 'upperArm'),
          ('rightUpperArmJiggle', 'rightUpperArm', 'upperArm')]

BONES = TORSO + side_bones('left') + side_bones('right') + [(n, p) for n, p, _ in JIGGLE]
NAMES = [b[0] for b in BONES]
PARENT = dict(BONES)


class Mesh:
    """The base body (skin primitive), welded, with adjacency and a left/right mirror map."""

    def __init__(self, P, I):
        self.P = P
        self.I = I
        key = np.round(P / 1e-5).astype(np.int64)
        _, first, inv = np.unique(key, axis=0, return_index=True, return_inverse=True)
        self.first, self.inv = first, inv.reshape(-1)
        self.W = P[first]
        n = len(self.W)
        E = set()
        for tri in self.inv[I]:
            for u, v in ((tri[0], tri[1]), (tri[1], tri[2]), (tri[2], tri[0])):
                if u != v:
                    E.add((min(u, v), max(u, v)))
        self.E = np.array(sorted(E))
        self.adj = [[] for _ in range(n)]
        for u, v in self.E:
            d = float(np.linalg.norm(self.W[u] - self.W[v]))
            self.adj[u].append((v, d)); self.adj[v].append((u, d))
        M = self.W * np.array([-1, 1, 1])
        self.mirror = np.array([int(np.argmin(((self.W - m) ** 2).sum(1))) for m in M])

    def geodesic(self, src, allowed):
        dist = np.full(len(self.W), np.inf)
        pq = [(0.0, int(s)) for s in src]
        for s in src:
            dist[s] = 0.0
        while pq:
            d, u = heapq.heappop(pq)
            if d > dist[u]:
                continue
            for v, w in self.adj[u]:
                if allowed[v] and d + w < dist[v]:
                    dist[v] = d + w; heapq.heappush(pq, (d + w, v))
        return dist

    def components(self, mask):
        lab = -np.ones(len(self.W), int); n = 0
        for s in np.nonzero(mask)[0]:
            if lab[s] >= 0:
                continue
            st = [s]; lab[s] = n
            while st:
                u = st.pop()
                for v, _ in self.adj[u]:
                    if mask[v] and lab[v] < 0:
                        lab[v] = n; st.append(v)
            n += 1
        return lab, n


def uniform(mask):
    w = mask.astype(np.float64)
    s = w.sum()
    assert s > 0, 'empty vertex ring'
    return w / s


def soft(weights):
    w = np.maximum(weights, 0); return w / w.sum()


def find_joints(m: Mesh, log=print):
    """Joint regressors (welded-vertex weight vectors, each summing to 1) for every bone, on the base body."""
    W = m.W
    x, y, z = W[:, 0], W[:, 1], W[:, 2]
    R = {}
    mid = np.abs(x) < 2e-4
    y_crotch = float(y[mid & (y > 0.5) & (y < 1.1)].min())
    # ------------------------------------------------------------------ arms (left), along the arm's own axis
    armv = x > 0.3
    c = W[armv].mean(0); ax = np.linalg.svd(W[armv] - c)[2][0]
    ax = ax if ax[0] > 0 else -ax
    t = (W - c) @ ax
    rad = np.linalg.norm((W - c) - np.outer(t, ax), axis=1)
    near = (x > 0.12) & (rad < 0.09)

    def arm_ring(tt, h=0.012):
        while True:
            s = near & (np.abs(t - tt) < h)
            if s.sum() >= 8:
                return s
            h *= 1.4

    prof = [(tt, rad[arm_ring(tt)].mean()) for tt in np.arange(-0.08, 0.04, 0.005)]
    t_wrist = min(prof, key=lambda a: a[1])[0]
    # armpit: the last clean ring going up the arm (further in, the slab picks up the torso)
    t_pit = None
    for tt in np.arange(-0.30, -0.70, -0.02):
        s = (np.abs(t - tt) < 0.01) & (x > 0.05) & (rad < 0.2)
        if s.sum() and rad[s].max() > 0.11:
            t_pit = tt + 0.02; break
    assert t_pit is not None
    t_sh = t_pit - 0.12                       # the shoulder joint sits up inside the deltoid, past the armpit
    t_elbow = t_wrist + 0.45 * (t_sh - t_wrist)
    log(f'  arm axis {np.round(ax, 3)}, armpit t {t_pit:.3f}, wrist t {t_wrist:.3f}, elbow t {t_elbow:.3f}')
    ra, rb = uniform(arm_ring(t_pit + 0.04)), uniform(arm_ring(t_pit + 0.16))
    R['leftUpperArm'] = ra + (ra - rb) * ((t_pit + 0.04 - t_sh) / 0.12)
    R['leftLowerArm'] = uniform(arm_ring(t_elbow))
    R['leftHand'] = uniform(arm_ring(t_wrist))
    R['leftUpperArmJiggle'] = uniform(arm_ring(t_sh + 0.42 * (t_elbow - t_sh)))
    # ------------------------------------------------------------------ fingers: geodesic distance from the wrist
    hand = (x > 0.3) & (t > t_wrist - 0.004)
    src = np.nonzero(hand & (t < t_wrist + 0.006))[0]
    gd = m.geodesic(src, hand)
    # digit tips: local maxima of the geodesic distance (merged within 1.5 cm)
    hv = np.nonzero(hand)[0]
    maxima = [v for v in hv if gd[v] > 0.07 and all(gd[v] >= gd[u] for u, _ in m.adj[v] if hand[u])]
    maxima.sort(key=lambda v: -gd[v])
    tipv = []
    for v in maxima:
        if all(np.linalg.norm(W[v] - W[u]) > 0.015 for u in tipv):
            tipv.append(v)
    assert len(tipv) == 5, f'expected 5 digit tips, found {len(tipv)}'
    # each digit: the lowest level at which its tip's component holds no other tip
    digits = []
    for v in tipv:
        for tau in np.arange(0.03, gd[v], 0.002):
            lab, _ = m.components(hand & (gd > tau))
            if sum(lab[u] == lab[v] for u in tipv) == 1:
                digits.append((tau + 0.004, lab == lab[v], v)); break
    # the thumb splits off first (nearest the wrist)
    digits.sort(key=lambda d: d[0])
    tau_t, thumb_mask, _ = digits[0]
    wrist_c = R['leftHand'] @ W
    thumb_c = W[thumb_mask].mean(0)
    rest = sorted(digits[1:], key=lambda d: np.linalg.norm(W[d[2]] - W[digits[0][2]]))
    names = ['Index', 'Middle', 'Ring', 'Little']
    log('  digit split levels (cm from the wrist): thumb %.1f, ' % (tau_t * 100) +
        ', '.join(f'{nm} {d[0] * 100:.1f}' for nm, d in zip(names, rest)))

    def chain(mask, tau, frac):
        """Joints along a digit: ring centroids at geodesic levels, extrapolated back to the knuckle."""
        dmax = gd[mask].max()
        L = dmax - tau

        def ring(d):
            h = 0.003
            while True:
                s = mask & (np.abs(gd - d) < h)
                if s.sum() >= 4:
                    return uniform(s)
                h *= 1.4
        a, b = ring(tau + 0.15 * L), ring(tau + 0.40 * L)
        knuckle = a + (a - b) * frac[0]
        out = [knuckle]
        for f in frac[1:]:
            out.append(ring(tau + f * L))
        tip = uniform(mask & (gd > dmax - 0.004))
        return out, tip, L

    tips = {}
    for nm, (tau_f, mk, _) in zip(names, rest):
        (j1, j2, j3), tip, L = chain(mk, tau_f, (1.2, 0.30, 0.66))
        R[f'left{nm}Proximal'], R[f'left{nm}Intermediate'], R[f'left{nm}Distal'] = j1, j2, j3
        tips[f'left{nm}'] = tip
        log(f'  {nm}: {L * 100:.1f} cm beyond the web')
    (t1, t2), tip, L = chain(thumb_mask, tau_t, (0.5, 0.45))
    R['leftThumbProximal'], R['leftThumbDistal'] = t1, t2
    tips['leftThumb'] = tip
    # thumb base (CMC): from the wrist ring's thumb-side half toward the thumb knuckle
    wr = arm_ring(t_wrist)
    side = wr & ((W - wrist_c) @ (thumb_c - wrist_c) > 0)
    R['leftThumbMetacarpal'] = 0.55 * uniform(side) + 0.15 * R['leftHand'] + 0.30 * t1
    # ------------------------------------------------------------------ legs (left), horizontal rings
    legv = (x > 0.0) & (y < y_crotch - 0.01)

    def leg_ring(yy, h=0.01, extra=None):
        while True:
            s = legv & (np.abs(y - yy) < h)
            if extra is not None:
                s &= extra
            if s.sum() >= 8:
                return s
            h *= 1.4
    # ankle joint: the loop just above the foot (behind the instep), about 0.085 m up on the base body
    y_ankle = 0.085
    y_knee = y_ankle + 0.54 * (y_crotch - y_ankle)
    top, knee = uniform(leg_ring(y_crotch - 0.03)), uniform(leg_ring(y_knee))
    R['leftUpperLeg'] = top + (top - knee) * 0.2
    R['leftLowerLeg'] = knee
    R['leftThighJiggle'] = uniform(leg_ring(y_crotch - 0.03 - 0.38 * (y_crotch - 0.03 - y_knee)))
    R['leftFoot'] = uniform(leg_ring(y_ankle, 0.016, z < 0.05))
    foot = legv & (y < y_ankle - 0.02)
    zh, zt = z[foot].min(), z[foot].max()
    zb = zh + 0.70 * (zt - zh)
    R['leftToes'] = uniform(foot & (np.abs(z - zb) < 0.012))
    log(f'  crotch {y_crotch:.3f} m, knee {y_knee:.3f}, ankle {y_ankle:.3f}; foot {zh:.3f}..{zt:.3f}')
    # ------------------------------------------------------------------ torso: front and back midline points
    front = mid & (z > 0)
    back = mid & (z < 0)

    def midpt(yy, f=0.38):
        """A point on the midplane at height yy, f of the way from the back skin to the front skin (linear)."""
        def near_y(mask):
            idx = np.nonzero(mask)[0]
            o = idx[np.argsort(np.abs(y[idx] - yy))[:2]]
            ya, yb = y[o]
            wa = 0.5 if abs(yb - ya) < 1e-6 else np.clip((yb - yy) / (yb - ya), 0, 1)
            w = np.zeros(len(W)); w[o[0]] += wa; w[o[1]] += 1 - wa
            return w
        return (1 - f) * near_y(back) + f * near_y(front)

    neck = (np.abs(x) < 0.075) & (y > 1.3)
    # neck base: the lowest height where the cross-section is only the neck (narrow)
    y_nb = None
    for yy in np.arange(1.30, 1.55, 0.005):
        s = (np.abs(y - yy) < 0.006)
        if s.sum() and np.abs(x[s]).max() < 0.085:
            y_nb = yy; break
    assert y_nb
    hipj_y = float(R['leftUpperLeg'] @ y)
    log(f'  neck base {y_nb:.3f} m, hip joints {hipj_y:.3f} m')
    span = y_nb - hipj_y
    R['root'] = None
    R['hips'] = midpt(hipj_y + 0.03, 0.45)
    R['spine'] = midpt(hipj_y + 0.20 * span, 0.40)
    R['chest'] = midpt(hipj_y + 0.47 * span, 0.40)
    R['upperChest'] = midpt(hipj_y + 0.74 * span, 0.40)
    nb = uniform(neck & (np.abs(y - y_nb - 0.01) < 0.012))
    nt = uniform(neck & (np.abs(y - y_nb - 0.055) < 0.012))
    R['neck'] = nb
    R['head'] = nb + (nb - R['upperChest']) * 0.55       # skull base, straight up the neck (behind the jaw)
    R['leftShoulder'] = 0.78 * nb + 0.22 * R['leftUpperArm']
    # ------------------------------------------------------------------ soft tissue
    yb = float(R['spine'] @ y)
    bel = (np.abs(x) < 0.09) & (z > 0) & (np.abs(y - (yb + 0.05)) < 0.06)
    zfront = np.where(bel, z, -1)
    belly = bel & (zfront > np.percentile(z[bel], 55))
    R['bellyJiggle'] = 0.6 * uniform(belly) + 0.4 * R['spine']
    yc = float(R['upperChest'] @ y)
    ch = (x > 0.03) & (x < 0.16) & (z > 0) & (np.abs(y - (yc - 0.07)) < 0.05)
    ch &= z > np.percentile(z[ch], 50)
    R['leftChestJiggle'] = 0.65 * uniform(ch) + 0.35 * R['upperChest']
    gl = (x > 0.02) & (x < 0.16) & (z < 0) & (np.abs(y - (y_crotch + 0.06)) < 0.05)
    gl &= z < np.percentile(z[gl], 45)
    R['leftGluteJiggle'] = 0.65 * uniform(gl) + 0.35 * R['hips']
    regions = {'belly': belly, 'chest': ch, 'glute': gl}
    land = dict(y_crotch=y_crotch, y_knee=y_knee, y_ankle=y_ankle, y_neckbase=y_nb, t_wrist=t_wrist, arm_axis=ax,
                arm_c=c, tips=tips)
    # ------------------------------------------------------------------ mirror to the right side
    for k in list(R):
        if k.startswith('left') and R[k] is not None:
            r = np.zeros(len(W)); np.add.at(r, m.mirror, R[k])
            R['right' + k[4:]] = r
    for k in list(tips):
        r = np.zeros(len(W)); np.add.at(r, m.mirror, tips[k]); tips['right' + k[4:]] = r
    return R, land, regions


def joints_from(R, Wpos, eyes):
    """Evaluate regressors on welded positions; eyes = {'leftEye': xyz, 'rightEye': xyz} (not on the skin)."""
    J = {}
    for k in NAMES:
        if k in eyes:
            J[k] = np.asarray(eyes[k], np.float64)
        elif R.get(k) is None:
            J[k] = np.zeros(3)
        else:
            J[k] = R[k] @ Wpos
    for k in NAMES:   # exact symmetry on the base body
        if k.startswith('left') and k not in eyes:
            r = 'right' + k[4:]
            a, b = J[k], J[r]
            avg = (a + b * np.array([-1, 1, 1])) / 2
            J[k], J[r] = avg, avg * np.array([-1, 1, 1])
    for k in ('hips', 'spine', 'chest', 'upperChest', 'neck', 'head', 'bellyJiggle'):
        J[k] = J[k] * np.array([0, 1, 1])
    return J
