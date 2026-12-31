<a href="https://avioweave.github.io/"><img src="https://avioweave.github.io/brand/avioweave-icon-rounded.svg" width="32" height="32" alt="AvioWeave" align="left"></a>

# AvioWeave People

<img src="icon.svg" width="72" height="72" alt="icon" align="right">


AvioWeave People. Part of the AvioWeave family of browser-based flight simulator projects. AvioWeave is a collection
of open-source libraries that connects physical flight simulator hardware to web browsers, enabling cross-platform
cockpit integration without manufacturer-specific desktop software. AvioWeave People holds AvioWeave's own
characters: pilots, crew and passengers, free to drop into your own three.js games and demos.

**See the family together:** [AvioWeave Sim](https://github.com/avioweave/sim) is a browser sim where you drive and fly a real county (Warren County, Virginia). Live demo: https://avioweave.github.io/sim/ All AvioWeave libraries: https://github.com/avioweave and https://avioweave.github.io/

> **Working name.** "AvioWeave People" and the character names below are working names until they are confirmed. The
> package name and the code may change with them.

**Live demo:** https://avioweave.github.io/people/ (any browser with WebGL). Links to a person work too:
`#alien`, `#pilot`, `#worker`, `#random=<seed>`, `#compare` (heavy vs muscular, both walking),
`#crowd` / `#crowd=<seed>` (a live `makeCrowd()` of 12, each already walking out of step with the others).

Plain JavaScript modules, no build step. [three.js](https://threejs.org/) is the only thing it needs (a peer
dependency: you bring your own copy).

## The characters

| Id | Name (working name) | What it is | Status |
| --- | --- | --- | --- |
| `academy-alien` | **Saucer Academy alien** | **Made-up fun:** the friendly cartoon alien who flies the saucer in Ground School's bonus saucer courses. Rigged, 69 face shapes, spring antennae, eight clips. | Ready (0.1.1, unchanged since) |
| `pilot` | **Pilot** | A woman pilot: white short-sleeve shirt, tie, shoulder boards, slim trousers, headset, low bun, freckles. A saved look on the shared human body. | **Rigged in 0.3.0**: skeleton, 4 clips, soft-tissue jiggle |
| `worker` | **Worker** | A bearded ground-crew worker: polo, hi-vis safety vest, cargo trousers, work boots, short curls with faded sides. The same body as the Pilot with other slider values. | **Rigged in 0.3.0** |
| `random` | **Anyone** | Any person from a seed: body, face, skin, eyes, hair and clothes. Same seed, same person. | 0.2.0, rigged in 0.3.0 |

<p>
<a href="https://avioweave.github.io/people/#alien"><img src="docs/images/alien.png" width="260" alt="The Saucer Academy alien waving, smiling, in its navy flight suit with orange trim."></a>
<a href="https://avioweave.github.io/people/#pilot"><img src="docs/images/pilot.png" width="260" alt="The Pilot standing in an A-pose: white shirt, navy tie and trousers, headset, dark hair in a low bun."></a>
<a href="https://avioweave.github.io/people/#worker"><img src="docs/images/worker.png" width="260" alt="The Worker standing in an A-pose: navy polo, yellow hi-vis vest, cargo trousers, boots, short curls and a beard."></a>
</p>

[![A crowd of 24 random people made from seed 2026: different body types, skin tones, hair and clothing.](docs/images/crowd.png)](https://avioweave.github.io/people/#random=2026)

The crowd above is `makeCrowd({ seed: 2026, count: 24, spacing: 1.3, lod: 'low' })`. All four pictures are rendered by a
script from fixed seeds, so they can be made again whenever the models improve: `npm run images` (needs
[Playwright](https://playwright.dev/); see [Build](#build-maintainers)).

## Humans: one body, any look

Every human is **the same base body**. 83 shape sliders reshape it (0 to 1 each, combinable), and hair, beard and every
clothing item carry the same shape names, so any item follows any body the sliders make. That is why the Pilot can
wear the Worker's clothes and the other way round.

> **Status, plainly:** since 0.3.0 the humans are **rigged** (VRM-named skeleton with fingers, skin weights on the
> body and every clothing item), play four clips (idle, walk, wave, sit) and jiggle by body fat. They still have no
> talking face (no jaw bone, no ARKit or speech shapes) and no IK. The rest face is neutral with the mouth closed. The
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

pilot.play('walk');                   // 'idle' | 'walk' | 'wave' | 'sit'; null = the rest A-pose
pilot.setJiggle({ enabled: true, strength: 1 });   // soft tissue; how soft each body is comes from its sliders
// every frame:
pilot.update(deltaSeconds);           // clips, eyes, springs

const crowd = await makeCrowd({ seed: 2026, count: 24 });   // one baked mesh, one draw call
scene.add(crowd.root);
```

Geometry is downloaded once per level of detail and shared by every human you make; each human gets its own
materials, skeleton and slider state. `human.lookAt(point)` turns the eyes (the `leftEye` / `rightEye` bones).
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

### Skeleton, clips and jiggle (0.3.0)

[![The same worker twice, walking side by side: on the left a heavy, soft body whose belly bounces with each step, on the right a muscular body that stays firm.](docs/images/heavy-vs-muscular.gif)](https://avioweave.github.io/people/#compare)

*Heavy vs muscular, both walking (`#compare` in the demo). Same face and clothes; the belly joint's measured bounce
over 3 s of walking is 3.4 cm on the heavy body and 0.002 cm on the muscular one.*

**Bones.** 64 joints, the same in all three files: `root` (on the floor, carries the clips' body offset), then the VRM
1.0 humanoid names `hips spine chest upperChest neck head leftEye rightEye`, per side `Shoulder UpperArm LowerArm
Hand`, `ThumbMetacarpal ThumbProximal ThumbDistal`, `Index|Middle|Ring|Little` + `Proximal Intermediate Distal`,
`UpperLeg LowerLeg Foot Toes` (prefixed `left` / `right`, the same naming as the alien, so tools that retarget by VRM
name work). Soft-tissue joints (not humanoid bones): `bellyJiggle` (on `spine`), `leftChestJiggle` /
`rightChestJiggle` (on `upperChest`), `leftGluteJiggle` / `rightGluteJiggle` (on `hips`), `leftThighJiggle` /
`rightThighJiggle` (on the upper legs), `leftUpperArmJiggle` / `rightUpperArmJiggle` (on the upper arms). Rest
rotations are identity (every joint frame lines up with the model: +X the character's left, +Y up, +Z forward).
The list is in the GLB (`asset.extras.avioweaveHumans.rig`) and in `human.jointNames`.

**Skin.** The body is weighted with Blender's bone heat, the thighs' reach into the belly handed to the pelvis, and
the soft-tissue regions carved from their parents. Every garment, both hair styles, the beard, the headset, lashes,
brows and teeth are skinned too (garments take the weights of the nearest body surface facing the same way, then are
smoothed over the garment, so buttons, belts and shoulder boards move as one). The eye layers ride the eye bones. At
most 4 influences per vertex.

**Joints follow the sliders.** Each joint is a fixed blend of body vertices (a ring around the limb, points on the
midline, a finger's cross-sections), chosen once on the base body. Shape keys are linear, so each slider moves each
joint by a fixed offset; the GLB stores these per-shape-key joint offsets and `setSliders` refits the skeleton and
its inverse bind matrices in one pass. A tall, short, heavy, slim, masculine or feminine body bends at its own knees
and elbows. Clips are keyed on the base body; at run time the arms' and legs' rest angle (`body_arm_rest`,
`body_stance_narrow`) is corrected per person and the body offset scales with leg length.

**Clips.** `idle` (breathing, weight shift, glances), `walk` (in place, a 1.1 s cycle: heel strike, knee swing,
pelvis turn, arm swing, about 4 cm of bob), `wave` (right hand, plays once), `sit` (hips over the origin, thighs
level, hands on the thighs; the chair seat is about 0.40 m high on the base body and scales with leg length). Keyed in
code (`build/humans/clips.py`) for this skeleton, no motion capture. The alien's clips are not retargeted onto the
humans: its chibi proportions (big head, short limbs, cockpit sit) would not read on a human.

**Jiggle.** Each soft-tissue joint is a spring-damper pulled toward where its parent carries it, so it lags and
overshoots when the parent speeds up or stops. It runs in fixed sub-steps of at most 1/240 s, so the motion is the
same at 30, 60 or 144 fps (tested within 1%), and the offset is softly limited, so nothing explodes at extreme
sliders (tested for 60 s). `jiggleParams(sliders, outfit)` (pure, in `human-looks.js`) turns the sliders into
springs per region: softness = (0.1 + fat) x (1 - firmness), where fat adds up `body_weight` plus the region's own
sliders (`body_belly`, `body_bust`, `body_butt`, `body_hips`, `body_waist`, `body_age`) and firmness is mostly
`body_muscle` (plus a little arm/leg thickness, chest and slim frame). Softer means a lower frequency (7.5 Hz down to
2.4 Hz), less damping (so it wobbles longer), a bigger gain and a larger limit (belly up to 5 cm). The safety vest
holds belly and chest in (limit x0.55), a belt the belly (x0.85). Clothing moves with the body because it carries the
same weights. `human.setJiggle({ enabled, strength })` (strength 0 to 2), `human.jiggleStats()` (offset and peak per
joint, metres). Jiggle is off by default at Low detail.

**Crowds.** `makeCrowd` still bakes the whole crowd into one mesh and one draw call (now optionally posed:
`makeCrowd({ clip: 'idle' })` gives every member its own moment of the clip). `bake: false` makes live, animated
people (`crowd.update(dt)` every frame), but each person is still 23 to 31 draw calls, so a live crowd of 24 is about
560; instanced skinning is not done. Use the baked crowd for background people and a few live ones up close.

### Files and budgets

| File | Bytes | One dressed person | Whole wardrobe in the file |
| --- | ---: | --- | ---: |
| `dist/human.glb` (high) | 8,439,116 | about 20,000 triangles (Pilot 19,972, Worker 20,639), 28 to 29 draw calls | 27,647 triangles |
| `dist/human-medium.glb` | 5,342,708 | about 8,000 triangles (Pilot 7,958, Worker 8,374), 28 draw calls | 11,176 |
| `dist/human-low.glb` | 2,220,264 | about 2,500 triangles (Pilot 2,517, Worker 2,647), 27 draw calls | 3,514 |
| crowd, 24 people at Low, baked | | 44,270 triangles in 1 draw call (posed or A-pose) | |

Every file holds the 64-joint skeleton, the skin weights (8-bit, 4 per vertex), the four clips and the per-shape-key
joint offsets (about 2 % more bytes than 0.2.0). Shape deltas are stored as sparse, normalized 16-bit values
(`KHR_mesh_quantization`, read by three.js' own `GLTFLoader`, no extra decoder). Draw calls dropped from 38 to 41 per
person to 27 to 31 by merging parts that are always shown together (left and right eye layers, lashes and brows, both
teeth, the oral cavity into the body, same-material panels inside one garment). Merging different garments into one
mesh would need per-item masks in the shader and is not done.

Measured on Kaylee (headless Chromium, an RTX 3080 Ti shared with other jobs, 1280x720, shadows on), so only a rough
guide; smoothness on your own machine is what counts:

| Scene | Draw calls (with the shadow pass) | Frame |
| --- | ---: | ---: |
| one Worker, High, walking with jiggle | 60 | 6.7 ms render; `update()` 2.1 ms CPU |
| crowd of 24, baked (one mesh) | 4 | 2.2 ms |
| crowd of 24, live and walking, Low (jiggle off) | 1,131 | 66 ms; `update()` for all 24: 3.2 ms |
| crowd of 24, live and walking, Medium (jiggle on) | 1,179 | 70 ms; `update()` for all 24: 5.7 ms |

The live crowd is bound by its draw calls (about 23 per person at Low); use the baked crowd for background people.

### Known issues (0.3.0)

- No talking face yet: no jaw bone, ARKit or speech shapes on the humans; eyes turn (`lookAt`) but don't blink.
- Skinning is linear blend: a forearm twisted far, or a hip bent past about 100 degrees, thins a little (no twist
  bones or corrective shapes yet). The clips stay inside the range that reads well.
- The Low files are rigged and animated but cost about 23 draw calls a person, so animated crowds are expensive;
  instanced skinning (one draw call for many animated people) is not done.
- The heavy body's jiggle is moderate by design (a belly joint bounce of about 3.4 cm while walking, softly limited
  at 5 cm); turn `setJiggle({ strength })` up to 2 for more.
- The sit clip assumes a chair about 0.40 m high on the base body (scaled with leg length); there is no seat anchor
  or IK, so for a vehicle seat offset the root by hand.
- The alien's clips are not retargeted onto the humans (different proportions); the humans have their own four.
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
  "avioweave-people": "https://avioweave.github.io/people/src/index.js"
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
cushion, offset `alien.root.position.y`. The humans sit too (`human.play('sit')`, a chair about 0.40 m high).

## Demo

`index.html` (served by GitHub Pages from `main`): pick **Alien / Pilot / Worker / Random**. For humans: a seed box with
Go and **Randomize** (the seed goes into the URL hash, so the link shares the person), Body / Face / Clothing / Colors
tabs (body type and height, every slider, a face slider search, one drop-down plus color per clothing slot, hair and
beard, skin swatches plus a light-to-deep slider and any color, freckles, eye and hair presets plus any color), Reset,
Copy look (JSON), eyes that follow the camera, an **Animation** drop-down (idle, walk, wave, sit with a chair), a
**Jiggle** toggle and strength, and **Heavy vs Muscular, both walking** (`#compare`): the same worker with a heavy and
a muscular body side by side, with each belly joint's measured bounce shown live. The alien keeps its own controls (clips, antenna jiggle, Boing,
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
Since 0.3.0 it also rigs the humans: `build/humans/rig.py` finds the joints on the base body (limb rings, midline
points, finger cross-sections by geodesic distance from the wrist) and their per-shape-key offsets,
`build/humans/skin.py` runs Blender 4.5's bone heat headless through `build/bl.sh` (`bl_weights.py`) and carves the
soft-tissue weights, `build/humans/rigbuild.py` merges the always-together parts and skins every mesh at every level
of detail, and `build/humans/clips.py` keys the clips. `python3 build/humans/rig_sheets.py` writes check sheets
(joints, weights, soft-tissue map, CPU-skinned test poses) to `.tmp/rig/`.

**Images:** `npm run images` renders `docs/images/{alien,pilot,worker,crowd}.png` and the heavy-vs-muscular loop
(`heavy-vs-muscular.gif`, 30 frames at 15 fps, encoded by `build/anim.py`; `--anim-only` renders just the loop) through `demo/render.html` in headless
Chromium (it starts its own local server; `--checks` adds swapped-clothes, back, side, random-seed and LOD views for
review). The crowd seed lives in `build/readme-images.mjs` (`CROWD`).

**Tests:** `npm test` (Node: same seed = same look, looks complete and in range, presets, wardrobe, body type, seeds,
alien API unchanged; and `test/humans-rig.test.mjs`: the VRM-named skeleton at every level of detail, weights
normalized with at most 4 influences, every wardrobe item skinned, clips present, joints following the sliders,
jiggle parameters heavy vs muscular), `node test/humans-browser.mjs <demo url>` (browser: 1280x700 layout, character switching,
Randomize and seed links, clothing swaps through the UI, real pixels, slider clamping, every item on both presets,
crowd, alien still working, no console errors; since 0.3.0 also every clip playing with real pixel change, the
jiggle controls, the comparison view with the heavy vs muscular belly bounce measured, frame-rate independence at 30,
60 and 144 fps, and 60 s of clips at extreme sliders without NaN), `node test/browser.mjs <url>` (the alien's clips, sliders and springs),
`python3 test/rig_checks.py dist/academy-alien.glb` (the alien's rig numbers), `node test/rig-studio.mjs` (the alien
snapshot in Lewis's private Rig Studio viewer). Browser tests need Playwright (`NODE_PATH` pointing at its
`node_modules`).

Proof from the alien's 0.1.0 build: [walk then stop, antenna tip lag](docs/proof/walk-stop-springs.jpg),
[tip lag over time](docs/proof/tip-lag.png) ([numbers](docs/proof/tip-lag.json)), [clips](docs/proof/clips.jpg).

## Later

- Humans: face shapes for speech (ARKit 52 + visemes, a jaw bone), blinks, twist bones and corrective shapes, more
  clips (talk, point, turn), a seat anchor, instanced skinning for animated crowds, a Far/Dot level for big crowds.
- Second Life / Bento export.
- Ring finger and distal finger bones if a pipeline needs five-finger hands (the alien has four digits by design).

## Credits and license

Alien base mesh by Astra 6.3; human base meshes by Astra (v3), improved in Claude Opus and Claude Fable passes; all
provided by Lewis Moten. See [ASSETS.md](ASSETS.md) for sources and checksums. MIT license, © 2026 Lewis Moten.

## Character-creation depth (roadmap, added 2026-12-31)

One of the standing criticisms of AI-generated games Lewis wants this org to address is shallow
character creation. For `people`, that means going beyond "pick a model" toward:

- **Composable trait sliders/pickers** feeding the existing rig: body proportions, face shape,
  skin/hair/eye color, hairstyle (see `wardrobe`), age stage (via `growth`'s lifecycle module —
  child/teen/adult/senior visually distinct, not just a scale factor).
- **Personality traits as data**, not just cosmetics — a small typed trait set (e.g. sociable,
  cautious, routine-bound) that `minds`' NPC daily-schedule net and `dialogue`'s line-variation
  system can both read, so the same trait set drives how an NPC looks, talks, and spends their
  day instead of three disconnected systems.
- **Save/export a character definition** as JSON (traits + wardrobe selections + name) so a
  player-created or procedurally-rolled NPC is a portable data record, not baked geometry.

Depends on `wardrobe` for clothing/hair depth and loosely coordinates with `minds` and `dialogue`
on the shared trait vocabulary — see those repos' READMEs for their side of this.
