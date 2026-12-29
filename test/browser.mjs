// Browser check of the demo (real-GPU Chromium): GLB loads, every clip plays, sliders change morphs, springs move
// the antenna tips during a walk, no console errors. Also writes the walk/stop frame strip and tip-lag numbers.
// usage: NODE_PATH=<node_modules with playwright> node test/browser.mjs <url> <outDir>
import { createRequire } from 'node:module';
import { mkdirSync, writeFileSync } from 'node:fs';
const require = createRequire(import.meta.url);
const { chromium } = require('playwright');
const [url, out = '.tmp/browser'] = process.argv.slice(2);
mkdirSync(out, { recursive: true });
const browser = await chromium.launch({ args: ['--use-angle=vulkan', '--enable-features=Vulkan', '--ignore-gpu-blocklist'] });
const page = await browser.newPage({ viewport: { width: 1280, height: 760 } });
const errors = [];
page.on('console', (m) => { if (m.type() === 'error') errors.push(m.text()); });
page.on('pageerror', (e) => errors.push(String(e)));
const fail = [];
const check = (ok, msg) => { console.log((ok ? 'ok   ' : 'FAIL ') + msg); if (!ok) fail.push(msg); };
await page.goto(url + (url.includes('?') ? '&' : '?') + 'noloop=1#alien');   // 0.2.0: the demo opens on the Pilot
await page.waitForFunction(() => window.demo?.ready && window.demo.alien, null, { timeout: 300000 });
const info = await page.evaluate(() => {
  const d = window.demo; d.stop();
  const c = d.char;
  return { clips: Object.keys(c.clips), meshes: c.meshes.length, morphMeshes: c.morphMeshes.length, springs: c.springs.map((s) => s.name),
    head: c.morphMeshes.find((m) => m.name === 'Head' || m.parent?.name === 'Head')?.morphTargetDictionary, anchors: Object.fromEntries(Object.entries(c.anchors).map(([k, v]) => [k, !!v])) };
});
check(info.clips.length >= 8, `clips: ${info.clips.join(', ')}`);
check(info.springs.length === 4, `springs: ${info.springs.join(', ')}`);
const headKeys = Object.keys(info.head || {});
check(headKeys.length === 69, `head shape keys: ${headKeys.length}`);
check(Object.values(info.anchors).every(Boolean), `anchors: ${JSON.stringify(info.anchors)}`);
// sliders change morph influences
const morphOk = await page.evaluate(() => {
  const d = window.demo; d.char.resetShapes(); d.char.setShape('jawOpen', 1); d.render(1 / 60);
  const m = d.char.morphMeshes.find((x) => x.morphTargetDictionary.jawOpen !== undefined && (x.name === 'Head' || x.parent?.name === 'Head'));
  const v = m.morphTargetInfluences[m.morphTargetDictionary.jawOpen];
  d.char.resetShapes(); d.render(1 / 60);
  return v;
});
check(morphOk === 1, `setShape drives morph influence (jawOpen = ${morphOk})`);
// the slider UI itself
await page.evaluate(() => { document.querySelector('[data-tab=speech]').click(); });
const sliderOk = await page.evaluate(() => {
  const r = document.querySelector('#sliders input'); r.value = 0.8; r.dispatchEvent(new Event('input'));
  window.demo.render(1 / 60); const v = window.demo.char.shapes.REST; window.demo.char.resetShapes(); return v;
});
check(Math.abs(sliderOk - 0.8) < 1e-6, `speech slider sets REST = ${sliderOk}`);
// every clip advances bones
for (const name of info.clips) {
  const moved = await page.evaluate((name) => {
    const d = window.demo; d.setClip(name); d.char.action.fadeIn(0);
    const b = d.char.bones.rightUpperArm, h = d.char.bones.hips;
    for (let i = 0; i < 3; i++) d.render(1 / 30);
    const a = b.quaternion.toArray().concat(h.position.toArray());
    for (let i = 0; i < 12; i++) d.render(1 / 30);
    const c = b.quaternion.toArray().concat(h.position.toArray());
    return Math.max(...a.map((x, i) => Math.abs(x - c[i])));
  }, name);
  check(moved > 1e-4 || name === 'sit', `clip ${name} plays (bone change ${moved.toFixed(4)})`);
}
// walk then stop: tip lag over time (springs on), and a frame strip
await page.evaluate(() => { const d = window.demo; d.setClip('idle'); for (let i = 0; i < 90; i++) d.render(1 / 60); });
const series = [];
const strip = [];
await page.evaluate(() => { const d = window.demo; d.setClip('walk'); });
const base = await page.evaluate(() => Math.max(...window.demo.char.tipStats().map((x) => x.lag)));
for (let f = 0; f < 330; f++) {
  const t = f / 60;
  const s = await page.evaluate(([f]) => {
    const d = window.demo;
    if (f === 150) d.setClip('walkStop');
    const tgt = d.char.root.position.clone(); tgt.y = 0.62;
    d.controls.target.copy(tgt);
    d.camera.position.set(tgt.x + 2.1, 0.9, tgt.z + 1.0); tgt.y = 0.55; d.controls.target.copy(tgt);
    d.render(1 / 60);
    const st = d.char.tipStats();
    return st.map((x) => x.lag);
  }, [f]);
  series.push({ t: +t.toFixed(3), lagL: +s[0].toFixed(4), lagR: +s[1].toFixed(4) });
  if (f % 24 === 0 && f <= 288 || f === 159 || f === 171) { const p = `${out}/walk-${String(f).padStart(3, '0')}.png`; await page.locator('#c').screenshot({ path: p }); strip.push(p); }
}
writeFileSync(`${out}/tip-lag.json`, JSON.stringify(series, null, 1));
const walkPeak = Math.max(...series.filter((x) => x.t > 0.5 && x.t < 2.4).map((x) => Math.max(x.lagL, x.lagR)));
const settle = series.filter((x) => x.t > 4.9).map((x) => Math.max(x.lagL, x.lagR));
const end = Math.max(...settle) - base;
const phaseDiff = series.filter((x) => x.t > 0.5 && x.t < 2.4).reduce((a, x) => a + Math.abs(x.lagL - x.lagR), 0) / series.length;
check(walkPeak > 0.008, `walk tip lag peak ${(walkPeak * 100).toFixed(1)} cm (springs move the tips)`);
check(end < 0.01, `after the stop the tips settle to their resting droop (last 0.6 s within ${(end * 100).toFixed(2)} cm of the ${(base * 100).toFixed(1)} cm idle droop)`);
check(phaseDiff > 0.0003, `left and right tips differ (mean |L-R| ${(phaseDiff * 100).toFixed(2)} cm)`);
// springs off: no lag
const offLag = await page.evaluate(() => { const d = window.demo; d.char.jiggle.enabled = false; d.setClip('walk'); for (let i = 0; i < 30; i++) d.render(1 / 60); const v = Math.max(...d.char.tipStats().map((x) => x.lag)); d.char.jiggle.enabled = true; return v; });
check(offLag < 0.002, `springs off: tips follow the head (lag ${(offLag * 100).toFixed(2)} cm)`);
// a still for the record
await page.evaluate(() => { const d = window.demo; d.setClip('idle'); d.camera.position.set(0.9, 0.85, 2.2); d.controls.target.set(0, 0.5, 0); d.char.root.position.set(0, 0, 0); d.char.root.rotation.set(0, 0, 0); d.char.setShape('happy', 1); for (let i = 0; i < 30; i++) d.render(1 / 60); });
await page.screenshot({ path: `${out}/demo.png` });
check(errors.length === 0, `console errors: ${errors.length}${errors.length ? ' ' + errors.slice(0, 3).join(' | ') : ''}`);
writeFileSync(`${out}/result.json`, JSON.stringify({ fail, errors, walkPeak, idleDroop: base, settleOverDroop: end, phaseDiff, strip }, null, 1));
await browser.close();
process.exit(fail.length ? 1 : 0);
