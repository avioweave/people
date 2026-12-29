"""Refresh the "Shipped binaries" table in ASSETS.md (bytes and SHA-256 of every shipped GLB and image).
The prose (sources, licenses, what each build changed) is written by hand since 0.2.0.
usage: python3 build/assets_md.py"""
import glob, hashlib, os, re
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
files = sorted(glob.glob('dist/*.glb', root_dir=REPO)) + sorted(glob.glob('docs/images/*.png', root_dir=REPO) + glob.glob('docs/images/*.gif', root_dir=REPO)) + \
    ['docs/social-preview.jpg', 'docs/social-preview-640.jpg']
rows = []
for f in files:
    p = os.path.join(REPO, f)
    if os.path.exists(p):
        b = open(p, 'rb').read()
        rows.append(f'| `{f}` | {len(b):,} | `{hashlib.sha256(b).hexdigest()}` |')
path = os.path.join(REPO, 'ASSETS.md')
text = open(path).read()
table = '## Shipped binaries\n\n| File | Bytes | SHA-256 |\n| --- | ---: | --- |\n' + '\n'.join(rows) + '\n\n'
text = re.sub(r'## Shipped binaries\n.*?(?=## )', lambda m: table, text, flags=re.S)
open(path, 'w').write(text)
print(f'{len(rows)} files')
