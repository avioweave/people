#!/usr/bin/env python3
"""Encode the README's heavy-vs-muscular frames as a looping GIF (one shared palette, Pillow only).
usage: python3 build/anim.py <frames dir> <out.gif> <fps>"""
import os, sys
from PIL import Image

src, dst, fps = sys.argv[1], sys.argv[2], int(sys.argv[3])
files = sorted(f for f in os.listdir(src) if f.endswith('.png'))
frames = [Image.open(os.path.join(src, f)).convert('RGB') for f in files]
# one palette for every frame (built from a strip of samples) keeps colors steady and the file small
strip = Image.new('RGB', (frames[0].width, frames[0].height * 4))
for k, i in enumerate(range(0, len(frames), max(1, len(frames) // 4))):
    if k < 4:
        strip.paste(frames[i], (0, k * frames[0].height))
pal = strip.quantize(colors=128, method=Image.Quantize.MEDIANCUT)
q = [f.quantize(palette=pal, dither=Image.Dither.NONE) for f in frames]
q[0].save(dst, save_all=True, append_images=q[1:], duration=round(1000 / fps), loop=0, optimize=True, disposal=1)
print(f'{dst}: {len(q)} frames, {os.path.getsize(dst):,} bytes')
