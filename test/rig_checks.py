"""Numeric rig checks for the academy-alien GLB (system python, numpy only).

usage: python3 test/rig_checks.py dist/academy-alien.glb [--out report.json]

1. cuffs: every cuff vertex keeps its distance to the wrist joint (and to the wrist skin beneath) within 2 mm over
   every frame of every clip.
2. eye stack: eyeball, iris, cornea and catchlights are 100% on one eye bone whose head is the eyeball centre; no
   sclera vertex lies in front of the iris/cornea along the view ray at eyeLook* = 1 or at bone-aim extremes.
3. lids: for every eye-region shape at weights 0, 0.5 and 1 (alone and with each eyeLook* at 1) no lid surface dips
   inside the eyeball (penetration), and at a full blink no eyeball vertex is left uncovered by lid or skin.
4. tongue: tongueOut alone, with jawOpen 1 and with mouthClose (+jawOpen): no tongue vertex passes through the
   head skin (it may only leave through the lip opening).
Exit code 0 when every check passes.
"""
import sys, json, struct
import numpy as np

NT = {5126: np.float32, 5123: np.uint16, 5125: np.uint32, 5121: np.uint8, 5122: np.int16, 5120: np.int8}
NC = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}


def read_glb(path):
    b = open(path, "rb").read()
    jl = struct.unpack("<I", b[12:16])[0]
    J = json.loads(b[20:20 + jl])
    o = 20 + jl
    bl = struct.unpack("<I", b[o:o + 4])[0]
    return J, b[o + 8:o + 8 + bl]


class G:
    def __init__(self, path):
        self.J, self.B = read_glb(path)

    def vb(self, i):
        bv = self.J["bufferViews"][i]; o = bv.get("byteOffset", 0)
        return self.B[o:o + bv["byteLength"]]

    def acc(self, i):
        a = self.J["accessors"][i]; n, c = a["count"], NC[a["type"]]; dt = NT[a["componentType"]]
        if "bufferView" in a:
            bv = self.J["bufferViews"][a["bufferView"]]; st = bv.get("byteStride", 0); raw = self.vb(a["bufferView"])
            off = a.get("byteOffset", 0)
            if st and st != c * np.dtype(dt).itemsize:
                arr = np.stack([np.frombuffer(raw, dt, c, off + k * st) for k in range(n)])
            else:
                arr = np.frombuffer(raw, dt, n * c, off).reshape(n, c).copy()
        else:
            arr = np.zeros((n, c), dt)
        if "sparse" in a:
            sp = a["sparse"]
            idx = np.frombuffer(self.vb(sp["indices"]["bufferView"]), NT[sp["indices"]["componentType"]], sp["count"], sp["indices"].get("byteOffset", 0))
            val = np.frombuffer(self.vb(sp["values"]["bufferView"]), dt, sp["count"] * c, sp["values"].get("byteOffset", 0)).reshape(-1, c)
            arr = arr.copy(); arr[idx] = val
        arr = arr.astype(np.float64)
        if a.get("normalized"):
            arr = arr / {5121: 255.0, 5123: 65535.0}[a["componentType"]]
        return arr


def qmat(q):
    x, y, z, w = q
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                     [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                     [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])


def qmul(a, b):
    x1, y1, z1, w1 = a; x2, y2, z2, w2 = b
    return np.array([w1 * x2 + x1 * w2 + y1 * z2 - z1 * y2, w1 * y2 - x1 * z2 + y1 * w2 + z1 * x2,
                     w1 * z2 + x1 * y2 - y1 * x2 + z1 * w2, w1 * w2 - x1 * x2 - y1 * y2 - z1 * z2])


def axis_q(axis, deg):
    axis = np.asarray(axis, float); axis = axis / np.linalg.norm(axis); h = np.radians(deg) / 2
    return np.append(axis * np.sin(h), np.cos(h))


def effective_weights(names, morph, linear=False):
    """Logical shape weights -> target weights for one mesh. Shapes with in-between keys (name@25 ...) are played
    piecewise between keys, as src/index.js and Rig Studio do; linear=True ignores the keys (a naive player)."""
    eff = {}
    for nm, w in morph.items():
        if nm not in names or not w:
            continue
        keys = sorted(int(n.split("@")[1]) / 100 for n in names if n.startswith(nm + "@"))
        if not keys or linear:
            eff[nm] = eff.get(nm, 0) + w; continue
        ks = [0.0] + keys + [1.0]
        tn = [None] + ["%s@%d" % (nm, round(k * 100)) for k in keys] + [nm]
        w = min(max(w, 0.0), 1.0)
        i = max(j for j in range(len(ks) - 1) if ks[j] <= w) if w < 1 else len(ks) - 2
        f = (w - ks[i]) / (ks[i + 1] - ks[i])
        if tn[i]:
            eff[tn[i]] = eff.get(tn[i], 0) + (1 - f)
        eff[tn[i + 1]] = eff.get(tn[i + 1], 0) + f
    return eff


class Model:
    linear = False

    def __init__(self, path):
        self.g = G(path); J = self.g.J
        self.nodes = J["nodes"]
        self.parent = {}
        for i, n in enumerate(self.nodes):
            for c in n.get("children", []):
                self.parent[c] = i
        self.byname = {n.get("name"): i for i, n in enumerate(self.nodes)}
        self.skin = J["skins"][0]
        self.joints = self.skin["joints"]
        self.ibm = self.g.acc(self.skin["inverseBindMatrices"]).reshape(-1, 4, 4).transpose(0, 2, 1)
        self.meshes = {}
        for m in J["meshes"]:
            prims = []
            for p in m["primitives"]:
                d = dict(mat=J["materials"][p["material"]]["name"], P=self.g.acc(p["attributes"]["POSITION"]),
                         I=self.g.acc(p["indices"]).astype(np.int64).reshape(-1, 3),
                         T=[t["POSITION"] for t in p.get("targets", [])])
                if "JOINTS_0" in p["attributes"]:
                    d["Jn"] = self.g.acc(p["attributes"]["JOINTS_0"]).astype(int); d["W"] = self.g.acc(p["attributes"]["WEIGHTS_0"])
                prims.append(d)
            self.meshes[m["name"]] = dict(prims=prims, names=m.get("extras", {}).get("targetNames", []))
        self.anims = {a["name"]: a for a in J.get("animations", [])}
        self._tcache = {}

    def target(self, acc_i):
        if acc_i not in self._tcache:
            self._tcache[acc_i] = self.g.acc(acc_i)
        return self._tcache[acc_i]

    # ---- pose
    def local(self, i, over):
        n = self.nodes[i]
        t = np.array(n.get("translation", [0, 0, 0]), float); r = np.array(n.get("rotation", [0, 0, 0, 1]), float)
        s = np.array(n.get("scale", [1, 1, 1]), float)
        if i in over:
            o = over[i]
            t = o.get("t", t); r = o.get("r", r)
            if "rmul" in o:
                r = qmul(r, o["rmul"])
        M = np.eye(4); M[:3, :3] = qmat(r) * s; M[:3, 3] = t
        return M

    def world_all(self, over):
        W = {}
        def w(i):
            if i in W:
                return W[i]
            M = self.local(i, over)
            if i in self.parent:
                M = w(self.parent[i]) @ M
            W[i] = M; return M
        for i in range(len(self.nodes)):
            w(i)
        return W

    def anim_over(self, name, t):
        a = self.anims[name]; over = {}
        for ch in a["channels"]:
            s = a["samplers"][ch["sampler"]]
            ti = self.g.acc(s["input"]).ravel(); vo = self.g.acc(s["output"])
            k = np.searchsorted(ti, t)
            if k <= 0: v = vo[0]
            elif k >= len(ti): v = vo[-1]
            else:
                f = (t - ti[k - 1]) / (ti[k] - ti[k - 1]); v = vo[k - 1] * (1 - f) + vo[k] * f
                if ch["target"]["path"] == "rotation":
                    if np.dot(vo[k - 1], vo[k]) < 0: v = vo[k - 1] * (1 - f) - vo[k] * f
                    v = v / np.linalg.norm(v)
            key = {"rotation": "r", "translation": "t"}.get(ch["target"]["path"])
            if key:
                over.setdefault(ch["target"]["node"], {})[key] = v
        return over

    def duration(self, name):
        a = self.anims[name]
        return max(self.g.acc(s["input"]).max() for s in a["samplers"])

    def positions(self, mesh, morph=None, over=None, skinned=True):
        """All primitives' positions (list) after morphs and skinning."""
        m = self.meshes[mesh]; morph = morph or {}
        Wm = self.world_all(over or {}) if skinned else None
        if skinned:
            JM = np.stack([Wm[j] @ self.ibm[k] for k, j in enumerate(self.joints)])
        out = []
        eff = effective_weights(m["names"], morph, self.linear)
        for p in m["prims"]:
            P = p["P"].copy()
            for nm, w in eff.items():
                if w:
                    P += w * self.target(p["T"][m["names"].index(nm)])
            if skinned and "Jn" in p:
                Ph = np.c_[P, np.ones(len(P))]
                acc = np.zeros((len(P), 3))
                for k in range(4):
                    M = JM[p["Jn"][:, k]]
                    acc += p["W"][:, k:k + 1] * np.einsum("nij,nj->ni", M, Ph)[:, :3]
                P = acc
            out.append(P)
        return out

    def joint_world(self, name, over=None):
        return self.world_all(over or {})[self.byname[name]]


def ray_hits(O, D, V0, E1, E2, tmin=1e-6):
    """For rays (n) against triangles (m): matrix of hit distances (inf where no hit). Chunked."""
    out = np.full((len(O), len(V0)), np.inf)
    for a in range(0, len(O), 256):
        o = O[a:a + 256, None, :]; d = D[a:a + 256, None, :]
        pv = np.cross(d, E2[None]); det = (E1[None] * pv).sum(-1)
        ok = np.abs(det) > 1e-14; inv = np.where(ok, 1.0 / np.where(ok, det, 1), 0)
        tv = o - V0[None]; u = (tv * pv).sum(-1) * inv
        qv = np.cross(tv, E1[None]); v = (d * qv).sum(-1) * inv; t = (E2[None] * qv).sum(-1) * inv
        hit = ok & (u >= 0) & (v >= 0) & (u + v <= 1) & (t > tmin)
        out[a:a + 256] = np.where(hit, t, np.inf)
    return out


def tris(Plist, Ilist):
    P = np.vstack(Plist); off = np.cumsum([0] + [len(x) for x in Plist])
    I = np.vstack([I + off[k] for k, I in enumerate(Ilist)])
    return P[I[:, 0]], P[I[:, 1]] - P[I[:, 0]], P[I[:, 2]] - P[I[:, 0]]


# ---------------------------------------------------------------- checks
def check_cuffs(M, rep):
    res = {}
    rest_c = np.vstack(M.positions("Cuffs"))
    body_rest = np.vstack(M.positions("Body"))
    worst = 0.0; worst_skin = 0.0; where = None
    for side, sg in (("left", 1), ("right", -1)):
        sel = rest_c[:, 0] * sg > 0
        wj0 = M.joint_world(side + "Hand")[:3, 3]
        d0 = np.linalg.norm(rest_c[sel] - wj0, axis=1)
        # matched wrist skin point (nearest body vertex at rest)
        bs = body_rest[:, 0] * sg > 0
        bidx = np.where(bs)[0]
        nn = bidx[np.argmin(((rest_c[sel][:, None] - body_rest[bidx][None]) ** 2).sum(-1), 1)]
        g0 = np.linalg.norm(rest_c[sel] - body_rest[nn], axis=1)
        for clip in M.anims:
            dur = M.duration(clip)
            for t in np.linspace(0, dur, 25):
                over = M.anim_over(clip, t)
                C = np.vstack(M.positions("Cuffs", over=over))[sel]
                Bp = np.vstack(M.positions("Body", over=over))
                wj = M.joint_world(side + "Hand", over)[:3, 3]
                dd = np.abs(np.linalg.norm(C - wj, axis=1) - d0).max()
                gg = np.abs(np.linalg.norm(C - Bp[nn], axis=1) - g0).max()
                if dd > worst: worst, where = dd, (side, clip, round(float(t), 2))
                worst_skin = max(worst_skin, gg)
    res = dict(max_wrist_distance_change_mm=round(worst * 1000, 2), worst_at=where,
               max_gap_to_wrist_skin_change_mm=round(worst_skin * 1000, 2), clips=sorted(M.anims),
               passed=bool(worst <= 0.002))   # Lewis: cuff-to-wrist distance within 2 mm; skin gap is informational
    rep["cuffs"] = res


def eye_parts(M, morph=None, over=None):
    out = {}
    for nm in ("Eyes", "Irises", "EyeHighlights", "Eyelids", "Head"):
        out[nm] = M.positions(nm, morph, over)
    return out


def check_eye_stack(M, rep):
    res = {"bones": {}}
    ok = True
    for nm in ("Eyes", "Irises", "EyeHighlights"):
        for p in M.meshes[nm]["prims"]:
            jn = p["Jn"]; w = p["W"]
            names = [M.nodes[M.joints[j]]["name"] for j in np.unique(jn[w > 0])]
            full = np.isclose(w.max(1), 1.0, atol=1e-3).all()
            res["bones"][nm + "/" + p["mat"]] = dict(bones=names, all_100pct=bool(full))
            ok &= full and set(names) <= {"leftEye", "rightEye"}
    # sphericity about the bone head
    sc = np.vstack(M.positions("Eyes"))
    for side, sg in (("left", 1), ("right", -1)):
        c = M.joint_world(side + "Eye")[:3, 3]
        r = np.linalg.norm(sc[sc[:, 0] * sg > 0] - c, axis=1)
        res[side + "_ball"] = dict(centre=[round(x, 4) for x in c], radius_mm=round(r.mean() * 1000, 2), radius_spread_mm=round((r.max() - r.min()) * 1000, 3))
        ok &= (r.max() - r.min()) < 0.0005
    # sclera in front of iris along the view ray
    conds = [("eyeLook" + d + s, {"eyeLook" + d + s: 1.0}, None) for d in ("In", "Out", "Up", "Down") for s in ("Left", "Right")]
    for yaw in (-20, 20):
        for pitch in (-15, 0, 15):
            over = {}
            for side in ("left", "right"):
                q = qmul(axis_q([0, 1, 0], yaw), axis_q([1, 0, 0], -pitch))
                over[M.byname[side + "Eye"]] = {"rmul": q}
            conds.append(("bone yaw %+d pitch %+d" % (yaw, pitch), {}, over))
    worst = []
    views = {"front": np.array([0, 0, 1.0]), "three-quarter": np.array([0.6, 0, 0.8]), "three-quarter-r": np.array([-0.6, 0, 0.8])}
    for name, morph, over in conds:
        parts = {nm: M.positions(nm, morph, over) for nm in ("Eyes", "Irises", "Head")}
        V0, E1, E2 = tris(parts["Eyes"], [p["I"] for p in M.meshes["Eyes"]["prims"]])
        HV0, HE1, HE2 = tris(parts["Head"], [p["I"] for p in M.meshes["Head"]["prims"]])
        I = np.vstack(parts["Irises"])
        # iris/cornea points under the skin are never seen: skip them
        keep = np.zeros(len(I), bool)
        for side, sg in (("left", 1), ("right", -1)):
            c = M.joint_world(side + "Eye", over)[:3, 3]
            ms = I[:, 0] * sg > 0
            d = I[ms] - c; r = np.linalg.norm(d, axis=1)
            Hs = ray_hits(np.broadcast_to(c, d.shape), d / r[:, None], HV0, HE1, HE2).min(1)
            keep[np.where(ms)[0]] = Hs < r
        I = I[keep]
        bad = 0
        for vn, vd in views.items():
            vd = vd / np.linalg.norm(vd)
            # only iris points facing this camera (a point past the ball's own horizon is hidden by the ball itself,
            # which is correct, not clipping)
            front = np.zeros(len(I), bool)
            for side, sg in (("left", 1), ("right", -1)):
                c = M.joint_world(side + "Eye", over)[:3, 3]
                ms = I[:, 0] * sg > 0
                nrm = I - c; nrm /= np.linalg.norm(nrm, axis=1, keepdims=True)
                front |= ms & ((nrm @ vd) > 0.05)
            O = I[front] + vd * 1e-4
            H = ray_hits(O, np.broadcast_to(vd, O.shape), V0, E1, E2)
            bad += int((H.min(1) < np.inf).sum())
        worst.append((name, bad))
        ok &= bad == 0
    res["sclera_in_front_of_iris"] = {n: b for n, b in worst}
    res["passed"] = bool(ok)
    rep["eye_stack"] = res


def _near(V0, E1, E2, c, r):
    cen = V0 + (E1 + E2) / 3
    k = np.linalg.norm(cen - c, axis=1) < r
    return V0[k], E1[k], E2[k]


def lid_test(M, morph, over=None, need_cover=False):
    """Max lid penetration into the eyeball (mm) and uncovered eyeball vertices (full blink)."""
    E = M.positions("Eyes", morph, over); IR = M.positions("Irises", morph, over)
    L = M.positions("Eyelids", morph, over); H = M.positions("Head", morph, over)
    LV0, LE1, LE2 = tris(L, [p["I"] for p in M.meshes["Eyelids"]["prims"]])
    HV0, HE1, HE2 = tris(H, [p["I"] for p in M.meshes["Head"]["prims"]])
    pen = 0.0; unc = 0
    ball_all = np.vstack(E + IR)
    for side, sg in (("left", 1), ("right", -1)):
        c = M.joint_world(side + "Eye", over)[:3, 3]
        ball = ball_all[ball_all[:, 0] * sg > 0]
        d = ball - c; r = np.linalg.norm(d, axis=1); D = d / r[:, None]
        R = r.max() + 0.03
        hv = _near(HV0, HE1, HE2, c, R); lv = _near(LV0, LE1, LE2, c, R)
        # skin along each radial ray; points more than 4 mm under the skin are never seen
        Hs = ray_hits(np.broadcast_to(c, ball.shape), D, *hv).min(1)
        vis = Hs < r + 0.004
        bv, Dv, rv, Hv = ball[vis], D[vis], r[vis], Hs[vis]
        Ls = ray_hits(np.broadcast_to(c, bv.shape), Dv, *lv)
        inside = np.where(Ls < rv[:, None], rv[:, None] - Ls, 0.0)
        pen = max(pen, float(inside.max()) if inside.size else 0.0)
        if need_cover:
            covered = (Hv >= rv) | (Ls >= rv[:, None]).any(1)
            unc += int((~covered).sum())
    return pen * 1000, unc


def check_lids(M, rep, tol_mm=0.0):
    shapes = ["eyeBlinkLeft", "eyeBlinkRight", "eyeSquintLeft", "eyeSquintRight", "eyeWideLeft", "eyeWideRight",
              "cheekSquintLeft", "cheekSquintRight", "browDownLeft", "browDownRight", "browInnerUp", "browOuterUpLeft",
              "browOuterUpRight", "blink", "happy", "sad", "curious", "surprised"]
    looks = ["eyeLook" + d + s for d in ("In", "Out", "Up", "Down") for s in ("Left", "Right")]
    rows = []
    for nm in shapes + looks:
        for w in (0.0, 0.25, 0.5, 0.75, 1.0):
            full = (nm in ("eyeBlinkLeft", "eyeBlinkRight", "blink")) and w == 1.0
            pen, unc = lid_test(M, {nm: w}, need_cover=full)
            rows.append(dict(shape=nm, w=w, look=None, pen_mm=round(pen, 2), uncovered=unc))
    for nm in ["eyeBlinkLeft", "eyeBlinkRight", "eyeSquintLeft", "eyeSquintRight", "blink", "happy", "cheekSquintLeft", "cheekSquintRight"]:
        for lk in looks:
            for w in (0.5, 1.0):
                full = (nm in ("eyeBlinkLeft", "eyeBlinkRight", "blink")) and w == 1.0
                pen, unc = lid_test(M, {nm: w, lk: 1.0}, need_cover=full)
                rows.append(dict(shape=nm, w=w, look=lk, pen_mm=round(pen, 2), uncovered=unc))
    fails = [r for r in rows if r["pen_mm"] > tol_mm or r["uncovered"] > 0]
    rep["lids"] = dict(conditions=len(rows), failures=len(fails), worst=sorted(rows, key=lambda r: -r["pen_mm"])[:12],
                       fails=fails[:40], passed=not fails)


def check_tongue(M, rep):
    conds = {"tongueOut": {"tongueOut": 1}, "tongueOut.5": {"tongueOut": 0.5}, "tongueOut+jawOpen": {"tongueOut": 1, "jawOpen": 1},
             "tongueOut+jawOpen+mouthClose": {"tongueOut": 1, "jawOpen": 1, "mouthClose": 1},
             "tongueOut+jawOpen.5+mouthClose.5": {"tongueOut": 1, "jawOpen": 0.5, "mouthClose": 0.5},
             "tongueOut+jawOpen.5": {"tongueOut": 1, "jawOpen": 0.5}, "jawOpen": {"jawOpen": 1}, "rest": {}}
    # the tongue and lips move linearly with the weight: sweep it, the tip must not catch the lips on its way out
    conds.update({f"tongueOut.{k}": {"tongueOut": k / 10} for k in range(1, 10) if k != 5})
    # mouthClose is Apple's "lips closed while the jaw is open": it is only a pose together with jawOpen
    res = {}; ok = True
    for name, mo in conds.items():
        T = np.vstack(M.positions("Tongue", mo, skinned=False))
        H = M.positions("Head", mo, skinned=False)
        V0, E1, E2 = tris(H, [p["I"] for p in M.meshes["Head"]["prims"]])
        K = np.array([0.0, 0.615, 0.12])     # inside the mouth, behind the lips
        D = T - K; L = np.linalg.norm(D, axis=1); Dn = D / L[:, None]
        Hh = ray_hits(np.broadcast_to(K, T.shape), Dn, V0, E1, E2)
        through = (Hh < L[:, None] - 1e-4).any(1)
        res[name] = dict(tongue_verts=len(T), through_skin=int(through.sum()), tip_z=round(float(T[:, 2].max()), 4))
        ok &= through.sum() == 0
    res["passed"] = bool(ok)
    rep["tongue"] = res


if __name__ == "__main__":
    glb = sys.argv[1]
    out = sys.argv[sys.argv.index("--out") + 1] if "--out" in sys.argv else None
    only = sys.argv[sys.argv.index("--only") + 1].split(",") if "--only" in sys.argv else ["cuffs", "eyes", "lids", "tongue"]
    M = Model(glb); rep = {"glb": glb}
    if "cuffs" in only: check_cuffs(M, rep)
    if "eyes" in only: check_eye_stack(M, rep)
    if "lids" in only: check_lids(M, rep)
    if "tongue" in only: check_tongue(M, rep)
    s = json.dumps(rep, indent=1)
    print(s)
    if out:
        open(out, "w").write(s)
    sys.exit(0 if all(v.get("passed", True) for v in rep.values() if isinstance(v, dict)) else 1)
