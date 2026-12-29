"""v0.1.1 proof sheets: before (v0.1.0) / after close-ups at three angles for each of Lewis's review items, plus the
mouth sheet with Astra's original smile. Private output (refs/proof/<tag>/), the server must be up on :18931.

usage: python3 build/proof_items.py <before.glb> <after.glb> <tag>
"""
import sys, os, json, subprocess
from PIL import Image, ImageDraw, ImageFont
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "test"))
import rig_checks as rc

before, after, tag = sys.argv[1:4]
O = f"refs/proof/{tag}"; T = f"{O}/items"; os.makedirs(T, exist_ok=True)
try:
    F = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 22)
    f = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 15)
except Exception:
    F = f = ImageFont.load_default()

# wrist position in the wave clip (cuff check frame), from the after model
M = rc.Model(after)
over = M.anim_over("wave", 0.6)
wr = M.joint_world("rightHand", over)[:3, 3]
over2 = M.anim_over("point", 0.8)
wl = M.joint_world("leftHand", over2)[:3, 3]

VIEWS = [("front", "front"), ("3/4", "34"), ("side", "side")]
ITEMS = {
    "1-cuffs": dict(title="1. Cuffs follow the wrist (wave t=0.6, point t=0.8)", rows=[
        ("wave", "clip=wave&t=0.6", (wr[0], wr[1], wr[2]), 0.2),
        ("point", "clip=point&t=0.8", (wl[0], wl[1], wl[2]), 0.2)]),
    "2-eye-aim": dict(title="2. Eye aim: the eyeball, iris, cornea and catchlights turn as one", rows=[
        ("eyeLookIn 1", "morph=eyeLookInLeft:1,eyeLookInRight:1", (0, 0.70, 0.2), 0.36),
        ("eyeLookOut 1", "morph=eyeLookOutLeft:1,eyeLookOutRight:1", (0, 0.70, 0.2), 0.36),
        ("eyeLookUp 1", "morph=eyeLookUpLeft:1,eyeLookUpRight:1", (0, 0.70, 0.2), 0.36),
        ("eyeLookDown 1", "morph=eyeLookDownLeft:1,eyeLookDownRight:1", (0, 0.70, 0.2), 0.36),
        ("bone yaw +20 pitch +15", "eyeaim=20,15", (0, 0.70, 0.2), 0.36),
        ("bone yaw -20 pitch -15", "eyeaim=-20,-15", (0, 0.70, 0.2), 0.36)]),
    "3-lids": dict(title="3. Blinks and eye shapes: lids slide over the eyeball", rows=[
        ("eyeBlinkLeft 0.5", "morph=eyeBlinkLeft:0.5", (0.09, 0.71, 0.21), 0.24),
        ("eyeBlinkLeft 1", "morph=eyeBlinkLeft:1", (0.09, 0.71, 0.21), 0.24),
        ("blink 1 + eyeLookUp", "morph=eyeBlinkLeft:1,eyeLookUpLeft:1", (0.09, 0.71, 0.21), 0.24),
        ("eyeSquintLeft 1", "morph=eyeSquintLeft:1", (0.09, 0.71, 0.21), 0.24),
        ("eyeWideLeft 1", "morph=eyeWideLeft:1", (0.09, 0.71, 0.21), 0.24),
        ("browDownLeft 1", "morph=browDownLeft:1", (0.09, 0.71, 0.21), 0.24)]),
    "4-jaw": dict(title="4. jawOpen 1: soft cartoon mouth (Astra's open smile is the look target)", rows=[
        ("jawOpen 1", "morph=jawOpen:1", (0, 0.62, 0.17), 0.24),
        ("A 1", "morph=A:1", (0, 0.62, 0.17), 0.24)]),
    "5-tongue": dict(title="5. tongueOut leaves between the lips", rows=[
        ("tongueOut", "morph=tongueOut:1", (0, 0.62, 0.17), 0.24),
        ("tongueOut + jawOpen", "morph=tongueOut:1,jawOpen:1", (0, 0.62, 0.17), 0.24),
        ("tongueOut + jawOpen + mouthClose", "morph=tongueOut:1,jawOpen:1,mouthClose:1", (0, 0.62, 0.17), 0.24)]),
}
jobs = []
for key, it in ITEMS.items():
    for ri, (lab, q, (cx, cy, cz), span) in enumerate(it["rows"]):
        for ver, glb in (("before", before), ("after", after)):
            for vn, v in VIEWS:
                out = f"{T}/{key}-{ri}-{ver}-{v}.png"
                jobs.append({"q": f"glb=../{glb}&view={v}&span={span}&cx={cx}&cy={cy}&cz={cz}&{q}", "out": out, "w": 360, "h": 360})
# mouth sheet
MOUTH = [("neutral", ""), ("happy", "happy:1"), ("surprised", "surprised:1"), ("A", "A:1"), ("O", "O:1"), ("jawOpen", "jawOpen:1")]
for nm, m in MOUTH:
    for ver, glb in (("before", before), ("after", after)):
        jobs.append({"q": f"glb=../{glb}&view=front&span=0.22&cx=0&cy=0.625&morph={m}", "out": f"{T}/mouth-{nm}-{ver}.png", "w": 420, "h": 420})
jobs.append({"q": "glb=../.tmp/astra-web.glb&view=front&span=0.22&cx=0&cy=0.625", "out": f"{T}/mouth-astra.png", "w": 420, "h": 420})
json.dump(jobs, open(f"{T}/jobs.json", "w"))
subprocess.run(f"NODE_PATH=/home/ai/dev/anywhere-store/node_modules timeout 600 node test/shots.mjs http://127.0.0.1:18931 {T}/jobs.json > {T}/shots.log 2>&1", shell=True, check=True)


def label(im, text):
    d = ImageDraw.Draw(im)
    w = d.textlength(text, font=f)
    d.rectangle([4, 4, 12 + w, 26], fill=(0, 0, 0))
    d.text((8, 6), text, fill=(255, 255, 255), font=f)
    return im


def grid(out, title, rows, cols):
    """rows: list of (label, [paths]) ; cols: column labels"""
    cw = 360; pad = 6
    W = pad + len(cols) * (cw + pad); H = 50 + 26 + len(rows) * (cw + pad)
    sh = Image.new("RGB", (W, H), (20, 26, 36)); d = ImageDraw.Draw(sh)
    d.text((10, 10), title, fill=(240, 240, 240), font=F)
    for ci, c in enumerate(cols):
        d.text((pad + ci * (cw + pad) + 6, 52), c, fill=(255, 200, 120), font=f)
    for ri, (lab, paths) in enumerate(rows):
        for ci, p in enumerate(paths):
            im = Image.open(p).convert("RGB").resize((cw, cw))
            if ci == 0:
                label(im, lab)
            sh.paste(im, (pad + ci * (cw + pad), 76 + ri * (cw + pad)))
    sh.save(out, quality=88); print(out, sh.size)


cols = [f"{ver} {vn}" for ver in ("v0.1.0", "v0.1.1") for vn, _ in VIEWS]
for key, it in ITEMS.items():
    rows = []
    for ri, (lab, *_r) in enumerate(it["rows"]):
        rows.append((lab, [f"{T}/{key}-{ri}-{ver}-{v}.png" for ver in ("before", "after") for _, v in VIEWS]))
    grid(f"{O}/{key}.jpg", it["title"], rows, cols)
# mouth: one row before, one row after, Astra's original at the end of each
rows = [("v0.1.0", [f"{T}/mouth-{nm}-before.png" for nm, _ in MOUTH] + [f"{T}/mouth-astra.png"]),
        ("v0.1.1", [f"{T}/mouth-{nm}-after.png" for nm, _ in MOUTH] + [f"{T}/mouth-astra.png"])]
grid(f"{O}/mouth.jpg", "Mouth shapes at 1.0 (last column: Astra's original sculpted smile)", rows,
     [nm for nm, _ in MOUTH] + ["Astra original"])
