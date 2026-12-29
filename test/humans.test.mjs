// Unit tests for the humans' data side (no browser, no three.js): node --test test/
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import {
  randomLook, HUMAN_PRESETS, SLIDER_NAMES, HUMAN_SLIDERS, WARDROBE, WARDROBE_SLOTS, HAIR_STYLES, BEARDS, bodyTypeSliders,
  crowdMemberSeed, mulberry32, seedToInt, toneAt, SKIN_TONES, SOFT_TISSUE_SLIDERS, FRAME_SLIDERS,
} from '../src/human-looks.js';

test('same seed gives the identical look (JSON equality); different seeds differ', () => {
  for (const s of [0, 1, 7, 42, 2026, 999999, 'pilot-school', 'Ünïcode seed']) {
    assert.equal(JSON.stringify(randomLook(s)), JSON.stringify(randomLook(s)));
  }
  const seen = new Set([1, 2, 3, 4, 5, 6, 7, 8].map((s) => JSON.stringify({ ...randomLook(s), seed: 0 })));
  assert.equal(seen.size, 8);
});

test('a random look is complete and valid', () => {
  for (let s = 0; s < 300; s++) {
    const L = randomLook(s);
    assert.deepEqual(Object.keys(L.sliders).sort(), [...SLIDER_NAMES].sort());
    for (const [k, v] of Object.entries(L.sliders)) assert.ok(v >= 0 && v <= 1, `${k}=${v} (seed ${s})`);
    assert.ok(!(L.sliders.body_height > 0 && L.sliders.body_shorter > 0), 'taller and shorter never both');
    assert.ok(!(L.sliders.face_nose_tip_up > 0 && L.sliders.face_nose_tip_down > 0), 'nose tip up and down never both');
    assert.ok(L.bodyType >= -1 && L.bodyType <= 1);
    assert.ok(HAIR_STYLES[L.hair.style] && BEARDS[L.beard]);
    for (const c of [L.skin, L.eyes, L.hair.color]) assert.match(c, /^#[0-9a-f]{6}$/);
    for (const [slot, def] of Object.entries(WARDROBE_SLOTS)) {
      const v = L.outfit[slot];
      if (def.required) assert.ok(v, `required slot ${slot} filled (seed ${s})`);
      if (v) assert.equal(WARDROBE[v.item]?.slot, slot, `${v.item} belongs in ${slot}`);
    }
  }
});

test('presets: Pilot and Worker carry every slider and a full outfit', () => {
  for (const p of Object.values(HUMAN_PRESETS)) {
    assert.deepEqual(Object.keys(p.sliders).sort(), [...SLIDER_NAMES].sort());
    for (const [slot, def] of Object.entries(WARDROBE_SLOTS)) if (def.required) assert.ok(p.outfit[slot]);
  }
  assert.equal(HUMAN_PRESETS.pilot.outfit.top.item, 'shirt_white');
  assert.equal(HUMAN_PRESETS.worker.outfit.vest.item, 'vest_hivis');
});

test('wardrobe: every slot has items, every item names a slot and a mesh', () => {
  for (const slot of Object.keys(WARDROBE_SLOTS)) assert.ok(Object.values(WARDROBE).some((it) => it.slot === slot), slot);
  for (const [id, it] of Object.entries(WARDROBE)) { assert.ok(WARDROBE_SLOTS[it.slot], id); assert.ok(it.node, id); }
});

test('body type blends the two designed characters and stays in range', () => {
  const W = bodyTypeSliders(-1), P = bodyTypeSliders(1), M = bodyTypeSliders(0);
  assert.equal(P.body_feminine, 1); assert.equal(P.body_masculine, 0);
  assert.equal(W.body_feminine, 0); assert.ok(W.body_masculine > 0.8);
  assert.equal(M.body_feminine, 0); assert.equal(M.body_masculine, 0);
  assert.equal(P.face_jaw_slim, HUMAN_PRESETS.pilot.sliders.face_jaw_slim);
  assert.equal(W.body_chest, HUMAN_PRESETS.worker.sliders.body_chest);
  for (const t of [-2, -1, -0.3, 0, 0.5, 1, 3]) for (const [k, v] of Object.entries(bodyTypeSliders(t))) {
    assert.ok(SLIDER_NAMES.includes(k), k); assert.ok(v >= 0 && v <= 1, `${k}=${v}`);
  }
});

test('seeds: mulberry32 and crowd member seeds are deterministic', () => {
  const a = mulberry32(5), b = mulberry32(5);
  for (let i = 0; i < 10; i++) assert.equal(a(), b());
  assert.equal(seedToInt('abc'), seedToInt('abc'));
  assert.notEqual(seedToInt('abc'), seedToInt('abd'));
  const m = new Set(Array.from({ length: 200 }, (_, i) => crowdMemberSeed(2026, i)));
  assert.equal(m.size, 200);
  assert.equal(crowdMemberSeed(2026, 3), crowdMemberSeed(2026, 3));
});

test('skin tones run light to deep and toneAt hits the ends', () => {
  const lum = (h) => [1, 3, 5].map((k) => parseInt(h.slice(k, k + 2), 16)).reduce((a, x) => a + x, 0);
  for (let i = 1; i < SKIN_TONES.length; i++) assert.ok(lum(SKIN_TONES[i]) < lum(SKIN_TONES[i - 1]));
  assert.equal(toneAt(0), SKIN_TONES[0]); assert.equal(toneAt(1), SKIN_TONES.at(-1));
});

test('slider groups: every slider is labeled; soft-tissue and frame lists name real sliders', () => {
  for (const s of HUMAN_SLIDERS) assert.ok(s.label && ['body', 'face', 'pose'].includes(s.group), s.name);
  for (const n of [...SOFT_TISSUE_SLIDERS, ...FRAME_SLIDERS]) assert.ok(SLIDER_NAMES.includes(n), n);
});

test('alien API is unchanged (exports the 0.1.x names)', () => {
  const src = readFileSync(new URL('../src/index.js', import.meta.url), 'utf8');
  for (const n of ['applyShape', 'VERSION', 'CHARACTERS', 'ARKIT_52', 'SPEECH', 'EXPRESSIONS', 'DEFAULT_JIGGLE', 'loadCharacter', 'loadAcademyAlien', 'Character']) {
    assert.match(src, new RegExp(`export (const|async function|function|class) ${n}\\b`), n);
  }
  for (const m of ['play', 'setShape', 'setShapes', 'resetShapes', 'lookAt', 'setLook', 'setOutfit', 'boing', 'tipStats', 'update']) assert.match(src, new RegExp(`\\n  ${m}\\(`), m);
  const pkg = JSON.parse(readFileSync(new URL('../package.json', import.meta.url), 'utf8'));
  assert.match(src, new RegExp(`VERSION = '${pkg.version.replace(/\./g, '\\.')}'`), 'VERSION matches package.json');
});
