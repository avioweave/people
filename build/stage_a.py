"""Stage A: clean the Astra base and rebuild the parts that must move.

Run:  build/bl.sh <private>/Saucer-Academy-Pilot.blend --python build/stage_a.py -- .tmp/stageA.blend
- drops the sculpted-smile head, the mitten hands, the painted-iris eye texture and the cheek overlay patches
- new head (quad lat-long, closed neutral mouth slit with a lip tunnel) fitted radially to Astra's head; the
  sculpted smile is kept as the reference for the `happy` shape (object `_ref_head`, never exported)
- new hands: palm, thumb and three fingers (the sheets' count), joined inside the cuff
- eyes: Astra's eye lens becomes the sclera; a movable iris patch (kit Iris.png), a cornea, fixed catchlights
- blinking lids that slide over the lens; Astra's lash line stays
- mouth cavity (Astra's mouth bag, recessed), teeth and tongue joined; a green under-body for the outfit toggle
"""
import sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from bcommon import *
from lib.mesh import Part, merge, warp, grid_faces, loft, tube, ellipsoid, catmull, resample, norm, smoothstep, orient_outward, closest_on_curve, TILE

OUT = sys.argv[sys.argv.index("--") + 1]
KIT = os.path.expanduser("~/files/private/academy-alien-reference/20261228-pbr")
TEX = os.path.join(REPO, ".tmp", "tex"); os.makedirs(TEX, exist_ok=True)
HC = np.array([0.0, 0.698, 0.004])
MOUTH_Y = 0.630
MOUTH_HALF = 0.046
HEAD_LODS = {"high": (100, 76), "medium": (64, 50), "low": (40, 32)}
LIP_BAND = 0.0085       # rad: rows at PHI_M +- LIP_BAND hug the lip edge
LIP_GAP = 0.0010        # m: each lip sits this far off the mouth line at rest (centre)

scene = bpy.context.scene

# ---------------------------------------------------------------- kit materials not in the Astra file
with bpy.data.libraries.load(os.path.join(KIT, "Saucer-Academy-Materials.blend"), link=False) as (src, dst):
    dst.materials = [m for m in src.materials if m in ("SA_Sclera", "SA_Pupil") and m not in bpy.data.materials]

# make every mesh single-user, then bake transforms into the meshes
for o in bpy.data.objects:
    if o.type == "MESH" and o.data.users > 1:
        o.data = o.data.copy()
apply_all_transforms()
for o in list(bpy.data.objects):
    if o.type in ("EMPTY", "LIGHT", "CAMERA"):
        bpy.data.objects.remove(o)

OB = {o.name: o for o in bpy.data.objects}
# web budget: thin out Astra's densest smooth pieces (they keep their shape; quads where un-subdivide applies)
def thin(o, kind, val):
    m = o.modifiers.new("thin", "DECIMATE")
    if kind == "unsub":
        m.decimate_type = "UNSUBDIV"; m.iterations = val
    else:
        m.decimate_type = "COLLAPSE"; m.ratio = val
    with bpy.context.temp_override(object=o, active_object=o):
        bpy.ops.object.modifier_apply(modifier=m.name)
for nm in ("Ear.L", "Ear.R"):
    thin(OB[nm], "collapse", 0.5)
for nm in ("Stalk.L", "Stalk.R", "Tip.L", "Tip.R", "Tongue", "Tongue.001", "Brow.L", "Brow.R",
           "Eyelid.L", "Eyelid.R", "Milk tooth", "Milk tooth.001"):
    thin(OB[nm], "collapse", 0.5)
for nm in ("Collar", "Ankle.L", "Ankle.R", "Badge bezel", "Clasp bezel", "Cuff.L", "Cuff.R", "Wrist seal.L", "Wrist seal.R",
           "Shoulder piping.L", "Shoulder piping.R", "Waist ribbon", "Badge mount", "Clasp mount", "Badge inset", "Clasp inset"):
    thin(OB[nm], "collapse", 0.45)
head_src = OB["Head • smile sculpt"]
ref_coll = bpy.data.collections.new("_ref"); scene.collection.children.link(ref_coll)
for c in head_src.users_collection:
    c.objects.unlink(head_src)
ref_coll.objects.link(head_src); head_src.name = "_ref_head"
ref_coll.hide_render = True

Vs, Ts = mesh_tris_g(head_src, {"SA_Skin"})
Vm, Tm = mesh_tris_g(head_src, {"SA_Mouth"})
BVH_SKIN = bvh_of([(Vs, Ts)])

# ears tilted up 30 deg (side view vs the sheets: about 60 deg above horizontal): bend about where each ear leaves the skin, base stays put
EAR_TILT = np.radians(30.0)
ear_tilt = {}
for nm in ("Ear.L", "Ear.R"):
    o = OB[nm]; P = obj_verts_g(o)
    out = np.zeros(len(P))
    for i_, p_ in enumerate(P):
        d_ = p_ - HC; L_ = np.linalg.norm(d_)
        q_, dist_ = ray_g(BVH_SKIN, HC, d_ / L_, 1.0)
        out[i_] = L_ - (dist_ if q_ is not None else L_)
    piv = P[np.abs(out) < 0.003].mean(0)
    w = smoothstep(0.0, 0.02, out)
    Q = P - piv
    ang = EAR_TILT * w
    c_, s_ = np.cos(ang), np.sin(ang)
    P2 = np.stack([Q[:, 0], Q[:, 1] * c_ - Q[:, 2] * s_, Q[:, 1] * s_ + Q[:, 2] * c_], 1) + piv
    set_verts_g(o, P2)
    ear_tilt[nm] = dict(pivot=piv.tolist(), deg=30.0)
    print("ear tilt", nm, "pivot", piv)
json.dump(ear_tilt, open(os.path.join(REPO, ".tmp", "ear_tilt.json"), "w"), indent=1)


# ---------------------------------------------------------------- head
def ray_r(D):
    out = np.full(len(D), np.nan)
    for i, d in enumerate(D):
        p, dist = ray_g(BVH_SKIN, HC, d, 1.0)
        if p is not None:
            out[i] = dist
    return out


def sph(th, ph):
    return np.stack([np.cos(ph) * np.sin(th), np.sin(ph), np.cos(ph) * np.cos(th)], -1)


# mouth-line latitude: scan straight ahead (the front is a hole there, so use the sides' fill later)
ph_scan = np.radians(np.linspace(-40, 10, 501))
# measure on a column just outside the mouth hole and carry its radius to the centre line
r_side = ray_r(sph(np.full_like(ph_scan, np.radians(24)), ph_scan))
yy = HC[1] + np.sin(ph_scan) * np.nan_to_num(r_side, nan=0.22)
PHI_M = float(ph_scan[np.argmin(np.abs(yy - MOUTH_Y))])
print("mouth latitude", np.degrees(PHI_M))
EYE_PHI = np.radians(4.0)


def fill_holes(R, hole, iters=1500):
    R = R.copy()
    R[hole] = np.nanmean(R[~hole])
    for _ in range(iters):
        up = np.roll(R, -1, 0); dn = np.roll(R, 1, 0); lf = np.roll(R, 1, 1); rt = np.roll(R, -1, 1)
        up[-1] = R[-1]; dn[0] = R[0]
        avg = (up + dn + lf + rt) / 4
        R[hole] = avg[hole]
    return R


def build_head(NU, NV):
    ud = lambda x: 1 + 2.4 * np.exp(-(((x - 0.5) * 2 * np.pi) / 0.5) ** 2)
    vd = lambda x: 1 + 2.2 * np.exp(-((((x - 0.5) * np.pi) - PHI_M) / 0.16) ** 2) + 0.9 * np.exp(-((((x - 0.5) * np.pi) - EYE_PHI) / 0.3) ** 2)
    u = warp(ud, NU); v = warp(vd, NV)
    th = (u - 0.5) * 2 * np.pi; ph = (v - 0.5) * np.pi
    rm = int(np.argmin(np.abs(ph[1:-1] - PHI_M))) + 1
    ph[rm] = PHI_M; v[rm] = PHI_M / np.pi + 0.5
    # two rows hugging the lip line: the painted mouth line lives only between them, so an opening mouth carries
    # a thin dark rim at the lip edge instead of stretching the line into an outline around the opening
    ph = np.sort(np.concatenate([ph, [PHI_M - LIP_BAND, PHI_M + LIP_BAND]]))
    v = ph / np.pi + 0.5
    NV = len(ph) - 1
    rm = int(np.argmin(np.abs(ph - PHI_M)))
    TH, PH = np.meshgrid(th, ph)
    D = sph(TH, PH).reshape(-1, 3)
    R = ray_r(D).reshape(NV + 1, NU + 1)
    hole = np.isnan(R)
    # the seam column duplicates column 0; poles take the mean
    Rf = fill_holes(R[:, :NU], hole[:, :NU])
    # keep the muzzle's curvature across the mouth hole: quadratic fit to a band of known radii around it
    Hh = hole[:, :NU]
    if Hh.any():
        THm, PHm = np.meshgrid(th[:NU], ph)
        rr = np.where(Hh)
        t0, t1 = THm[Hh].min(), THm[Hh].max(); p0, p1 = PHm[Hh].min(), PHm[Hh].max()
        band = (~Hh) & (THm > t0 - 0.25) & (THm < t1 + 0.25) & (PHm > p0 - 0.2) & (PHm < p1 + 0.2) & ~np.isnan(R[:, :NU])
        X = lambda a, b: np.stack([np.ones_like(a), a, b, a * a, a * b, b * b, a ** 3, b ** 3, a * a * b, a * b * b], -1)
        coef, *_ = np.linalg.lstsq(X(THm[band], PHm[band]), R[:, :NU][band], rcond=None)
        Rq = X(THm, PHm) @ coef
        Rf[Hh] = Rq[Hh]
        # relax the seam between fit and measured data a little
        for _ in range(60):
            up_ = np.roll(Rf, -1, 0); dn_ = np.roll(Rf, 1, 0); lf_ = np.roll(Rf, 1, 1); rt_ = np.roll(Rf, -1, 1)
            Rf[Hh] = 0.5 * Rf[Hh] + 0.125 * (up_ + dn_ + lf_ + rt_)[Hh]
    Rf = np.hstack([Rf, Rf[:, :1]])
    Rf[0, :] = Rf[0].mean(); Rf[-1, :] = Rf[-1].mean()
    V = HC + D * Rf.reshape(-1, 1)
    C = NU + 1
    idx = lambda r, c: r * C + c
    r_front = Rf[rm, np.argmin(np.abs(th))]
    thc = np.arcsin(MOUTH_HALF / (r_front * np.cos(PHI_M)))
    c0 = int(np.argmin(np.abs(th + thc))); c1 = int(np.argmin(np.abs(th - thc)))
    # resting mouth: corners a touch higher than the centre (friendly, still neutral)
    for r in range(NV + 1):
        for c in range(C):
            t = th[c] / thc
            if abs(th[c]) < thc * 2.2:
                fall = np.exp(-((ph[r] - PHI_M) / 0.16) ** 2) * np.exp(-(max(abs(t) - 1, 0) / 0.8) ** 2)
                V[idx(r, c), 1] += 0.0014 * min(t * t, 1.3) * fall
    UV = np.stack(np.meshgrid(u, v), -1).reshape(-1, 2)
    weld = np.arange((NV + 1) * C).reshape(NV + 1, C); weld[:, NU] = weld[:, 0]; weld[0, :] = weld[0, 0]; weld[NV, :] = weld[NV, 0]
    weld = list(weld.reshape(-1)); V = list(V); UV = list(UV)
    n0 = len(V)
    side = [0.0] * n0; tag = [""] * n0
    low = {}
    nxt = max(weld) + 1
    for c in range(c0 + 1, c1):
        low[c] = len(V); V.append(V[idx(rm, c)].copy()); UV.append(UV[idx(rm, c)].copy()); weld.append(nxt); nxt += 1
        side.append(-1.0); tag.append("lip")
        side[idx(rm, c)] = 1.0; tag[idx(rm, c)] = "lip"
    tag[idx(rm, c0)] = "corner"; tag[idx(rm, c1)] = "corner"
    # v0.1.1: the closed mouth line is geometry, not paint: the lips rest 1.2 mm apart in the middle (tapering to
    # the corners) over a dark inner lip that meets behind them, so an opening mouth has no painted outline
    for c in range(c0 + 1, c1):
        t = th[c] / thc
        g = LIP_GAP * np.sqrt(max(0.0, 1 - t * t))
        V[idx(rm, c)] = V[idx(rm, c)] + np.array([0, g, 0]); V[low[c]] = V[low[c]] - np.array([0, g, 0])
    F = []
    for r in range(NV):
        for c in range(NU):
            a, b, d, e = idx(r, c), idx(r, c + 1), idx(r + 1, c), idx(r + 1, c + 1)
            if r + 1 == rm:
                d = low.get(c, d); e = low.get(c + 1, e)
            F += [[a, e, b], [a, d, e]]
    loop = [idx(rm, c0)] + [idx(rm, c) for c in range(c0 + 1, c1)] + [idx(rm, c1)] + [low[c] for c in range(c1 - 1, c0, -1)]
    loop_side = [0.0] + [1.0] * (c1 - c0 - 1) + [0.0] + [-1.0] * (c1 - c0 - 1)
    depth = [0.0, 0.0035, 0.010, 0.018]
    gap = [0.0, -LIP_GAP * 1.02, 0.0042, 0.0065]   # first ring meets its partner behind the lips: a dark slit at rest, and an open lip rolls inward
    rings = [loop]
    for k in range(1, len(depth)):
        ring = []
        for i, vi in enumerate(loop):
            p = np.array(V[vi], float); q = p.copy()
            q[2] -= depth[k]; q[0] *= (1 - 0.015 * k)   # v0.1.1: the sleeve stays wide so the open corners show it, not the inside of the head
            w = max(0.0, 1 - abs(p[0]) / (MOUTH_HALF * 1.1)) ** 0.5
            q[1] += gap[k] * loop_side[i] * w
            ring.append(len(V)); V.append(q); UV.append(np.array(UV[vi], float)); weld.append(nxt); nxt += 1
            side.append(loop_side[i]); tag.append("tunnel%d" % k)
        rings.append(ring)
    tf = []
    nl = len(loop)
    for k in range(1, len(rings)):
        for i in range(nl):
            a, b = rings[k - 1][i], rings[k - 1][(i + 1) % nl]; d, e = rings[k][i], rings[k][(i + 1) % nl]
            tf += [[a, b, e], [a, e, d]]
    V = np.array(V); UV = np.array(UV); tf = np.array(tf)
    t0 = tf[(c1 - c0) // 2 * 2]
    fn = np.cross(V[t0[1]] - V[t0[0]], V[t0[2]] - V[t0[0]])
    if fn[1] > 0:
        tf = tf[:, ::-1]
    F = np.array(F)
    mats = np.array(["SA_SkinFace"] * len(F) + ["SA_Mouth"] * len(tf), dtype=object)
    p = Part("Head", V, np.vstack([F, tf]), UV, mats, np.array(weld))
    w = p.weld
    good = (w[p.F[:, 0]] != w[p.F[:, 1]]) & (w[p.F[:, 1]] != w[p.F[:, 2]]) & (w[p.F[:, 0]] != w[p.F[:, 2]])
    p.F = p.F[good]; p.mat = p.mat[good]
    side = np.array(side); tag = np.array(tag, dtype=object)
    dd = norm(V - HC)
    below = (side == 0) & (tag == "") & (dd[:, 1] < np.sin(PHI_M))
    side[below] = -1.0
    side[(side == 0) & (tag == "")] = 1.0
    p.side = side; p.tag = tag
    d2 = norm(V - HC)
    p.UV1 = np.stack([np.arctan2(d2[:, 0], d2[:, 2]) * 0.23 / TILE, np.arcsin(np.clip(d2[:, 1], -1, 1)) * 0.23 / TILE], 1)
    info = dict(rm=rm, c0=c0, c1=c1, thc=float(thc), phi_m=PHI_M, NU=NU, NV=NV,
                th=th.tolist(), ph=ph.tolist(), R=Rf.tolist())
    return p, info


heads = {}
for lod, (NU, NV) in HEAD_LODS.items():
    heads[lod] = build_head(NU, NV)
    print("head", lod, heads[lod][0].n)

# ---------------------------------------------------------------- face texture (skin + blush mixed through the blush UV)
def face_texture(info, size=2048, strength=0.85):
    th = np.array(info["th"]); ph = np.array(info["ph"]); R = np.array(info["R"])
    NU = info["NU"]
    u = np.linspace(0, 1, NU + 1)  # warped u is monotonic in theta, so interpolate in theta directly
    px = (np.arange(size) + 0.5) / size
    TH = (px - 0.5) * 2 * np.pi
    PH = ((1 - px) - 0.5) * np.pi    # image row 0 = v 1 (top)
    # radius field on the image grid (bilinear over the irregular theta/phi grid)
    Rt = np.array([np.interp(TH, th, R[i]) for i in range(R.shape[0])])           # rows=phi grid, cols=image x
    Rimg = np.stack([np.interp(PH, ph, Rt[:, j]) for j in range(size)], 1)          # rows=image y
    THg, PHg = np.meshgrid(TH, PH)
    P = HC + sph(THg, PHg) * Rimg[..., None]
    bimg = bpy.data.images.load(os.path.join(KIT, "Face/Cheek_Blush.png"))
    bimg.colorspace_settings.name = "Non-Color"
    blush = np.array(bimg.pixels[:], np.float32).reshape(bimg.size[1], bimg.size[0], 4)[::-1]
    # second UV: a front projection centred on each cheek (where Astra's cheek patches sat)
    bu = (np.abs(P[..., 0]) - 0.142) / 0.150 + 0.5
    bv = (P[..., 1] - 0.612) / 0.106 + 0.5
    inside = (bu > 0) & (bu < 1) & (bv > 0) & (bv < 1) & (P[..., 2] > 0.0)
    bi = np.clip((bu * (blush.shape[1] - 1)).astype(int), 0, blush.shape[1] - 1)
    bj = np.clip(((1 - bv) * (blush.shape[0] - 1)).astype(int), 0, blush.shape[0] - 1)
    a = np.where(inside, blush[bj, bi, 3], 0.0)
    skin = np.array([158, 225, 139], np.float32) / 255
    bcol = np.array([255, 124, 109], np.float32) / 255
    # mix in linear light
    lin = lambda c: np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    srgb = lambda c: np.where(c <= 0.0031308, c * 12.92, 1.055 * np.power(np.maximum(c, 0), 1 / 2.4) - 0.055)
    m = (a * strength)[..., None]
    rgb = srgb(lin(skin) * (1 - m) + lin(bcol) * m)
    thc = info["thc"]; phm = info["phi_m"]
    tt = np.clip(np.abs(THg) / thc, 0, 1.2)
    width = 0.0066 * np.clip(1 - tt ** 4, 0.25, 1)
    dph = np.abs(PHg - phm)
    edge = np.clip((LIP_BAND - dph) / (0.3 * LIP_BAND), 0, 1)       # nothing outside the lip band rows
    line = np.exp(-(dph / width) ** 4) * edge * (np.abs(THg) < thc * 1.04) * (np.cos(THg) > 0)
    mc = np.array([0.30, 0.10, 0.14])
    line = line * 0.0     # v0.1.1: no painted mouth line (the slit is geometry)
    rgb = rgb * (1 - 0.95 * line[..., None]) + mc * 0.95 * line[..., None]
    img = np.dstack([rgb, a[..., None]])
    out = bpy.data.images.new("face_2048", size, size, alpha=True)
    out.colorspace_settings.name = "Non-Color"   # pixels already sRGB-encoded; store them as-is
    out.pixels.foreach_set(np.clip(img[::-1], 0, 1).astype(np.float32).ravel())
    out.filepath_raw = os.path.join(TEX, "face_2048.png"); out.file_format = "PNG"; out.save()
    bpy.data.images.remove(out); bpy.data.images.remove(bimg)
    return os.path.join(TEX, "face_2048.png")

face_png = face_texture(heads["high"][1])

# SA_SkinFace: SA_Skin's grain (normal/ORM on the tile UV) + the baked face colour on the face UV
skin = get_mat("SA_Skin")
face = skin.copy(); face.name = "SA_SkinFace"
nt = face.node_tree
bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
img = nt.nodes.new("ShaderNodeTexImage"); img.image = bpy.data.images.load(face_png); img.image.colorspace_settings.name = "sRGB"
uvn = nt.nodes.new("ShaderNodeUVMap"); uvn.uv_map = "FaceUV"; uvn.name = "FaceUVNode"
nt.links.new(uvn.outputs["UV"], img.inputs["Vector"])
for l in list(bsdf.inputs["Base Color"].links):
    nt.links.remove(l)
nt.links.new(img.outputs["Color"], bsdf.inputs["Base Color"])
# every other texture in the skin material reads the tile UV
for n in nt.nodes:
    if n.type == "UVMAP" and n.name != "FaceUVNode":
        n.uv_map = "TileUV"
    if n.type == "TEX_COORD":
        tc = n
        for l in list(n.outputs["UV"].links):
            t = nt.nodes.new("ShaderNodeUVMap"); t.uv_map = "TileUV"
            nt.links.new(t.outputs["UV"], l.to_socket)  # replaces the old link
face["blush_strength"] = 0.85

coll_main = scene.collection
lod_colls = {}
for lod in ("medium", "low"):
    c = bpy.data.collections.new("_lod_" + lod); scene.collection.children.link(c); lod_colls[lod] = c
    c.hide_render = True
head_objs = {}
for lod, (p, info) in heads.items():
    o = part_to_object(p, None, uv_names=("FaceUV", "TileUV"), coll=coll_main if lod == "high" else lod_colls[lod],
                       name="Head" if lod == "high" else "Head_" + lod)
    o["mouth"] = json.dumps({k: info[k] for k in ("rm", "c0", "c1", "thc", "phi_m")})
    head_objs[lod] = o
json.dump({lod: {k: v for k, v in info.items()} for lod, (p, info) in heads.items()}, open(os.path.join(REPO, ".tmp", "head_info.json"), "w"))

# ---------------------------------------------------------------- eyes, iris, cornea, catchlights, lids
def eye_model(o):
    E = obj_verts_g(o)
    m = E.mean(0)
    w, vec = np.linalg.eigh((E - m).T @ (E - m))
    f = vec[:, 0] * (1 if vec[2, 0] > 0 else -1)
    S = norm(np.cross([0, 1.0, 0], f)); U = norm(np.cross(f, S))
    s = (E - m) @ S; u = (E - m) @ U; h = (E - m) @ f
    sc, uc = (s.max() + s.min()) / 2, (u.max() + u.min()) / 2
    a, b = (s.max() - s.min()) / 2, (u.max() - u.min()) / 2
    front = h > np.percentile(h, 45)
    A = np.stack([np.ones(front.sum()), s[front], u[front], s[front] ** 2, s[front] * u[front], u[front] ** 2], 1)
    coef, *_ = np.linalg.lstsq(A, h[front], rcond=None)
    H = lambda ss, uu: coef[0] + coef[1] * ss + coef[2] * uu + coef[3] * ss * ss + coef[4] * ss * uu + coef[5] * uu * uu
    Rc = -1 / (coef[3] + coef[5])
    # Astra projected the painted eye from the front with the pupil at UV (0.5, 0.5): use her iris placement and size
    me = o.data
    uvl = me.uv_layers.active.data
    lv = np.array([l.vertex_index for l in me.loops]); luv = np.array([d.uv[:] for d in uvl])
    fr = front[lv]
    M = np.stack([s[lv][fr], u[lv][fr], np.ones(fr.sum())], 1)
    cu, *_ = np.linalg.lstsq(M, luv[fr], rcond=None)      # uv = [s u 1] @ cu
    Am = cu[:2].T; c0 = cu[2]
    ic = np.linalg.solve(Am, np.array([0.5, 0.5]) - c0)   # (s, u) of the pupil centre
    scale = np.sqrt(abs(np.linalg.det(Am)))              # uv per metre
    iris_r = 0.369 / scale
    c3 = m + ic[0] * S + ic[1] * U + H(ic[0], ic[1]) * f
    near = front & ((s - ic[0]) ** 2 + (u - ic[1]) ** 2 < (0.369 / np.sqrt(abs(np.linalg.det(Am)))) ** 2)
    print("lens vs quadric inside iris: max dev mm", float(np.abs(H(s[near], u[near]) - h[near]).max() * 1000) if near.any() else -1)
    print("eye", o.name, "iris centre s,u", ic, "outline centre", sc, uc, "iris r", iris_r, "a b", a, b, "Rc", Rc)
    return dict(coef=coef.tolist(), m=m, f=f, S=S, U=U, sc=float(ic[0]), uc=float(ic[1]), osc=sc, ouc=uc, a=a, b=b, H=H, Rc=Rc,
                pivot=c3 - f * Rc, front=c3, iris_r=iris_r)


def surf(em, ss, uu, off):
    ss = np.asarray(ss, float); uu = np.asarray(uu, float)
    return em["m"] + ss[..., None] * em["S"] + uu[..., None] * em["U"] + (em["H"](ss, uu) + off)[..., None] * em["f"]


def surf_exact(em, ss, uu, off):
    """Point on the outermost real surface (Astra's eye lens or the head skin) seen along -f, plus off along f."""
    ss = np.atleast_1d(np.asarray(ss, float)); uu = np.atleast_1d(np.asarray(uu, float)); off = np.broadcast_to(np.asarray(off, float), ss.shape)
    out = []
    for s_, u_, o_ in zip(ss.ravel(), uu.ravel(), off.ravel()):
        org = em["m"] + s_ * em["S"] + u_ * em["U"] + 0.08 * em["f"]
        best = None
        for bv in (em["bvh"], BVH_SKIN):
            p, dist = ray_g(bv, org, -em["f"], 0.3)
            if p is not None and (best is None or dist < best[1]):
                best = (p, dist)
        if best is None:
            best = (org - 0.08 * em["f"], 0)
        out.append(best[0] + o_ * em["f"])
    return np.array(out).reshape(ss.shape + (3,))


def surf_max(em, ss, uu, off):
    ss = np.atleast_1d(np.asarray(ss, float)); uu = np.atleast_1d(np.asarray(uu, float)); off = np.broadcast_to(np.asarray(off, float), ss.shape)
    q = surf(em, ss, uu, 0.0)
    out = []
    for i in range(len(ss)):
        org = em["m"] + ss[i] * em["S"] + uu[i] * em["U"] + 0.08 * em["f"]
        p, dist = ray_g(BVH_SKIN, org, -em["f"], 0.3)
        base = q[i]
        if p is not None and (p - q[i]) @ em["f"] > 0:
            base = p
        out.append(base + off[i] * em["f"])
    return np.array(out)


def disc_patch(em, name, r, off, mat, nr=8, na=40, bulge=0.0, center=(0, 0)):
    rr = np.linspace(0, 1, nr + 1); aa = np.linspace(0, 2 * np.pi, na + 1)
    RR, AA = np.meshgrid(rr, aa, indexing="ij")
    ss = em["sc"] + center[0] + r * RR * np.cos(AA); uu = em["uc"] + center[1] + r * RR * np.sin(AA)
    V = surf(em, ss, uu, off + bulge * (1 - RR ** 2)).reshape(-1, 3)
    F = grid_faces(nr + 1, na + 1, flip=False)
    weld = np.arange(len(V)).reshape(nr + 1, na + 1); weld[:, -1] = weld[:, 0]; weld[0, :] = weld[0, 0]
    UV = np.stack([0.5 + 0.5 * (RR * np.cos(AA)).reshape(-1), 0.5 + 0.5 * (RR * np.sin(AA)).reshape(-1)], 1)
    p = Part(name, V, F, UV, mat, weld.reshape(-1))
    p.attrs.update(ps=ss.reshape(-1), pu=uu.reshape(-1), poff=(off + bulge * (1 - RR ** 2)).reshape(-1))
    good = (p.weld[p.F[:, 0]] != p.weld[p.F[:, 1]]) & (p.weld[p.F[:, 1]] != p.weld[p.F[:, 2]]) & (p.weld[p.F[:, 0]] != p.weld[p.F[:, 2]])
    p.F = p.F[good]; p.mat = p.mat[good]
    orient_outward(p, lambda fc: np.broadcast_to(em["pivot"], fc.shape))
    return p


# ---------------------------------------------------------------- the eye as one rigid ball (v0.1.1)
# Astra's lens front is a sphere to 0.5 mm RMS: the eyeball becomes that sphere (centre C, radius R), extended well
# under the skin, so the whole stack (sclera, iris, cornea, catchlights) can turn rigidly about C (the eye bone's
# head) without anything clipping. Lids live on shells just outside the ball.
EYE_CAP_DEG = 76.0      # sclera cap half-angle (the visible white ends near 55-60 deg, where the ball meets the skin; deeper would reach the mouth corners)
LID_REST_OFF = 0.0026   # lids at rest: 2.6 mm outside the ball (clears the cornea bulge), under the skin


def sphere_fit(P):
    A = np.c_[2 * P, np.ones(len(P))]; b = (P ** 2).sum(1)
    x = np.linalg.lstsq(A, b, rcond=None)[0]; c = x[:3]
    return c, float(np.sqrt(x[3] + c @ c))


def sdir(em, ss, uu):
    """Lens (s, u) -> direction from C: orthographic along f near the middle, continued smoothly past the rim."""
    ss = np.asarray(ss, float); uu = np.asarray(uu, float)
    ds = ss - em["c0"][0]; du = uu - em["c0"][1]
    rho = np.hypot(ds, du); R = em["R"]; r0 = 0.8 * R
    th = np.where(rho <= r0, np.arcsin(np.clip(rho / R, 0, 1)), np.arcsin(0.8) + (rho - r0) / (0.6 * R))
    k = np.sin(th) / np.maximum(rho, 1e-12)
    return np.cos(th)[..., None] * em["f"] + (k * ds)[..., None] * em["S"] + (k * du)[..., None] * em["U"]


def ssurf(em, ss, uu, off):
    ss = np.asarray(ss, float)
    off = np.broadcast_to(np.asarray(off, float), ss.shape)
    return em["C"] + (em["R"] + off)[..., None] * sdir(em, ss, uu)


def skin_r(em, D):
    """Distance from C to the head skin along each direction (nan: no hit)."""
    out = np.full(len(D), np.nan)
    for i, d in enumerate(D):
        p, dist = ray_g(BVH_SKIN, em["C"], d, 1.0)
        if p is not None:
            out[i] = dist
    return out


def hide_u(em, ss, sg, off):
    """For each column s: the first u (going up for sg=+1, down for -1) where a point `off` outside the ball is
    under the skin by 0.6 mm or more."""
    us = em["uc"] + sg * np.linspace(0.0, 0.11, 221)
    out = []
    for s_ in ss:
        D = sdir(em, np.full(len(us), s_), us)
        r = skin_r(em, D)
        ok = np.nan_to_num(r, nan=0) > em["R"] + off + 0.0006
        # first index after which it stays hidden for 3 mm
        j = next((k for k in range(len(us) - 6) if ok[k:k + 6].all()), len(us) - 1)
        out.append(us[j])
    return np.array(out)


def disc_patch(em, name, r, off, mat, nr=8, na=40, bulge=0.0, center=(0, 0)):
    rr = np.linspace(0, 1, nr + 1); aa = np.linspace(0, 2 * np.pi, na + 1)
    RR, AA = np.meshgrid(rr, aa, indexing="ij")
    ss = em["sc"] + center[0] + r * RR * np.cos(AA); uu = em["uc"] + center[1] + r * RR * np.sin(AA)
    V = ssurf(em, ss, uu, off + bulge * (1 - RR ** 2)).reshape(-1, 3)
    F = grid_faces(nr + 1, na + 1, flip=False)
    weld = np.arange(len(V)).reshape(nr + 1, na + 1); weld[:, -1] = weld[:, 0]; weld[0, :] = weld[0, 0]
    UV = np.stack([0.5 + 0.5 * (RR * np.cos(AA)).reshape(-1), 0.5 + 0.5 * (RR * np.sin(AA)).reshape(-1)], 1)
    p = Part(name, V, F, UV, mat, weld.reshape(-1))
    good = (p.weld[p.F[:, 0]] != p.weld[p.F[:, 1]]) & (p.weld[p.F[:, 1]] != p.weld[p.F[:, 2]]) & (p.weld[p.F[:, 0]] != p.weld[p.F[:, 2]])
    p.F = p.F[good]; p.mat = p.mat[good]
    orient_outward(p, lambda fc: np.broadcast_to(em["C"], fc.shape))
    return p


def sclera_part(em, name, nt=30, na=56):
    th = np.radians(np.linspace(0, EYE_CAP_DEG, nt + 1)); aa = np.linspace(0, 2 * np.pi, na + 1)
    TH, AA = np.meshgrid(th, aa, indexing="ij")
    D = (np.cos(TH)[..., None] * em["f"] + (np.sin(TH) * np.cos(AA))[..., None] * em["S"]
         + (np.sin(TH) * np.sin(AA))[..., None] * em["U"])
    V = (em["C"] + em["R"] * D).reshape(-1, 3)
    F = grid_faces(nt + 1, na + 1, flip=False)
    weld = np.arange(len(V)).reshape(nt + 1, na + 1); weld[:, -1] = weld[:, 0]; weld[0, :] = weld[0, 0]
    UV = np.stack([0.5 + 0.5 * (TH / TH.max() * np.cos(AA)).reshape(-1), 0.5 + 0.5 * (TH / TH.max() * np.sin(AA)).reshape(-1)], 1)
    p = Part(name, V, F, UV, "SA_Sclera", weld.reshape(-1))
    good = (p.weld[p.F[:, 0]] != p.weld[p.F[:, 1]]) & (p.weld[p.F[:, 1]] != p.weld[p.F[:, 2]]) & (p.weld[p.F[:, 0]] != p.weld[p.F[:, 2]])
    p.F = p.F[good]; p.mat = p.mat[good]
    orient_outward(p, lambda fc: np.broadcast_to(em["C"], fc.shape))
    return p


def lid_part(em, upper, side, nw=18, ext=1.05):
    """Lids on shells outside the eyeball. Rest: 1.2 mm outside the ball, just past where the ball goes under the
    skin (hidden). Closed: over the eye and the cornea bulge. Every shape evaluates the lid on its shell."""
    a, b, sc, uc = em["a"], em["b"], em["osc"], em["ouc"]
    ws = np.linspace(-1, 1, nw + 1)
    ss = sc + ws * a * ext
    ell = np.sqrt(np.clip(1 - ws ** 2, 0, 1))
    sg = 1 if upper else -1
    hid = hide_u(em, ss, sg, LID_REST_OFF)
    edge_rest = hid + sg * 0.0015
    edge_close = em["uc"] - 0.004 - 0.05 * b * ell + (0.0 if upper else 0.004 * ell)   # meet a little below the middle
    top = np.where(sg > 0, np.maximum(uc + b + 0.022, edge_rest + 0.03), edge_rest - 0.02)   # the lower lid stays clear of the mouth
    if upper:   # (u step, closed offset, lash)
        rows = [(0, 0.0120, 1), (0.0024, 0.0128, 1), (0.0058, 0.0128, 1), (0.0092, 0.0115, 1), (0.0128, 0.0100, 0)]
    else:
        rows = [(0, 0.0115, 0), (0.003, 0.0110, 0), (0.007, 0.0095, 0)]
    nrest = 11
    U0, U1, O0, O1, lash, rowt, SS = [], [], [], [], [], [], []
    NR = len(rows) + nrest
    for ri in range(NR):
        t = ri / (NR - 1)
        for i in range(len(ws)):
            if ri < len(rows):
                du, co, la = rows[ri]
                u0 = edge_rest[i] + sg * du; u1 = edge_close[i] + sg * du; oc = co
            else:
                tt = (ri - len(rows) + 1) / nrest
                l0 = edge_rest[i] + sg * rows[-1][0]; l1 = edge_close[i] + sg * rows[-1][0]
                u0 = l0 + (top[i] - l0) * tt; u1 = l1 + (top[i] - l1) * tt; la = 0
                base = rows[-1][1]
                oc = LID_REST_OFF + (base - LID_REST_OFF) * np.clip((1 - tt) / 0.45, 0, 1)   # stays clear of the cornea and catchlights until well under the skin
            U0.append(u0); U1.append(u1); O0.append(LID_REST_OFF); O1.append(oc); lash.append(la); rowt.append(t); SS.append(ss[i])
    SS = np.array(SS)
    V = ssurf(em, SS, np.array(U0), np.array(O0))
    Vc = ssurf(em, SS, np.array(U1), np.array(O1))
    lash = np.array(lash)
    F = grid_faces(NR, len(ws), flip=not upper)
    fm = np.array(["SA_Brow" if lash[f].sum() >= 3 else "SA_Skin" for f in F], dtype=object)
    UV = np.stack([SS / TILE, np.repeat(np.arange(NR), len(ws)) * 0.004 / TILE], 1)
    p = Part(("LidUp" if upper else "LidLo") + side, V, F, UV, fm)
    orient_outward(p, lambda fc: np.broadcast_to(em["C"], fc.shape))
    p.attrs.update(cx=Vc[:, 0], cy=Vc[:, 1], cz=Vc[:, 2], rowt=np.array(rowt), upper=np.full(len(V), float(upper)),
                   ls=SS, lu0=np.array(U0), lu1=np.array(U1), lo0=np.array(O0), lo1=np.array(O1), islid=np.ones(len(V)))
    p.side[:] = 1.0; p.tag[:] = "lid"
    return p


eyes_info = {}
eye_parts, iris_parts, hl_parts, lid_parts = [], [], [], []
for side, nm in (("L", "Eye.L"), ("R", "Eye.R")):
    o = OB[nm]
    em = eye_model(o)
    E = obj_verts_g(o)
    hE = (E - em["m"]) @ em["f"]
    C, Rs = sphere_fit(E[hE > np.percentile(hE, 45)])
    em["C"] = C; em["R"] = Rs; em["pivot"] = C
    em["c0"] = np.array([(C - em["m"]) @ em["S"], (C - em["m"]) @ em["U"]])
    print("eye", side, "ball centre", C, "radius", Rs)
    sgn = 1.0 if side == "L" else -1.0
    ri = em["iris_r"]
    iris = disc_patch(em, "Iris" + side, ri, 0.0012, "SA_Iris", nr=8, na=36)
    cornea = disc_patch(em, "Cornea" + side, ri * 1.08, 0.0016, "SA_Cornea", nr=6, na=36, bulge=0.0038)
    ir = merge("Iris" + side, [iris, cornea]); ir.tag[:] = "iris"; ir.side[:] = 1.0
    ir.attrs["eyeside"] = np.full(ir.n, sgn)
    iris_parts.append(ir)
    # catchlights ride with the eye (one rigid stack); upper-left as in the sheets
    hl = merge("HL" + side, [disc_patch(em, "hl1", ri * 0.21, 0.0052, "SA_Highlight", nr=2, na=20, center=(-0.34 * ri, 0.36 * ri)),
                             disc_patch(em, "hl2", ri * 0.085, 0.0050, "SA_Highlight", nr=1, na=14, center=(0.30 * ri, -0.30 * ri))])
    hl.tag[:] = "highlight"; hl.side[:] = 1.0; hl.attrs["eyeside"] = np.full(hl.n, sgn)
    hl_parts.append(hl)
    for up in (True, False):
        lp = lid_part(em, up, side); lp.attrs["eyeside"] = np.full(lp.n, sgn); lid_parts.append(lp)
    # sclera: a true sphere cap about C (replaces Astra's lens, which it matches to 0.5 mm RMS in front)
    sp = sclera_part(em, "Sclera" + side); sp.attrs["eyeside"] = np.full(sp.n, sgn); sp.tag[:] = "sclera"
    eye_parts.append(sp)
    bpy.data.objects.remove(o)
    # Astra's lash line hugged her lens; on the rounder ball its inner face would dip inside: lift it onto a shell
    lo_ = OB.get("Eyelid." + side)
    if lo_ is not None:
        LV = obj_verts_g(lo_); dv = LV - C; rr = np.linalg.norm(dv, axis=1)
        LV = C + dv / rr[:, None] * np.maximum(rr, Rs + 0.0035)[:, None]
        set_verts_g(lo_, LV)
    eyes_info[side] = dict(coef=em["coef"], outline=[float(em["osc"]), float(em["ouc"])], iris_c=[em["sc"], em["uc"]], m=em["m"].tolist(), pivot=C.tolist(), front=em["front"].tolist(), f=em["f"].tolist(), S=em["S"].tolist(),
                           U=em["U"].tolist(), a=float(em["a"]), b=float(em["b"]), Rc=float(em["Rc"]), iris_r=float(ri), C=C.tolist(), R=Rs, c0=em["c0"].tolist())
json.dump(eyes_info, open(os.path.join(REPO, ".tmp", "eyes_info.json"), "w"), indent=1)

# iris / cornea / highlight materials
def new_mat(name, color, rough=0.5, metal=0.0, alpha=1.0, emission=None, image=None):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree; b = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Roughness"].default_value = rough; b.inputs["Metallic"].default_value = metal
    if image:
        t = nt.nodes.new("ShaderNodeTexImage"); t.image = bpy.data.images.load(image)
        nt.links.new(t.outputs["Color"], b.inputs["Base Color"]); nt.links.new(t.outputs["Alpha"], b.inputs["Alpha"])
        m.blend_method = "BLEND" if hasattr(m, "blend_method") else None
    if alpha < 1:
        b.inputs["Alpha"].default_value = alpha
    if alpha < 1 or image:
        m.surface_render_method = "BLENDED"
    if emission is not None:
        b.inputs["Emission Color"].default_value = (*emission, 1); b.inputs["Emission Strength"].default_value = 1.0
    return m

new_mat("SA_Iris", (1, 1, 1), rough=0.14, image=os.path.join(KIT, "Face/Iris.png"))
new_mat("SA_Cornea", (1, 1, 1), rough=0.04, alpha=0.08)
new_mat("SA_Highlight", (1, 1, 1), rough=1.0, emission=(1, 1, 1))

# ---------------------------------------------------------------- hands (thumb + three fingers, as on the sheets)
WRIST = np.array([0.262, 0.316, 0.0])
HX = norm(np.array([0.84, -0.54, 0.04]))
HZ = np.array([0, 0, 1.0]); HY = norm(np.cross(HZ, HX)); HZ = norm(np.cross(HX, HY))
FINGERS = {"Thumb": (0.004, 0.027, 0.031, 0.0158, 72), "Index": (0.029, 0.0205, 0.033, 0.0160, 9),
           "Middle": (0.032, 0.000, 0.036, 0.0163, -3), "Little": (0.027, -0.0205, 0.030, 0.0152, -15)}
PALM_C = WRIST + HX * 0.034


def finger_pts(nm):
    bx, by, ln, r, ang = FINGERS[nm]
    a = np.radians(ang)
    d = np.cos(a) * HX + np.sin(a) * HY
    b0 = PALM_C + bx * HX + by * HY
    curl = -HZ * (0.004 if nm != "Thumb" else 0.0)
    return np.array([b0 - d * 0.010, b0 + d * ln * 0.5 + curl * 0.5, b0 + d * ln + curl]), r


def build_hand(side):
    parts = []
    palm = ellipsoid("palm", (0, 0, 0), (0.039, 0.037, 0.0205), 22, 14, "SA_Skin")
    Rm = np.stack([HX, HY, HZ], 1)
    palm.V = palm.V @ Rm.T + PALM_C
    palm.attrs["finger"] = np.zeros(palm.n); palm.attrs["fs"] = np.zeros(palm.n)
    parts.append(palm)
    wr = tube("wrist", np.array([WRIST - HX * 0.03, WRIST + HX * 0.012]), np.array([0.025, 0.024]), 16, "SA_Skin", ncap=2)
    wr.attrs["finger"] = np.zeros(wr.n); wr.attrs["fs"] = np.zeros(wr.n)
    parts.append(wr)
    for i, nm in enumerate(["Thumb", "Index", "Middle", "Little"]):
        P, r = finger_pts(nm)
        Pp = catmull(P, 7)
        tb = tube("f" + nm, Pp, np.linspace(r, r * 0.96, len(Pp)), 14, "SA_Skin", ncap=3)
        tb.attrs["finger"] = np.full(tb.n, float(i + 1))
        dvec = P[-1] - P[0]
        tb.attrs["fs"] = ((tb.V - P[0]) @ dvec) / (dvec @ dvec)
        parts.append(tb)
    h = merge("Hand" + side, parts)
    h.tag[:] = "hand"
    h.attrs["hand"] = np.ones(h.n)
    if side == "R":
        h.V[:, 0] *= -1; h.flip()
    return h

hands = [build_hand("L"), build_hand("R")]
hand_info = {nm: [p.tolist() for p in finger_pts(nm)[0]] for nm in FINGERS}
hand_info["wrist"] = WRIST.tolist(); hand_info["palm"] = PALM_C.tolist(); hand_info["axes"] = [HX.tolist(), HY.tolist(), HZ.tolist()]
json.dump(hand_info, open(os.path.join(REPO, ".tmp", "hand_info.json"), "w"), indent=1)

# ---------------------------------------------------------------- mouth interior
cav = Part("MouthCavity", Vm, Tm, np.zeros((len(Vm), 2)), "SA_Mouth")
# recess the bag a little so its rim never touches the closed lips
cc = Vm.mean(0)
cav.V = cc + (cav.V - cc) * 0.93 + np.array([0, 0, -0.006])
cav.V[:, 0] *= 1.3      # v0.1.1: a little wider, so the rounder open shapes show cavity (not the inside of the head) at the corners
cav.tag[:] = "cavity"
cav.side = np.where(cav.V[:, 1] < MOUTH_Y - 0.006, -1.0, 1.0)
# weld coincident verts (the sculpt duplicates along seams)
key = np.round(cav.V, 6); _, inv = np.unique(key, axis=0, return_inverse=True); cav.weld = inv.reshape(-1)

TONGUE_C = np.array([0.0, 0.568, 0.156]); TONGUE_REST = dict(scale=0.85, offset=[0.0, 0.032, -0.008])
for nm in ("Tongue", "Tongue.001"):
    o = OB[nm]
    V = obj_verts_g(o)
    set_verts_g(o, TONGUE_C + (V - TONGUE_C) * TONGUE_REST["scale"] + np.array(TONGUE_REST["offset"]))
json.dump(dict(center=TONGUE_C.tolist(), **TONGUE_REST), open(os.path.join(REPO, ".tmp", "tongue_rest.json"), "w"))

objs = []
for p in eye_parts + iris_parts + hl_parts + lid_parts + hands + [cav]:
    objs.append(part_to_object(p, None, uv_names=("UVMap",), coll=coll_main))
OB = {o.name: o for o in bpy.data.objects}

# ---------------------------------------------------------------- green under-body (for the outfit toggle)
under = []
for nm in ("Flight suit • torso", "Sleeve.L", "Sleeve.R", "Leg.L", "Leg.R", "Boot.L", "Boot.R", "Tread.L", "Tread.R"):
    src = OB[nm]
    o = src.copy(); o.data = src.data.copy(); o.name = "under_" + nm
    coll_main.objects.link(o)
    bm = bmesh.new(); bm.from_mesh(o.data)
    bm.normal_update()
    for v in bm.verts:
        v.co -= v.normal * 0.006
    bm.to_mesh(o.data); bm.free()
    o.data.materials.clear(); o.data.materials.append(get_mat("SA_Skin"))
    thin(o, "collapse", 0.5)
    under.append(o)

# ---------------------------------------------------------------- group into deliverable objects
G = lambda *names: [OB.get(n) for n in names]
OB = {o.name: o for o in bpy.data.objects}
groups = {
    "Body": [OB["Neck"], OB["HandL"], OB["HandR"]] + under,
    "Ears": G("Ear.L", "Ear.R"),
    "Eyes": G("ScleraL", "ScleraR"),
    "Irises": G("IrisL", "IrisR"),
    "EyeHighlights": G("HLL", "HLR"),
    "Eyelids": G("LidUpL", "LidLoL", "LidUpR", "LidLoR", "Eyelid.L", "Eyelid.R"),
    "Eyebrows": G("Brow.L", "Brow.R"),
    "Teeth": G("Milk tooth", "Milk tooth.001"),
    "Tongue": G("Tongue", "Tongue.001"),
    "Antennae": G("Stalk.L", "Tip.L", "Stalk.R", "Tip.R"),
    "Jumpsuit": G("Flight suit • torso", "Sleeve.L", "Sleeve.R", "Leg.L", "Leg.R", "Seam L", "Seam R", "Shoulder piping.L", "Shoulder piping.R"),
    "Belt": G("Waist ribbon", "Clasp bezel", "Clasp inset", "Clasp mount"),
    "Collar": G("Collar"),
    "Cuffs": G("Cuff.L", "Cuff.R", "Wrist seal.L", "Wrist seal.R"),
    "KneeRings": G("Ankle.L", "Ankle.R"),
    "Boots": G("Boot.L", "Boot.R", "Tread.L", "Tread.R"),
    "Emblem": G("Badge bezel", "Badge inset", "Badge mount"),
}
for nm in ("Cheek.L", "Cheek.R", "Palm.L", "Palm.R"):
    if nm in OB:
        bpy.data.objects.remove(OB[nm])
for gname, objs_ in groups.items():
    # tag source part per vertex before joining (useful for weights: which side, which piece)
    for o in objs_:
        if o is None:
            continue
        n = len(o.data.vertices)
        nm = o.name
        sideval = 1.0 if (nm.endswith(".L") or nm.endswith("L") and not nm.endswith("LL")) else (-1.0 if (nm.endswith(".R") or nm.endswith("R")) else 0.0)
        a = o.data.attributes.get("a_piece") or o.data.attributes.new("a_piece", "FLOAT", "POINT")
        pid = abs(hash(nm)) % 100000
        a.data.foreach_set("value", np.full(n, float(pid), np.float32))
        o["piece_name"] = nm
    j = join([o for o in objs_ if o is not None], gname)
for o in bpy.data.objects:
    if o.type == "MESH":
        o.data.update()
# keep the lens and the ears smooth; clean duplicate verts on Astra pieces
for nm in ("Teeth", "Tongue"):
    o = bpy.data.objects[nm]
    bm = bmesh.new(); bm.from_mesh(o.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=0.0004)
    bm.to_mesh(o.data); bm.free()
for o in bpy.data.objects:
    if o.type == "MESH" and not o.name.startswith("_"):
        bm = bmesh.new(); bm.from_mesh(o.data)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces) if o.name not in ("MouthCavity", "Head", "Eyelids", "Irises", "EyeHighlights") else None
        bm.to_mesh(o.data); bm.free()
save(OUT)
print("STAGE A OK", [o.name for o in bpy.data.objects if o.type == "MESH"])
