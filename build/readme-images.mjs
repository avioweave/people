// Render the README images (and optional visual-check images) through demo/render.html in headless Chromium.
// usage: npm run images            (starts a local static server on a free port, writes docs/images/*.png)
//        node build/readme-images.mjs [--base http://host/path] [--checks] [--out docs/images]
// Needs Playwright (NODE_PATH pointing at a node_modules with playwright, or installed in this repo).
// Same seeds = same pictures, so the images can be regenerated whenever the models improve.
import { createRequire } from 'node:module';
import { createServer } from 'node:http';
import { readFile, mkdir } from 'node:fs/promises';
import { extname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

export const CROWD = { seed: 2026, count: 24, spacing: 1.3, lod: 'low' };
const ROOT = resolve(fileURLToPath(new URL('..', import.meta.url)));
const args = process.argv.slice(2);
const opt = (k, d) => { const i = args.indexOf(k); return i >= 0 ? args[i + 1] : d; };
const out = resolve(opt('--out', join(ROOT, 'docs/images')));
const require = createRequire(import.meta.url);
const { chromium } = require('playwright');

let base = opt('--base'), server;
if (!base) {
  const types = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript', '.css': 'text/css', '.glb': 'model/gltf-binary', '.json': 'application/json', '.png': 'image/png', '.jpg': 'image/jpeg' };
  server = createServer(async (req, res) => {
    try {
      const p = decodeURIComponent(new URL(req.url, 'http://x').pathname);
      const f = join(ROOT, p.endsWith('/') ? p + 'index.html' : p);
      if (!f.startsWith(ROOT)) throw new Error('outside');
      res.writeHead(200, { 'content-type': types[extname(f)] || 'application/octet-stream' }); res.end(await readFile(f));
    } catch { res.writeHead(404); res.end(); }
  });
  await new Promise((ok) => server.listen(0, '127.0.0.1', ok));
  base = `http://127.0.0.1:${server.address().port}`;
}
await mkdir(out, { recursive: true });
const browser = await chromium.launch({ args: ['--use-angle=vulkan', '--enable-features=Vulkan', '--ignore-gpu-blocklist', '--enable-gpu'] });
const errors = [];
async function page(w, h) {
  const p = await browser.newPage({ viewport: { width: w, height: h } });
  p.on('pageerror', (e) => errors.push(String(e)));
  p.on('console', (m) => { if (m.type() === 'error') errors.push(m.text()); });
  await p.goto(`${base}/demo/render.html?w=${w}&h=${h}`);
  await p.waitForFunction(() => window.ready === true, null, { timeout: 300000 });
  return p;
}
// share of pixels that are neither the background blue nor near-black: proves something was drawn
const painted = (p) => p.evaluate(() => {
  const c = document.querySelector('canvas'), w = 160, h = Math.round(160 * c.height / c.width);
  const x = Object.assign(document.createElement('canvas'), { width: w, height: h }).getContext('2d');
  x.drawImage(c, 0, 0, w, h); const d = x.getImageData(0, 0, w, h).data; let n = 0;
  for (let i = 0; i < d.length; i += 4) { const bg = Math.abs(d[i] - 27) + Math.abs(d[i + 1] - 58) + Math.abs(d[i + 2] - 82) < 30; if (!bg && d[i] + d[i + 1] + d[i + 2] > 40) n++; }
  return n / (w * h);
});
async function shot(p, file, setup, framing = {}) {
  let info;
  for (let attempt = 0; attempt < 3; attempt++) {
    info = await p.evaluate(async ([setup, framing]) => {
      const r = await window.R[setup.kind](setup.opts);
      window.R.frame(framing); window.R.render(); window.R.render();
      return { ...r, drawn: window.R.info() };
    }, [setup, framing]);
    await p.waitForTimeout(400);
    await p.evaluate(() => window.R.render());
    info.painted = await painted(p);
    if (info.painted > 0.08) break;
    console.log(file, 'looked blank, rendering again');
  }
  if (!(info.painted > 0.08)) throw new Error(file + ' stayed blank');
  await p.locator('canvas').screenshot({ path: join(out, file) });
  console.log(file, JSON.stringify(info.stats || info.meshes || ''), 'renderer:', JSON.stringify(info.drawn), 'painted', info.painted.toFixed(2));
  return info;
}

const animOnly = args.includes('--anim-only');   // just the heavy-vs-muscular loop (a fresh tab)
const portrait = await page(animOnly ? 720 : 720, animOnly ? 440 : 960);
if (!animOnly) {
await shot(portrait, 'alien.png', { kind: 'alien', opts: { lod: 'high', clip: 'wave', t: 0.9, shapes: { happy: 1 } } }, { yaw: 18, pitch: 6, margin: 1.15 });
await shot(portrait, 'pilot.png', { kind: 'human', opts: { lod: 'high', preset: 'pilot' } }, { yaw: 18, pitch: 6, margin: 1.12 });
await shot(portrait, 'worker.png', { kind: 'human', opts: { lod: 'high', preset: 'worker' } }, { yaw: 18, pitch: 6, margin: 1.12 });
if (args.includes('--checks')) {
  const swapToWorker = { top: 'polo_navy', bottom: 'trousers_cargo', vest: 'vest_hivis', tie: null, shoulders: null, belt: 'belt_work', shoes: 'boots_work', headwear: null };
  const swapToPilot = { top: 'shirt_white', bottom: 'trousers_slim', vest: null, tie: 'tie_navy', shoulders: 'epaulettes', belt: 'belt_dress', shoes: 'shoes_black', headwear: 'headset' };
  await shot(portrait, 'check-pilot-in-worker-clothes.png', { kind: 'human', opts: { preset: 'pilot', outfit: swapToWorker } });
  await shot(portrait, 'check-worker-in-pilot-clothes.png', { kind: 'human', opts: { preset: 'worker', outfit: swapToPilot } });
  await shot(portrait, 'check-pilot-back.png', { kind: 'human', opts: { preset: 'pilot' } }, { yaw: 160, pitch: 6 });
  await shot(portrait, 'check-worker-side.png', { kind: 'human', opts: { preset: 'worker' } }, { yaw: 90, pitch: 4 });
  for (const s of [7, 42, 1234]) await shot(portrait, `check-random-${s}.png`, { kind: 'human', opts: { seed: s } });
  for (const l of ['medium', 'low']) await shot(portrait, `check-worker-${l}.png`, { kind: 'human', opts: { lod: l, preset: 'worker' } });
}
// reuse the tab (a second tab sometimes never finished loading on a busy host), reloaded so the scene is fresh
await portrait.setViewportSize({ width: 1600, height: 800 });
await portrait.goto(`${base}/demo/render.html?w=1600&h=800`);
await portrait.waitForFunction(() => window.ready === true, null, { timeout: 300000 });
const wide = portrait;
await shot(wide, 'crowd.png', { kind: 'crowd', opts: CROWD }, { yaw: 10, pitch: 11, margin: 0.86 });
}
const wideA = portrait;
// heavy vs muscular, both walking: a short loop (two walk cycles at 15 fps), encoded by build/anim.py
const A = { w: 720, h: 440, fps: 15, frames: 30 };
if (!animOnly) {
  await wideA.setViewportSize({ width: A.w, height: A.h });
  await wideA.goto(`${base}/demo/render.html?w=${A.w}&h=${A.h}`);
  await wideA.waitForFunction(() => window.ready === true, null, { timeout: 300000 });
}
const cmp = await shot(wideA, 'heavy-vs-muscular.png', { kind: 'compare', opts: { t: 2.2 } }, { yaw: 18, pitch: 5, margin: 1.04 });
console.log('belly offset at the still frame: heavy', (cmp.heavy.offset * 100).toFixed(2), 'cm, muscular', (cmp.muscular.offset * 100).toFixed(3), 'cm');
const frames = join(ROOT, '.tmp/anim');
await mkdir(frames, { recursive: true });
const peaks = { heavy: 0, muscular: 0 };
for (let i = 0; i < A.frames; i++) {
  const st = await wideA.evaluate((fps) => { window.R.step(1 / (2 * fps), 2); window.R.render(); return window.R.bellies(); }, A.fps);
  peaks.heavy = Math.max(peaks.heavy, st.heavy); peaks.muscular = Math.max(peaks.muscular, st.muscular);
  await wideA.locator('canvas').screenshot({ path: join(frames, `f${String(i).padStart(3, '0')}.png`) });
}
console.log(`heavy-vs-muscular frames: belly offset peak heavy ${(peaks.heavy * 100).toFixed(2)} cm, muscular ${(peaks.muscular * 100).toFixed(3)} cm`);
const { execFileSync } = await import('node:child_process');
console.log(execFileSync('python3', [join(ROOT, 'build/anim.py'), frames, join(out, 'heavy-vs-muscular.gif'), String(A.fps)]).toString().trim());
await wideA.close();
await browser.close();
server?.close();
if (errors.length) { console.log('ERRORS\n' + errors.join('\n')); process.exit(1); }
