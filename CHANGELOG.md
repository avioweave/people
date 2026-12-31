# Changelog

## 0.3.1 (2026-12-31): a live Crowd view in the demo

- **Demo: Crowd button.** `makeCrowd()` has been a documented, tested API (and the `docs/images/crowd.png`
  screenshot in the README) since 0.2.0, but the interactive demo at `/` never let a visitor see it run — the
  flagship "crowds for three.js" line in the page's own meta description had nothing live behind it. Added a
  `Crowd` entry next to Alien/Pilot/Worker/Random that calls the real public `makeCrowd({ seed, count: 12,
  lod, bake: false, clip: 'walk' })` and adds its `root` to the scene: twelve distinct, independently rigged
  people (body, skin tone, hair, outfit per seed), each already out of step in the walk cycle, all animating
  live every frame via `crowd.update(dt)`.
- Shareable as `#crowd` / `#crowd=<seed>`, same pattern as `#random=<seed>`; the seed field, Go/Randomize
  buttons and the Animation/Jiggle controls all drive the crowd through the same `activeHumans()` list the
  Heavy-vs-Muscular compare view already used, so no new per-feature UI was needed for those.
- Entering Crowd for the first time drops Detail to Low if it was High: a dozen unbaked, independently skinned
  people at High detail is ~300 draw calls, and Low is what `makeCrowd` is built for (the baked, `bake: true`
  path used for static crowd screenshots stays a single draw call, as before).
- Fixed a `crowd.stats is not a function` bug caught by a local render check before this shipped: `makeCrowd`
  returns `stats` as a plain object, not a method.

## 0.3.0 (2026-12-29): rigged humans, clips, fat-scaled jiggle

- **Skeleton:** every human (Pilot, Worker, random people) is rigged with VRM 1.0 humanoid bone names, the same naming
  as the alien: hips, spine, chest, upperChest, neck, head, eyes, shoulders, arms, hands, five fingers with three
  segments each (thumb: metacarpal, proximal, distal), legs, feet and toes. A `root` joint on the floor carries the
  clips' body offset. Nine soft-tissue joints: `bellyJiggle`, `left/rightChestJiggle`, `left/rightGluteJiggle`,
  `left/rightThighJiggle`, `left/rightUpperArmJiggle`. 64 joints, the same at all three levels of detail.
- **Skin weights:** Blender bone heat on the body (headless, scripted), then soft-tissue regions carved from their
  parents; every garment, hair style, the beard, the headset, eyes, teeth and lashes are skinned (garments by
  normal-aware transfer from the body, then smoothed over the garment). At most 4 influences per vertex.
- **Joints follow the sliders:** each joint is a fixed blend of body vertices, so every shape key moves every joint
  by a fixed offset. The GLB stores those per-shape-key joint offsets; `setSliders` refits the skeleton (one
  multiply-add per joint) and the inverse bind matrices, so tall, short, heavy, slim, masculine and feminine bodies
  all bend at their own joints.
- **Clips:** `idle`, `walk` (in place), `wave`, `sit` (chair seat about 0.40 m on the base body), hand-keyed in
  code for this skeleton (no mocap). The runtime corrects each person's rest arm and leg angle (`body_arm_rest`,
  `body_stance_narrow`) and scales the body offset with leg length. `human.play(name)`, `human.update(dt)`.
- **Jiggle:** a spring-damper per soft-tissue joint, driven by its parent's motion, integrated in fixed sub-steps
  of at most 1/240 s (the same at 30, 60 and 144 fps). Softness rises with the fat sliders (weight, belly, bust,
  seat, hips, waist, age) and falls with muscle and frame sliders; soft bodies spring slower, swing further and
  settle later. The vest and belt hold the belly and chest in. `setJiggle({ enabled, strength })`,
  `jiggleParams()` (pure, also exported from `human-looks.js`), `jiggleStats()`. Off by default at Low detail.
  Measured on the belly joint over 3 s of walking: heavy 3.4 cm, muscular 0.002 cm.
- **Fewer draw calls:** left and right eye layers, lashes, brows, both teeth and the oral cavity are merged, and
  same-material parts inside one item joined: Pilot 29 draw calls (was 39), Worker 28.
- **Crowds:** `makeCrowd` still bakes into one draw call, now optionally posed (`clip`, a per-member clip time);
  `bake: false` gives live, animated people (`crowd.update(dt)`).
- **Demo:** Animation drop-down, Jiggle toggle and strength, and a "Heavy vs Muscular, both walking" view
  (`#compare`) with the measured belly bounce of each; a chair appears for the sit clip.
- **README:** an animated heavy-vs-muscular loop; the four images are unchanged in content.
- **Tests:** a rig unit test (VRM names, weights normalized, every item skinned, joint offsets, clips, jiggle
  parameters) and a longer browser test (clips play and pixels move, heavy vs muscular measured, frame-rate
  independence, 60 s at extreme sliders without NaN).

## 0.2.0 (2026-12-29): customizable humans

Humans on one shared body (Pilot, Worker, random people from a seed, crowds in one draw call), 83 shape sliders,
interchangeable clothing with per-item colors, skin hidden under clothes. Posed, not rigged.

## 0.1.1 (2026-12-29): alien face and rig polish

Smoother open mouth shapes, rigid eye stacks, lids with in-between keys, ears tilted up, cuffs weighted to the
forearm, the Ground School blue everywhere, Lewis's social preview.

## 0.1.0 (2026-12-29): the Saucer Academy alien

The rigged cartoon alien: VRM-named skeleton, ARKit 52 plus speech shapes, spring antennae, eight hand-keyed clips,
three levels of detail.
