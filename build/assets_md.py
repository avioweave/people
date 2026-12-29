"""Write ASSETS.md (sources, licences, SHA-256 of every shipped binary). usage: python3 build/assets_md.py"""
import hashlib, os, glob
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sha = lambda p: hashlib.sha256(open(p, "rb").read()).hexdigest()
rows = []
for p in sorted(glob.glob(os.path.join(REPO, "dist", "*.glb"))):
    rows.append(f"| `dist/{os.path.basename(p)}` | {os.path.getsize(p):,} | `{sha(p)}` |")
for p in ["docs/social-preview.jpg", "docs/social-preview-640.jpg"]:
    q = os.path.join(REPO, p)
    if os.path.exists(q):
        rows.append(f"| `{p}` | {os.path.getsize(q):,} | `{sha(q)}` |")
three = os.path.join(REPO, "demo", "vendor", "three", "three.module.js")
text = f"""# Assets

Everything shipped in this repository, where it came from and under which licence.

## Saucer Academy alien (`academy-alien`)

**Base mesh by Astra 6.3, provided by Lewis Moten, 2026-12-28.**

Astra 6.3 built the unrigged model (head with a sculpted open smile, eyes, lids, brows, ears, antennae, flight suit
pieces, boots, mitten hands) from Lewis's Saucer Academy art. Lewis chose it as the starting point. The original
files stay private and are **not** in this repository; only cleaned, derived files are committed.

| Original (private) | SHA-256 |
| --- | --- |
| `Saucer-Academy-Pilot.blend` (Blender 4.3) | `21e672d0871468c4a63044b8bd391f3b62cc65a2b264c58cb9924373ef7a15f4` |
| `Saucer-Academy-Pilot.glb` | `0747d48e656f9cfdf641eaa7dedf7d4851244b15c2a2e69313b52df004f8a63b` |
| `Saucer-Academy-Pilot-Web.glb` | `e00fd47afe90d9a98627510934b79985ce7c5d5b10a35388f6d19f0f2cdd65ea` |
| `Saucer-Academy-Pilot.jpg` (render) | `add69695e60a50476fc168929b1109a8e9816180392d4f5d1173bca609d91c74` |

What this repo's build (`build/stage_a.py` … `build/post.py`, Blender 4.5.17, scripted) changed:

- clean-up: mirrored halves of the teeth and tongue joined (they were halves, not leftovers), transforms checked (all unit scale, no modifiers), face normals recalculated on the closed parts, small parts thinned;
- new hands: thumb + three fingers (the count in the sheets), posable, with wrist joins (replacing the mitten palms);
- head re-topologised as a quad grid (high / medium / low) with a **closed, neutral mouth** as the rest face; Astra's
  sculpted smile is kept as the `happy` shape;
- eyes (v0.1.1): Astra's eye lens (a sphere to 0.5 mm RMS) rebuilt as a true eyeball sphere; eyeball, iris, cornea and
  catchlights turn as one rigid unit on the eye bone; lids slide on shells outside the ball (blinks and squints carry
  in-between keys on the lid mesh);
- mouth (v0.1.1): the closed-mouth line is a geometric slit instead of a painted line; open shapes are rounded, the
  happy shape is re-projected smoothly onto Astra's sculpted smile;
- skeleton (VRM 1.0 humanoid names), skin weights, 69 shape keys, VRMC_springBone springs, eight hand-keyed clips.

**Materials:** the `SA_*` PBR material kit (tileable 1024² maps, iris and blush decals, `materials.json`) generated for
this character and provided by Lewis Moten, 2026-12-28 (private kit, `SHA256SUMS` sha-256
`f7a1cae11d16f8b202d1d9b8cc22cb5224d79b99a815f5ea3cab6f63daa124e5`). The maps are embedded (re-encoded as WebP) in
the GLBs.

**Reference sheets:** Lewis's A-pose and head sheets (ChatGPT images) were only looked at and measured for
landmarks. They were never fed to any generator and are not in this repository (`refs/` is git-ignored).

Licence of the derived model, its build scripts and the demo: MIT (see `LICENSE`), © 2026 Lewis Moten.

**Social preview:** `docs/social-preview.jpg` (1280x640) and `docs/social-preview-640.jpg`: social preview image
provided by Lewis Moten (AI-generated), 2026-12-29 (the GitHub repository's social preview; original kept privately,
sha-256 `72fd7120849439b2d103d614fc8fc662e955d86f138b57a2661c2afbdff8336e`). `build/banner.py` (the v0.1.0 banner)
is retired.

## Shipped binaries

| File | Bytes | SHA-256 |
| --- | ---: | --- |
{chr(10).join(rows)}

## Third-party code

| What | Version | Licence | Where |
| --- | --- | --- | --- |
| [three.js](https://threejs.org/) (core, GLTFLoader, OrbitControls, RoomEnvironment, BufferGeometryUtils, SkeletonUtils) | 0.187.0 | MIT | `demo/vendor/three/` (licence file alongside) |

No Mixamo or other third-party animation: every clip is hand-keyed in `build/stage_d.py`.
"""
open(os.path.join(REPO, "ASSETS.md"), "w").write(text)
print("ASSETS.md", len(rows), "binaries")
