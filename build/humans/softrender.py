"""Tiny orthographic software renderer for rig checks (PIL painter's algorithm, flat Lambert)."""
import numpy as np
from PIL import Image, ImageDraw

VIEWS = {'front': (np.array([1, 0, 0.]), np.array([0, 1, 0.]), np.array([0, 0, 1.])),
         'side': (np.array([0, 0, -1.]), np.array([0, 1, 0.]), np.array([1, 0, 0.])),   # looking from +x (character's left)
         'back': (np.array([-1, 0, 0.]), np.array([0, 1, 0.]), np.array([0, 0, -1.]))}


def render(meshes, view='front', size=(600, 900), center=(0, 0.9), scale=480, joints=None, bones=None, labels=False, yaw=0.0):
    """meshes: [(P (n,3), I (m,3), rgb)]; joints {name: xyz}; bones [(a_xyz, b_xyz)]."""
    ex, ey, ez = VIEWS[view]
    if yaw:
        c, s = np.cos(yaw), np.sin(yaw)
        R = np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])
        ex, ez = R @ ex, R @ ez
    im = Image.new('RGB', size, (27, 58, 82)); d = ImageDraw.Draw(im)
    L = np.array([0.3, 0.5, 0.8]); L /= np.linalg.norm(L)
    Lv = L[0] * ex + L[1] * ey + L[2] * ez
    polys = []
    def to2(p):
        return np.stack([size[0] / 2 + (p @ ex - center[0]) * scale, size[1] / 2 - (p @ ey - center[1]) * scale], -1)
    for P, I, rgb in meshes:
        T = P[I]
        n = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0])
        n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
        depth = T.mean(1) @ ez
        shade = np.clip(np.abs(n @ Lv), 0, 1) * 0.75 + 0.25
        xy = to2(T.reshape(-1, 3)).reshape(-1, 3, 2)
        for k in range(len(T)):
            polys.append((depth[k], xy[k], tuple(int(c * shade[k]) for c in rgb)))
    polys.sort(key=lambda x: x[0])
    for _, xy, col in polys:
        d.polygon([tuple(p) for p in xy], fill=col)
    if bones:
        for a, b in bones:
            pa, pb = to2(np.array([a, b]))
            d.line([tuple(pa), tuple(pb)], fill=(255, 200, 0), width=2)
    if joints:
        for name, p in joints.items():
            u, v = to2(np.array(p))
            d.ellipse((u - 3, v - 3, u + 3, v + 3), fill=(255, 60, 40))
            if labels: d.text((u + 5, v - 5), name, fill=(255, 255, 255))
    return im


def sheet(images, path):
    w = sum(i.width for i in images); h = max(i.height for i in images)
    out = Image.new('RGB', (w, h)); x = 0
    for i in images:
        out.paste(i, (x, 0)); x += i.width
    out.save(path)
