# Assets

Everything shipped in this repository, where it came from and under which license.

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

License of the derived model, its build scripts and the demo: MIT (see `LICENSE`), © 2026 Lewis Moten.

**Social preview:** `docs/social-preview.jpg` (1280x640) and `docs/social-preview-640.jpg`: social preview image
provided by Lewis Moten (AI-generated), 2026-12-29 (the GitHub repository's social preview; original kept privately,
sha-256 `72fd7120849439b2d103d614fc8fc662e955d86f138b57a2661c2afbdff8336e`). `build/banner.py` (the v0.1.0 banner)
is retired.

## Humans: Pilot, Worker and the shared base (`dist/human*.glb`)

**Base meshes by Astra (v3), provided by Lewis Moten, 2026-12-29; improved by a Claude Opus pass (r4) and a Claude
Fable pass (r5F, the round Lewis chose).**

Astra (an outside AI modeling agent working for Lewis) built the shared human base: one body for both characters
(8,165-vertex quad master, its own UV layout, 71 named shape keys, separate eye layers, brows, lashes, teeth, tongue,
oral cavity), the hair, beard and every garment as separate meshes carrying the same shape names, and the Pilot and
Worker recipes. Astra's package names no third-party meshes, and the base's vertex counts do not match the MakeHuman
HM08 base or its proxies. The Opus pass added 3 shape keys and refit clothing; the Fable pass added 10 shape keys,
rebuilt the lashes, both hair styles and the beard, added the vest pockets, eye catch-lights and fades, and refit the
clothing (numpy edits of the GLB data; no external assets). The original files stay private and are **not** in this
repository; only the derived files below are committed.

| Original (private, r5F) | SHA-256 |
| --- | --- |
| `captain.glb` (Pilot, high) | `f0573c96d9e4c34080fd34920f4484e2b7314ca961b012cbd19c2ca6a1f00445` |
| `captain-medium.glb` | `79c5ffd916eeae9aebfb17a8c3ae48512a6f74ebb64bf6ce27de0b4d3a1e4717` |
| `captain-low.glb` | `53733d04e444a1c98eeb95668ee4e661531f82f585229be7737b27a4d890464c` |
| `crew.glb` (Worker, high) | `7c8ad7fe0256849c8837a3a6bd4ff811f3aecfd9cc8ade143f7f108ba381ebe2` |
| `crew-medium.glb` | `194ac2c2bdbeb7d964b63c16d5e2b31c42df991cf7532925748fffd16d976f53` |
| `crew-low.glb` | `cc9b927a56d6d6fbfbb53d3c501abc34016871eff57febf08f34891d5d08e49b` |
| `captain.json`, `crew.json` (recipes, copied into `src/human-looks.js`) | `9105724ca3a5abafa152fb2e334ba43a9586321d5352276aa4233e939f9bd5f2`, `9b23f32924580c8b973a7e01aa353a39d69e873fd9525881b2363320b16d9dbd` |
| `people-base.blend` (64 MB working file assembled by the Fable pass; kept private) | `0d0f4e86f323038eaf20692f7e319da278b69611c8d8a88c78ee076fee919bd0` |

What this repo's build (`build/humans/build.py`) changed: merged both files into one wardrobe file per level of detail
(the shared body, eyes, brows, lashes and mouth parts once; every garment and hair piece from both; the two belts named
`belt_dress` / `belt_work`); baked `body_hand_relax` into the base with recomputed normals (its shape normals shaded
the fingers with gray blotches); lowered the Pilot shirt's hem 3.5 cm; stored shape deltas as sparse normalized
integers; turned recolorable tiles into gray detail tiles; added per-garment body cover masks. Since 0.3.0 it also
merges parts that are always shown together (left and right eye layers, lashes, brows, both teeth, the oral cavity into
the body), adds the 64-joint skeleton (VRM 1.0 humanoid names plus soft-tissue joints) with per-shape-key joint
offsets, skin weights on every mesh (Blender 4.5.17 bone heat on the body, run headless and scripted, then transferred
to every garment, hair and beard in numpy), and four clips keyed in code (`build/humans/clips.py`: idle, walk, wave,
sit). No outside rig, weights or motion data were used.

**Materials:** the Pilot and Crew PBR material kits (tileable maps: skin, hair, beard, shirt, polo, tie, uniform, safety
vest mesh, binding, safety tape, leather, rubber, steel, rank gold; `Face/Iris.png`; `materials.json`), AI-made
(ChatGPT) for this project and provided by Lewis Moten, 2026-12-29, as an approved head start (private kits:
`AvioWeave-Pilot-Kit.zip` sha-256 `2688fdf9b78947ead8b874023cda458746c8853db7ef93b2e59c9400825ae438`,
`AvioWeave-Crew-Kit.zip` sha-256 `5c6bdbabc3c164cea6d0dd5ef4bc4a10729c1cb281d66e19290328b2f46164a5`). Reduced copies
of the tiles (192 to 768 px JPEG) are embedded in the High and Medium GLBs; Low uses flat colors. Every tile was checked
by eye: plain tileable surfaces, no logos, lettering, registrations or watermarks. The hair and beard fades use a 2x64
alpha gradient generated by the Fable pass.

**Reference art:** Lewis's Pilot and Crew reference sheets (ChatGPT images: A-pose, head and per-garment views) were
only looked at and measured. They were never fed to any generator and are not in this repository.

License of the derived humans, the build script and the demo: MIT (see `LICENSE`), © 2026 Lewis Moten.

**README images:** `docs/images/alien.png`, `pilot.png`, `worker.png`, `crowd.png` are renders of this repository's own
models made by `build/readme-images.mjs` (crowd seed 2026). `docs/images/heavy-vs-muscular.gif` (0.3.0) is the same
script's 30-frame render of the comparison looks (`COMPARE_LOOKS` in `src/human-looks.js`) walking, encoded by
`build/anim.py`.

## Shipped binaries

| File | Bytes | SHA-256 |
| --- | ---: | --- |
| `dist/academy-alien-low.glb` | 2,523,184 | `a4e40f87eee98b0e5ce40d2689ddf7905421f71fe480f724cc3b576ee74c34c1` |
| `dist/academy-alien-medium.glb` | 3,327,436 | `10f722f6289e0c0119064888edff4e18058245cf7e0aae5cf9316f1f02807be2` |
| `dist/academy-alien.glb` | 5,713,180 | `3bf4af3cc1943fda4e89b4df676c0b64387f38b38874cd81736dd3353dad8fc4` |
| `dist/human-low.glb` | 2,220,264 | `0be39197025780dca5719a680838bfb2a63b69e585865c28dce38e9dc47a2188` |
| `dist/human-medium.glb` | 5,342,708 | `0f3820cc3ffc7b189ee6a380f7e4e82eb850fb0a672ad09c59b61129b01b95b7` |
| `dist/human.glb` | 8,439,116 | `da857ee830d9c9d9a2e4f27b75970ff009697ccd2b54bd9e04550021a9a38471` |
| `docs/images/alien.png` | 231,645 | `44fe0f40437ae7f13619860d53516f9bf65e3f9833ccea8297f7c5c369db1afa` |
| `docs/images/crowd.png` | 437,685 | `94ff1696bbd22c8d8f4e41fcb161acdeceee3190a89d409e9974ee3a98096de5` |
| `docs/images/heavy-vs-muscular.gif` | 1,011,996 | `3e17368cb55e91e64947bd15b3bbc1da2201307036586758df9613fcd7c4530a` |
| `docs/images/pilot.png` | 170,777 | `46f9cf9a792a43a6d9aefaac7110b859925e7a46126eda9ef77db89a4f61d79e` |
| `docs/images/worker.png` | 220,976 | `3ed375be8f6429166fc767ef299724a81fa0dadaefae38ae8c56b6460f1c7bca` |
| `docs/social-preview.jpg` | 236,251 | `82c3e1c400b7421ba57ac80369fbad5303f2c82fef254dc9fc66a4671cb04a64` |
| `docs/social-preview-640.jpg` | 60,055 | `c4261f09427911640a2e65418b036a8737722904ebd773035e2cbdc132c933be` |

## Third-party code

| What | Version | License | Where |
| --- | --- | --- | --- |
| [three.js](https://threejs.org/) (core, GLTFLoader, OrbitControls, RoomEnvironment, BufferGeometryUtils, SkeletonUtils) | 0.187.0 | MIT | `demo/vendor/three/` (license file alongside) |

No Mixamo or other third-party animation and no motion capture: every alien clip is hand-keyed in
`build/stage_d.py`, every human clip is keyed in code in `build/humans/clips.py`.

`build/humans/glb.py` (a small numpy GLB reader/writer) was written for these characters in the Opus pass (MIT, as
the rest of the repository).
