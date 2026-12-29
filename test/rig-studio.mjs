// Rig Studio check (viewer only, no changes to rig-studio): the academy-alien snapshot loads, its embedded clips are
// offered and play, and the VRMC_springBone antennae swing (spring angles change) during the walk clip.
// usage: NODE_PATH=/home/ai/dev/anywhere-store/node_modules node test/rig-studio.mjs [http://127.0.0.1:18868] [outDir]
import { createRequire } from 'node:module';
import { mkdirSync, writeFileSync } from 'node:fs';
const require = createRequire(import.meta.url);
const { chromium } = require('playwright');
const [base = 'http://127.0.0.1:18868', out = '.tmp/rig-studio'] = process.argv.slice(2);
mkdirSync(out, { recursive: true });
const browser = await chromium.launch({ args: ['--use-angle=vulkan', '--enable-features=Vulkan', '--ignore-gpu-blocklist'] });
const page = await browser.newPage({ viewport: { width: 1280, height: 800 }, ignoreHTTPSErrors: true });
const errors = [];
page.on('console', (m) => { if (m.type() === 'error') errors.push(m.text()); });
page.on('pageerror', (e) => errors.push(String(e)));
const S = (src) => page.evaluate(`(${src})(window.rigStudio.studio())`);
await page.goto(`${base}/#/view/academy-alien`);
await page.waitForFunction(() => { const s = window.rigStudio?.state().studio; return !!s && s.panes[0].model === 'academy-alien' && !s.panes[0].loading; }, null, { timeout: 120000 });
const srcs = await S('(api) => api.sources().map((s) => ({ key: s.key, label: s.label }))');
const sources = srcs.map((s) => s.key);
const sec0 = await S('(api) => api.debugSecondary()[0]');
const res = { sources: srcs.filter((s) => s.key.startsWith('embedded:')), springs: sec0?.springs, clips: {} };
const want = ['walk', 'idle', 'wave', 'sit', 'point', 'talk', 'walkStop', 'hop'];
for (const c of want) {
  const emb = srcs.find((s) => s.key.startsWith('embedded:') && (s.label === c || s.label.split(/[ (]/)[0] === c));
  const key = emb?.key;
  if (!key) { res.clips[c] = 'missing'; continue; }
  await page.evaluate(`(async () => { const api = window.rigStudio.studio(); await api.playMotion(api.sources().find((s) => s.key === ${JSON.stringify(key)})); })()`);
  const angles = [];
  for (let i = 0; i < (c === 'walk' ? 10 : 3); i++) { await page.waitForTimeout(300); angles.push(await S('(api) => Math.max(...api.debugSecondary()[0].angles)')); }
  res.clips[c] = { key, maxSpringDeg: Math.max(...angles), spreadDeg: Math.max(...angles) - Math.min(...angles) };
  if (c === 'walk') await page.screenshot({ path: `${out}/walk.png` });
}
res.errors = errors;
writeFileSync(`${out}/result.json`, JSON.stringify(res, null, 1));
console.log(JSON.stringify(res, null, 1));
await browser.close();
const walk = res.clips.walk;
process.exit(walk && walk.spreadDeg > 1 && walk.maxSpringDeg > 2 && !errors.length ? 0 : 1);
