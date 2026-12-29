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
