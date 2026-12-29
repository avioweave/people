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
        lipish = np.isin(c.tags, ["lip", "corner", "tunnel1", "tunnel2"])
        w = np.where(lipish, lat, w)
    return w


def prof(x, width=MW * 1.06, p=0.6):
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
        d += lips_open(c, 0.002 * deg / 20, 0.004 * deg / 20)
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


def eye_look(c, sgn, yaw=0.0, pitch=0.0):
    """Slide the iris/cornea along the lens surface. yaw > 0 moves toward the character's left (+x), pitch > 0 up."""
    d = zeros(c)
    if c.kind != "Irises":
        return d
    e = eye_frame(sgn)
    m = c.eyeside * sgn > 0
    ps, pu, po = attr(c.o, "ps"), attr(c.o, "pu"), attr(c.o, "poff")
    ss = ps[m] + e["Rc"] * yaw; uu = pu[m] + e["Rc"] * pitch
    a, b = e["a"] * 0.975, e["b"] * 0.965
    osc, ouc = e["outline"]
    es = (ss - osc) / a; eu = (uu - ouc) / b
    rr = np.sqrt(es ** 2 + eu ** 2); out = rr > 1
    k = np.where(out, 1 / np.maximum(rr, 1e-9), 1.0)
    ns = np.where(out, osc + es * k * a, ss); nu = np.where(out, ouc + eu * k * b, uu)
    off = np.where(out, -0.0025 - 0.004 * np.clip(rr - 1, 0, 1), po[m])
    d[m] = quad_surf(e, ns, nu, off) - c.P[m]
    return d


LENS = {}
def lens_bvh(sgn):
    if sgn not in LENS:
        o = bpy.data.objects["Eyes"]
        V, Tt = mesh_tris_g(o)
        keep = (V[Tt].mean(1)[:, 0] * sgn) > 0
        LENS[sgn] = bvh_of([(V, Tt[keep])])
    return LENS[sgn]


def surf_exact(sgn, ss, uu, off):
    e = eye_frame(sgn)
    out = []
    for s_, u_, o_ in zip(ss, uu, off):
        org = e["m"] + s_ * e["S"] + u_ * e["U"] + 0.08 * e["f"]
        best = None
        for bv in (lens_bvh(sgn), BVH_SKIN):
            p, dist = ray_g(bv, org, -e["f"], 0.3)
            if p is not None and (best is None or dist < best[1]):
                best = (p, dist)
        out.append((best[0] if best else org - 0.08 * e["f"]) + o_ * e["f"])
    return np.array(out)


def surf_max(sgn, ss, uu, off):
    e = eye_frame(sgn)
    q = quad_surf(e, np.asarray(ss, float), np.asarray(uu, float), np.zeros(len(ss)))
    out = []
    for i in range(len(ss)):
        org = e["m"] + ss[i] * e["S"] + uu[i] * e["U"] + 0.08 * e["f"]
        p, dist = ray_g(BVH_SKIN, org, -e["f"], 0.3)
        base = q[i]
        if p is not None and (p - q[i]) @ e["f"] > 0:
            base = p
        out.append(base + off[i] * e["f"])
    return np.array(out)


def lids(c, sgn, up_frac, lo_frac, exact=False):
    """Close the lids of one eye: fractions of the full blink for the upper and lower lid."""
    d = zeros(c)
    if c.kind != "Eyelids":
        return d
    islid = attr(c.o, "islid", 0.0) > 0.5
    upper = attr(c.o, "upper", 0.0) > 0.5
    m = islid & (c.eyeside * sgn > 0)
    if not exact:
        Cc = np.stack([attr(c.o, "cx"), attr(c.o, "cy"), attr(c.o, "cz")], 1)
        fr = np.where(upper, up_frac, lo_frac)
        d[m] = (Cc[m] - c.P[m]) * fr[m, None]
        return d
    ls, lu0, lu1, lo1 = attr(c.o, "ls"), attr(c.o, "lu0"), attr(c.o, "lu1"), attr(c.o, "lo1")
    idx = np.where(m)[0]
    fr = np.where(upper[idx], up_frac, lo_frac)
    uu = lu0[idx] + (lu1[idx] - lu0[idx]) * fr
    off = np.where(fr > 0.1, lo1[idx], -0.006)
    Q = surf_max(sgn, ls[idx], uu, off)
    d[idx] = Q - c.P[idx]
    return d


def eye_scale(c, sgn, k):
    d = zeros(c)
    if c.kind not in ("Eyes", "Irises", "EyeHighlights", "Eyelids"):
        return d
    e = eye_frame(sgn)
    m = (c.P[:, 0] * sgn > 0)
    if c.kind == "Eyelids":
        m &= attr(c.o, "islid", 0.0) < 0.5
    ctr = e["m"] + e["outline"][0] * e["S"] + e["outline"][1] * e["U"]
    Q = c.P[m] - ctr
    # grow in the eye plane (wider/taller), not toward the viewer
    inplane = Q - np.outer(Q @ e["f"], e["f"])
    d[m] = inplane * k
    return d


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
        # skin: column-wise remap between the mouth line and the chin / nose, widened near the mouth, then onto the sculpt
        skin = ~lipish & ~tun & (P[:, 2] > 0.05)
        Y_CHIN, Y_NOSE = 0.505, 0.685
        lat = smoothstep(0.115, 0.07, np.abs(x))
        wide = 1 + (xs - 1) * lat * np.exp(-((P[:, 1] - MY) / 0.05) ** 2)
        Q = P.copy()
        Q[:, 0] = x * wide
        txq = np.clip(Q[:, 0], -0.066, 0.066)
        below = skin & (P[:, 1] < MY) & (P[:, 1] > Y_CHIN)
        s_lo = (yl(txq) - Y_CHIN) / (MY - Y_CHIN)
        s_lo = 1 + (s_lo - 1) * lat
        Q[below, 1] = Y_CHIN + (P[below, 1] - Y_CHIN) * s_lo[below]
        above = skin & (P[:, 1] >= MY) & (P[:, 1] < Y_NOSE)
        s_up = (Y_NOSE - yu(txq)) / (Y_NOSE - MY)
        s_up = 1 + (s_up - 1) * lat
        Q[above, 1] = Y_NOSE - (Y_NOSE - P[above, 1]) * s_up[above]
        moved = skin & ((below | above) | (np.abs(Q[:, 0] - x) > 1e-5))
        idx = np.where(moved)[0]
        R, hit = ray_skin(Q[idx])
        # fade the snap onto the sculpt toward the edge of the remapped area (a hard edge leaves a visible step)
        yq = P[idx, 1]
        wsn = (smoothstep(0.118, 0.075, np.abs(x[idx])) * smoothstep(Y_CHIN, Y_CHIN + 0.045, yq)
               * smoothstep(Y_NOSE, Y_NOSE - 0.035, yq))
        wsn = np.where(hit, wsn, 0.0); R = np.where(hit[:, None], np.nan_to_num(R), Q[idx])
        Q[idx] = Q[idx] + (R - Q[idx]) * wsn[:, None]
        T[moved] = Q[moved]
        # tunnel rings follow their lip vertex (nearest lip vertex on the same side)
        li = np.where(lipish)[0]
        for i in np.where(tun)[0]:
            cand = li[(np.sign(c.side[li]) == np.sign(c.side[i])) | (tags[li] == "corner")]
            j = cand[np.argmin(np.abs(P[cand, 0] - P[i, 0] / (1 - 0.05 * int(tags[i][-1]))))]
            T[i] = P[i] + (T[j] - P[j]) + np.array([0, 0, -0.002])
        d = T - P
    elif c.kind == "Tongue":
        tr = json.load(open(os.path.join(TMPD, "tongue_rest.json")))
        ctr = np.array(tr["center"])
        orig = (P - np.array(tr["offset"]) - ctr) / tr["scale"] + ctr
        d = orig - P
    elif c.kind == "MouthCavity":
        cc = Vm.mean(0)
        orig = (P - np.array([0, 0, -0.006]) - cc) / 0.93 + cc
        d = (orig - P) * 0.85
    return d


# ---------------------------------------------------------------- the shape table
def shape(c, name):
    L, R = 1, -1
    if name.startswith("eyeBlink"):
        s = L if name.endswith("Left") else R
        return lids(c, s, 1.0, 1.0) + hide_highlights(c, s)
    if name.startswith("eyeSquint"):
        s = L if name.endswith("Left") else R
        return lids(c, s, 0.08, 0.42, exact=True) + (corner(c, s, (0, 0, 0)) * 0) + region_lift(c, s)
    if name.startswith("eyeWide"):
        s = L if name.endswith("Left") else R
        return eye_scale(c, s, 0.07) + brows(c, s, 0.004, 0.004)
    if name.startswith("eyeLook"):
        s = L if name.endswith("Left") else R
        deg = np.radians
        if "Up" in name: return eye_look(c, s, pitch=deg(7))
        if "Down" in name: return eye_look(c, s, pitch=-deg(7))
        if "In" in name: return eye_look(c, s, yaw=-s * deg(10))
        if "Out" in name: return eye_look(c, s, yaw=s * deg(10))
    if name == "jawOpen": return jaw_open(c, 20)
    if name == "jawForward": return translate_w(c, c.jaw, [0, 0, 0.008])
    if name in ("jawLeft", "jawRight"):
        s = L if name == "jawLeft" else R
        return translate_w(c, c.jaw, [0.010 * s, 0, 0])
    if name == "mouthClose":
        return -(jaw_open(c, 20) - lips_open(c, 0.002, 0.004)) * lip_fall(c)[:, None] * (c.kind == "Head")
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
        return region_lift(c, s) + lids(c, s, 0.0, 0.25, exact=True)
    if name.startswith("noseSneer"):
        s = L if name.endswith("Left") else R
        d = zeros(c)
        if c.kind == "Head":
            w = region(c, s * 0.022, 0.675, 0.03, 0.025, 0.15)
            d += translate_w(c, w, [0, 0.004, 0.0])
            d += lips_open(c, 0.003, 0.0, sided=s)
        return d
    if name == "tongueOut":
        d = lips_open(c, 0.003, 0.010)
        if c.kind == "Tongue":
            P = c.P
            z0 = P[:, 2].min(); z1 = P[:, 2].max()
            t = np.clip((P[:, 2] - z0) / (z1 - z0), 0, 1)
            d[:, 2] = 0.045 * t ** 1.2 + 0.01
            d[:, 1] = -0.006 * t + 0.02 * (1 - t) * 0 + 0.012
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
        return happy_mouth(c) + lids(c, L, 0.0, 0.18, exact=True) + lids(c, R, 0.0, 0.18, exact=True) + brows(c, L, 0.004, 0.003) + brows(c, R, 0.004, 0.003)
    if name == "surprised":
        return jaw_open(c, 13) + pucker(c, 0.2, 0.006) + lips_open(c, 0.006, 0.010) + brows(c, L, 0.014, 0.012) + brows(c, R, 0.014, 0.012) + eye_scale(c, L, 0.06) + eye_scale(c, R, 0.06)
    if name == "curious":
        return brows(c, L, 0.006, 0.014) + brows(c, R, -0.004, -0.002) + translate_w(c, mouth_w(c, 0.07, 0.04) * (c.kind != "Teeth"), [0.008, 0, 0]) + pucker(c, 0.12, 0.004) + lids(c, R, 0.12, 0.2, exact=True) + eye_look(c, L, yaw=np.radians(6), pitch=np.radians(3)) + eye_look(c, R, yaw=np.radians(6), pitch=np.radians(3))
    if name == "sad":
        return brows(c, L, 0.012, -0.004, -0.002) + brows(c, R, 0.012, -0.004, -0.002) + corner(c, L, (0.002, -0.012, -0.002)) + corner(c, R, (0.002, -0.012, -0.002)) + lids(c, L, 0.30, 0.0, exact=True) + lids(c, R, 0.30, 0.0, exact=True) + eye_look(c, L, pitch=-np.radians(4)) + eye_look(c, R, pitch=-np.radians(4))
    if name == "blink":
        return lids(c, L, 1, 1) + lids(c, R, 1, 1) + hide_highlights(c, L) + hide_highlights(c, R)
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
        kb = o.shape_key_add(name=name, from_mix=False)
        kb.data.foreach_set("co", g2b(c.P + d).astype(np.float32).ravel())
        stats.append((name, float(np.abs(d).max())))
    moving = sum(1 for s_ in stats if s_[1] > 1e-6)
    print("shapes", nm, len(ALL), "moving", moving, "max", round(max(s_[1] for s_ in stats), 4))
json.dump({"arkit": ARKIT, "speech": SPEECH, "expressions": EXPR}, open(os.path.join(TMPD, "shapes.json"), "w"), indent=1)
save(OUT)
print("STAGE C OK", len(ALL))
