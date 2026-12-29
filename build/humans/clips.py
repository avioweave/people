"""Hand-keyed (procedural) clips for the human skeleton: idle, walk, wave, sit.

The skeleton's rest rotations are identity (every joint frame is aligned with the model: +X left, +Y up, +Z forward),
so local rotations read directly as "pitch about X, yaw about Y, roll about Z". Arms are posed by aiming the upper arm
and forearm at world directions, which works for any rest arm angle. Clips are authored on the base body (all sliders
0); the runtime corrects the rest arm/leg angle per person (body_arm_rest, body_stance_narrow) and scales the root
offset by leg length.
"""
import numpy as np
import rig

FPS = 30


def q_axis(axis, deg):
    a = np.asarray(axis, np.float64); a = a / np.linalg.norm(a)
    h = np.radians(deg) / 2
    return np.array([*(a * np.sin(h)), np.cos(h)])


def qm(a, b):
    x1, y1, z1, w1 = a; x2, y2, z2, w2 = b
    return np.array([w1 * x2 + x1 * w2 + y1 * z2 - z1 * y2, w1 * y2 - x1 * z2 + y1 * w2 + z1 * x2,
                     w1 * z2 + x1 * y2 - y1 * x2 + z1 * w2, w1 * w2 - x1 * x2 - y1 * y2 - z1 * z2])


def qinv(q):
    return np.array([-q[0], -q[1], -q[2], q[3]])


def qrot(q, v):
    u = np.array([q[0], q[1], q[2]]); w = q[3]
    return v + 2 * np.cross(u, np.cross(u, v) + w * v)


def arc(a, b):
    a = a / np.linalg.norm(a); b = b / np.linalg.norm(b)
    c = np.cross(a, b); d = float(np.dot(a, b))
    if d < -0.999999:
        ax = np.cross(a, [1, 0, 0]) if abs(a[0]) < 0.9 else np.cross(a, [0, 1, 0])
        return q_axis(ax, 180)
    q = np.array([c[0], c[1], c[2], 1 + d]); return q / np.linalg.norm(q)


def eul(x=0, y=0, z=0):
    """Rotation by pitch x, then yaw y, then roll z (degrees), as YXZ-ish composition: Y * X * Z."""
    return qm(qm(q_axis([0, 1, 0], y), q_axis([1, 0, 0], x)), q_axis([0, 0, 1], z))


def unit(*v):
    v = np.array(v, np.float64); return v / np.linalg.norm(v)


def bump(p, c, w):
    """Smooth periodic bump centered at c (phase units) of half-width w."""
    d = (p - c + 0.5) % 1.0 - 0.5
    return np.exp(-0.5 * (d / w) ** 2)


class Pose:
    """Local rotations for one frame, with world-direction aiming for limbs."""

    def __init__(self, J):
        self.J = J; self.L = {}; self.root = np.zeros(3)

    def world(self, b):
        q = np.array([0, 0, 0, 1.0]); chain = []
        while b:
            chain.append(b); b = rig.PARENT[b]
        for n in reversed(chain):
            q = qm(q, self.L.get(n, np.array([0, 0, 0, 1.0])))
        return q

    def aim(self, bone, child, target, twist=0.0):
        """Point bone->child along a world direction (after the parent chain), with an optional twist (deg)."""
        d0 = self.J[child] - self.J[bone]
        Wp = self.world(rig.PARENT[bone])
        Wb = arc(d0, np.asarray(target, np.float64))
        if twist:
            Wb = qm(q_axis(target, twist), Wb)
        self.L[bone] = qm(qinv(Wp), Wb)

    def open_hand(self, side, amount=0.8):
        """Straighten the relaxed fingers: each segment turns toward its parent segment's direction."""
        for f in ('Index', 'Middle', 'Ring', 'Little'):
            segs = [f'{side}{f}{s}' for s in ('Proximal', 'Intermediate', 'Distal')]
            for k in (1, 2):
                a, b = segs[k - 1], segs[k]
                parent_dir = self.J[b] - self.J[a]
                nxt = self.J[segs[k + 1]] - self.J[b] if k < 2 else parent_dir
                q = arc(nxt, parent_dir)
                ang = 2 * np.degrees(np.arccos(np.clip(q[3], -1, 1)))
                if ang > 1e-3:
                    self.L[b] = q_axis(q[:3], ang * amount)


def arm_dirs(side, down_deg, fwd_deg=0.0, out_sign=None):
    """A direction hanging `down_deg` from vertical, out to the side, swung `fwd_deg` forward."""
    s = 1 if side == 'left' else -1
    d = unit(s * np.sin(np.radians(down_deg)), -np.cos(np.radians(down_deg)), 0)
    return qrot(q_axis([1, 0, 0], -fwd_deg), d)


def clip_idle(J, T=4.0):
    frames = []
    for i in range(int(T * FPS) + 1):
        t = i / FPS; p = t / T
        P = Pose(J)
        sway = np.sin(2 * np.pi * p)
        breath = np.sin(2 * np.pi * 2 * p)
        P.L['hips'] = eul(0, 1.5 * np.sin(2 * np.pi * p + 1), 1.2 * sway)
        P.L['spine'] = eul(1.0 + 0.4 * breath, 0, -0.6 * sway)
        P.L['chest'] = eul(0.6 * breath, 0, -0.4 * sway)
        P.L['upperChest'] = eul(0.5 * breath, 0, 0)
        P.L['neck'] = eul(-1, 2 * np.sin(2 * np.pi * p * 0.5), 0)
        P.L['head'] = eul(-1.5 + 1.0 * np.sin(2 * np.pi * p + 2), 4 * np.sin(2 * np.pi * p * 0.5 + 0.7), 0.8 * sway)
        for s, k in (('left', 1), ('right', -1)):
            P.aim(f'{s}UpperArm', f'{s}LowerArm', arm_dirs(s, 22 + 1.5 * k * sway, 3 + breath))
            P.aim(f'{s}LowerArm', f'{s}Hand', arm_dirs(s, 14, 14 + breath))
            P.L[f'{s}UpperLeg'] = eul(-1.5, 0, -1.2 * sway)
            P.L[f'{s}LowerLeg'] = eul(3 + (1.5 if k * sway > 0 else 0.3) * abs(sway), 0, 0)
            P.L[f'{s}Foot'] = eul(-1.5, 0, 1.2 * sway)
        P.root = np.array([0.008 * sway, -0.002 * abs(sway), 0])
        frames.append(P)
    return 'idle', T, frames


def clip_walk(J, T=1.1):
    """A walk in place (about 1.2 m/s if the root were moved forward): stride, knee swing, pelvis turn, arm swing."""
    frames = []
    for i in range(int(T * FPS) + 1):
        t = i / FPS; p = t / T
        P = Pose(J)
        c, s = np.cos(2 * np.pi * p), np.sin(2 * np.pi * p)
        P.L['hips'] = eul(2, -5 * c, 3.5 * s)
        P.L['spine'] = eul(2, 3 * c, -1.5 * s)
        P.L['chest'] = eul(1, 3 * c, -1.0 * s)
        P.L['upperChest'] = eul(0, 2 * c, 0)
        P.L['neck'] = eul(-1, -3 * c, 0)
        P.L['head'] = eul(-2 + 1.2 * np.cos(4 * np.pi * p), -2 * c, -1.5 * s)
        for side, ph in (('left', 0.0), ('right', 0.5)):
            q = (p + ph) % 1.0       # 0 = this foot's heel strike
            hip = 20 * np.cos(2 * np.pi * q) + 4                    # flexion (+ forward)
            knee = 6 + 12 * bump(q, 0.10, 0.07) + 58 * bump(q, 0.73, 0.11)
            heel = 14 * bump(q, 0.52, 0.06)                          # heel lifts at push-off
            ankle = hip - knee + heel - 12 * bump(q, 0.66, 0.06) - 8 * bump(q, 0.97, 0.05)
            roll = 3.5 * np.sin(2 * np.pi * q) * (1 if side == 'left' else -1)
            P.L[f'{side}UpperLeg'] = eul(-hip, 0, -roll * 0.6)
            P.L[f'{side}LowerLeg'] = eul(knee, 0, 0)
            P.L[f'{side}Foot'] = eul(ankle, 0, roll * 0.6)
            P.L[f'{side}Toes'] = eul(-22 * bump(q, 0.55, 0.05), 0, 0)
            swing = -16 * np.cos(2 * np.pi * (q + 0.5))              # arm swings with the other leg
            P.aim(f'{side}UpperArm', f'{side}LowerArm', arm_dirs(side, 20, swing + 2))
            P.aim(f'{side}LowerArm', f'{side}Hand', arm_dirs(side, 12, swing + 18 + 10 * max(0, np.sin(np.radians(swing * 4)))))
        P.root = np.array([0.012 * s, 0.019 * np.cos(4 * np.pi * p) - 0.016, 0])
        frames.append(P)
    return 'walk', T, frames


def clip_wave(J, T=2.6):
    frames = []
    for i in range(int(T * FPS) + 1):
        t = i / FPS
        P = Pose(J)
        up = np.clip(t / 0.45, 0, 1); down = np.clip((T - t) / 0.45, 0, 1)
        e = 0.5 - 0.5 * np.cos(np.pi * min(up, down))                # ease in and out of the raised arm
        w = np.sin(2 * np.pi * (t - 0.45) / 0.62) if 0.45 < t < T - 0.45 else 0.0
        P.L['hips'] = eul(0, 0, -1.5 * e)
        P.L['spine'] = eul(1, 0, 1.2 * e)
        P.L['chest'] = eul(0, -3 * e, 1.0 * e)
        P.L['head'] = eul(-2, -6 * e, -3 * e)
        P.aim('leftUpperArm', 'leftLowerArm', arm_dirs('left', 22, 3))
        P.aim('leftLowerArm', 'leftHand', arm_dirs('left', 14, 14))
        rest_u, rest_f = arm_dirs('right', 22, 3), arm_dirs('right', 14, 14)
        ua = unit(-0.80, 0.42, 0.42)
        fa = unit(-0.10 - 0.42 * w * e, 1.0, 0.22)
        P.aim('rightUpperArm', 'rightLowerArm', unit(*((1 - e) * rest_u + e * ua)))
        P.aim('rightLowerArm', 'rightHand', unit(*((1 - e) * rest_f + e * fa)), twist=-70 * e)
        P.L['rightHand'] = eul(-8 * e, 0, 10 * w * e)
        if e > 0:
            P.open_hand('right', 0.85 * e)
        for s in ('left', 'right'):
            P.L[f'{s}UpperLeg'] = eul(-1, 0, 0); P.L[f'{s}LowerLeg'] = eul(2, 0, 0); P.L[f'{s}Foot'] = eul(-1, 0, 0)
        frames.append(P)
    return 'wave', T, frames


SIT_HIPS_Y = 0.47       # hip joints above the floor when seated (base body); seat top about 0.40 m


def clip_sit(J, T=4.0):
    frames = []
    drop = SIT_HIPS_Y - J['leftUpperLeg'][1]
    for i in range(int(T * FPS) + 1):
        t = i / FPS; p = t / T
        P = Pose(J)
        br = np.sin(2 * np.pi * 2 * p)
        P.L['hips'] = eul(-4, 0, 0)
        P.L['spine'] = eul(5 + 0.6 * br, 0, 0)
        P.L['chest'] = eul(3 + 0.5 * br, 0, 0)
        P.L['upperChest'] = eul(0.4 * br, 0, 0)
        P.L['neck'] = eul(-3, 3 * np.sin(2 * np.pi * p), 0)
        P.L['head'] = eul(-3, 5 * np.sin(2 * np.pi * p + 0.5), 0)
        for s, k in (('left', 1), ('right', -1)):
            P.L[f'{s}UpperLeg'] = eul(-88 + 4, k * -4, 0)
            P.L[f'{s}LowerLeg'] = eul(86, 0, 0)
            P.L[f'{s}Foot'] = eul(-2, 0, 0)
            P.aim(f'{s}UpperArm', f'{s}LowerArm', unit(k * 0.22, -0.88, 0.42))
            P.aim(f'{s}LowerArm', f'{s}Hand', unit(k * 0.04, -0.62, 0.78), twist=k * 25)
        P.root = np.array([0, drop, 0.0])
        frames.append(P)
    return 'sit', T, frames


ALL = [clip_idle, clip_walk, clip_wave, clip_sit]


def build(J):
    """[(name, duration, times, {bone: quats (n,4)}, root (n,3))]"""
    out = []
    for fn in ALL:
        name, T, frames = fn(J)
        times = np.arange(len(frames), dtype=np.float32) / FPS
        bones = sorted({b for f in frames for b in f.L})
        rot = {}
        for b in bones:
            Q = np.array([f.L.get(b, np.array([0, 0, 0, 1.0])) for f in frames])
            for k in range(1, len(Q)):          # keep quaternion signs continuous
                if np.dot(Q[k], Q[k - 1]) < 0:
                    Q[k] = -Q[k]
            rot[b] = Q / np.linalg.norm(Q, axis=1, keepdims=True)
        root = np.array([f.root for f in frames])
        out.append((name, T, times, rot, root))
    return out


def add_animations(g, jn, J, add_raw):
    anims = []
    for name, T, times, rot, root in build(J):
        ti = add_raw(g, times.astype(np.float32), 5126, 'SCALAR', target=None)
        g.g['accessors'][ti]['min'] = [0.0]; g.g['accessors'][ti]['max'] = [float(times[-1])]
        samplers, channels = [], []
        for b, Q in rot.items():
            o = add_raw(g, Q.astype(np.float32), 5126, 'VEC4', target=None)
            samplers.append({'input': ti, 'output': o, 'interpolation': 'LINEAR'})
            channels.append({'sampler': len(samplers) - 1, 'target': {'node': jn[b], 'path': 'rotation'}})
        o = add_raw(g, root.astype(np.float32), 5126, 'VEC3', target=None)
        samplers.append({'input': ti, 'output': o, 'interpolation': 'LINEAR'})
        channels.append({'sampler': len(samplers) - 1, 'target': {'node': jn['root'], 'path': 'translation'}})
        anims.append({'name': name, 'samplers': samplers, 'channels': channels})
    g.g['animations'] = anims
    return [a['name'] for a in anims]
