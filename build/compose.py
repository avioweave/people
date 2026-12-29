"""Compose side-by-side comparison sheets (reference | render) with labels. System python (PIL).
usage: python3 build/compose.py out.jpg "label" ref1.png render1.png [ref2.png render2.png ...] [--h 768]"""
import sys
from PIL import Image, ImageDraw, ImageFont

args = sys.argv[1:]
H = 768
if "--h" in args:
    i = args.index("--h"); H = int(args[i + 1]); del args[i:i + 2]
out, title, files = args[0], args[1], args[2:]
ims = []
for f in files:
    im = Image.open(f).convert("RGB")
    ims.append(im.resize((round(im.width * H / im.height), H), Image.LANCZOS))
W = sum(i.width for i in ims) + 8 * (len(ims) + 1)
sheet = Image.new("RGB", (W, H + 56), (30, 34, 44))
d = ImageDraw.Draw(sheet)
try:
    font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 22)
    small = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 16)
except Exception:
    font = small = ImageFont.load_default()
d.text((10, 6), title, fill=(240, 240, 240), font=font)
x = 8
for k, im in enumerate(ims):
    sheet.paste(im, (x, 48))
    lab = files[k].split("/")[-1].rsplit(".", 1)[0]
    d.text((x + 6, 52), lab, fill=(20, 20, 20), font=small)
    x += im.width + 8
sheet.save(out, quality=88)
print(out, sheet.size)
