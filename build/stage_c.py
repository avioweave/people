"""Stage C: face shapes. All 52 ARKit blendshapes (exact Apple names), the 12 speech shapes and five expressions,
written as shape keys on every face mesh (head and its LOD heads, lids, irises, eyes, brows, teeth, tongue, cavity,
catchlights) so a consumer can set one name on all meshes.

Run: build/bl.sh .tmp/stageB.blend --python build/stage_c.py -- .tmp/stageC.blend
Shapes are displacement fields over space (plus each vertex's lip side), so neighbouring parts deform together.
`happy` is Astra's sculpted smile: the closed lips are mapped onto her mouth outline and the surrounding skin is
re-projected onto her sculpt, so the original smile is preserved as a shape.
"""
import sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from bcommon import *
from lib.mesh import norm, smoothstep

OUT = sys.argv[sys.argv.index("--") + 1]
TMPD = os.path.join(REPO, ".tmp")
EYES = json.load(open(os.path.join(TMPD, "eyes_info.json")))
SKEL = json.load(open(os.path.join(TMPD, "skeleton.json")))
HC = np.array([0.0, 0.698, 0.004])
MY = 0.630           # closed mouth line
MW = 0.046           # closed mouth half width
HINGE = np.array(SKEL["jaw"]["head"])

ARKIT = ["eyeBlinkLeft", "eyeLookDownLeft", "eyeLookInLeft", "eyeLookOutLeft", "eyeLookUpLeft", "eyeSquintLeft", "eyeWideLeft",
         "eyeBlinkRight", "eyeLookDownRight", "eyeLookInRight", "eyeLookOutRight", "eyeLookUpRight", "eyeSquintRight", "eyeWideRight",
         "jawForward", "jawLeft", "jawRight", "jawOpen", "mouthClose", "mouthFunnel", "mouthPucker", "mouthLeft", "mouthRight",
         "mouthSmileLeft", "mouthSmileRight", "mouthFrownLeft", "mouthFrownRight", "mouthDimpleLeft", "mouthDimpleRight",
         "mouthStretchLeft", "mouthStretchRight", "mouthRollLower", "mouthRollUpper", "mouthShrugLower", "mouthShrugUpper",
         "mouthPressLeft", "mouthPressRight", "mouthLowerDownLeft", "mouthLowerDownRight", "mouthUpperUpLeft", "mouthUpperUpRight",
         "browDownLeft", "browDownRight", "browInnerUp", "browOuterUpLeft", "browOuterUpRight", "cheekPuff", "cheekSquintLeft",
         "cheekSquintRight", "noseSneerLeft", "noseSneerRight", "tongueOut"]
assert len(ARKIT) == 52 and len(set(ARKIT)) == 52
SPEECH = ["REST", "MBP", "A", "E", "O", "OO", "FV", "TH", "L", "SSH", "R", "W"]
EXPR = ["happy", "surprised", "curious", "sad", "blink"]
ALL = ARKIT + SPEECH + EXPR

ref = bpy.data.objects["_ref_head"]
Vs, Ts = mesh_tris_g(ref, {"SA_Skin"})
BVH_SKIN = bvh_of([(Vs, Ts)])
Vm, Tm = mesh_tris_g(ref, {"SA_Mouth"})
# Astra's mouth outline (shared by skin and mouth faces)
rim_idx = np.intersect1d(np.unique(Ts), np.unique(Tm))
RIM = Vs[rim_idx] if len(rim_idx) else Vm[:0]
xb = np.linspace(-0.066, 0.066, 45)
up_y, up_z, lo_y, lo_z = [], [], [], []
for x in xb:
    sel = RIM[np.abs(RIM[:, 0] - x) < 0.006]
    hi = sel[np.argmax(sel[:, 1])]; lo = sel[np.argmin(sel[:, 1])]
    up_y.append(hi[1]); up_z.append(hi[2]); lo_y.append(lo[1]); lo_z.append(lo[2])
RIM_XMAX = float(np.abs(RIM[:, 0]).max())
corner_pt = RIM[np.argmax(RIM[:, 0])]
print("rim: xmax", RIM_XMAX, "corner", corner_pt, "upper y", np.mean(up_y), "lower min", min(lo_y))


def ray_skin(points, dirs=None):
    out = points.copy(); hit = np.zeros(len(points), bool)
    for i, p in enumerate(points):
        d = (p - HC) if dirs is None else dirs[i]
        q, dist = ray_g(BVH_SKIN, HC, d / np.linalg.norm(d), 1.0)
        if q is not None:
            out[i] = q; hit[i] = True
    return out, hit


# ---------------------------------------------------------------- per-object context
class Ctx:
    def __init__(self, o):
        self.o = o
        self.P = obj_verts_g(o)
        self.n = len(self.P)
        self.side = attr(o, "side", 1.0)
        self.tags = tags_of(o)
        self.jaw = np.zeros(self.n)
        g = o.vertex_groups.get("jaw")
        if g:
            for v in o.data.vertices:
                for ge in v.groups:
                    if ge.group == g.index:
                        self.jaw[v.index] = ge.weight
        self.kind = o.name.split("_")[0]
        self.eyeside = attr(o, "eyeside", 0.0)


def zeros(c):
    return np.zeros((c.n, 3))


def mouth_w(c, rx=0.075, ry=0.05):
    P = c.P
    if c.kind in ("Eyelids", "Eyebrows", "Eyes", "Irises", "EyeHighlights"):
        return np.zeros(c.n)
    front = smoothstep(0.12, 0.19, P[:, 2])
    return np.exp(-((P[:, 0] / rx) ** 2 + ((P[:, 1] - MY) / ry) ** 2)) * front


def lip_fall(c):
    """1 at the lips, falling off over the skin around the mouth (interior parts: by side)."""
    P = c.P
    dy = P[:, 1] - MY
    lat = np.exp(-(np.maximum(np.abs(P[:, 0]) - MW * 0.9, 0) / 0.03) ** 2)
    up = np.exp(-(np.maximum(dy, 0) / 0.022) ** 2)
    lo = np.exp(-(np.maximum(-dy, 0) / 0.035) ** 2)
    w = np.where(c.side < 0, lo, up) * lat * smoothstep(0.12, 0.18, P[:, 2])
    if c.kind in ("Head",):
        lipish = np.isin(c.tags, ["lip", "corner", "tunnel1", "tunnel2", "tunnel3"])
        w = np.where(lipish, lat, w)
    return w


def prof(x, width=MW * 1.06, p=1.0):
    return np.clip(1 - (x / width) ** 2, 0, 1) ** p


def lips_open(c, upper, lower, sided=0):
    """Open the lips: upper lip up by `upper`, lower lip down by `lower` (m), D-shaped across the mouth."""
    P = c.P; d = zeros(c)
    pr = prof(P[:, 0])
    if sided:
        pr = pr * smoothstep(-0.02, 0.02, P[:, 0] * sided)
    w = lip_fall(c)
    if c.kind == "Tongue":
        d[:, 1] = -lower * 0.8 * (1 if not sided else 0.5); return d
    if c.kind == "MouthCavity":
        d[:, 1] = np.where(c.side < 0, -lower * 0.9 * prof(P[:, 0], 0.08, 0.5), upper * 0.6 * prof(P[:, 0], 0.08, 0.5)) * (1 if not sided else 0.5)
        return d
    if c.kind == "Teeth":
        return d
    d[:, 1] = np.where(c.side < 0, -lower, upper) * pr * w
    d[:, 2] = np.where(c.side < 0, -0.25 * lower, -0.1 * upper) * pr * w
    return d


def rotx(P, center, ang):
    Q = P - center
    c, s = np.cos(ang), np.sin(ang)
    return np.stack([Q[:, 0], Q[:, 1] * c - Q[:, 2] * s, Q[:, 1] * s + Q[:, 2] * c], 1) + center


def jaw_open(c, deg=20.0):
    P = c.P
    w = c.jaw.copy()
    R = rotx(P, HINGE, np.radians(deg))
    d = (R - P) * w[:, None]
    if c.kind == "Head":
        # lips part a little more than the bone alone, and the upper lip lifts a touch
        d += lips_open(c, 0.004 * deg / 20, 0.004 * deg / 20)
    return d


def translate_w(c, w, v):
    return w[:, None] * np.asarray(v)[None, :]


def corner(c, sgn, v, r=0.024, cheek=0.0):
    """Move one mouth corner (sgn +1 = character's left) by v; the lips follow toward the centre."""
    P = c.P
    xc = sgn * MW
    dx = P[:, 0] - xc; dy = P[:, 1] - MY
    near = np.exp(-(dx ** 2 + dy ** 2) / (r * r))
    along = np.clip(P[:, 0] * sgn / MW, 0, 1) ** 1.5 * np.exp(-(dy / 0.018) ** 2)
    w = np.maximum(near, along * 0.9) * smoothstep(0.13, 0.19, P[:, 2])
    if c.kind in ("Teeth",):
        w *= 0
    if c.kind in ("Tongue",):
        w *= 0
    if c.kind == "MouthCavity":
        w = np.clip(P[:, 0] * sgn / 0.07, 0, 1) * 0.6
    d = translate_w(c, w, [v[0] * sgn, v[1], v[2]])
    if cheek and c.kind == "Head":
        cw = np.exp(-(((P[:, 0] - sgn * 0.10) / 0.05) ** 2 + ((P[:, 1] - (MY + 0.03)) / 0.04) ** 2)) * smoothstep(0.08, 0.16, P[:, 2])
        d += translate_w(c, cw, [0.0, cheek, cheek * 0.3])
    return d


def region(c, cx, cy, rx, ry, zmin=0.08):
    P = c.P
    return np.exp(-(((P[:, 0] - cx) / rx) ** 2 + ((P[:, 1] - cy) / ry) ** 2)) * smoothstep(zmin, zmin + 0.06, P[:, 2])


def brows(c, sgn, inner, outer, mid=0.0):
    """Lift the brow on one side: inner/outer ends (m); brow skin above the eye follows at half strength."""
    P = c.P
    d = zeros(c)
    xs = P[:, 0] * sgn
    t = np.clip((xs - 0.086) / (0.158 - 0.086), 0, 1)     # 0 inner .. 1 outer end of the brow
    amt = inner * (1 - t) + outer * t + mid * np.sin(np.pi * t)
    if c.kind == "Eyebrows":
        m = (P[:, 0] * sgn > 0).astype(float)
    elif c.kind == "Head":
        m = region(c, sgn * 0.122, 0.84, 0.07, 0.045) * 0.5
    elif c.kind == "Eyelids":
        m = ((P[:, 0] * sgn > 0) & (attr(c.o, "islid", 0.0) < 0.5)).astype(float) * 0.25   # Astra's lash line lifts a little
    else:
        return d
    d[:, 1] = amt * m
    d[:, 0] = -0.25 * (inner - outer) * m * sgn * 0.3
    return d


# eyes ----------------------------------------------------------------
def eye_frame(sgn):
    e = EYES["L" if sgn > 0 else "R"]
    return {k: np.array(v) if isinstance(v, list) else v for k, v in e.items()}


def rot_axis(P, center, axis, ang):
    axis = axis / np.linalg.norm(axis)
    Q = P - center
    c, s = np.cos(ang), np.sin(ang)
    return center + Q * c + np.cross(axis, Q) * s + np.outer(Q @ axis, axis) * (1 - c)


def quad_surf(e, ss, uu, off):
    k = e["coef"]
    h = k[0] + k[1] * ss + k[2] * uu + k[3] * ss * ss + k[4] * ss * uu + k[5] * uu * uu
    return e["m"] + ss[:, None] * e["S"] + uu[:, None] * e["U"] + (h + off)[:, None] * e["f"]


def sdir(e, ss, uu):
    """Same mapping as stage A: lens (s, u) -> direction from the eyeball centre C."""
    ss = np.asarray(ss, float); uu = np.asarray(uu, float)
    ds = ss - e["c0"][0]; du = uu - e["c0"][1]
    rho = np.hypot(ds, du); R = e["R"]; r0 = 0.8 * R
    th = np.where(rho <= r0, np.arcsin(np.clip(rho / R, 0, 1)), np.arcsin(0.8) + (rho - r0) / (0.6 * R))
    k = np.sin(th) / np.maximum(rho, 1e-12)
    return np.cos(th)[..., None] * e["f"] + (k * ds)[..., None] * e["S"] + (k * du)[..., None] * e["U"]


def ssurf(e, ss, uu, off):
    ss = np.asarray(ss, float)
    off = np.broadcast_to(np.asarray(off, float), ss.shape)
    return e["C"] + (e["R"] + off)[..., None] * sdir(e, ss, uu)


EYE_STACK = ("Eyes", "Irises", "EyeHighlights")
LIDK = [1.0]      # in-between keys evaluate the lid path at a fraction of each shape
# Lids slide over a round eyeball; a straight (linear) morph from open to closed would cut through the ball halfway.
# These shapes get in-between keys on the Eyelids mesh (name@12, @25, @50, @75) evaluated ON the lid path, so a
# player that interpolates piecewise between keys (src/index.js, Rig Studio) keeps the lids outside the ball.
INB = {"eyeBlinkLeft": (0.12, 0.25, 0.5, 0.75), "eyeBlinkRight": (0.12, 0.25, 0.5, 0.75), "blink": (0.12, 0.25, 0.5, 0.75),
       "eyeSquintLeft": (0.5,), "eyeSquintRight": (0.5,), "cheekSquintLeft": (0.5,), "cheekSquintRight": (0.5,)}


def eye_look(c, sgn, yaw=0.0, pitch=0.0):
    """Turn the whole eye stack (ball, iris, cornea, catchlights) rigidly about the ball centre.
    yaw > 0 turns toward the character's left (+x), pitch > 0 up."""
    d = zeros(c)
    if c.kind not in EYE_STACK:
        return d
    e = eye_frame(sgn)
    m = c.eyeside * sgn > 0
    Q = rot_axis(c.P[m], e["C"], e["U"], yaw)
    Q = rot_axis(Q, e["C"], e["S"], -pitch)
    d[m] = Q - c.P[m]
    return d


def lids(c, sgn, up_frac, lo_frac, exact=True):
    """Lids of one eye moved along their shells (always outside the eyeball): fractions of the full blink."""
    d = zeros(c)
    if c.kind != "Eyelids":
        return d
    islid = attr(c.o, "islid", 0.0) > 0.5
    upper = attr(c.o, "upper", 0.0) > 0.5
    m = islid & (c.eyeside * sgn > 0)
    idx = np.where(m)[0]
    if not len(idx):
        return d
    e = eye_frame(sgn)
    ls, lu0, lu1, lo0, lo1 = (attr(c.o, k) for k in ("ls", "lu0", "lu1", "lo0", "lo1"))
    # in-between keys: the upper lid leads (it does most of a blink), the lower lid follows
    fr = np.where(upper[idx], up_frac * LIDK[0] ** 0.75, lo_frac * LIDK[0] ** 1.4)
    uu = lu0[idx] + (lu1[idx] - lu0[idx]) * fr
    off = lo0[idx] + (lo1[idx] - lo0[idx]) * fr
    Q = ssurf(e, ls[idx], uu, off)
    R0 = ssurf(e, ls[idx], lu0[idx], lo0[idx])
    d[idx] = Q - R0
    return d


def harmonic(n, ev, free, D, iters=600):
    """Solve the graph Laplace equation for the free vertices (others fixed at D) by conjugate gradients."""
    fi = np.where(free)[0]
    pos = -np.ones(n, np.int64); pos[fi] = np.arange(len(fi))
    deg = np.bincount(ev.ravel(), minlength=n).astype(float)
    a_, b_ = ev[:, 0], ev[:, 1]
    def lap_free(X):   # (L X) restricted to free rows/cols; X lives on the free set
        full = np.zeros((n, X.shape[1])); full[fi] = X
        acc = np.zeros_like(full)
        np.add.at(acc, a_, full[b_]); np.add.at(acc, b_, full[a_])
        return (deg[fi, None] * X - acc[fi])
    # right-hand side: neighbours that are fixed
    fixed = np.where(free, 0.0, 1.0)[:, None] * D
    acc = np.zeros_like(D); np.add.at(acc, a_, fixed[b_]); np.add.at(acc, b_, fixed[a_])
    rhs = acc[fi]
    X = D[fi].copy()
    r = rhs - lap_free(X); p = r.copy(); rs = (r * r).sum(0)
    for _ in range(iters):
        Ap = lap_free(p); al = rs / np.maximum((p * Ap).sum(0), 1e-30)
        X += p * al; r -= Ap * al
        rn = (r * r).sum(0)
        if rn.max() < 1e-20:
            break
        p = r + p * (rn / np.maximum(rs, 1e-30)); rs = rn
    out = D.copy(); out[fi] = X
    return out


# ---------------------------------------------------------------- happy: Astra's sculpted smile
def happy_mouth(c):
    P = c.P
    d = zeros(c)
    xs = RIM_XMAX / MW
    yu = lambda x: np.interp(x, xb, up_y); zu = lambda x: np.interp(x, xb, up_z)
    yl = lambda x: np.interp(x, xb, lo_y); zl = lambda x: np.interp(x, xb, lo_z)
    if c.kind == "Head":
        tags = c.tags
        lipish = np.isin(tags, ["lip", "corner"])
        tun = np.array([t.startswith("tunnel") for t in tags])
        x = P[:, 0]
        # lips onto the outline
        tx = np.clip(x * xs, -0.066, 0.066)
        T = P.copy()
        up = lipish & (c.side >= 0); lo = lipish & (c.side < 0)
        T[up, 0] = x[up] * xs; T[up, 1] = yu(tx[up]); T[up, 2] = zu(tx[up])
        T[lo, 0] = x[lo] * xs; T[lo, 1] = yl(tx[lo]); T[lo, 2] = zl(tx[lo])
        cor = tags == "corner"
        T[cor] = np.array([[np.sign(p[0]) * corner_pt[0], corner_pt[1], corner_pt[2]] for p in P[cor]])
        # skin: a smooth (harmonic) displacement field over the mesh, pinned at the lips and zero outside an oval
        # around the mouth, then laid onto Astra's sculpt with an oval falloff. No column remap, no box edges.
        rho = np.sqrt((x / 0.19) ** 2 + ((P[:, 1] - 0.605) / 0.15) ** 2)
        front = P[:, 2] > 0.04
        free = (~lipish & front & (rho < 1.0)) | tun
        pinned = lipish
        D = np.zeros_like(P); D[pinned] = (T - P)[pinned]
        ev = np.zeros(len(c.o.data.edges) * 2, np.int64); c.o.data.edges.foreach_get("vertices", ev); ev = ev.reshape(-1, 2)
        D = harmonic(len(P), ev, free, D)
        # soften the outer edge of the field (no crease where it meets the still skin)
        D[~tun] *= smoothstep(1.0, 0.55, rho[~tun])[:, None] ** 0.5
        D[pinned] = (T - P)[pinned]
        Q = P + D
        sk = np.where(free & ~tun)[0]
        R_, hit = ray_skin(Q[sk])
        # near the lips keep the smooth harmonic surface (projecting there folds the skin over Astra's lip curl)
        TL = T[pinned]
        dl = np.sqrt(((Q[sk][:, None, :] - TL[None, :, :]) ** 2).sum(-1)).min(1)
        wsn = smoothstep(1.0, 0.7, rho[sk]) * hit * smoothstep(0.004, 0.016, dl)
        R_ = np.where(hit[:, None], np.nan_to_num(R_), Q[sk])
        Q[sk] = Q[sk] + (R_ - Q[sk]) * wsn[:, None]
        T[free] = Q[free]
        T[tun] += np.array([0, 0, -0.002])
        d = T - P
    elif c.kind == "Tongue":
        tr = json.load(open(os.path.join(TMPD, "tongue_rest.json")))
        ctr = np.array(tr["center"])
        orig = (P - np.array(tr["offset"]) - ctr) / tr["scale"] + ctr
        d = orig - P
    elif c.kind == "MouthCavity":
        cc = Vm.mean(0)
        Pq = P.copy(); Pq[:, 0] /= 1.3      # undo stage A's widening, then its recess
        orig = (Pq - np.array([0, 0, -0.006]) - cc) / 0.93 + cc
        d = (orig - P) * 0.85
    return d


# ---------------------------------------------------------------- the shape table
def shape(c, name):
    L, R = 1, -1
    if name.startswith("eyeBlink"):
        s = L if name.endswith("Left") else R
        return lids(c, s, 1.0, 1.0)
    if name.startswith("eyeSquint"):
        s = L if name.endswith("Left") else R
        return lids(c, s, 0.08, 0.42) + region_lift(c, s)
    if name.startswith("eyeWide"):
        s = L if name.endswith("Left") else R
        return brows(c, s, 0.005, 0.005)      # the eyeball never scales; the lids are already clear of it
    if name.startswith("eyeLook"):
        s = L if name.endswith("Left") else R
        deg = np.radians
        if "Up" in name: return eye_look(c, s, pitch=deg(7))
        if "Down" in name: return eye_look(c, s, pitch=-deg(7))
        if "In" in name: return eye_look(c, s, yaw=-s * deg(8))     # 10 put the cornea under the inner-corner lid (1.3 mm)
        if "Out" in name: return eye_look(c, s, yaw=s * deg(10))
    if name == "jawOpen":   # soft cartoon open: the corners ease out a little so the opening is a wide rounded D
        return jaw_open(c, 20) + corner(c, 1, (0.005, -0.002, -0.001)) + corner(c, -1, (0.005, -0.002, -0.001))
    if name == "jawForward": return translate_w(c, c.jaw, [0, 0, 0.008])
    if name in ("jawLeft", "jawRight"):
        s = L if name == "jawLeft" else R
        return translate_w(c, c.jaw, [0.010 * s, 0, 0])
    if name == "mouthClose":
        if c.kind == "Tongue":      # lips closed over an open jaw: the tongue goes back inside too
            return -jaw_open(c, 20)
        ease = corner(c, 1, (0.005, -0.002, -0.001)) + corner(c, -1, (0.005, -0.002, -0.001))   # undo jawOpen's corner ease too
        return (-(jaw_open(c, 20) - lips_open(c, 0.004, 0.004)) * lip_fall(c)[:, None] - ease) * (c.kind == "Head")
    if name == "mouthFunnel":
        return pucker(c, 0.22, 0.010) + lips_open(c, 0.006, 0.009)
    if name == "mouthPucker":
        return pucker(c, 0.36, 0.013)
    if name in ("mouthLeft", "mouthRight"):
        s = L if name == "mouthLeft" else R
        return translate_w(c, mouth_w(c, 0.07, 0.04) * (c.kind not in ("Teeth",)), [0.014 * s, 0, 0])
    if name.startswith("mouthSmile"):
        s = L if name.endswith("Left") else R
        return corner(c, s, (0.007, 0.013, -0.004), cheek=0.006)
    if name.startswith("mouthFrown"):
        s = L if name.endswith("Left") else R
        return corner(c, s, (0.003, -0.013, -0.002))
    if name.startswith("mouthDimple"):
        s = L if name.endswith("Left") else R
        return corner(c, s, (0.004, 0.002, -0.007))
    if name.startswith("mouthStretch"):
        s = L if name.endswith("Left") else R
        return corner(c, s, (0.010, -0.006, -0.003)) + lips_open(c, 0.0, 0.006, sided=s)
    if name == "mouthRollLower": return roll(c, -1)
    if name == "mouthRollUpper": return roll(c, 1)
    if name == "mouthShrugLower":
        w = lip_fall(c) * (c.side < 0) * (c.kind == "Head")
        return translate_w(c, w * prof(c.P[:, 0], MW * 1.4, 0.5), [0, 0.006, 0.004])
    if name == "mouthShrugUpper":
        w = lip_fall(c) * (c.side > 0) * (c.kind == "Head")
        return translate_w(c, w * prof(c.P[:, 0], MW * 1.4, 0.5), [0, 0.004, 0.003])
    if name.startswith("mouthPress"):
        s = L if name.endswith("Left") else R
        w = lip_fall(c) * smoothstep(-0.01, 0.03, c.P[:, 0] * s) * (c.kind == "Head")
        return translate_w(c, w, [0, 0, -0.003]) + translate_w(c, w * np.where(c.side < 0, 1, -1), [0, 0.0015, 0])
    if name.startswith("mouthLowerDown"):
        s = L if name.endswith("Left") else R
        return lips_open(c, 0.0, 0.011, sided=s)
    if name.startswith("mouthUpperUp"):
        s = L if name.endswith("Left") else R
        return lips_open(c, 0.009, 0.0, sided=s)
    if name == "browInnerUp": return brows(c, L, 0.012, 0.002) + brows(c, R, 0.012, 0.002)
    if name.startswith("browDown"):
        s = L if name.endswith("Left") else R
        return brows(c, s, -0.010, -0.004)
    if name.startswith("browOuterUp"):
        s = L if name.endswith("Left") else R
        return brows(c, s, 0.002, 0.012)
    if name == "cheekPuff":
        d = zeros(c)
        if c.kind == "Head":
            for s in (L, R):
                w = region(c, s * 0.115, MY + 0.01, 0.055, 0.045)
                d += w[:, None] * norm(c.P - HC) * 0.012
        return d
    if name.startswith("cheekSquint"):
        s = L if name.endswith("Left") else R
        return region_lift(c, s) + lids(c, s, 0.0, 0.25)
    if name.startswith("noseSneer"):
        s = L if name.endswith("Left") else R
        d = zeros(c)
        if c.kind == "Head":
            w = region(c, s * 0.022, 0.675, 0.03, 0.025, 0.15)
            d += translate_w(c, w, [0, 0.004, 0.0])
            d += lips_open(c, 0.003, 0.0, sided=s)
        return d
    if name == "tongueOut":
        # out between the parted lips: tip forward and up to the lip line, flattened to fit the opening
        # wide enough at every weight (the tongue moves linearly with it); most of the lower-lip drop comes from the jaw
        # so the chin and the lip tunnel move together (a big lip-only drop pushed the tunnel out through the chin)
        d = jaw_open(c, 7) + lips_open(c, 0.010, 0.026)
        if c.kind == "Tongue":
            P = c.P
            z0 = P[:, 2].min(); z1 = P[:, 2].max()
            t = np.clip((P[:, 2] - z0) / (z1 - z0), 0, 1)
            yc = 0.5 * (P[:, 1].min() + P[:, 1].max())
            d = zeros(c)
            d[:, 2] = 0.080 * t ** 1.5 + 0.005
            target = MY + 0.002      # mid-opening (checked at every 0.1 of weight)
            d[:, 1] = (target - yc) * t + (yc - P[:, 1]) * 0.75 * t
            d[:, 0] = -P[:, 0] * 0.5 * np.clip(t * 1.4, 0, 1)      # narrower where it passes the lips
        return d
    # speech
    if name == "REST": return roll(c, -1) * 0.08 + roll(c, 1) * 0.05
    if name == "MBP": return roll(c, -1) * 0.45 + roll(c, 1) * 0.35 + shape(c, "mouthPressLeft") * 0.8 + shape(c, "mouthPressRight") * 0.8
    if name == "A": return jaw_open(c, 11) + lips_open(c, 0.004, 0.012)
    if name == "E": return jaw_open(c, 5) + corner(c, L, (0.008, 0.004, -0.003)) + corner(c, R, (0.008, 0.004, -0.003)) + lips_open(c, 0.005, 0.006)
    if name == "O": return jaw_open(c, 8) + pucker(c, 0.25, 0.010) + lips_open(c, 0.006, 0.010)
    if name == "OO": return jaw_open(c, 2) + pucker(c, 0.40, 0.014) + lips_open(c, 0.002, 0.003)
    if name == "FV": return roll(c, -1) * 0.7 + lips_open(c, 0.004, 0.0) + jaw_open(c, 2)
    if name == "TH": return jaw_open(c, 4) + lips_open(c, 0.003, 0.005) + tongue_tip(c, 0.018, 0.002)
    if name == "L": return jaw_open(c, 7) + lips_open(c, 0.004, 0.007) + tongue_tip(c, 0.006, 0.020)
    if name == "SSH": return jaw_open(c, 1.5) + pucker(c, 0.14, 0.008) + lips_open(c, 0.004, 0.004)
    if name == "R": return jaw_open(c, 3) + pucker(c, 0.24, 0.010) + lips_open(c, 0.003, 0.004)
    if name == "W": return jaw_open(c, 1.5) + pucker(c, 0.42, 0.015) + lips_open(c, 0.0015, 0.002)
    # expressions
    if name == "happy":
        return happy_mouth(c) + lids(c, L, 0.0, 0.18) + lids(c, R, 0.0, 0.18) + brows(c, L, 0.004, 0.003) + brows(c, R, 0.004, 0.003)
    if name == "surprised":
        return jaw_open(c, 13) + pucker(c, 0.2, 0.006) + lips_open(c, 0.006, 0.010) + brows(c, L, 0.014, 0.012) + brows(c, R, 0.014, 0.012)
    if name == "curious":
        return brows(c, L, 0.006, 0.014) + brows(c, R, -0.004, -0.002) + translate_w(c, mouth_w(c, 0.07, 0.04) * (c.kind != "Teeth"), [0.008, 0, 0]) + pucker(c, 0.12, 0.004) + lids(c, R, 0.12, 0.2)
    if name == "sad":
        return brows(c, L, 0.012, -0.004, -0.002) + brows(c, R, 0.012, -0.004, -0.002) + corner(c, L, (0.002, -0.012, -0.002)) + corner(c, R, (0.002, -0.012, -0.002)) + lids(c, L, 0.30, 0.0) + lids(c, R, 0.30, 0.0)
    if name == "blink":
        return lids(c, L, 1, 1) + lids(c, R, 1, 1)
    raise KeyError(name)


def hide_highlights(c, sgn):
    d = zeros(c)
    if c.kind in ("EyeHighlights", "Irises"):
        e = eye_frame(sgn)
        m = c.P[:, 0] * sgn > 0
        d[m] = -e["f"] * (0.012 if c.kind == "EyeHighlights" else 0.005)   # sink under the closed lid
    return d


def region_lift(c, s):
    if c.kind != "Head":
        return zeros(c)
    w = region(c, s * 0.12, 0.64, 0.05, 0.035)
    return translate_w(c, w, [0, 0.005, 0.0015])


def pucker(c, k, fwd):
    P = c.P
    w = mouth_w(c, 0.06, 0.035)
    if c.kind == "Teeth":
        w *= 0
    if c.kind == "Tongue":
        w = np.zeros(c.n)
    if c.kind == "MouthCavity":
        w = np.full(c.n, 0.5)
    d = zeros(c)
    d[:, 0] = -P[:, 0] * k * w
    d[:, 2] = fwd * w * (c.kind != "MouthCavity")
    d[:, 1] = -(P[:, 1] - MY) * 0.15 * w
    return d


def roll(c, which):
    """Roll the upper (which=1) or lower (which=-1) lip in toward the teeth."""
    if c.kind != "Head":
        return zeros(c)
    w = lip_fall(c) * (c.side * which > 0) * np.exp(-((c.P[:, 1] - MY) / 0.012) ** 2) * prof(c.P[:, 0], MW * 1.3, 0.4)
    return translate_w(c, w, [0, -0.0025 * which, -0.006])


def tongue_tip(c, fwd, up):
    d = zeros(c)
    if c.kind != "Tongue":
        return d
    P = c.P
    z0 = P[:, 2].min(); z1 = P[:, 2].max()
    t = np.clip((P[:, 2] - z0) / (z1 - z0), 0, 1) ** 1.5
    d[:, 2] = fwd * t; d[:, 1] = up * t + 0.010 * t
    return d


# ---------------------------------------------------------------- write the keys
TARGETS = ["Head", "Head_medium", "Head_low", "Eyelids", "Irises", "Eyes", "EyeHighlights", "Eyebrows", "Teeth", "Tongue", "MouthCavity"]
for nm in TARGETS:
    o = bpy.data.objects.get(nm)
    if o is None:
        continue
    c = Ctx(o)
    if o.data.shape_keys:
        o.shape_key_clear()
    o.shape_key_add(name="Basis", from_mix=False)
    stats = []
    for name in ALL:
        d = shape(c, name)
        d = np.nan_to_num(np.asarray(d, float))
        if c.kind == "Eyelids":     # the lash line stays 3.5 mm outside the eyeball (clear of the cornea bulge)
            Qe = c.P + d
            for sg_ in (1, -1):
                e_ = eye_frame(sg_)
                dv = Qe - e_["C"]; rr = np.linalg.norm(dv, axis=1)
                ms = (c.P[:, 0] * sg_ > 0) & (rr < e_["R"] + 0.0035) & (attr(c.o, "islid", 0.0) < 0.5)
                Qe[ms] = e_["C"] + dv[ms] / rr[ms, None] * (e_["R"] + 0.0035)
            d = Qe - c.P
        if c.kind in EYE_STACK and not name.startswith("eyeLook"):
            d[:] = 0      # the eyeball never deforms in a face shape; only eyeLook* turns the stack rigidly
        if c.kind == "Eyes":
            d[:] = 0      # the white ball turned about its own centre is itself (same surface, same normals): no delta to ship
        d[np.abs(d).max(1) < 2e-5] = 0
        kb = o.shape_key_add(name=name, from_mix=False)
        kb.data.foreach_set("co", g2b(c.P + d).astype(np.float32).ravel())
        stats.append((name, float(np.abs(d).max())))
    if nm == "Eyelids":
        for name, keys in INB.items():
            LIDK[0] = 0.0; d0 = np.nan_to_num(np.asarray(shape(c, name), float))
            for k in keys:
                LIDK[0] = k; dk = np.nan_to_num(np.asarray(shape(c, name), float))
                d = d0 * k + (dk - d0)
                Qe = c.P + d
                for sg_ in (1, -1):
                    e_ = eye_frame(sg_)
                    dv = Qe - e_["C"]; rr = np.linalg.norm(dv, axis=1)
                    ms = (c.P[:, 0] * sg_ > 0) & (rr < e_["R"] + 0.0035) & (attr(c.o, "islid", 0.0) < 0.5)
                    Qe[ms] = e_["C"] + dv[ms] / rr[ms, None] * (e_["R"] + 0.0035)
                d = Qe - c.P
                d[np.abs(d).max(1) < 2e-5] = 0
                kb = o.shape_key_add(name="%s@%d" % (name, round(k * 100)), from_mix=False)
                kb.data.foreach_set("co", g2b(c.P + d).astype(np.float32).ravel())
            LIDK[0] = 1.0
    moving = sum(1 for s_ in stats if s_[1] > 1e-6)
    print("shapes", nm, len(ALL), "moving", moving, "max", round(max(s_[1] for s_ in stats), 4))
json.dump({"arkit": ARKIT, "speech": SPEECH, "expressions": EXPR, "inbetweens": {"mesh": "Eyelids", "keys": {k: [round(x * 100) for x in v] for k, v in INB.items()}}}, open(os.path.join(TMPD, "shapes.json"), "w"), indent=1)
save(OUT)
print("STAGE C OK", len(ALL))
