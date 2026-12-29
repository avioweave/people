"""Stage D: hand-keyed skeletal clips (no Mixamo). The antennae and ears are never keyed: their motion comes from the
spring bones reacting to the body, so a walk bounces them purely through physics.

Run: build/bl.sh .tmp/stageC.blend --python build/stage_d.py -- .tmp/stageD.blend
Clips (30 fps): idle, wave, sit, point, talk, walk, walkStop, hop. Rotations are written as 'relative to the parent,
about the model's rest axes' (glTF axes: x = character's left, y up, z forward) and converted to each bone's frame.
`sit` puts the seat contact (the `seat` anchor) at the model origin, so a parent at a vehicle's seatMount seats it.
"""
import sys, os, json, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from bcommon import *
from mathutils import Quaternion

OUT = sys.argv[sys.argv.index("--") + 1]
FPS = 30
scene = bpy.context.scene
scene.render.fps = FPS
arm = bpy.data.objects["AcademyAlien"]
HAND = json.load(open(os.path.join(REPO, ".tmp", "hand_info.json")))
HX = np.array(HAND["axes"][0]); HY = np.array(HAND["axes"][1])


def axis_b(v):
    v = np.asarray(v, float)
    return Vector((v[0], -v[2], v[1])).normalized()


def R(axis, deg):
    return Quaternion(axis_b(axis), math.radians(deg)).to_matrix()


def comp(*Ms):
    out = Matrix.Identity(3)
    for M in Ms:
        out = out @ M
    return out


def to_local(bone, Rm):
    B = arm.data.bones[bone].matrix_local.to_3x3()
    return (B.inverted() @ Rm @ B).to_quaternion()


def loc_local(bone, d):
    B = arm.data.bones[bone].matrix_local.to_3x3()
    return B.inverted() @ Vector((d[0], -d[2], d[1]))


X, Y, Z = (1, 0, 0), (0, 1, 0), (0, 0, 1)
SIDES = (("left", 1), ("right", -1))
FINGERS = ["Index", "Middle", "Little"]


def curl(side, sg, amount_deg, fingers=FINGERS, thumb=None):
    """Finger curl toward the palm (palm faces forward). Returns {bone: matrix}."""
    hx = HX * np.array([sg, 1, 1]); hy = HY * np.array([sg, 1, 1])
    ax = -hy * sg            # axis that turns the finger tip toward +z (palm side)
    out = {}
    for f in fingers:
        out[side + f + "Proximal"] = R(ax, amount_deg * sg)
        out[side + f + "Intermediate"] = R(ax, amount_deg * 1.1 * sg)
    if thumb is not None:
        out[side + "ThumbMetacarpal"] = R(hx, -thumb * sg * 0.6) @ R((0, 0, 1), -thumb * 0.4 * sg)
        out[side + "ThumbProximal"] = R(ax, thumb * 0.8 * sg)
    return out


def key_clip(name, frames, pose_fn, loop=True):
    act = bpy.data.actions.new(name)
    act.use_fake_user = True
    arm.animation_data_create()
    arm.animation_data.action = act
    bones_used = set()
    for f in range(frames + 1):
        t = f / frames
        pose = pose_fn(t, f / FPS)
        for pb in arm.pose.bones:
            pb.rotation_mode = "QUATERNION"
        for b, M in pose.get("rot", {}).items():
            bones_used.add(b)
        for b in bones_used:
            pb = arm.pose.bones[b]
            M = pose.get("rot", {}).get(b, Matrix.Identity(3))
            q = to_local(b, M)
            pb.rotation_quaternion = q
            pb.keyframe_insert("rotation_quaternion", frame=f)
        hl = pose.get("hips_loc")
        if hl is not None:
            pb = arm.pose.bones["hips"]
            pb.location = loc_local("hips", hl)
            pb.keyframe_insert("location", frame=f)
    act["loop"] = loop
    # reset pose for the next clip
    for pb in arm.pose.bones:
        pb.rotation_quaternion = (1, 0, 0, 0); pb.location = (0, 0, 0)
    arm.animation_data.action = None
    return act


S = math.sin
C = math.cos
TAU = 2 * math.pi


def arms_relaxed(t, amp=1.0):
    r = {}
    for side, sg in SIDES:
        r[side + "UpperArm"] = R(Z, sg * -6 * amp)    # A-pose arms ease down a little
        r[side + "LowerArm"] = R(X, -8 * amp)
        r.update(curl(side, sg, 12 * amp, thumb=6 * amp))
    return r


# ---------------------------------------------------------------- idle: breathing, weight shift, head drift
def idle(t, sec):
    b = S(TAU * t * 2)          # two breaths per 4 s loop
    sway = S(TAU * t)
    r = arms_relaxed(t)
    r["spine"] = R(X, 1.2 * b) @ R(Z, 1.0 * sway)
    r["chest"] = R(X, -1.5 * b)
    r["neck"] = R(X, 0.8 * b)
    r["head"] = R(Z, -2.5 * sway) @ R(X, 2.0 * S(TAU * t + 1.2)) @ R(Y, 4.0 * S(TAU * t + 0.4))
    for side, sg in SIDES:
        r[side + "Shoulder"] = R(Z, sg * 1.8 * b)
        r[side + "UpperArm"] = r[side + "UpperArm"] @ R(Z, sg * -1.5 * b)
    r["leftEye"] = R(Y, 4 * S(TAU * t * 1 + 2.0)); r["rightEye"] = r["leftEye"]
    r["hips"] = R(Z, -1.2 * sway)
    return {"rot": r, "hips_loc": (0.004 * sway, 0.002 * b, 0)}


# ---------------------------------------------------------------- wave (right hand, friendly)
def wave(t, sec):
    r = arms_relaxed(t)
    up = min(1.0, t / 0.18) if t < 0.82 else max(0.0, (1 - t) / 0.18)
    e = up * up * (3 - 2 * up)
    w = S(TAU * 3 * t) * e
    # chibi arms are short and the head is big: keep the hand out beside the cheek, a little forward, or the head hides it
    r["rightShoulder"] = R(Z, -8 * e)
    r["rightUpperArm"] = R(Z, -50 * e) @ R(X, -22 * e)
    r["rightLowerArm"] = R(Z, (-38 + 16 * w) * e)
    r["rightHand"] = R(Z, 12 * w) @ R(X, -10 * e)
    r.update(curl("right", -1, 4, thumb=2))
    r["head"] = R(Z, 6 * e) @ R(Y, -8 * e)
    r["chest"] = R(Z, 3 * e)
    r["spine"] = R(Z, 1.5 * w * 0.3)
    return {"rot": r}


# ---------------------------------------------------------------- sit (pilot seat): seat contact at the origin
def sit(t, sec):
    b = S(TAU * t)
    r = {}
    for side, sg in SIDES:
        r[side + "UpperLeg"] = R(X, -74) @ R(Z, sg * 4)
        r[side + "LowerLeg"] = R(X, 70)
        r[side + "Foot"] = R(X, 6)
        r[side + "UpperArm"] = R(Z, sg * -28) @ R(X, -42)
        r[side + "LowerArm"] = R(X, -40) @ R(Z, sg * -20)
        r[side + "Hand"] = R(Z, sg * 10)
        r.update(curl(side, sg, 38, thumb=20))
    r["hips"] = R(X, -10)                 # tip the pelvis back so the thighs bend less against the seat of the suit
    r["spine"] = R(X, 12 + 0.8 * b)
    r["chest"] = R(X, -1.0 * b)
    r["head"] = R(X, -3) @ R(Y, 3 * S(TAU * t + 0.7))
    # hips bone at y 0.215: drop so the seat contact (0, 0.175, -0.02) lands on the origin
    return {"rot": r, "hips_loc": (0.0, -0.175, 0.02)}


# ---------------------------------------------------------------- point (right index finger forward)
def point(t, sec):
    r = arms_relaxed(t)
    up = min(1.0, t / 0.25) if t < 0.85 else max(0.0, (1 - t) / 0.15)
    e = up * up * (3 - 2 * up)
    r["rightUpperArm"] = R(Y, 35 * e) @ R(Z, -15 * e) @ R(X, -80 * e)   # forward, about shoulder height
    r["rightLowerArm"] = R(X, -4 * e)
    r["rightHand"] = R(Z, 0)
    c = curl("right", -1, 85 * e, fingers=["Middle", "Little"], thumb=40 * e)
    c.update(curl("right", -1, 0, fingers=["Index"]))
    r.update(c)
    r["chest"] = R(Y, -8 * e)
    r["head"] = R(Y, -6 * e) @ R(X, -3 * e)
    return {"rot": r}


# ---------------------------------------------------------------- talk loop: jaw + nods + small hand gestures
def talk(t, sec):
    r = arms_relaxed(t)
    syll = [0.0, 0.7, 0.2, 0.9, 0.4, 1.0, 0.1, 0.8, 0.3, 0.6, 0.0, 0.5]
    x = t * len(syll)
    i = int(x) % len(syll); fr = x - int(x)
    a = syll[i] * (1 - fr) + syll[(i + 1) % len(syll)] * fr
    r["jaw"] = R(X, 9 * a)
    r["head"] = R(X, -3 * S(TAU * 2 * t)) @ R(Z, 2.5 * S(TAU * t + 0.5)) @ R(Y, 4 * S(TAU * t))
    r["neck"] = R(X, 1.5 * S(TAU * 2 * t + 1))
    g = S(TAU * 2 * t)
    for side, sg in SIDES:
        r[side + "UpperArm"] = R(Z, sg * -14) @ R(X, -22 + 6 * g * sg)
        r[side + "LowerArm"] = R(X, -38 - 10 * g * sg) @ R(Z, sg * -15)
    return {"rot": r}


# ---------------------------------------------------------------- walk cycle (in place; move the root at ~0.5 m/s)
def walk_pose(ph, amt=1.0):
    """ph: cycle phase 0..1 (left foot forward at 0)."""
    s = S(TAU * ph); c2 = C(TAU * 2 * ph)
    r = {}
    r["leftUpperLeg"] = R(X, -24 * s * amt)
    r["rightUpperLeg"] = R(X, 24 * s * amt)
    kl = max(0.0, S(TAU * ph + 1.6)); kr = max(0.0, S(TAU * ph + 1.6 + math.pi))
    r["leftLowerLeg"] = R(X, 34 * kl * amt)
    r["rightLowerLeg"] = R(X, 34 * kr * amt)
    r["leftFoot"] = R(X, -8 * s * amt); r["rightFoot"] = R(X, 8 * s * amt)
    for side, sg in SIDES:
        r[side + "UpperArm"] = R(Z, sg * -10 * amt) @ R(X, 22 * s * sg * amt)
        r[side + "LowerArm"] = R(X, -16 * amt)
        r.update(curl(side, sg, 14, thumb=6))
    r["hips"] = R(Y, 7 * s * amt) @ R(Z, 3 * s * amt)
    r["spine"] = R(Y, -4 * s * amt) @ R(X, 3 * amt)
    r["chest"] = R(Y, -3 * s * amt)
    # head bob that drives the antennae: a nod on every footstep plus a side tilt
    r["head"] = R(X, 4.5 * c2 * amt) @ R(Z, -2.5 * s * amt) @ R(Y, -2 * s * amt)
    return r, (0.0, (0.016 * (1 - c2) / 2 - 0.006) * amt, 0.0)


def walk(t, sec):
    r, loc = walk_pose(t)
    return {"rot": r, "hips_loc": loc}


def walk_stop(t, sec):
    # 0..0.55: last stride easing out; 0.55..1: stop with a forward lean, rock back and settle (excites the springs)
    if t < 0.55:
        u = t / 0.55
        amt = 1 - u * u
        r, loc = walk_pose(u * 0.75, amt)
        return {"rot": r, "hips_loc": loc}
    u = (t - 0.55) / 0.45
    lean = 7 * math.exp(-4 * u) * C(TAU * 1.4 * u)
    r = arms_relaxed(t)
    r["spine"] = R(X, lean * 0.6)
    r["chest"] = R(X, lean * 0.4)
    r["head"] = R(X, lean * 0.8)
    r["hips"] = R(X, lean * 0.2)
    return {"rot": r, "hips_loc": (0, -0.004 * math.exp(-3 * u), 0.006 * math.exp(-4 * u))}


# ---------------------------------------------------------------- hop: crouch, jump, land with a squash (springs boing)
def hop(t, sec):
    r = arms_relaxed(t)
    if t < 0.25:
        c = S(math.pi * t / 0.25 / 2); y = -0.04 * c; air = 0
    elif t < 0.6:
        u = (t - 0.25) / 0.35; y = -0.04 + 0.22 * S(math.pi * u) + 0.04 * u; c = max(0.0, 1 - u * 3); air = 1
    elif t < 0.75:
        u = (t - 0.6) / 0.15; y = -0.05 * S(math.pi * u / 2) ** 0.7; c = u; air = 0
    else:
        u = (t - 0.75) / 0.25; y = -0.05 * (1 - u) ** 2; c = (1 - u); air = 0
    for side, sg in SIDES:
        r[side + "UpperLeg"] = R(X, -40 * c)
        r[side + "LowerLeg"] = R(X, 75 * c)
        r[side + "Foot"] = R(X, -30 * c)
        r[side + "UpperArm"] = R(Z, sg * (-6 - 50 * air)) @ R(X, 10 * c)
    r["spine"] = R(X, 12 * c)
    r["head"] = R(X, -10 * c)
    return {"rot": r, "hips_loc": (0, y, 0.02 * c)}


CLIPS = [("idle", 4.0, idle, True), ("wave", 2.4, wave, False), ("sit", 3.0, sit, True), ("point", 2.0, point, False),
         ("talk", 3.0, talk, True), ("walk", 1.0, walk, True), ("walkStop", 1.4, walk_stop, False), ("hop", 1.2, hop, False)]
for nm, dur, fn, loop in CLIPS:
    key_clip(nm, int(round(dur * FPS)), fn, loop)
    print("clip", nm, dur)
arm.animation_data.action = None
scene.frame_start = 0; scene.frame_end = 120
json.dump({nm: {"seconds": dur, "loop": loop} for nm, dur, fn, loop in CLIPS}, open(os.path.join(REPO, ".tmp", "clips.json"), "w"), indent=1)
save(OUT)
print("STAGE D OK", len(CLIPS))
