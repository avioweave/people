// Render proof stills through demo/proof.html in real-GPU Chromium.
// usage: NODE_PATH=/home/ai/dev/anywhere-store/node_modules node test/shots.mjs <baseUrl> <jobs.json>
// jobs.json: [{ "q": "glb=...&view=front", "out": "path.png", "w": 1024, "h": 1536 }]
import { createRequire } from 'node:module';
import { readFileSync } from 'node:fs';
const require = createRequire(import.meta.url);
const { chromium } = require('playwright');
const [base, jobsFile] = process.argv.slice(2);
const jobs = JSON.parse(readFileSync(jobsFile, 'utf8'));
const browser = await chromium.launch({ args: ['--use-angle=vulkan', '--enable-features=Vulkan', '--ignore-gpu-blocklist', '--enable-gpu'] });
const page = await browser.newPage();
const errors = [];
page.on('console', (m) => { if (m.type() === 'error') errors.push(m.text()); });
page.on('pageerror', (e) => errors.push(String(e)));
for (const j of jobs) {
  const w = j.w || 1024, h = j.h || 1536;
  await page.setViewportSize({ width: w, height: h });
  await page.goto(`${base}/demo/proof.html?w=${w}&h=${h}&${j.q}`);
  await page.waitForFunction(() => window.ready === true, null, { timeout: 60000 });
  await page.locator('canvas').screenshot({ path: j.out });
  console.log('shot', j.out);
}
if (errors.length) console.log('ERRORS', errors.join('\n'));
await browser.close();
