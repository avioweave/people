# AvioWeave People

AvioWeave People. Part of the AvioWeave family of browser-based flight simulator projects. AvioWeave is a collection
of open-source libraries that connects physical flight simulator hardware to web browsers, enabling cross-platform
cockpit integration without manufacturer-specific desktop software. AvioWeave People holds AvioWeave's own
characters: pilots, crew and passengers, free to drop into your own three.js games and demos.

> **Working name.** "AvioWeave People" and the character names below are working names until they are confirmed. The
> package name and the code may change with them.

**Live demo:** https://lewismoten.github.io/avioweave-people/ (any browser with WebGL). Links to a person work too:
`#alien`, `#pilot`, `#worker`, `#random=<seed>`.

Plain JavaScript modules, no build step. [three.js](https://threejs.org/) is the only thing it needs (a peer
dependency: you bring your own copy).

## The characters

| Id | Name (working name) | What it is | Status |
| --- | --- | --- | --- |
| `academy-alien` | **Saucer Academy alien** | **Made-up fun:** the friendly cartoon alien who flies the saucer in Ground School's bonus saucer courses. Rigged, 69 face shapes, spring antennae, eight clips. | Ready (0.1.1, unchanged in 0.2.0) |
| `pilot` | **Pilot** | A woman pilot: white short-sleeve shirt, tie, shoulder boards, slim trousers, headset, low bun, freckles. A saved look on the shared human body. | New in 0.2.0, **posed, not rigged** |
| `worker` | **Worker** | A bearded ground-crew worker: polo, hi-vis safety vest, cargo trousers, work boots, short curls with faded sides. The same body as the Pilot with other slider values. | New in 0.2.0, **posed, not rigged** |
| `random` | **Anyone** | Any person from a seed: body, face, skin, eyes, hair and clothes. Same seed, same person. | New in 0.2.0 |

<p>
<a href="https://lewismoten.github.io/avioweave-people/#alien"><img src="docs/images/alien.png" width="260" alt="The Saucer Academy alien waving, smiling, in its navy flight suit with orange trim."></a>
<a href="https://lewismoten.github.io/avioweave-people/#pilot"><img src="docs/images/pilot.png" width="260" alt="The Pilot standing in an A-pose: white shirt, navy tie and trousers, headset, dark hair in a low bun."></a>
<a href="https://lewismoten.github.io/avioweave-people/#worker"><img src="docs/images/worker.png" width="260" alt="The Worker standing in an A-pose: navy polo, yellow hi-vis vest, cargo trousers, boots, short curls and a beard."></a>
</p>

[![A crowd of 24 random people made from seed 2026: different body types, skin tones, hair and clothing.](docs/images/crowd.png)](https://lewismoten.github.io/avioweave-people/#random=2026)

The crowd above is `makeCrowd({ seed: 2026, count: 24, spacing: 1.3, lod: 'low' })`. All four pictures are rendered by a
script from fixed seeds, so they can be made again whenever the models improve: `npm run images` (needs
[Playwright](https://playwright.dev/); see [Build](#build-maintainers)).

## Humans: one body, any look

Every human is **the same base body**. 83 shape sliders reshape it (0 to 1 each, combinable), and hair, beard and every
clothing item carry the same shape names, so any item follows any body the sliders make. That is why the Pilot can
wear the Worker's clothes and the other way round.

> **Status, plainly:** the humans are **posed (A-pose) and not rigged yet**: no skeleton, no animation, no talking
> face. The rest face is neutral with the mouth closed. A skeleton (and soft-tissue jiggle) is the next phase. The
> Pilot and Worker are stylized and not yet the "same two people" as their reference art; faces need real sculpting.

```js
import { loadHuman, makeCrowd } from 'avioweave-people';   // import map as in "Use it in your app" below

const pilot = await loadHuman({ preset: 'pilot', lod: 'high' });   // 'pilot' | 'worker' | 'random'; lod 'medium' | 'low'
scene.add(pilot.root);

pilot.setSliders({ body_belly: 0.4, face_eye_size: 0.8 });   // any of the 83 sliders, clamped to 0..1
pilot.setBodyType(-0.5);                                     // -1 masculine ... +1 feminine (a blend, see below)
pilot.setSkinTone(0.7);                                      // 0..1 along the curated range, or '#8d5524'
pilot.setEyeColor('#4a78b0');
pilot.setHair('short_curly'); pilot.setHairColor('#c9a46a'); pilot.setBeard('full_short');
pilot.setOutfit({ top: 'polo_navy', vest: { item: 'vest_hivis', color: '#ff8a1a' }, tie: null });

const look = pilot.toJSON();          // everything as plain JSON: save it, send it
other.fromJSON(look);                 // the same person again

const someone = await loadHuman({ preset: 'random', seed: 42 });   // same seed = same person, at any level of detail
someone.randomize('gate 12');         // strings work as seeds too

const crowd = await makeCrowd({ seed: 2026, count: 24 });   // one baked mesh, one draw call
scene.add(crowd.root);
```

Geometry is downloaded once per level of detail and shared by every human you make; each human gets its own
materials and slider state. `human.lookAt(point)` turns the eyes (the eye layers turn about their centers).
`human.stats()` reports draw calls and triangles. The data side (sliders, wardrobe, presets, seeded looks) is
[`src/human-looks.js`](src/human-looks.js), which has no three.js dependency (handy for servers that store looks).

### Sliders

Grouped in `HUMAN_SLIDERS` (and in the demo) as **Body** (height, legs, arms, neck, head, hands, feet, shoulders,
waist, hips, belly, seat, bust, chest, weight, muscle, age, frame, arm and leg thickness, …), **Face** (head width and
length, jaw, chin, cheeks, eyes, lids, brows, nose, mouth, lips, ears, lashes, iris size) and **Pose and expression**
(arms down, feet together, head forward, S-curve posture, gentle closed-mouth smile). Names follow the base's own
shape keys (for example `body_leg_length`, `face_jaw_slim`).

**Body type (masculine ↔ feminine)** is not a new shape: `setBodyType(t)` blends existing body and face shapes
(chest, bust, hips, shoulders, waist, jaw, chin, brows, lashes, lips, …) between the Worker's values at -1, a midpoint
at 0 and the Pilot's at +1, plus the base's own `body_masculine` / `body_feminine` shapes. Hair, beard and clothes stay
separate choices. `body_hand_relax` (the 84th shape in the source files) is baked into the base in 0.2.0: its shape
normals shaded the curled fingers with gray blotches in real time.

### Wardrobe

Every item fits either preset (one drop-down per slot in the demo). Top, trousers and shoes are always worn.

| Slot | Items |
| --- | --- |
| `top` | `shirt_white` short-sleeve shirt (color), `polo_navy` polo shirt (color) |
| `bottom` | `trousers_slim` slim trousers (color), `trousers_cargo` cargo trousers (color) |
| `vest` | `vest_hivis` safety vest (color; no logos or lettering) |
| `tie` | `tie_navy` tie (color) |
| `shoulders` | `epaulettes` shoulder boards |
| `belt` | `belt_dress` dress belt, `belt_work` work belt (belt loops follow the trousers' color) |
| `shoes` | `shoes_black` dress shoes, `boots_work` work boots |
| `headwear` | `headset` headset with boom mic |

Hair: `bun_low`, `short_curly` (faded sides), `none`. Beard: `full_short`, `none`. Freckles: 0 to 1 (High detail only).
Skin under worn clothes is hidden per vertex (each garment carries a mask of the body it covers), so skin doesn't poke
through when a body slider pushes past the cloth; stacked garments are nudged apart in layers (trousers and tops,
then belts and tie, then vest and shoulder boards).

### Colors

`SKIN_TONES` is a curated range of ten tones from light to deep (`setSkinTone(0..1)` blends along it) plus any color;
lips, nostrils and freckles follow the skin. `EYE_COLORS` and `HAIR_COLORS` are natural presets; any color works.
Brows and lashes follow the hair color. Clothing tiles are neutral gray detail, so any color keeps the cloth grain.

### Random people and crowds

`randomLook(seed)` (pure data) and `human.randomize(seed)` use a seeded mulberry32 generator: the same seed gives the
identical look (`toJSON()` equality, tested), at any level of detail. `makeCrowd({ seed, count, spacing, columns, lod,
bake })` places member *i* = `randomLook(crowdMemberSeed(seed, i))` on a jittered grid. With `bake: true` (default) the
whole crowd is merged into **one mesh, one draw call** (morphs applied on the CPU, hidden skin and see-through parts
dropped, vertex colors); with `bake: false` every member is a live `Human`.

### Files and budgets

| File | Bytes | One dressed person | Whole wardrobe in the file |
| --- | ---: | --- | ---: |
| `dist/human.glb` (high) | 8,252,036 | about 20,000 triangles (Pilot 19,972, Worker 20,639), 39 draw calls | 27,647 triangles |
| `dist/human-medium.glb` | 5,244,628 | about 8,000 triangles (Worker 8,374), 39 draw calls | 11,176 |
| `dist/human-low.glb` | 2,163,896 | about 2,500 triangles (Worker 2,647), 38 to 41 draw calls | 3,514 |
| crowd, 24 people at Low, baked | | 44,270 triangles in 1 draw call | |

Shape deltas are stored as sparse, normalized 16-bit values (`KHR_mesh_quantization`, read by three.js' own
`GLTFLoader`, no extra decoder). The per-person draw-call count is high because every part (body, eight eye layers,
lashes, brows, mouth parts, each garment) is its own mesh; merging them is on the list below.

### Known issues (0.2.0)

- Unrigged: no skeleton, clips or face shapes for speech yet (see "Later").
- Clothing pushed far past its authored body (extreme sliders) can still cross itself: the vest can touch the shirt
  at the armholes, shoulder boards sink into the vest if both are worn, and the slim trousers kink slightly behind the
  knee. Skin no longer shows through, but garment-on-garment clipping can.
- The Pilot's shirt was lengthened by 3.5 cm at the hem so it also covers the Worker's lower cargo waistband.
- The Worker's beard edge and hair fade are see-through bands with a visible stepped edge up close; at Low detail the
  fades are flat 60% shells.
- Freckles exist at High detail only. Medium and Low use flat colors.
- Head proportions are stylized (about 6 to 6.5 heads tall); faces are simple.

## Saucer Academy alien at a glance

| | |
| --- | --- |
| Files | `dist/academy-alien.glb` (high, 74k triangles), `dist/academy-alien-medium.glb` (46k), `dist/academy-alien-low.glb` (29k); every level has the full rig, shapes, springs and clips |
| Skeleton | 56 joints. VRM 1.0 humanoid names (hips … head, jaw, eyes, arms, legs, thumb + three fingers per hand: index, middle, little; no ring finger, two segments per finger), plus antenna chains (3 stalk joints + the ball tip) and ear chains. Maps to Mixamo, UE5, Unity and Rigify names in [`character.json`](characters/academy-alien/character.json). At most 4 influences per vertex. Rest pose: A-pose. |
| Face | 69 morph targets on the head, lids, brows, eyes, teeth, tongue and mouth: all 52 ARKit names (Apple's exact spelling), speech `REST MBP A E O OO FV TH L SSH R W`, expressions `happy` (the reference's big open smile) `surprised curious sad blink`. The rest face is neutral with the mouth closed. |
| Eyes | Each eye (eyeball, iris, cornea, catchlights) is one rigid ball on its `leftEye`/`rightEye` bone, pivot at the ball's center: `character.lookAt(point)` turns the bones, the `eyeLook*` shapes turn the same ball. Lids slide on shells outside the ball. |
| In-between keys | Blinks and squints have extra targets on the `Eyelids` mesh (`eyeBlinkLeft@12`, `@25`, `@50`, `@75` …) so a half-closed lid follows its arc over the ball. `setShape()` plays them for you; in your own player use the exported `applyShape(mesh, dict, influences, name, value)`. |
| Springs | `VRMC_springBone` in the GLB: antennae are a personality feature (lag, overshoot and wobble that settles in about a second, left and right tuned differently so they never move as a mirrored pair), ears are subtle, one head collider. Nothing keys the antennae: in the walk they bounce from the body and head bob alone. |
| Clips | `idle` (breathing, weight shift), `walk` (in place, about 0.42 m/s), `walkStop`, `hop`, `wave`, `point`, `talk` (jaw, nods, small gestures), `sit` (pilot seat: the seat contact lands on the model origin) |
| Anchors | `seat`, `handSocket_L`, `handSocket_R`, `headTop`, `lookTarget` (empty nodes in the skeleton) |
| Outfit | `Jumpsuit`, `Belt` (with the round buckle), `Collar`, `Cuffs`, `KneeRings`, `Boots`, `Emblem`: separate meshes on the same skeleton, over a green `Body` |
| Colors | runtime: skin, inner ear, suit, trim, boots, blush (`character.setLook({...})`) |

## Use it in your app

```html
<script type="importmap">
{ "imports": {
  "three": "https://unpkg.com/three@0.187.0/build/three.module.js",
  "three/addons/": "https://unpkg.com/three@0.187.0/examples/jsm/",
  "avioweave-people": "https://lewismoten.github.io/avioweave-people/src/index.js"
} }
</script>
<script type="module">
import * as THREE from 'three';
import { loadAcademyAlien } from 'avioweave-people';

const alien = await loadAcademyAlien({ lod: 'high' });   // 'medium' | 'low'
scene.add(alien.root);
alien.play('idle');                    // walk, walkStop, hop, wave, point, talk, sit; null = A-pose
alien.setShape('happy', 1);            // any ARKit / speech / expression name, 0..1
alien.lookAt(camera.position);         // eyes follow a point (null = straight ahead)
alien.setLook({ suit: '#5a2d82', trim: '#ffd166' });
alien.setOutfit(false);                // just the green alien
alien.jiggle.stiffness = 0.8;          // antenna springs: stiffness, damping, gravity, tipWeight, enabled
alien.boing();                         // an extra antenna wobble
// every frame:
alien.update(deltaSeconds);
</script>
```

`loadCharacter({ url })` loads a copied alien GLB instead (for example a vendored `dist/` file); `loadHuman({ url })`
does the same for a human file. The GLBs are normal glTF 2.0 files, so any glTF loader shows them; the alien's springs
are standard `VRMC_springBone` (three-vrm simulates them too), but the blush recoloring, the built-in spring solver,
the humans' skin masks, layering and recoloring come from `src/`.

### In a vehicle seat (Ground School, the hangar's Doily saucer)

The `sit` clip puts the seat contact on the character's origin. Parent the root to the vehicle's seat anchor:

```js
import { buildDoily } from 'avioweave-hangar';            // AvioWeave Hangar 0.9+
import { loadAcademyAlien } from 'avioweave-people';

const alien = await loadAcademyAlien({ lod: 'high' });
const saucer = buildDoily({ pilot: alien.root });          // Doily seats an app's own pilot at `seatMount`
alien.play('sit');
// or with any vehicle: vehicle.anchors.seatMount.add(alien.root); alien.root.position.set(0, 0, 0);
// keep calling alien.update(dt) every frame (springs, blinks, clips)
```

The seat anchor faces the vehicle's forward direction (+Z for the character). If a seat sits lower or higher than the
cushion, offset `alien.root.position.y`. The humans can't sit yet (no rig).

## Demo

`index.html` (served by GitHub Pages from `main`): pick **Alien / Pilot / Worker / Random**. For humans: a seed box with
Go and **Randomize** (the seed goes into the URL hash, so the link shares the person), Body / Face / Clothing / Colors
tabs (body type and height, every slider, a face slider search, one drop-down plus color per clothing slot, hair and
beard, skin swatches plus a light-to-deep slider and any color, freckles, eye and hair presets plus any color), Reset,
Copy look (JSON) and eyes that follow the camera. The alien keeps its own controls (clips, antenna jiggle, Boing,
Expressions / Speech / ARKit 52 sliders with an auto demo, blinking, colors, the outfit toggle). Three levels of detail
for everyone.

## Build (maintainers)

The builds need private originals, so they only run on Lewis's machine.

**Alien:** `build/release.sh` runs Blender 4.5 LTS headless and scripted, stage by stage, under a shared lock:

| Stage | Script | What |
| --- | --- | --- |
| A | `build/stage_a.py` | clean-up, new hands, head re-topology with the closed mouth, eyes, face texture |
| B | `build/stage_b.py` | skeleton and weights |
| C | `build/stage_c.py` | 69 shape keys (`happy` = Astra's sculpted smile) plus lid in-between keys |
| D | `build/stage_d.py` | hand-keyed clips |
| post | `build/post.py` | GLB clean-up, WebP textures, springs, anchors, metadata |

**Humans:** `npm run build:humans -- <r5F out folder>` (`build/humans/build.py`, numpy + Pillow, no Blender) merges the
private Pilot and Worker GLBs of the r5F pass into one wardrobe file per level of detail: the shared body once, every
garment and hair piece from both, the relaxed hands baked in with fresh normals, the shirt hem lengthened, quantized
sparse shape deltas, gray detail tiles for recoloring, and per-garment skin masks (ray tests at both recipes).

**Images:** `npm run images` renders `docs/images/{alien,pilot,worker,crowd}.png` through `demo/render.html` in headless
Chromium (it starts its own local server; `--checks` adds swapped-clothes, back, side, random-seed and LOD views for
review). The crowd seed lives in `build/readme-images.mjs` (`CROWD`).

**Tests:** `npm test` (Node: same seed = same look, looks complete and in range, presets, wardrobe, body type, seeds,
alien API unchanged), `node test/humans-browser.mjs <demo url>` (browser: 1280x700 layout, character switching,
Randomize and seed links, clothing swaps through the UI, real pixels, slider clamping, every item on both presets,
crowd, alien still working, no console errors), `node test/browser.mjs <url>` (the alien's clips, sliders and springs),
`python3 test/rig_checks.py dist/academy-alien.glb` (the alien's rig numbers), `node test/rig-studio.mjs` (the alien
snapshot in Lewis's private Rig Studio viewer). Browser tests need Playwright (`NODE_PATH` pointing at its
`node_modules`).

Proof from the alien's 0.1.0 build: [walk then stop, antenna tip lag](docs/proof/walk-stop-springs.jpg),
[tip lag over time](docs/proof/tip-lag.png) ([numbers](docs/proof/tip-lag.json)), [clips](docs/proof/clips.jpg).

## Later

- Humans: a skeleton (VRM humanoid names), skin weights, soft-tissue jiggle scaled by the body sliders, face shapes
  for speech, then clips; fewer draw calls per person (merge the static parts); a Far/Dot level for big crowds.
- Second Life / Bento export.
- Ring finger and distal finger bones if a pipeline needs five-finger hands (the alien has four digits by design).

## Credits and license

Alien base mesh by Astra 6.3; human base meshes by Astra (v3), improved in Claude Opus and Claude Fable passes; all
provided by Lewis Moten. See [ASSETS.md](ASSETS.md) for sources and checksums. MIT license, © 2026 Lewis Moten.
