"""Stage B: VRM 1.0 humanoid skeleton + antenna/ear chains + jaw/eyes, and analytic skin weights (<= 4 per vertex).

Run: build/bl.sh .tmp/stageA.blend --python build/stage_b.py -- .tmp/stageB.blend
Joints sit on the model's landmarks: wrist under the cuff, knee just above the knee ring, jaw hinge in front of the
ear, eye pivots at the centre of each lens curvature, neck top inside the collar.
"""
import sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from bcommon import *
from lib.mesh import norm, smoothstep

OUT = sys.argv[sys.argv.index("--") + 1]
T = os.path.join(REPO, ".tmp")
EYES = json.load(open(os.path.join(T, "eyes_info.json")))
HAND = json.load(open(os.path.join(T, "hand_info.json")))
EARS = json.load(open(os.path.join(T, "ear_tilt.json")))
HC = np.array([0.0, 0.698, 0.004])
MOUTH_Y = 0.630

# ---------------------------------------------------------------- joints (glTF coords); parent, head, tail
J = {}
def bone(name, parent, head, tail):
    J[name] = dict(parent=parent, head=np.array(head, float), tail=np.array(tail, float))

bone("hips", None, (0, 0.215, 0.0), (0, 0.27, 0.0))
bone("spine", "hips", (0, 0.27, 0.0), (0, 0.34, 0.0))
bone("chest", "spine", (0, 0.34, 0.0), (0, 0.45, 0.0))
bone("neck", "chest", (0, 0.45, 0.0), (0, 0.50, 0.0))
bone("head", "neck", (0, 0.50, 0.0), (0, 0.72, 0.0))
bone("jaw", "head", (0, 0.655, 0.02), (0, 0.60, 0.17))
for s, sg in (("left", 1), ("right", -1)):
    S = "L" if sg > 0 else "R"
    e = EYES[S]
    piv = np.array(e["pivot"]); f = np.array(e["f"])
    bone(s + "Eye", "head", piv, piv + f * 0.06)
    X = lambda p: np.array([p[0] * sg, p[1], p[2]])
    bone(s + "Shoulder", "chest", X((0.03, 0.43, 0.0)), X((0.10, 0.442, 0.0)))
    bone(s + "UpperArm", s + "Shoulder", X((0.10, 0.442, 0.0)), X((0.181, 0.379, 0.0)))
    bone(s + "LowerArm", s + "UpperArm", X((0.181, 0.379, 0.0)), X(HAND["wrist"]))
    hx = np.array(HAND["axes"][0])
    bone(s + "Hand", s + "LowerArm", X(HAND["wrist"]), X(np.array(HAND["palm"]) + hx * 0.02))
    for fn, vn in (("Thumb", ("ThumbMetacarpal", "ThumbProximal")), ("Index", ("IndexProximal", "IndexIntermediate")),
                   ("Middle", ("MiddleProximal", "MiddleIntermediate")), ("Little", ("LittleProximal", "LittleIntermediate"))):
        P = [X(p) for p in HAND[fn]]
        bone(s + vn[0], s + "Hand", P[0], P[1])
        bone(s + vn[1], s + vn[0], P[1], P[2])
    bone(s + "UpperLeg", "hips", X((0.087, 0.235, 0.0)), X((0.095, 0.135, 0.004)))
    bone(s + "LowerLeg", s + "UpperLeg", X((0.095, 0.135, 0.004)), X((0.105, 0.052, 0.0)))
    bone(s + "Foot", s + "LowerLeg", X((0.105, 0.052, 0.0)), X((0.108, 0.026, 0.075)))
    bone(s + "Toes", s + "Foot", X((0.108, 0.026, 0.075)), X((0.108, 0.02, 0.125)))
    # ears: two segments, base inside the head; tilted with the mesh (stage A, ear_tilt.json)
    et = EARS["Ear." + S]; ep = np.array(et["pivot"]); ea = np.radians(et["deg"])
    def TL(p, ep=ep, ea=ea):
        q = np.array(p, float) - ep
        return ep + np.array([q[0], q[1] * np.cos(ea) - q[2] * np.sin(ea), q[1] * np.sin(ea) + q[2] * np.cos(ea)])
    bone("ear_" + S, "head", X((0.200, 0.598, 0.080)), TL(X((0.262, 0.646, 0.012))))
    bone("ear_" + S + "_tip", "ear_" + S, TL(X((0.262, 0.646, 0.012))), TL(X((0.318, 0.694, -0.052))))
    # antennae: three stalk joints + the ball tip (spring chain), plus an end node for the last joint
    a0, a1, a2, a3, ab = X((0.071, 0.870, 0.0)), X((0.078, 0.915, 0.0)), X((0.092, 0.958, 0.001)), X((0.128, 0.993, 0.002)), X((0.180, 1.000, 0.002))
    bone("antenna_" + S + "_1", "head", a0, a1)
    bone("antenna_" + S + "_2", "antenna_" + S + "_1", a1, a2)
    bone("antenna_" + S + "_3", "antenna_" + S + "_2", a2, a3)
    bone("antenna_" + S + "_tip", "antenna_" + S + "_3", a3, ab)
    bone("antenna_" + S + "_end", "antenna_" + S + "_tip", ab, ab + (ab - a3) * 0.5)
    bone("ear_" + S + "_end", "ear_" + S + "_tip", TL(X((0.318, 0.694, -0.052))), TL(X((0.335, 0.708, -0.07))))

ORDER = list(J.keys())
arm_d = bpy.data.armatures.new("AcademyAlienRig")
arm = bpy.data.objects.new("AcademyAlien", arm_d)
bpy.context.scene.collection.objects.link(arm)
bpy.context.view_layer.objects.active = arm
bpy.ops.object.mode_set(mode="EDIT")
eb = {}
for n in ORDER:
    b = arm_d.edit_bones.new(n)
    b.head = Vector(g2b(J[n]["head"])); b.tail = Vector(g2b(J[n]["tail"]))
    b.roll = 0.0
    eb[n] = b
for n in ORDER:
    if J[n]["parent"]:
        eb[n].parent = eb[J[n]["parent"]]
        eb[n].use_connect = False
for n in ORDER:
    eb[n].use_deform = not n.endswith("_end")
bpy.ops.object.mode_set(mode="OBJECT")
json.dump({n: dict(parent=J[n]["parent"], head=J[n]["head"].tolist(), tail=J[n]["tail"].tolist()) for n in ORDER},
          open(os.path.join(T, "skeleton.json"), "w"), indent=1)

# ---------------------------------------------------------------- weights
def seg_dist(P, a, b):
    ab = b - a; t = np.clip(((P - a) @ ab) / (ab @ ab), 0, 1)
    return np.linalg.norm(P - (a + t[:, None] * ab), axis=1), t


def softmax_weights(P, bones, sigma=0.012):
    D = np.stack([seg_dist(P, J[b]["head"], J[b]["tail"])[0] for b in bones], 1)
    W = np.exp(-(D - D.min(1, keepdims=True)) / sigma)
    return W


def limit4(W):
    W = W.copy()
    if W.shape[1] > 4:
        idx = np.argsort(-W, 1)[:, 4:]
        np.put_along_axis(W, idx, 0, 1)
    W[W < 0.01] = 0
    s = W.sum(1, keepdims=True); s[s == 0] = 1
    return W / s


def assign(o, bones, W):
    W = limit4(W)
    o.vertex_groups.clear()
    for j, b in enumerate(bones):
        idx = np.where(W[:, j] > 0)[0]
        if len(idx) == 0:
            continue
        g = o.vertex_groups.new(name=b)
        for i in idx:
            g.add([int(i)], float(W[i, j]), "REPLACE")


def body_weights(P, hand_fingers=None):
    """Torso/arms/legs by region; returns (bones, W)."""
    bones = ["hips", "spine", "chest", "neck", "leftShoulder", "leftUpperArm", "leftLowerArm", "leftHand",
             "rightShoulder", "rightUpperArm", "rightLowerArm", "rightHand", "leftUpperLeg", "leftLowerLeg", "leftFoot", "leftToes",
             "rightUpperLeg", "rightLowerLeg", "rightFoot", "rightToes"]
    bi = {b: i for i, b in enumerate(bones)}
    W = softmax_weights(P, bones, 0.010)
    x, y, z = P[:, 0], P[:, 1], P[:, 2]
    ax = np.abs(x)
    for side, sg in (("left", 1), ("right", -1)):
        mine = (x * sg) > 0
        other = ~mine
        for b in ("Shoulder", "UpperArm", "LowerArm", "Hand", "UpperLeg", "LowerLeg", "Foot", "Toes"):
            W[other, bi[side + b]] = 0
    # arm region: outside the torso silhouette above the hips
    torso_hw = np.interp(y, [0.19, 0.22, 0.25, 0.31, 0.37, 0.43, 0.46, 0.49], [0.076, 0.129, 0.146, 0.157, 0.151, 0.145, 0.128, 0.09])
    # the arm hangs at ~45 deg in the A-pose: below its underside line the side of the torso stays torso
    # (otherwise lifting the arms drags fins of suit up the back and sides)
    under_line = 0.40 - 0.92 * np.maximum(ax - 0.14, 0) - 0.015
    # (the under-line only applies beside the torso: v0.1.0 let it catch the forearm and wrist end of the sleeve,
    # which then stayed with the torso and legs while the cuff and hand moved away)
    in_arm = (ax > torso_hw + 0.004) & (y > 0.25) & ((y > under_line) | (ax > torso_hw + 0.045))
    leg = y < 0.205
    torso = ~in_arm & ~leg
    for b in ("UpperArm", "LowerArm", "Hand"):
        for s in ("left", "right"):
            W[torso, bi[s + b]] *= 0.0
    for b in ("hips", "spine", "chest", "neck"):
        W[in_arm, bi[b]] *= 0.15
    for s in ("left", "right"):
        for b in ("UpperLeg", "LowerLeg", "Foot", "Toes"):
            W[in_arm, bi[s + b]] = 0
            W[(y > 0.30), bi[s + b]] = 0
        for b in ("Shoulder",):
            W[leg, bi[s + b]] = 0
            W[y < 0.36, bi[s + b]] = 0
        for b in ("Foot", "Toes"):
            W[y > 0.12, bi[s + b]] = 0
    for b in ("chest", "neck", "spine"):
        W[leg, bi[b]] = 0
    # seat/back above the hip joint stays with the hips (otherwise sitting lifts a flap of suit up the back)
    back = smoothstep(0.01, -0.03, z)
    fade = back * smoothstep(0.255, 0.205, y) + (1 - back) * smoothstep(0.29, 0.235, y)
    fade = np.where(y < 0.205, 1.0, fade)
    for s in ("left", "right"):
        W[:, bi[s + "UpperLeg"]] *= fade
    W[y > 0.40, bi["hips"]] = 0
    W[y < 0.42, bi["neck"]] = 0
    return bones, W


OB = {o.name: o for o in bpy.data.objects if o.type == "MESH"}
for o in OB.values():
    if o.name.startswith("_"):
        continue
    o.parent = arm
    m = o.modifiers.new("Armature", "ARMATURE"); m.object = arm
for lod in ("medium", "low"):
    o = bpy.data.objects.get("Head_" + lod)
    if o:
        o.parent = arm
        if not o.modifiers.get("Armature"):
            m = o.modifiers.new("Armature", "ARMATURE"); m.object = arm


def head_like(o, jaw=True):
    P = obj_verts_g(o)
    n = len(P)
    side = attr(o, "side", 1.0)
    tags = tags_of(o)
    if not jaw:
        assign(o, ["head"], np.ones((n, 1))); return
    d = P - HC; dn = d / np.linalg.norm(d, axis=1, keepdims=True)
    front = smoothstep(-0.15, 0.55, dn[:, 2])
    below = smoothstep(MOUTH_Y + 0.004, MOUTH_Y - 0.035, P[:, 1])
    # v0.1.1: no hinged block. Under the mouth the jaw share is 1 in the middle and fades toward the corners
    # (a rounded opening, corners stay), cheeks and chin blend smoothly; lips match the skin below them.
    colw = np.clip(1 - (np.abs(P[:, 0]) / (0.046 * 1.3)) ** 2, 0, 1) ** 0.9
    wj = np.where(side < 0, front * np.maximum(below, colw), 0.0)
    wj = np.clip(wj, 0, 1) * smoothstep(0.50, 0.56, P[:, 1])   # chin bottom near the collar stays with the head
    assign(o, ["head", "jaw"], np.stack([1 - wj, wj], 1))
    return wj


for nm in ("Head", "Head_medium", "Head_low"):
    if nm in bpy.data.objects:
        head_like(bpy.data.objects[nm])
for nm in ("Eyebrows", "Eyelids", "Teeth"):
    head_like(OB[nm], jaw=False)
# the tongue rides the jaw (60%: with the jaw open it stays above the lower lip, so tongueOut exits between the lips)
o = OB["Tongue"]; nT = len(o.data.vertices); assign(o, ["head", "jaw"], np.tile([0.4, 0.6], (nT, 1)))
o = OB["MouthCavity"]; P = obj_verts_g(o)
wj = smoothstep(MOUTH_Y + 0.004, MOUTH_Y - 0.03, P[:, 1])
assign(o, ["head", "jaw"], np.stack([1 - wj, wj], 1))
# the eye stack (eyeball, iris + cornea, catchlights) is one rigid unit: 100% on its eye bone, head at the ball centre
for nm in ("Eyes", "Irises", "EyeHighlights"):
    o = OB[nm]; es = attr(o, "eyeside", 0.0)
    if not np.any(es):
        es = np.sign(obj_verts_g(o)[:, 0])
    assign(o, ["leftEye", "rightEye"], np.stack([(es > 0).astype(float), (es < 0).astype(float)], 1))

# ears: along the ear axis, base blended into the head
o = OB["Ears"]; P = obj_verts_g(o)
bones = ["head", "ear_L", "ear_L_tip", "ear_R", "ear_R_tip"]
W = np.zeros((len(P), 5))
for S, sg, c in (("L", 1, 1), ("R", -1, 3)):
    mine = P[:, 0] * sg > 0
    a = J["ear_" + S]["head"]; b = J["ear_" + S + "_tip"]["tail"]
    t = np.clip(((P - a) @ (b - a)) / ((b - a) @ (b - a)), 0, 1)
    w_head = 1 - smoothstep(0.05, 0.22, t); w_tip = smoothstep(0.45, 0.65, t); w_ear = 1 - w_head - w_tip
    W[mine, 0] = w_head[mine]; W[mine, c] = np.clip(w_ear[mine], 0, 1); W[mine, c + 1] = w_tip[mine]
assign(o, bones, W)

# antennae: along the stalk polyline; the ball rides the tip joint only
o = OB["Antennae"]; P = obj_verts_g(o)
bones = ["head"] + ["antenna_%s_%s" % (S, k) for S in "LR" for k in ("1", "2", "3", "tip")]
W = np.zeros((len(P), len(bones)))
for S, sg, c in (("L", 1, 1), ("R", -1, 5)):
    mine = P[:, 0] * sg > 0
    chain = ["antenna_%s_%s" % (S, k) for k in ("1", "2", "3", "tip")]
    D = np.stack([seg_dist(P, J[b]["head"], J[b]["tail"])[0] for b in chain], 1)
    Wc = np.exp(-(D - D.min(1, keepdims=True)) / 0.006)
    ball = np.linalg.norm(P - J[chain[-1]]["tail"], axis=1) < 0.043
    Wc[ball] = [0, 0, 0, 1]
    base = P[:, 1] < 0.885
    Wh = np.where(base, smoothstep(0.885, 0.868, P[:, 1]), 0)
    Wc = Wc / Wc.sum(1, keepdims=True) * (1 - Wh)[:, None]
    W[mine, 0] = Wh[mine]; W[mine, c:c + 4] = Wc[mine]
assign(o, bones, W)

# body, suit and outfit pieces
hand_bones = {}
for nm in ("Body", "Jumpsuit"):
    o = OB[nm]; P = obj_verts_g(o)
    bones, W = body_weights(P)
    if nm == "Body":
        fing = attr(o, "finger", 0.0); fs = attr(o, "fs", 0.0)
        handv = attr(o, "hand", 0.0) > 0.5
        # hands: palm -> hand, each finger split between its two joints along its length
        extra = []
        for s in ("left", "right"):
            extra += [s + b for b in ("ThumbMetacarpal", "ThumbProximal", "IndexProximal", "IndexIntermediate",
                                      "MiddleProximal", "MiddleIntermediate", "LittleProximal", "LittleIntermediate")]
        bones = bones + extra
        W = np.hstack([W, np.zeros((len(P), len(extra)))])
        bi = {b: i for i, b in enumerate(bones)}
        names = [None, ("ThumbMetacarpal", "ThumbProximal"), ("IndexProximal", "IndexIntermediate"),
                 ("MiddleProximal", "MiddleIntermediate"), ("LittleProximal", "LittleIntermediate")]
        for i in np.where(handv)[0]:
            s = "left" if P[i, 0] > 0 else "right"
            W[i, :] = 0
            k = int(round(fing[i]))
            if k == 0:
                wr = smoothstep(0.004, -0.02, (P[i] - np.array([HAND["wrist"][0] * (1 if s == "left" else -1), HAND["wrist"][1], HAND["wrist"][2]])) @ np.array([HAND["axes"][0][0] * (1 if s == "left" else -1), HAND["axes"][0][1], HAND["axes"][0][2]]))
                W[i, bi[s + "Hand"]] = 1 - 0.5 * wr; W[i, bi[s + "LowerArm"]] = 0.5 * wr
            else:
                a, b = names[k]
                t = fs[i]
                w2 = smoothstep(0.38, 0.62, t); w0 = 1 - smoothstep(-0.05, 0.15, t)
                W[i, bi[s + "Hand"]] = w0
                W[i, bi[s + a]] = (1 - w2) * (1 - w0)
                W[i, bi[s + b]] = w2 * (1 - w0)
    # relax the region weights over the mesh (hands keep theirs): soft ramps at the shoulders and hips instead of
    # sharp steps, which tore the armpits and pulled fins up the back when the arms or legs lifted
    W = W / np.maximum(W.sum(1, keepdims=True), 1e-9)
    ev = np.zeros(len(o.data.edges) * 2, np.int64); o.data.edges.foreach_get("vertices", ev); ev = ev.reshape(-1, 2)
    keep = attr(o, "hand", 0.0) > 0.5 if nm == "Body" else np.zeros(len(P), bool)
    deg = np.bincount(ev.ravel(), minlength=len(P)).astype(float)[:, None]
    for _ in range(12):
        acc = np.zeros_like(W)
        np.add.at(acc, ev[:, 0], W[ev[:, 1]]); np.add.at(acc, ev[:, 1], W[ev[:, 0]])
        Wn = np.where(deg > 0, 0.5 * W + 0.5 * acc / np.maximum(deg, 1), W)
        W = np.where(keep[:, None], W, Wn)
    # well out along the arm (forearm, wrist) only arm bones: the relax above must not drag torso or leg weight
    # down the sleeve (v0.1.0 left ~20% spine/chest at the wrist, so the sleeve end lagged behind the cuff)
    ax_ = np.abs(P[:, 0])
    thw = np.interp(P[:, 1], [0.19, 0.22, 0.25, 0.31, 0.37, 0.43, 0.46, 0.49], [0.076, 0.129, 0.146, 0.157, 0.151, 0.145, 0.128, 0.09])
    far = (ax_ > thw + 0.035) & (P[:, 1] > 0.25)
    for b_ in ("hips", "spine", "chest", "neck", "leftUpperLeg", "rightUpperLeg", "leftLowerLeg", "rightLowerLeg",
               "leftFoot", "rightFoot", "leftToes", "rightToes", "leftShoulder", "rightShoulder"):
        if b_ in bones:
            W[far, bones.index(b_)] = 0
    # around the wrist (within 7 cm of the joint) only the forearm and hand bones: the sleeve end, the wrist skin and
    # the cuff then keep their distance to the wrist joint in every pose
    for sd, sg in (("left", 1), ("right", -1)):
        wj = np.array([HAND["wrist"][0] * sg, HAND["wrist"][1], HAND["wrist"][2]])
        nearw = (np.linalg.norm(P - wj, axis=1) < 0.072) & (P[:, 0] * sg > 0) & ~keep
        for j_, b_ in enumerate(bones):
            if b_ not in (sd + "LowerArm", sd + "Hand"):
                W[nearw, j_] = 0
        bad = nearw & (W.sum(1) < 1e-6)
        W[bad, bones.index(sd + "LowerArm")] = 1
    W = W / np.maximum(W.sum(1, keepdims=True), 1e-9)
    assign(o, bones, W)

def rigid(o, mapping):
    P = obj_verts_g(o)
    bones = sorted({b for _, ws in mapping for b in ws})
    W = np.zeros((len(P), len(bones)))
    for cond, ws in mapping:
        m = cond(P)
        for b, w in ws.items():
            W[m, bones.index(b)] = w
    assign(o, bones, W)

rigid(OB["Collar"], [(lambda P: np.ones(len(P), bool), {"chest": 0.8, "neck": 0.2})])
rigid(OB["Emblem"], [(lambda P: np.ones(len(P), bool), {"chest": 1.0})])
rigid(OB["Belt"], [(lambda P: np.ones(len(P), bool), {"hips": 0.55, "spine": 0.45})])
# cuffs and wrist seals: weights copied from the surface beneath (sleeve end + wrist skin), so they follow the
# forearm and hand exactly like the jumpsuit and hand do
def group_weights(o):
    names = [g.name for g in o.vertex_groups]
    W = np.zeros((len(o.data.vertices), len(names)))
    for v in o.data.vertices:
        for ge in v.groups:
            W[v.index, ge.group] = ge.weight
    return names, W
srcP, srcW, allb = [], [], []
for nm in ("Body",):      # the wrist skin right under the cuff
    o = OB[nm]; names, W = group_weights(o); P = obj_verts_g(o)
    near = (np.abs(P[:, 0]) > 0.17) & (P[:, 1] < 0.40) & (P[:, 1] > 0.24)
    srcP.append(P[near]); srcW.append((names, W[near]))
    allb += [n for n in names if n not in allb]
SP = np.vstack(srcP)
SW = np.zeros((len(SP), len(allb))); k0 = 0
for names, W in srcW:
    for j, n in enumerate(names):
        SW[k0:k0 + len(W), allb.index(n)] = W[:, j]
    k0 += len(W)
o = OB["Cuffs"]; P = obj_verts_g(o)
from mathutils.kdtree import KDTree
kd = KDTree(len(SP))
for i, p in enumerate(SP):
    kd.insert(Vector(p), i)
kd.balance()
Wc = np.zeros((len(P), len(allb)))
for i, p in enumerate(P):
    hits = kd.find_n(Vector(p), 3)
    ws = np.array([1.0 / max(h[2], 1e-4) ** 2 for h in hits]); ids = [h[1] for h in hits]
    Wc[i] = (SW[ids] * ws[:, None]).sum(0) / ws.sum()
for sd, sg in (("left", 1), ("right", -1)):
    mine = P[:, 0] * sg > 0
    for j_, b_ in enumerate(allb):
        if b_ not in (sd + "LowerArm", sd + "Hand"):
            Wc[mine, j_] = 0
    bad = mine & (Wc.sum(1) < 1e-6)
    Wc[bad, allb.index(sd + "LowerArm")] = 1
Wc = Wc / np.maximum(Wc.sum(1, keepdims=True), 1e-9)
assign(o, allb, Wc)
rigid(OB["KneeRings"], [(lambda P: P[:, 0] > 0, {"leftLowerLeg": 1.0}), (lambda P: P[:, 0] < 0, {"rightLowerLeg": 1.0})])
o = OB["Boots"]; P = obj_verts_g(o)
bones = ["leftLowerLeg", "leftFoot", "leftToes", "rightLowerLeg", "rightFoot", "rightToes"]
W = np.zeros((len(P), 6))
toe = smoothstep(0.035, 0.085, P[:, 2]); top = smoothstep(0.07, 0.10, P[:, 1])
for c, m in ((0, P[:, 0] > 0), (3, P[:, 0] < 0)):
    W[m, c] = top[m]; W[m, c + 1] = ((1 - toe) * (1 - top))[m]; W[m, c + 2] = (toe * (1 - top))[m]
assign(o, bones, W)

arm["vrm_humanoid"] = json.dumps({n: n for n in ORDER if not (n.startswith("ear_") or n.startswith("antenna_"))})
save(OUT)
print("STAGE B OK bones", len(ORDER))
