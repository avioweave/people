// Unit tests for the humans' rig (no browser): the GLBs at every level of detail carry the VRM-named skeleton, every
// mesh is skinned with normalized weights, joints follow the sliders, and the jiggle parameters follow fat vs muscle.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { jiggleParams, JIGGLE_REGIONS, COMPARE_LOOKS, HUMAN_PRESETS, SLIDER_NAMES, WARDROBE, HAIR_STYLES, BEARDS, randomLook } from '../src/human-looks.js';

const LODS = { high: 'dist/human.glb', medium: 'dist/human-medium.glb', low: 'dist/human-low.glb' };
const VRM = ['hips', 'spine', 'chest', 'upperChest', 'neck', 'head', 'leftEye', 'rightEye'];
for (const s of ['left', 'right']) {
  VRM.push(`${s}Shoulder`, `${s}UpperArm`, `${s}LowerArm`, `${s}Hand`, `${s}UpperLeg`, `${s}LowerLeg`, `${s}Foot`, `${s}Toes`,
    `${s}ThumbMetacarpal`, `${s}ThumbProximal`, `${s}ThumbDistal`);
  for (const f of ['Index', 'Middle', 'Ring', 'Little']) for (const g of ['Proximal', 'Intermediate', 'Distal']) VRM.push(`${s}${f}${g}`);
}
const JIGGLE = Object.values(JIGGLE_REGIONS).flatMap((r) => r.joints);

function readGlb(path) {
  const b = readFileSync(new URL('../' + path, import.meta.url));
  const jl = b.readUInt32LE(12);
  const json = JSON.parse(b.subarray(20, 20 + jl).toString('utf8'));
  const bin = b.subarray(20 + jl + 8);
  const acc = (i) => {
    const a = json.accessors[i], v = json.bufferViews[a.bufferView];
    const nc = { SCALAR: 1, VEC2: 2, VEC3: 3, VEC4: 4, MAT4: 16 }[a.type];
    const T = { 5121: Uint8Array, 5123: Uint16Array, 5125: Uint32Array, 5126: Float32Array }[a.componentType];
    const off = (v.byteOffset || 0) + (a.byteOffset || 0);
    return new T(bin.buffer.slice(bin.byteOffset + off, bin.byteOffset + off + a.count * nc * T.BYTES_PER_ELEMENT));
  };
  return { json, acc };
}
const files = Object.fromEntries(Object.entries(LODS).map(([k, p]) => [k, readGlb(p)]));

test('every level of detail has the same VRM 1.0-named skeleton (fingers included) plus the soft-tissue joints', () => {
  let ref = null;
  for (const [lod, { json }] of Object.entries(files)) {
    assert.equal(json.skins.length, 1, lod);
    const names = json.skins[0].joints.map((j) => json.nodes[j].name);
    for (const n of [...VRM, ...JIGGLE, 'root']) assert.ok(names.includes(n), `${lod}: ${n}`);
    assert.equal(names.length, VRM.length + JIGGLE.length + 1, `${lod}: no extra joints`);
    const rig = json.asset.extras.avioweaveHumans.rig;
    assert.deepEqual(rig.joints, names, `${lod}: extras list the skin joints in order`);
    for (const n of rig.humanoid) assert.ok(VRM.includes(n), `${lod}: humanoid map holds only VRM names (${n})`);
    if (ref) assert.deepEqual(rig.rest, ref, `${lod}: same rest joints as High`);
    ref = rig.rest;
    // rest rotations are identity (joint frames aligned with the model), so clips read as plain pitch/yaw/roll
    for (const j of json.skins[0].joints) assert.ok(!json.nodes[j].rotation, `${lod}: ${json.nodes[j].name} has no rest rotation`);
  }
});

test('every mesh is skinned; weights are normalized with at most 4 influences; joints in range', () => {
  for (const [lod, { json, acc }] of Object.entries(files)) {
    const nj = json.skins[0].joints.length;
    const meshNodes = json.scenes[0].nodes.map((i) => json.nodes[i]).filter((n) => n.mesh !== undefined);
    assert.ok(meshNodes.length >= 20, `${lod}: ${meshNodes.length} mesh nodes`);
    for (const n of meshNodes) {
      assert.equal(n.skin, 0, `${lod}: ${n.name} skinned`);
      for (const p of json.meshes[n.mesh].primitives) {
        const J = acc(p.attributes.JOINTS_0), W = acc(p.attributes.WEIGHTS_0);
        assert.equal(J.length, W.length, `${lod}: ${n.name}`);
        for (let v = 0; v < W.length; v += 4) {
          const s = W[v] + W[v + 1] + W[v + 2] + W[v + 3];
          if (s !== 255) assert.fail(`${lod}: ${n.name} vertex ${v / 4} weights sum ${s}/255`);
          for (let k = 0; k < 4; k++) if (J[v + k] >= nj) assert.fail(`${lod}: ${n.name} joint index ${J[v + k]}`);
        }
      }
    }
  }
});

test('every wardrobe item, hair style and beard is a skinned mesh at every level of detail', () => {
  const nodes = [...Object.values(WARDROBE).map((w) => w.node), ...Object.values(HAIR_STYLES).map((h) => h.node), ...Object.values(BEARDS).map((b) => b.node)].filter(Boolean);
  for (const [lod, { json }] of Object.entries(files)) {
    for (const name of nodes) {
      const n = json.nodes.find((x) => x.name === name);
      assert.ok(n && n.skin === 0 && n.mesh !== undefined, `${lod}: ${name}`);
    }
  }
});

test('clips idle, walk, wave and sit are in every file and key real bones', () => {
  for (const [lod, { json }] of Object.entries(files)) {
    const names = json.animations.map((a) => a.name);
    for (const c of ['idle', 'walk', 'wave', 'sit']) assert.ok(names.includes(c), `${lod}: ${c}`);
    for (const a of json.animations) {
      const targets = new Set(a.channels.map((c) => json.nodes[c.target.node].name));
      for (const b of ['hips', 'leftUpperLeg', 'rightUpperArm', 'root']) assert.ok(targets.has(b), `${lod} ${a.name}: ${b}`);
    }
  }
});

test('joints follow the sliders: height, leg length and arm rest move the right joints', () => {
  const rig = files.high.json.asset.extras.avioweaveHumans.rig;
  const off = (k, j) => rig.offsets[k]?.[j] || [0, 0, 0];
  assert.ok(off('body_height', 'head')[1] > 0.05, 'taller lifts the head joint');
  assert.ok(off('body_shorter', 'head')[1] < -0.05, 'shorter lowers it');
  assert.ok(off('body_leg_length', 'hips')[1] > 0.03, 'longer legs lift the hips');
  assert.ok(Math.abs(off('body_leg_length', 'leftFoot')[1]) < 0.01, 'the feet stay on the floor');
  assert.ok(off('body_arm_rest', 'leftHand')[1] < -0.03 && off('body_arm_rest', 'leftHand')[0] < 0, 'arms down brings the left hand in and down');
  assert.ok(off('body_belly', 'bellyJiggle')[2] > 0.005, 'a bigger belly moves the belly joint forward');
  // left and right mirror
  const L = off('body_shoulder_width', 'leftUpperArm'), R = off('body_shoulder_width', 'rightUpperArm');
  assert.ok(Math.abs(L[0] + R[0]) < 1e-4 && Math.abs(L[1] - R[1]) < 1e-4);
  for (const k of Object.keys(rig.offsets)) assert.ok(SLIDER_NAMES.includes(k) || k === 'body_hand_relax', k);
});

test('jiggle: deterministic, heavy softer than muscular, muscle firms, garments hold tissue in', () => {
  const h = jiggleParams(COMPARE_LOOKS.heavy.sliders, COMPARE_LOOKS.heavy.outfit);
  const m = jiggleParams(COMPARE_LOOKS.muscular.sliders, COMPARE_LOOKS.muscular.outfit);
  assert.deepEqual(h, jiggleParams(COMPARE_LOOKS.heavy.sliders, COMPARE_LOOKS.heavy.outfit));
  for (const r of Object.keys(JIGGLE_REGIONS)) {
    assert.ok(h[r].softness > m[r].softness * 5, `${r}: heavy ${h[r].softness} vs muscular ${m[r].softness}`);
    assert.ok(h[r].freq < m[r].freq && h[r].damping < m[r].damping && h[r].gain > m[r].gain && h[r].limit > m[r].limit, r);
  }
  const base = { body_weight: 0.6, body_belly: 0.6 };
  const soft = jiggleParams(base).belly, firm = jiggleParams({ ...base, body_muscle: 1 }).belly;
  assert.ok(firm.gain < soft.gain * 0.3, 'muscle firms the belly');
  const vest = jiggleParams(base, { vest: { item: 'vest_hivis' } }).belly;
  assert.ok(vest.limit < soft.limit && vest.gain < soft.gain, 'the vest holds the belly in');
  assert.equal(jiggleParams(base, {}, 0).belly.gain, 0, 'strength 0 = no jiggle');
  // every parameter stays finite and in range for extreme and random sliders
  const looks = [Object.fromEntries(SLIDER_NAMES.map((k) => [k, 1])), Object.fromEntries(SLIDER_NAMES.map((k) => [k, 0])),
    ...Array.from({ length: 50 }, (_, i) => randomLook(i).sliders)];
  for (const s of looks) for (const p of Object.values(jiggleParams(s, {}, 2))) {
    for (const v of Object.values(p)) assert.ok(Number.isFinite(v), JSON.stringify(p));
    assert.ok(p.freq >= 2.3 && p.freq <= 7.6 && p.damping >= 0.13 && p.damping <= 0.61 && p.limit <= 0.05);
  }
});

test('presets and the comparison looks are valid looks', () => {
  for (const L of [...Object.values(HUMAN_PRESETS), ...Object.values(COMPARE_LOOKS)]) {
    assert.deepEqual(Object.keys(L.sliders).sort(), [...SLIDER_NAMES].sort());
    assert.ok(!L.outfit.vest || L.name !== 'Heavy', 'the comparison shows the belly (no vest)');
  }
});
