// Browser test of the humans in the demo (real-GPU Chromium; falls back to whatever WebGL the browser has):
// loads the demo at 1280x700, switches characters, randomizes, swaps clothing through the UI, checks real pixels,
// slider clamping, seed determinism, every wardrobe item on both presets, the crowd, and no console errors.
// usage: NODE_PATH=<node_modules with playwright> node test/humans-browser.mjs <demo url> [outDir]
import { createRequire } from 'node:module';
import { mkdirSync, writeFileSync } from 'node:fs';
const require = createRequire(import.meta.url);
const { chromium } = require('playwright');
const [url, out = '.tmp/humans-browser'] = process.argv.slice(2);
mkdirSync(out, { recursive: true });
const browser = await chromium.launch({ args: ['--use-angle=vulkan', '--enable-features=Vulkan', '--ignore-gpu-blocklist', '--enable-gpu'] });
const page = await browser.newPage({ viewport: { width: 1280, height: 700 } });
const errors = [];
page.on('console', (m) => { if (m.type() === 'error') errors.push(m.text()); });
page.on('pageerror', (e) => errors.push(String(e)));
const fail = [];
let n = 0;
const check = (ok, msg) => { n++; console.log((ok ? 'ok   ' : 'FAIL ') + msg); if (!ok) fail.push(msg); };
const base = url.split('#')[0];
await page.goto(base + (base.includes('?') ? '&' : '?') + 'noloop=1#pilot');
await page.waitForFunction(() => window.demo?.ready && window.demo.human, null, { timeout: 300000 });
await page.evaluate(() => window.demo.stop());
// share of canvas pixels that are neither the background blue nor near-black (real pixels, not just a canvas)
const painted = () => page.evaluate(() => {
  const d = window.demo; d.render(1 / 60);
  const c = d.renderer.domElement, w = 200, h = Math.round(200 * c.height / c.width);
  const x = Object.assign(document.createElement('canvas'), { width: w, height: h }).getContext('2d');
  x.drawImage(c, 0, 0, w, h); const px = x.getImageData(0, 0, w, h).data; let k = 0;
  for (let i = 0; i < px.length; i += 4) { const bg = Math.abs(px[i] - 27) + Math.abs(px[i + 1] - 58) + Math.abs(px[i + 2] - 82) < 30; if (!bg && px[i] + px[i + 1] + px[i + 2] > 40) k++; }
  return k / (w * h);
});
// the person's own pixels: render once with the person hidden and compare
const personPixels = () => page.evaluate(() => {
  const d = window.demo, h = d.human, c = d.renderer.domElement;
  const grab = () => { d.render(1 / 60); const x = Object.assign(document.createElement('canvas'), { width: 160, height: 90 }).getContext('2d'); x.drawImage(c, 0, 0, 160, 90); return x.getImageData(0, 0, 160, 90).data; };
  const a = grab(); h.root.visible = false; const b = grab(); h.root.visible = true; d.render(1 / 60);
  let k = 0; for (let i = 0; i < a.length; i += 4) if (Math.abs(a[i] - b[i]) + Math.abs(a[i + 1] - b[i + 1]) + Math.abs(a[i + 2] - b[i + 2]) > 30) k++;
  return k / (160 * 90);
});

// layout: fits 1280x700 without the page scrolling the 3D view away
const layout = await page.evaluate(() => ({ docH: document.scrollingElement.scrollHeight, winH: innerHeight, canvas: document.getElementById('c').getBoundingClientRect().toJSON() }));
check(layout.docH <= layout.winH && layout.canvas.height >= 690 && layout.canvas.width >= 850, `layout at 1280x700: page ${layout.docH}px of ${layout.winH}, canvas ${layout.canvas.width}x${layout.canvas.height}`);
let pp = await personPixels();
check(pp > 0.03, `Pilot draws real pixels (${(pp * 100).toFixed(1)}% of the view is the person)`);
await page.screenshot({ path: `${out}/demo-pilot.png` });
const pilot = await page.evaluate(() => ({ s: window.demo.human.stats(), status: document.getElementById('status').textContent, worn: window.demo.human.worn() }));
check(pilot.worn.includes('shirt_white') && pilot.worn.includes('headset'), `Pilot wears ${pilot.worn.join(', ')}`);
check(pilot.s.triangles > 15000 && pilot.s.triangles < 26000, `Pilot at high detail: ${pilot.s.triangles} triangles, ${pilot.s.drawCalls} draw calls`);

// switch to the Worker with the button
await page.click('#who [data-who=worker]');
await page.waitForFunction(() => window.demo.who === 'worker' && /Worker/.test(document.getElementById('status').textContent), null, { timeout: 120000 });
const worker = await page.evaluate(() => ({ worn: window.demo.human.worn(), beard: window.demo.human.state.beard, hash: location.hash }));
check(worker.worn.includes('vest_hivis') && worker.beard === 'full_short' && worker.hash === '#worker', `Worker: ${worker.worn.join(', ')}, beard ${worker.beard}, hash ${worker.hash}`);
check((await personPixels()) > 0.03, 'Worker draws real pixels');

// Randomize: the seed lands in the URL hash and the same seed gives the same person
await page.click('#rand');
await page.waitForFunction(() => window.demo.who === 'random' && /seed/.test(document.getElementById('status').textContent), null, { timeout: 120000 });
const r1 = await page.evaluate(() => ({ seed: window.demo.seed, hash: location.hash, look: JSON.stringify(window.demo.human.toJSON()) }));
check(r1.hash === `#random=${r1.seed}`, `Randomize puts the seed in the hash (${r1.hash})`);
await page.click('#who [data-who=pilot]');
await page.waitForFunction(() => window.demo.who === 'pilot');
await page.fill('#seed', String(r1.seed));
await page.click('#seed-go');
await page.waitForFunction(() => window.demo.who === 'random');
const r2 = await page.evaluate(() => JSON.stringify(window.demo.human.toJSON()));
check(r1.look === r2, `same seed ${r1.seed} gives the identical look (JSON)`);
check((await personPixels()) > 0.03, 'random person draws real pixels');
await page.screenshot({ path: `${out}/demo-random.png` });
const sameSeedOtherLod = await page.evaluate(async () => {
  const { loadHuman } = await import(new URL('src/index.js', location.href).href);
  const a = await loadHuman({ preset: 'random', seed: 'determinism', lod: 'low' }), b = await loadHuman({ preset: 'random', seed: 'determinism', lod: 'high' });
  return JSON.stringify(a.toJSON()) === JSON.stringify(b.toJSON());
});
check(sameSeedOtherLod, 'same seed gives the same look at Low and High detail');

// swap clothing through the UI
await page.click('[data-htab=clothing]');
await page.selectOption('#slot-top', 'polo_navy');
await page.selectOption('#slot-vest', 'vest_hivis');
await page.selectOption('#slot-shoes', 'boots_work');
const sw = await page.evaluate(() => { const h = window.demo.human; return { worn: h.worn(), polo: h.nodes.polo_navy.visible, shirt: h.nodes.shirt_short_sleeve_white.visible, mask: h._hide.value }; });
check(sw.worn.includes('polo_navy') && sw.polo && !sw.shirt && sw.mask > 0, `clothing swap via the drop-downs: ${sw.worn.join(', ')} (skin mask ${sw.mask})`);
await page.evaluate(() => { const c = document.getElementById('slotcol-top'); c.value = '#7a1f2b'; c.dispatchEvent(new Event('input')); });
const col = await page.evaluate(() => window.demo.human.state.outfit.top.color);
check(col === '#7a1f2b', `top color picker sets ${col}`);
check((await personPixels()) > 0.03, 'after the swap the person still draws real pixels');

// sliders clamp to 0..1 and unknown names are ignored
const clamp = await page.evaluate(() => {
  const h = window.demo.human; h.setSliders({ body_weight: 5, face_eye_size: -2, not_a_slider: 1 });
  const s = h.getSliders(); const m = h.morphMeshes.find((x) => x.morphTargetDictionary.body_weight !== undefined);
  return { w: s.body_weight, e: s.face_eye_size, unknown: 'not_a_slider' in s, inf: m.morphTargetInfluences[m.morphTargetDictionary.body_weight] };
});
check(clamp.w === 1 && clamp.e === 0 && !clamp.unknown && clamp.inf === 1, `sliders clamp (${JSON.stringify(clamp)})`);
// the UI slider drives the morph
await page.click('[data-htab=body]');
const ui = await page.evaluate(() => { const r = [...document.querySelectorAll('#h-body input')].find((i) => i.getAttribute('aria-label') === 'Belly'); r.value = 0.7; r.dispatchEvent(new Event('input')); return window.demo.human.state.sliders.body_belly; });
check(Math.abs(ui - 0.7) < 1e-9, `Belly slider sets body_belly = ${ui}`);

// every wardrobe item loads and shows on both presets, carrying the shared morph names
const items = await page.evaluate(async () => {
  const { HUMAN_PRESETS, WARDROBE, SLIDER_NAMES } = await import(new URL('src/index.js', location.href).href);
  const h = window.demo.human, res = [];
  for (const p of ['pilot', 'worker']) {
    for (const [id, it] of Object.entries(WARDROBE)) {
      h.fromJSON(HUMAN_PRESETS[p]); h.setOutfit({ [it.slot]: id });
      const node = h.nodes[it.node]; let meshes = 0, keys = 1e9;
      node?.traverse((m) => { if (m.isMesh) { meshes++; keys = Math.min(keys, SLIDER_NAMES.filter((k) => k in m.morphTargetDictionary).length); } });
      res.push({ p, id, ok: !!node && node.visible && h.worn().includes(id) && meshes > 0 && keys === SLIDER_NAMES.length });
    }
  }
  return res;
});
const bad = items.filter((x) => !x.ok);
check(bad.length === 0, `${items.length} item/preset combinations show and follow all sliders${bad.length ? ': ' + bad.map((b) => b.p + '/' + b.id).join(', ') : ''}`);

// ---------------------------------------------------------------- 0.3.0: skeleton, clips, jiggle
await page.evaluate(() => window.demo.human.fromJSON(window.demo.human.toJSON()));
const rigInfo = await page.evaluate(() => { const h = window.demo.human; return { bones: h.jointNames.length, skinned: h.skinnedMeshes.length, meshes: h._mats.length, calls: h.stats().drawCalls }; });
check(rigInfo.bones === 64 && rigInfo.skinned === rigInfo.meshes, `rigged: ${rigInfo.bones} joints, ${rigInfo.skinned} of ${rigInfo.meshes} meshes skinned, ${rigInfo.calls} draw calls`);
check(rigInfo.calls <= 32, `draw calls for this person ${rigInfo.calls} (0.2.0: 38 to 41)`);
// a frame of the canvas, downscaled, to compare two moments
const grab = () => page.evaluate(() => { const c = window.demo.renderer.domElement; const x = Object.assign(document.createElement('canvas'), { width: 160, height: 90 }).getContext('2d'); x.drawImage(c, 0, 0, 160, 90); return Array.from(x.getImageData(0, 0, 160, 90).data); });
const diff = (a, b) => { let k = 0; for (let i = 0; i < a.length; i += 4) if (Math.abs(a[i] - b[i]) + Math.abs(a[i + 1] - b[i + 1]) + Math.abs(a[i + 2] - b[i + 2]) > 30) k++; return k / (a.length / 4); };
for (const clip of ['idle', 'walk', 'wave', 'sit']) {
  await page.selectOption('#h-clip', clip);
  const r = await page.evaluate(async (clip) => {
    const d = window.demo, h = d.human;
    for (let i = 0; i < 20; i++) d.render(1 / 30);
    const q = (n) => h.bones[n].quaternion.toArray();
    const a = { arm: q('rightUpperArm'), leg: [...q('leftUpperLeg'), ...q('spine'), ...q('head'), ...q('rightLowerArm')], hip: h.bones.root.position.toArray() };
    for (let i = 0; i < 9; i++) d.render(1 / 30);
    const b = { arm: q('rightUpperArm'), leg: [...q('leftUpperLeg'), ...q('spine'), ...q('head'), ...q('rightLowerArm')], hip: h.bones.root.position.toArray() };
    const moved = Math.max(...a.arm.map((v, i) => Math.abs(v - b.arm[i])), ...a.leg.map((v, i) => Math.abs(v - b.leg[i])), ...a.hip.map((v, i) => Math.abs(v - b.hip[i])));
    const posed = 2 * Math.acos(Math.min(1, Math.abs(b.arm[3]))) * 180 / Math.PI;
    return { clip: h.clipName, moved, posed, finite: [...a.arm, ...b.leg, ...b.hip].every(Number.isFinite) };
  }, clip);
  const f1 = await grab(); await page.evaluate(() => { for (let i = 0; i < 8; i++) window.demo.render(1 / 30); }); const f2 = await grab();
  const px = diff(f1, f2);
  check(r.clip === clip && r.finite && r.moved > 1e-4 && r.posed > 3 && (clip === 'sit' || px > 0.0015),
    `clip ${clip} plays from the drop-down: bones move (${r.moved.toFixed(4)}), right arm ${r.posed.toFixed(0)} deg off rest, ${(px * 100).toFixed(2)}% of pixels change in 0.27 s`);
  if (clip === 'walk' || clip === 'sit') await page.screenshot({ path: `${out}/demo-${clip}.png` });
}
// jiggle toggle and strength through the UI
await page.selectOption('#h-clip', 'walk');
await page.evaluate(() => { const c = document.getElementById('h-jig'); c.checked = false; c.dispatchEvent(new Event('change')); const s = document.getElementById('h-jig-s'); s.value = 1.5; s.dispatchEvent(new Event('input')); });
const jt = await page.evaluate(() => { const h = window.demo.human; for (let i = 0; i < 10; i++) window.demo.render(1 / 30); return { on: h.jiggle.enabled, strength: h.jiggle.strength, off: Math.max(...Object.values(h.jiggleStats()).map((s) => s.offset)) }; });
check(!jt.on && jt.strength === 1.5 && jt.off === 0, `jiggle off through the UI: springs at rest (${jt.off}), strength ${jt.strength}`);
await page.evaluate(() => { const c = document.getElementById('h-jig'); c.checked = true; c.dispatchEvent(new Event('change')); const s = document.getElementById('h-jig-s'); s.value = 1; s.dispatchEvent(new Event('input')); });

// heavy vs muscular, both walking: the comparison view, and the belly joint's measured bounce
await page.click('#compare');
await page.waitForFunction(() => window.demo.who === 'compare' && window.demo.pair, null, { timeout: 300000 });
const cmpLayout = await page.evaluate(() => (window.demo.render(1 / 60), { docH: document.scrollingElement.scrollHeight, winH: innerHeight, clip: document.getElementById('h-clip').value, tags: [...document.querySelectorAll('.tag')].filter((t) => !t.hidden).length }));
const cmp = await page.evaluate(() => {
  const { a, b } = window.demo.pair;
  for (const h of [a, b]) { h.play('walk', { fade: 0 }); h.resetJiggleStats(); }
  for (let i = 0; i < 240; i++) { a.update(1 / 60); b.update(1 / 60); }
  for (const h of [a, b]) h.resetJiggleStats();
  for (let i = 0; i < 180; i++) { a.update(1 / 60); b.update(1 / 60); }
  return { heavy: a.jiggleStats().bellyJiggle.peak, muscular: b.jiggleStats().bellyJiggle.peak, heavyChest: a.jiggleStats().leftChestJiggle.peak,
    aClip: a.clipName, bClip: b.clipName, pa: a.jiggleParams().belly, pb: b.jiggleParams().belly };
});
check(cmpLayout.docH <= cmpLayout.winH && cmpLayout.clip === 'walk' && cmpLayout.tags === 2 && cmp.aClip === 'walk' && cmp.bClip === 'walk',
  `comparison view: both walking, 2 labels, page ${cmpLayout.docH}px of ${cmpLayout.winH}`);
check(cmp.heavy > 0.01 && cmp.heavy > 8 * cmp.muscular,
  `belly bounce while walking (peak over 3 s): heavy ${(cmp.heavy * 100).toFixed(2)} cm vs muscular ${(cmp.muscular * 100).toFixed(3)} cm (springs ${cmp.pa.freq.toFixed(1)} Hz / ${cmp.pb.freq.toFixed(1)} Hz)`);
for (let i = 0; i < 6; i++) await page.evaluate(() => window.demo.render(1 / 30));
await page.screenshot({ path: `${out}/demo-compare.png` });
check((await page.evaluate(() => { const d = window.demo; d.render(1 / 60); return d.pair.a.root.visible && d.pair.b.root.visible && !d.human.root.visible; })), 'comparison hides the single person and shows both');
// frame-rate independence: the same 3 s of walking at 30 and at 144 fps
const fps = await page.evaluate(() => {
  const h = window.demo.pair.a, out = {};
  for (const f of [30, 60, 144]) {
    h.setJiggle({ enabled: false }); h.setJiggle({ enabled: true }); h.play('walk', { fade: 0 }); h.action.time = 0;
    for (let i = 0; i < f * 2; i++) h.update(1 / f);
    h.resetJiggleStats();
    for (let i = 0; i < f * 3; i++) h.update(1 / f);
    out[f] = h.jiggleStats().bellyJiggle.peak;
  }
  return out;
});
const spread = Math.max(...Object.values(fps)) / Math.min(...Object.values(fps));
check(spread < 1.2, `frame-rate independent: heavy belly peak ${Object.entries(fps).map(([f, v]) => `${f} fps ${(v * 100).toFixed(2)} cm`).join(', ')} (spread ${((spread - 1) * 100).toFixed(1)}%)`);
// 60 s at extreme sliders (all 0, all 1, heavy + strength 2, random): no NaN, offsets within limits
const ext = await page.evaluate(async () => {
  const { loadHuman, SLIDER_NAMES, JIGGLE_REGIONS } = await import(new URL('src/index.js', location.href).href);
  const h = await loadHuman({ lod: 'medium' });
  const sets = { zero: Object.fromEntries(SLIDER_NAMES.map((k) => [k, 0])), one: Object.fromEntries(SLIDER_NAMES.map((k) => [k, 1])),
    heavy: { body_weight: 1, body_belly: 1, body_bust: 1, body_butt: 1, body_hips: 1, body_waist: 1, body_age: 1, body_muscle: 0 } };
  const res = {};
  for (const [name, s] of Object.entries(sets)) {
    h.setSliders(Object.fromEntries(SLIDER_NAMES.map((k) => [k, 0]))); h.setSliders(s); h.setJiggle({ enabled: true, strength: 2 });
    let bad = 0, maxOff = 0, t = 0;
    const clips = ['walk', 'wave', 'sit', 'idle'];
    for (let i = 0; i < 3600; i++) {
      if (i % 900 === 0) h.play(clips[(i / 900) | 0]);
      const dt = i % 7 === 0 ? 1 / 30 : (i % 3 === 0 ? 1 / 144 : 1 / 60); t += dt;
      h.update(dt);
      if (i % 60 === 0) {
        for (const b of h.skeleton.bones) if (!b.matrixWorld.elements.every(Number.isFinite)) bad++;
        for (const st of Object.values(h.jiggleStats())) maxOff = Math.max(maxOff, st.offset);
      }
    }
    res[name] = { bad, maxOff, t };
  }
  return { res, limit: Math.max(...Object.values(JIGGLE_REGIONS).map((r) => r.limit)) };
});
check(Object.values(ext.res).every((r) => r.bad === 0 && r.maxOff <= ext.limit + 1e-6 && r.t > 55),
  `60+ s of clips at extreme sliders (mixed 30/60/144 fps, strength 2): ${Object.entries(ext.res).map(([k, r]) => `${k} NaN ${r.bad}, max offset ${(r.maxOff * 100).toFixed(1)} cm`).join('; ')}`);
await page.click('#compare');
await page.waitForFunction(() => window.demo.who === 'worker', null, { timeout: 300000 });
check(!(await page.evaluate(() => window.demo.pair.a.root.visible)), 'Back to one person: the pair is hidden again');

// level of detail switch keeps the look
await page.click('#lods button:nth-child(3)');
await page.waitForFunction(() => /low detail/.test(document.getElementById('status').textContent), null, { timeout: 120000 });
const low = await page.evaluate(() => window.demo.human.stats());
check(low.triangles < 3500, `Low detail: ${low.triangles} triangles, ${low.drawCalls} draw calls`);
check((await personPixels()) > 0.02, 'Low detail draws real pixels');

// crowd: one draw call, deterministic
const crowd = await page.evaluate(async () => {
  const { makeCrowd } = await import(new URL('src/index.js', location.href).href);
  const a = await makeCrowd({ seed: 2026, count: 12 }), b = await makeCrowd({ seed: 2026, count: 12 });
  return { stats: a.stats, same: JSON.stringify(a.looks) === JSON.stringify(b.looks), verts: a.root.children[0].geometry.attributes.position.count };
});
check(crowd.stats.drawCalls === 1 && crowd.same && crowd.verts > 1000, `crowd of 12: ${crowd.stats.triangles} triangles in ${crowd.stats.drawCalls} draw call, deterministic ${crowd.same}`);

// the alien still works from the same page
await page.click('#who [data-who=alien]');
await page.waitForFunction(() => window.demo.who === 'alien' && window.demo.alien, null, { timeout: 300000 });
const al = await page.evaluate(() => { const a = window.demo.alien; return { clips: Object.keys(a.clips).length, springs: a.springs.length, ui: !document.getElementById('alien-ui').hidden }; });
check(al.clips >= 8 && al.springs === 4 && al.ui, `Alien: ${al.clips} clips, ${al.springs} springs, its controls shown`);
check((await painted()) > 0.05, 'Alien draws real pixels');
await page.screenshot({ path: `${out}/demo-alien.png` });
check(errors.length === 0, `console errors: ${errors.length}${errors.length ? ' ' + errors.slice(0, 3).join(' | ') : ''}`);
writeFileSync(`${out}/result.json`, JSON.stringify({ checks: n, fail, errors }, null, 1));
console.log(`${n - fail.length}/${n} checks passed`);
await browser.close();
process.exit(fail.length ? 1 : 0);
