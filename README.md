# AvioWeave People

<a href="https://lewismoten.github.io/avioweave-people/"><img src="docs/social-preview.jpg" width="640" height="320" alt="AvioWeave People: From browser to cockpit. The Saucer Academy alien waving between a pilot and a ground-crew worker."></a>

AvioWeave People. Part of the AvioWeave family of browser-based flight simulator projects. AvioWeave is a collection
of open-source libraries that connects physical flight simulator hardware to web browsers, enabling cross-platform
cockpit integration without manufacturer-specific desktop software. AvioWeave People holds AvioWeave's own rigged
characters: pilots, crew and passengers, free to drop into your own three.js games and demos.

> **Working name.** "AvioWeave People" and the character names below are working names until they are confirmed. The
> package name and the code may change with them.

**Live demo:** https://lewismoten.github.io/avioweave-people/ (any browser with WebGL)

Plain JavaScript modules, no build step. [three.js](https://threejs.org/) is the only thing it needs (a peer
dependency: you bring your own copy).

## The characters

| Id | Name (working name) | What it is | Status |
| --- | --- | --- | --- |
| `academy-alien` | **Saucer Academy alien** | **Made-up fun:** the friendly cartoon alien who flies the saucer in Ground School's bonus saucer courses. Chibi (about 2.5 heads tall, 1.02 m to the antenna tips), mint-green, big glossy eyes, pointed ears, two ball-tipped antennae, navy flight suit with orange trim. Rigged (VRM 1.0 humanoid names), 69 face shapes (ARKit 52, speech, expressions), eyes that aim, lively spring antennae, eight hand-keyed clips, outfit as separate meshes, runtime colours, three levels of detail. | Ready (0.1.1) |

[![A-pose](docs/proof/a-pose-front.png)](https://lewismoten.github.io/avioweave-people/)
[![Waving](docs/proof/wave-happy.png)](https://lewismoten.github.io/avioweave-people/)

### Saucer Academy alien at a glance

| | |
| --- | --- |
| Files | `dist/academy-alien.glb` (high, 74k triangles), `dist/academy-alien-medium.glb` (46k), `dist/academy-alien-low.glb` (29k); every level has the full rig, shapes, springs and clips |
| Skeleton | 56 joints. VRM 1.0 humanoid names (hips … head, jaw, eyes, arms, legs, thumb + three fingers per hand: index, middle, little; no ring finger, two segments per finger), plus antenna chains (3 stalk joints + the ball tip) and ear chains. Maps to Mixamo, UE5, Unity and Rigify names in [`character.json`](characters/academy-alien/character.json). At most 4 influences per vertex. Rest pose: A-pose. |
| Face | 69 morph targets on the head, lids, brows, eyes, teeth, tongue and mouth: all 52 ARKit names (Apple's exact spelling), speech `REST MBP A E O OO FV TH L SSH R W`, expressions `happy` (the reference's big open smile) `surprised curious sad blink`. The rest face is neutral with the mouth closed. |
| Eyes | Each eye (eyeball, iris, cornea, catchlights) is one rigid ball on its `leftEye`/`rightEye` bone, pivot at the ball's centre: `character.lookAt(point)` turns the bones, the `eyeLook*` shapes turn the same ball. Lids slide on shells outside the ball. |
| In-between keys | Blinks and squints have extra targets on the `Eyelids` mesh (`eyeBlinkLeft@12`, `@25`, `@50`, `@75` …) so a half-closed lid follows its arc over the ball. `setShape()` plays them for you; in your own player use the exported `applyShape(mesh, dict, influences, name, value)`. |
| Springs | `VRMC_springBone` in the GLB: antennae are a personality feature (lag, overshoot and wobble that settles in about a second, left and right tuned differently so they never move as a mirrored pair), ears are subtle, one head collider. Nothing keys the antennae: in the walk they bounce from the body and head bob alone. |
| Clips | `idle` (breathing, weight shift), `walk` (in place, about 0.42 m/s), `walkStop`, `hop`, `wave`, `point`, `talk` (jaw, nods, small gestures), `sit` (pilot seat: the seat contact lands on the model origin) |
| Anchors | `seat`, `handSocket_L`, `handSocket_R`, `headTop`, `lookTarget` (empty nodes in the skeleton) |
| Outfit | `Jumpsuit`, `Belt` (with the round buckle), `Collar`, `Cuffs`, `KneeRings`, `Boots`, `Emblem`: separate meshes on the same skeleton, over a green `Body` |
| Colours | runtime: skin, inner ear, suit, trim, boots, blush (`character.setLook({...})`) |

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

`loadCharacter({ url })` loads a copied GLB instead (for example a vendored `dist/` file). The GLB is a normal glTF 2.0
file, so any glTF loader shows it; the springs are standard `VRMC_springBone` (three-vrm and
[Rig Studio](https://kaylee.tail4cc93a.ts.net:8466) simulate them too), but the blush recolouring and the built-in spring
solver come from `src/index.js`.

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
cushion, offset `alien.root.position.y`.

## Demo

`index.html` (served by GitHub Pages from `main`): the alien in A-pose and posed, an animation picker (with walking
around the floor), the antenna jiggle sliders and a Boing button, Expressions / Speech / ARKit 52 sliders with an
auto demo, blinking and eyes that follow the camera, colour pickers, the outfit toggle and the three levels of detail.

## Build (maintainers)

The build needs the private originals (Astra's model, the material kit, the reference sheets), so it only runs on
Lewis's machine. `build/release.sh` runs Blender 4.5 LTS headless and scripted, stage by stage, under a shared lock:

| Stage | Script | What |
| --- | --- | --- |
| A | `build/stage_a.py` | clean-up, new hands, head re-topology with the closed mouth, eyes, face texture |
| B | `build/stage_b.py` | skeleton and weights |
| C | `build/stage_c.py` | 69 shape keys (`happy` = Astra's sculpted smile) plus lid in-between keys |
| D | `build/stage_d.py` | hand-keyed clips |
| post | `build/post.py` | GLB clean-up, WebP textures, springs, anchors, metadata |

Checks: `python3 test/rig_checks.py dist/academy-alien.glb` (numeric: cuffs keep their distance to the wrist in every
clip, the eye stack is one rigid ball with nothing clipping at eyeLook 1 or bone-aim extremes, no lid dips into the
eyeball for any eye shape at 0 to 1 alone or with eyeLook, the tongue never passes through the skin),
`node test/browser.mjs <url>` (demo: loads, clips, sliders, springs during a walk, no console errors),
`node test/rig-studio.mjs` (the snapshot in Rig Studio plays the clips and its springs swing), `build/proof.sh`
(comparison sheets against the private references; they stay private).

Proof from the 0.1.0 build: [walk then stop, antenna tip lag](docs/proof/walk-stop-springs.jpg),
[tip lag over time](docs/proof/tip-lag.png) ([numbers](docs/proof/tip-lag.json)), [clips](docs/proof/clips.jpg).

## Later

- Second Life / Bento export (not in 0.1.1).
- Ring finger and distal finger bones if a pipeline needs five-finger hands (the alien has four digits by design).

## Credits and licence

Base mesh by Astra 6.3, provided by Lewis Moten, 2026-12-28. See [ASSETS.md](ASSETS.md) for sources and checksums.
MIT licence, © 2026 Lewis Moten.
