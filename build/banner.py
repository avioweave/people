"""RETIRED in v0.1.1 (docs/social-preview*.jpg is now Lewis's own image; do not run). Social preview (family convention: docs/social-preview.jpg 1280x640 + -640). Needs .tmp/shots/banner-alien.png
(proof.html view=front&clip=wave&t=0.9&morph=happy:1&bg=0b1a33, 800x1000)."""
from PIL import Image, ImageDraw, ImageFont, ImageFilter
import random, math, numpy as np
W, H = 1280, 640
bg = Image.new('RGB', (W, H)); d = ImageDraw.Draw(bg)
for y in range(H):
    t = y / H; d.line((0, y, W, y), fill=(int(8 + 10 * t), int(18 + 14 * t), int(40 + 30 * t)))
random.seed(3)
for i in range(140):
    x, y = random.randrange(W), random.randrange(H); r = random.choice((1, 1, 1, 2)); d.ellipse((x - r, y - r, x + r, y + r), fill=(150, 200, 255))
pts = [(x, 150 + 40 * math.sin(x / 180)) for x in range(0, 700, 4)]
for k, c in ((5, (20, 90, 160)), (2, (80, 220, 255))): d.line(pts, fill=c, width=k)
al = Image.open('.tmp/shots/banner-alien.png').convert('RGB')
A = np.array(al).astype(int); m = (np.abs(A - np.array([11, 26, 51])).sum(-1) > 40).astype(np.uint8) * 255
mask = Image.fromarray(m).filter(ImageFilter.GaussianBlur(1.2)).resize((512, 640)); al = al.resize((512, 640))
glow = Image.new('RGB', (W, H)); ImageDraw.Draw(glow).ellipse((760, 420, 1180, 640), fill=(40, 140, 200))
bg = Image.blend(bg, glow.filter(ImageFilter.GaussianBlur(40)), 0.35)
bg.paste(al, (720, 0), mask)
d = ImageDraw.Draw(bg)
B = '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'; R = '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'
f1, f2, f3 = ImageFont.truetype(B, 96), ImageFont.truetype(B, 58), ImageFont.truetype(R, 38)
d.text((60, 215), "Avio", font=f1, fill=(255, 255, 255)); w = d.textlength("Avio", font=f1); d.text((60 + w, 215), "Weave", font=f1, fill=(60, 210, 255))
d.text((64, 330), "People", font=f2, fill=(255, 255, 255))
d.text((64, 410), "From browser to cockpit", font=f3, fill=(110, 225, 255))
bg.save('docs/social-preview.jpg', quality=88); bg.resize((640, 320), Image.LANCZOS).save('docs/social-preview-640.jpg', quality=88)
print('banner ok')
