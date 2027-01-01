# Audit (2027-01-01)

## npm placeholder (`0.0.0-stage`)
During a past publish batch, npm's internal `0.0.0-stage` "Temporary package
placeholder" landed as a real, permanent version entry in this package's
history (`npm view @avioweave/people versions` shows `0.0.0-stage, 0.3.1`).
Confirmed **cosmetic only**: `dist-tags.latest` correctly points at `0.3.1`
(the real content), verified directly against the public registry
(`https://registry.npmjs.org/@avioweave%2fpeople`). `npm install
@avioweave/people` resolves the real package. npm versions are immutable, so
the stray entry can't be deleted — no action needed unless Lewis wants it
flagged differently.

## Git content: real, not a stub
Fresh `git clone` of `main` (HEAD `1a0c9a5`) confirms this is a fully built
library, not a placeholder:
- `src/human-looks.js`, `src/humans.js` — one shared rigged body (VRM
  1.0-named skeleton, fingers included), skinned wardrobe/hair/beard items,
  jiggle physics, presets (Pilot/Worker), seeded random looks.
- `characters/academy-alien/` — the Doily-saucer pilot asset consumed by
  `avioweave/hangar`.
- `dist/*.glb` (human + academy-alien, each at low/medium/high detail),
  `build/` (Blender-driven export pipeline, Python).
- 51 MB repo, real commit history back through multiple tagged releases
  (v0.1.0 .. v0.3.1).

## Tests: real, passing
Fresh clone, `npm ci` (clean, no lockfile drift) + `npm test`:
```
tests 16
pass  16
fail  0
```
Covers skeleton/skinning correctness across all LODs, wardrobe fit, jiggle
determinism and physics ordering (heavy vs muscular), preset/seed validity,
slider-to-joint mapping, and the alien API's backward compatibility.
(`test/humans-browser.mjs`, `test/rig-studio.mjs` and the Python rig-check
script are additional tooling not run by the default `npm test` target but
present and real, not stubs.)

## Live Pages demo: verified, no console errors
`https://avioweave.github.io/people/` — GitHub Pages status `built`, HTTP
200. Loaded in a real headless Chromium session with a persistent
`window.onerror`/`unhandledrejection`/`console.error` hook installed before
navigation (survives reloads via CDP `Page.addScriptToEvaluateOnNewDocument`):
zero errors on initial load and after cycling through all 5 view modes
(Alien, Pilot, Worker, Random, Crowd) and all 3 detail levels. Crowd view
(12 distinct bodies/skins/outfits from one seed) renders correctly.

## Bugs found
None. No fixes needed this pass.

## Items for Lewis's decision
- None beyond the harmless npm `0.0.0-stage` placeholder noted above.
