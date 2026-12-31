import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';
import {
  loadAcademyAlien, VERSION, ARKIT_52, SPEECH, EXPRESSIONS, DEFAULT_JIGGLE, CHARACTERS,
  loadHuman, randomLook, HUMAN_SLIDERS, HUMAN_PRESETS, WARDROBE, WARDROBE_SLOTS, HAIR_STYLES, BEARDS, SKIN_TONES, EYE_COLORS, HAIR_COLORS, toneAt,
  COMPARE_LOOKS, makeCrowd,
} from '../src/index.js';

const q = new URLSearchParams(location.search);
const $ = (id) => document.getElementById(id);
$('ver').textContent = 'v' + VERSION;
const canvas = $('c');
const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, preserveDrawingBuffer: true });
renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
renderer.toneMapping = THREE.NeutralToneMapping;
const scene = new THREE.Scene();
scene.background = new THREE.Color('#1b3a52');   // the Ground School course scenes' blue (plane3d.js BACKGROUND)
const pm = new THREE.PMREMGenerator(renderer);
scene.environment = pm.fromScene(new RoomEnvironment(), 0.04).texture;
scene.environmentIntensity = 0.9;
const key = new THREE.DirectionalLight(0xffffff, 1.6); key.position.set(-1.2, 2.4, 2.5); key.castShadow = true;
key.shadow.mapSize.set(1024, 1024); Object.assign(key.shadow.camera, { left: -2, right: 2, top: 2.4, bottom: -2 });
renderer.shadowMap.enabled = true;
scene.add(key);
const fill = new THREE.DirectionalLight(0xffffff, 0.45); fill.position.set(1.5, 1, 1); scene.add(fill);
// soft cool rim from behind so navy clothing separates from the dark blue background
const rim = new THREE.DirectionalLight(0xcfe4ff, 1.1); rim.position.set(0.6, 2.0, -2.6); scene.add(rim);
const floor = new THREE.Mesh(new THREE.CircleGeometry(2.4, 64), new THREE.MeshStandardMaterial({ color: '#2b5576', roughness: 0.9 }));
floor.rotation.x = -Math.PI / 2; floor.receiveShadow = true; scene.add(floor);
const ring = new THREE.Mesh(new THREE.RingGeometry(2.38, 2.42, 64), new THREE.MeshBasicMaterial({ color: '#ff9a11' }));
ring.rotation.x = -Math.PI / 2; ring.position.y = 0.001; scene.add(ring);

const camera = new THREE.PerspectiveCamera(32, 1, 0.05, 50);
const HOMES = {
  alien: { pos: new THREE.Vector3(0.9, 0.85, 2.2), target: new THREE.Vector3(0, 0.5, 0) },
  human: { pos: new THREE.Vector3(1.55, 1.3, 4.4), target: new THREE.Vector3(0, 0.93, 0) },
  compare: { pos: new THREE.Vector3(1.9, 1.35, 5.0), target: new THREE.Vector3(0, 0.9, 0) },
  crowd: { pos: new THREE.Vector3(0, 3.2, 7.4), target: new THREE.Vector3(0, 0.7, 0) },
};
const controls = new OrbitControls(camera, canvas);
controls.enableDamping = true; controls.screenSpacePanning = true;
const home = (k) => { camera.position.copy(HOMES[k].pos); controls.target.copy(HOMES[k].target); };
canvas.addEventListener('dblclick', () => home(who === 'alien' ? 'alien' : who === 'compare' ? 'compare' : who === 'crowd' ? 'crowd' : 'human'));
canvas.addEventListener('contextmenu', (e) => e.preventDefault());
function resize() {
  const r = canvas.parentElement.getBoundingClientRect();
  renderer.setSize(r.width, r.height, false); camera.aspect = r.width / r.height; camera.updateProjectionMatrix();
}
addEventListener('resize', resize); resize();

// ---------------------------------------------------------------- shared UI helpers
function slider(parent, label, min, max, step, value, onInput, cls = '') {
  const row = document.createElement('div'); row.className = 'slider ' + cls;
  const l = document.createElement('span'); l.textContent = label;
  const r = document.createElement('input'); r.type = 'range'; r.min = min; r.max = max; r.step = step; r.value = value;
  r.setAttribute('aria-label', label);
  const v = document.createElement('span'); v.textContent = (+value).toFixed(2);
  r.oninput = () => { v.textContent = (+r.value).toFixed(2); onInput(+r.value); };
  r.sync = (x) => { r.value = x; v.textContent = (+x).toFixed(2); };
  row.append(l, r, v); parent.appendChild(row); return r;
}
const el = (tag, props = {}, kids = []) => { const e = Object.assign(document.createElement(tag), props); e.append(...kids); return e; };

// ---------------------------------------------------------------- state and URL hash (#alien, #pilot, #worker, #random=<seed>)
const LODS = ['high', 'medium', 'low'];
let lod = LODS.includes(q.get('lod')) ? q.get('lod') : 'high';
let who = 'pilot', seed = null, edited = false;
function parseHash() {
  const h = decodeURIComponent(location.hash.slice(1));
  const m = h.match(/^(?:random|seed)=(.+)$/);
  if (m) return { who: 'random', seed: /^\d+$/.test(m[1]) ? +m[1] : m[1] };
  const cm = h.match(/^crowd(?:=(.+))?$/);
  if (cm) return { who: 'crowd', seed: cm[1] ? (/^\d+$/.test(cm[1]) ? +cm[1] : cm[1]) : undefined };
  if (['alien', 'pilot', 'worker', 'random', 'compare'].includes(h)) return { who: h };
  return { who: 'pilot' };
}
function writeHash() {
  const h = who === 'random' ? `random=${encodeURIComponent(seed)}` : who === 'crowd' ? `crowd${seed != null ? '=' + encodeURIComponent(seed) : ''}` : who;
  if (location.hash.slice(1) !== h) history.replaceState(null, '', '#' + h);
}

// ---------------------------------------------------------------- alien
let alien = null, clip = null;
const alienCache = {};
const walking = { active: false, stopping: false, dir: 1, speed: 0.42 };
const seat = new THREE.Group(); // a stand-in seat cushion for the sit clip (vehicles use their own seatMount)
{
  const cushion = new THREE.Mesh(new THREE.BoxGeometry(0.42, 0.06, 0.4), new THREE.MeshStandardMaterial({ color: '#33415f', roughness: 0.7 }));
  cushion.position.y = -0.03; seat.add(cushion);
  const legs = new THREE.Mesh(new THREE.CylinderGeometry(0.05, 0.07, 0.42, 16), new THREE.MeshStandardMaterial({ color: '#8893a8', metalness: 0.6, roughness: 0.4 }));
  legs.position.y = -0.27; seat.add(legs);
  seat.position.y = 0.48; seat.visible = false; scene.add(seat);
}
function setClip(name) {
  clip = name;
  if (name === 'sit') { seat.visible = true; seat.add(alien.root); alien.root.position.set(0, 0, 0); alien.root.rotation.set(0, 0, 0); }
  else if (alien.root.parent === seat) { seat.visible = false; scene.add(alien.root); alien.root.position.set(0, 0, 0); }
  if (name === 'walkStop' && walking.active) walking.stopping = true;
  if (name !== 'walk' && name !== 'walkStop') walking.active = false;
  if (name === 'walk') walking.active = true;
  alien.play(name);
  for (const b of $('clips').children) b.classList.toggle('on', b.dataset.clip === String(name));
}
let alienUiBuilt = false, tab = 'expr';
const faceInputs = {}, jigInputs = {}, colInputs = {};
const alienDefaults = { ...CHARACTERS['academy-alien'].colors };
const faceGroups = { expr: EXPRESSIONS, speech: SPEECH, arkit: [...ARKIT_52].sort((a, b) => a.toLowerCase().localeCompare(b.toLowerCase())) };
function showTab(t) {
  tab = t; $('sliders').innerHTML = '';
  for (const n of faceGroups[t]) faceInputs[n] = slider($('sliders'), n, 0, 1, 0.01, alien.shapes[n] || 0, (v) => { alien.setShape(n, v); });
  for (const b of document.querySelectorAll('.tab')) b.classList.toggle('on', b.dataset.tab === t);
}
let lookCam = false, demoT = 0, demoOn = false;
function buildAlienUi() {
  if (alienUiBuilt) return; alienUiBuilt = true;
  const clipNames = [null, 'idle', 'walk', 'walkStop', 'hop', 'wave', 'point', 'talk', 'sit'];
  const labels = { null: 'A-pose (rest)', idle: 'Idle', walk: 'Walk', walkStop: 'Walk, then stop', hop: 'Hop', wave: 'Wave', point: 'Point', talk: 'Talk', sit: 'Sit (pilot seat)' };
  for (const n of clipNames) { const b = el('button', { textContent: labels[n] }); b.dataset.clip = String(n); b.onclick = () => setClip(n); $('clips').appendChild(b); }
  const JIG = [['stiffness', 'Stiffness', 0.3, 2.5], ['damping', 'Damping', 0.3, 3], ['gravity', 'Gravity', 0, 3], ['tipWeight', 'Tip weight', 0.4, 3]];
  for (const [k, label, min, max] of JIG) jigInputs[k] = slider($('jiggle'), label, min, max, 0.01, DEFAULT_JIGGLE[k], (v) => { alien.jiggle[k] = v; });
  $('jig-on').onchange = (e) => { alien.jiggle.enabled = e.target.checked; };
  $('boing').onclick = () => alien.boing(1.2);
  $('jig-reset').onclick = () => { Object.assign(alien.jiggle, DEFAULT_JIGGLE); for (const [k] of JIG) jigInputs[k].sync(alien.jiggle[k]); $('jig-on').checked = true; };
  for (const b of document.querySelectorAll('.tab')) b.onclick = () => showTab(b.dataset.tab);
  $('face-reset').onclick = () => { alien.resetShapes(); showTab(tab); };
  $('autoblink').onchange = (e) => { alien.autoBlink = e.target.checked; };
  $('lookcam').onchange = (e) => { lookCam = e.target.checked; if (!lookCam) alien.lookAt(null); };
  $('autodemo').onchange = (e) => { demoOn = e.target.checked; demoT = 0; if (!demoOn) alien.resetShapes(); };
  for (const [k, label] of [['skin', 'Skin'], ['suit', 'Suit'], ['trim', 'Trim'], ['boot', 'Boots'], ['blush', 'Blush']]) {
    const c = el('input', { type: 'color', value: alienDefaults[k] }); const h = el('span', { className: 'mono', textContent: alienDefaults[k] });
    c.oninput = () => { h.textContent = c.value; alien.setLook({ [k]: c.value }); };
    $('colors').appendChild(el('div', { className: 'color' }, [el('span', { textContent: label }), c, h])); colInputs[k] = c;
  }
  $('blush-s').oninput = (e) => alien.setLook({ blushStrength: +e.target.value });
  $('outfit').onchange = (e) => alien.setOutfit(e.target.checked);
  $('col-reset').onclick = () => { alien.setLook({ ...alienDefaults, blushStrength: 0.85 }); for (const k in colInputs) { colInputs[k].value = alienDefaults[k]; colInputs[k].oninput(); } $('blush-s').value = 0.85; };
}
function getAlien(l) {
  alienCache[l] ||= loadAcademyAlien({ lod: l }).then((c) => { c.root.traverse((o) => { if (o.isMesh) o.castShadow = true; }); return c; });
  return alienCache[l];
}
async function showAlien() {
  const prev = alien;
  alien = await getAlien(lod);
  if (prev && prev !== alien) prev.root.removeFromParent();
  buildAlienUi();
  // carry the UI state over to this level of detail
  alien.jiggle.enabled = $('jig-on').checked; alien.autoBlink = $('autoblink').checked;
  for (const k in jigInputs) alien.jiggle[k] = +jigInputs[k].value;
  alien.setOutfit($('outfit').checked);
  const look = { blushStrength: +$('blush-s').value }; for (const k in colInputs) look[k] = colInputs[k].value; alien.setLook(look);
  scene.add(alien.root); alien.root.position.set(0, 0, 0); alien.root.rotation.set(0, 0, 0);
  showTab(tab); setClip(clip ?? 'idle');
}
const DEMO = [['happy', 1], ['surprised', 1], ['curious', 1], ['sad', 1], ['A', 1], ['E', 1], ['O', 1], ['OO', 1], ['MBP', 1], ['FV', 1], ['TH', 1], ['L', 1],
  ['mouthSmileLeft', 1], ['browInnerUp', 1], ['eyeLookOutLeft', 1], ['tongueOut', 1], ['jawOpen', 1], ['cheekPuff', 1], ['blink', 1]];
function runDemo(dt) {
  demoT += dt;
  const per = 1.4, i = Math.floor(demoT / per) % DEMO.length, f = (demoT % per) / per;
  alien.resetShapes(); const [n, v] = DEMO[i]; alien.setShape(n, v * Math.sin(Math.PI * Math.min(1, f * 1.25)));
  $('status').textContent = `Auto demo: ${n}`;
}
function moveWalker(dt) {
  if (!walking.active || !$('walkabout').checked || alien.root.parent !== scene) return;
  let sp = walking.speed;
  if (clip === 'walkStop') { const a = alien.action; const t = a ? a.time / a.getClip().duration : 1; sp *= Math.max(0, 1 - t / 0.55); }
  const r = alien.root;
  r.position.z += Math.cos(r.rotation.y) * sp * dt; r.position.x += Math.sin(r.rotation.y) * sp * dt;
  if (Math.hypot(r.position.x, r.position.z) > 1.6) r.rotation.y += dt * 2.2; // circle round near the edge
}

// ---------------------------------------------------------------- humans
let human = null;
const humanCache = {};
function getHuman(l) {
  humanCache[l] ||= loadHuman({ lod: l }).then((h) => { h.root.traverse((o) => { if (o.isMesh) o.castShadow = true; }); return h; });
  return humanCache[l];
}
const hIn = {}; // slider name -> input
const derived = {};
function buildHumanUi() {
  if (buildHumanUi.done) return; buildHumanUi.done = true;
  for (const b of document.querySelectorAll('.htab')) b.onclick = () => {
    for (const x of document.querySelectorAll('.htab')) x.classList.toggle('on', x === b);
    for (const p of document.querySelectorAll('[data-hpane]')) p.hidden = p.dataset.hpane !== b.dataset.htab;
  };
  const touched = () => { edited = true; status(); };
  derived.bodyType = slider($('h-derived'), 'Body type ♂ ↔ ♀', -1, 1, 0.01, 0, (v) => { human.setBodyType(v); syncSliders(); touched(); }, 'bipolar');
  derived.bodyType.parentElement.title = 'A blend of existing body and face shapes: -1 = the Worker\'s masculine shapes, +1 = the Pilot\'s feminine shapes';
  derived.height = slider($('h-derived'), 'Height ↓ ↔ ↑', -1, 1, 0.01, 0, (v) => { human.setSliders({ body_height: Math.max(0, v), body_shorter: Math.max(0, -v) }); syncSliders(); touched(); }, 'bipolar');
  for (const s of HUMAN_SLIDERS) {
    const parent = s.group === 'face' ? $('h-face') : s.group === 'pose' ? $('h-pose') : $('h-body');
    hIn[s.name] = slider(parent, s.label, 0, 1, 0.01, 0, (v) => { human.setSliders({ [s.name]: v }); if (s.name === 'body_height' || s.name === 'body_shorter') syncSliders(); touched(); });
    hIn[s.name].parentElement.title = s.name;
    hIn[s.name].parentElement.dataset.find = (s.label + ' ' + s.name).toLowerCase();
  }
  $('face-find').oninput = (e) => { const f = e.target.value.toLowerCase().trim(); for (const r of $('h-face').children) r.hidden = !!f && !r.dataset.find.includes(f); };
  // clothing: one row per slot
  for (const [slot, def] of Object.entries(WARDROBE_SLOTS)) {
    const sel = el('select', { id: 'slot-' + slot }); sel.setAttribute('aria-label', def.label);
    if (!def.required) sel.append(el('option', { value: '', textContent: 'None' }));
    for (const [id, it] of Object.entries(WARDROBE)) if (it.slot === slot) sel.append(el('option', { value: id, textContent: it.label }));
    const col = el('input', { type: 'color', id: 'slotcol-' + slot }); col.setAttribute('aria-label', def.label + ' color');
    sel.onchange = () => { human.setOutfit({ [slot]: sel.value || null }); syncOutfit(); touched(); };
    col.oninput = () => { const cur = human.state.outfit[slot]; if (cur) human.setOutfit({ [slot]: { item: cur.item, color: col.value } }); touched(); };
    $('h-outfit').append(el('div', { className: 'slot' }, [el('span', { textContent: def.label }), sel, col]));
  }
  const hairSel = el('select', { id: 'hair-style' }); for (const [k, v] of Object.entries(HAIR_STYLES)) hairSel.append(el('option', { value: k, textContent: v.label }));
  hairSel.onchange = () => { human.setHair(hairSel.value); touched(); };
  const beardSel = el('select', { id: 'beard' }); for (const [k, v] of Object.entries(BEARDS)) beardSel.append(el('option', { value: k, textContent: v.label }));
  beardSel.onchange = () => { human.setBeard(beardSel.value); touched(); };
  $('h-hair').append(el('div', { className: 'slot' }, [el('span', { textContent: 'Style' }), hairSel, el('span')]), el('div', { className: 'slot' }, [el('span', { textContent: 'Beard' }), beardSel, el('span')]));
  // colors
  const swatches = (parent, colors, apply, id) => {
    const box = el('div', { className: 'swatches', id });
    for (const [name, c] of colors) { const b = el('button', { title: name }); b.style.background = c; b.dataset.c = c; b.onclick = () => { apply(c); syncColors(); touched(); }; box.append(b); }
    const pick = el('input', { type: 'color', id: id + '-pick' }); pick.setAttribute('aria-label', id + ' color'); pick.oninput = () => { apply(pick.value); syncColors(); touched(); };
    parent.append(box, el('div', { className: 'picker' }, [el('span', { textContent: 'Any color' }), pick, el('span', { className: 'mono', id: id + '-hex' })]));
  };
  swatches($('h-skin'), SKIN_TONES.map((c, i) => [`tone ${i + 1} of ${SKIN_TONES.length}`, c]), (c) => human.setSkinTone(c), 'skin');
  derived.tone = slider($('h-skin'), 'Light ↔ deep', 0, 1, 0.01, 0.3, (v) => { human.setSkinTone(toneAt(v)); syncColors(); touched(); });
  derived.freckles = slider($('h-skin'), 'Freckles', 0, 1, 0.01, 0, (v) => { human.setFreckles(v); touched(); });
  derived.freckles.parentElement.title = 'Freckles show at High detail';
  swatches($('h-eyes'), Object.entries(EYE_COLORS), (c) => human.setEyeColor(c), 'eyes');
  swatches($('h-haircol'), Object.entries(HAIR_COLORS), (c) => human.setHairColor(c), 'hair');
  $('h-reset').onclick = () => { if (who === 'random') human.randomize(seed); else human.fromJSON(HUMAN_PRESETS[who]); edited = false; syncHumanUi(); status(); };
  $('h-copy').onclick = () => { const t = JSON.stringify(human.toJSON(), null, 1); navigator.clipboard?.writeText(t).catch(() => {}); console.log(t); $('status').textContent = 'Look copied as JSON (also in the console).'; };
  $('h-look').onchange = (e) => { if (!e.target.checked) human.lookAt(null); };
  $('h-clip').onchange = () => { for (const h of activeHumans()) h.play($('h-clip').value || null); };
  $('h-jig').onchange = () => { for (const h of activeHumans()) h.setJiggle({ enabled: $('h-jig').checked }); };
  $('h-jig-s').oninput = () => { $('h-jig-v').textContent = (+$('h-jig-s').value).toFixed(2); for (const h of activeHumans()) h.setJiggle({ strength: +$('h-jig-s').value }); };
  $('compare').onclick = () => select(who === 'compare' ? 'worker' : 'compare');
}
/** The humans on screen now (one person, the heavy and muscular pair, or every crowd member). */
function activeHumans() { return who === 'compare' ? (pair ? [pair.a, pair.b] : []) : who === 'crowd' ? (crowd ? crowd.humans : []) : (human ? [human] : []); }
/** Bring a human in line with the animation and jiggle controls. */
function applyMotion(h) {
  const clip = $('h-clip').value || null;
  h.setJiggle({ enabled: $('h-jig').checked, strength: +$('h-jig-s').value });
  if (h.clipName !== clip) h.play(clip, { fade: 0.2 });
}
function syncSliders() {
  const s = human.state.sliders;
  for (const [k, r] of Object.entries(hIn)) r.sync(s[k]);
  derived.bodyType.sync(human.state.bodyType || 0);
  derived.height.sync((s.body_height || 0) - (s.body_shorter || 0));
}
function syncOutfit() {
  for (const slot of Object.keys(WARDROBE_SLOTS)) {
    const cur = human.state.outfit[slot], col = $('slotcol-' + slot);
    $('slot-' + slot).value = cur ? cur.item : '';
    col.style.visibility = cur && WARDROBE[cur.item].color ? 'visible' : 'hidden'; if (cur?.color) col.value = cur.color;
  }
  $('hair-style').value = human.state.hair.style; $('beard').value = human.state.beard;
}
function syncColors() {
  const st = human.state;
  for (const [id, c] of [['skin', st.skin], ['eyes', st.eyes], ['hair', st.hair.color]]) {
    for (const b of $(id).children) b.classList.toggle('on', b.dataset.c === c);
    $(id + '-pick').value = c; $(id + '-hex').textContent = c;
  }
  derived.freckles.sync(st.freckles || 0);
}
function syncHumanUi() { syncSliders(); syncOutfit(); syncColors(); }
async function showHuman(look) {
  const prev = human;
  const carry = prev ? prev.toJSON() : null;
  human = await getHuman(lod);
  if (prev && prev !== human) prev.root.removeFromParent();
  buildHumanUi();
  if (look) human.fromJSON(look); else if (carry) human.fromJSON(carry);
  scene.add(human.root);
  applyMotion(human);
  syncHumanUi();
}

// a plain chair for the humans' sit clip (seat top about 0.40 m on the base body, scaled with leg length)
const chairs = new Map();
function chairFor(h) {
  if (!chairs.has(h)) {
    const g = new THREE.Group(), m = new THREE.MeshStandardMaterial({ color: '#5b6f86', roughness: 0.6 });
    const seatM = new THREE.Mesh(new THREE.BoxGeometry(0.46, 0.05, 0.44), m); seatM.position.set(0, -0.025, 0); g.add(seatM);
    const back = new THREE.Mesh(new THREE.BoxGeometry(0.46, 0.5, 0.04), m); back.position.set(0, 0.25, -0.23); g.add(back);
    for (const [x, z] of [[-0.2, -0.19], [0.2, -0.19], [-0.2, 0.19], [0.2, 0.19]]) {
      const leg = new THREE.Mesh(new THREE.CylinderGeometry(0.017, 0.017, 1, 10), new THREE.MeshStandardMaterial({ color: '#8893a8', metalness: 0.6, roughness: 0.4 }));
      leg.name = 'leg'; leg.position.set(x, -0.5, z); g.add(leg);
    }
    g.traverse((o) => { if (o.isMesh) { o.castShadow = true; o.receiveShadow = true; } });
    g.visible = false; scene.add(g); chairs.set(h, g);
  }
  return chairs.get(h);
}
function placeChairs() {
  const on = new Set(activeHumans().filter((h) => h.root.visible && h.clipName === 'sit'));
  for (const h of on) {
    const c = chairFor(h), top = 0.40 * h._legScale;
    c.visible = true; c.position.set(h.root.position.x, top, h.root.position.z - 0.06); c.rotation.y = h.root.rotation.y;
    c.traverse((o) => { if (o.name === 'leg') { o.scale.y = top - 0.05; o.position.y = -0.05 - (top - 0.05) / 2; } });
  }
  for (const [h, c] of chairs) if (!on.has(h)) c.visible = false;
}

// ---------------------------------------------------------------- heavy vs muscular (both walking)
let pair = null;
const pairCache = {};
const belly = { a: [], b: [] };
async function showCompare() {
  const prev = pair;
  pair = await (pairCache[lod] ||= Promise.all([loadHuman({ lod, look: COMPARE_LOOKS.heavy }), loadHuman({ lod, look: COMPARE_LOOKS.muscular })])
    .then(([a, b]) => { for (const h of [a, b]) h.root.traverse((o) => { if (o.isMesh) o.castShadow = true; }); return { a, b }; }));
  if (prev && prev !== pair) { prev.a.root.removeFromParent(); prev.b.root.removeFromParent(); }
  pair.a.root.position.set(-0.6, 0, 0); pair.b.root.position.set(0.6, 0, 0);
  scene.add(pair.a.root, pair.b.root);
  for (const h of [pair.a, pair.b]) { h.root.visible = true; applyMotion(h); h.resetJiggleStats(); }
  belly.a.length = belly.b.length = 0;
}
const tagPos = new THREE.Vector3();
function placeTags() {
  const on = who === 'compare' && pair;
  for (const [id, h] of [['tag-a', pair?.a], ['tag-b', pair?.b]]) {
    const el = $(id); el.hidden = !on; if (!on) continue;
    h.bones.head.getWorldPosition(tagPos); tagPos.y += 0.3; tagPos.project(camera);
    el.style.left = ((tagPos.x + 1) / 2 * 100) + '%'; el.style.top = ((1 - tagPos.y) / 2 * 100) + '%';
  }
}
function compareStatus(dt) {
  const keep = (arr, h) => { arr.push(h.jiggleStats().bellyJiggle?.offset || 0); while (arr.length > 120) arr.shift(); return Math.max(...arr); };
  const a = keep(belly.a, pair.a), b = keep(belly.b, pair.b);
  if (++compareStatus.n % 6) return;
  $('status').textContent = `Heavy vs Muscular, ${lod} detail: belly bounce (peak, last 2 s) heavy ${(a * 100).toFixed(1)} cm, muscular ${(b * 100).toFixed(1)} cm`;
}
compareStatus.n = 0;

// ---------------------------------------------------------------- crowd (makeCrowd, live and rigged, not baked)
let crowd = null;
const crowdCache = {};
async function showCrowd(s) {
  const prev = crowd;
  crowd = await (crowdCache[lod + ':' + s] ||= makeCrowd({ seed: s, count: 12, spacing: 1.15, lod, bake: false, clip: 'walk' })
    .then((c) => { c.root.traverse((o) => { if (o.isMesh) { o.castShadow = true; o.receiveShadow = true; } }); return c; }));
  if (prev && prev !== crowd) prev.root.removeFromParent();
  scene.add(crowd.root); crowd.root.visible = true;
  for (const h of crowd.humans) applyMotion(h);
}

// ---------------------------------------------------------------- switching characters
const newSeed = () => Math.floor(Math.random() * 1e6);
async function select(w, s) {
  const was = select.done ? who : null; who = w; edited = false;
  for (const b of $('who').children) b.classList.toggle('on', b.dataset.who === w);
  $('human-ui').hidden = w === 'alien'; $('alien-ui').hidden = w !== 'alien';
  $('status').textContent = 'Loading…';
  if (w === 'random' || w === 'crowd') { seed = s ?? seed ?? newSeed(); $('seed').value = seed; } else { seed = null; $('seed').value = ''; }
  writeHash();
  const cmp = w === 'compare', crd = w === 'crowd', hidePanel = cmp || crd;
  for (const id of ['htabs', 'hpanel']) $(id).hidden = hidePanel;
  for (const id of ['h-reset', 'h-copy']) $(id).disabled = hidePanel;
  $('compare-note').hidden = !cmp; $('crowd-note').hidden = !crd; $('compare').classList.toggle('on', cmp);
  $('compare').textContent = cmp ? 'Back to one person' : 'Heavy vs Muscular, both walking';
  if (!cmp && pair) { pair.a.root.visible = pair.b.root.visible = false; }
  if (!crd && crowd) crowd.root.visible = false;
  if (cmp) {
    if (human) human.root.visible = false;
    if (alien) { alien.root.visible = false; seat.visible = false; }
    buildHumanUi();
    if (was !== 'compare') $('h-clip').value = 'walk';
    await showCompare();
    if (was !== 'compare') home('compare');
  } else if (w === 'crowd') {
    if (human) human.root.visible = false;
    if (alien) { alien.root.visible = false; seat.visible = false; }
    if (pair) pair.a.root.visible = pair.b.root.visible = false;
    buildHumanUi();
    if (was !== 'crowd') {
      $('h-clip').value = 'walk';
      if (lod === 'high') {   // a dozen rigged, unbaked people at High detail is ~300 draw calls; Low is what makeCrowd is built for
        lod = 'low';
        for (const b of $('lods').children) b.classList.toggle('on', b.textContent === lod);
        const u = new URL(location.href); u.searchParams.set('lod', lod); history.replaceState(null, '', u.href);
      }
    }
    await showCrowd(seed);
    if (was !== 'crowd') home('crowd');
  } else if (w === 'alien') {
    if (human) human.root.visible = false;
    await showAlien(); alien.root.visible = true;
    if (was !== 'alien') home('alien');
  } else {
    if (alien) { alien.root.visible = false; seat.visible = false; }
    await showHuman(w === 'random' ? randomLook(seed) : HUMAN_PRESETS[w]);
    human.root.visible = true;
    if (was === 'alien' || was === null) home('human');
  }
  select.done = true;
  status();
}
function status() {
  if (who === 'compare') { $('status').textContent = `Heavy vs Muscular, ${lod} detail: measuring the belly bounce…`; return; }
  if (who === 'crowd') { const s = crowd.stats; $('status').textContent = `Crowd of ${s.people}, seed ${seed}, ${lod} detail: ${s.triangles.toLocaleString('en-US')} triangles, ${s.drawCalls} draw calls`; return; }
  if (who === 'alien') { $('status').textContent = `${CHARACTERS['academy-alien'].name}: ${lod} detail, ${alien.meshes.length} meshes, ${Object.keys(alien.clips).length} animations`; return; }
  const s = human.stats();
  const name = who === 'random' ? `Random person, seed ${seed}` : HUMAN_PRESETS[who].name;
  $('status').textContent = `${name}${edited ? ' (edited)' : ''}: ${lod} detail, ${s.triangles.toLocaleString('en-US')} triangles, ${s.drawCalls} draw calls`;
}
async function setLod(l) {
  lod = l;
  for (const b of $('lods').children) b.classList.toggle('on', b.textContent === l);
  const u = new URL(location.href); u.searchParams.set('lod', l); history.replaceState(null, '', u.href);
  if (who === 'alien') { await showAlien(); alien.root.visible = true; } else if (who === 'compare') await showCompare(); else if (who === 'crowd') await showCrowd(seed); else { await showHuman(); human.root.visible = true; }
  status();
}
for (const l of LODS) { const b = el('button', { textContent: l }); b.classList.toggle('on', l === lod); b.onclick = () => setLod(l); $('lods').appendChild(b); }
for (const b of $('who').children) b.onclick = () => select(b.dataset.who);
$('rand').onclick = () => select(who === 'crowd' ? 'crowd' : 'random', newSeed());
const goSeed = () => { const v = $('seed').value.trim(); if (v) select(who === 'crowd' ? 'crowd' : 'random', /^\d+$/.test(v) ? +v : v); };
$('seed-go').onclick = goSeed;
$('seed').onkeydown = (e) => { if (e.key === 'Enter') goSeed(); };
$('copy-link').onclick = () => { navigator.clipboard?.writeText(location.href).catch(() => {}); $('status').textContent = 'Link copied: ' + location.href; };
addEventListener('hashchange', () => { const h = parseHash(); if (h.who !== who || ((h.who === 'random' || h.who === 'crowd') && h.seed !== undefined && h.seed !== seed)) select(h.who, h.seed); });

// ---------------------------------------------------------------- loop
const clock = new THREE.Timer();
let looping = !q.has('noloop');
let tipFrame = 0;
function render(dt) {
  if (who === 'alien' && alien) {
    if (demoOn) runDemo(dt);
    if (lookCam) alien.lookAt(camera.position);
    moveWalker(dt);
    alien.update(dt);
    if (++tipFrame % 10 === 0) $('tips').textContent = alien.tipStats().map((s) => `${s.name}: tip lag ${(s.lag * 100).toFixed(1)} cm`).join('\n');
  } else if (who === 'compare' && pair) {
    pair.a.update(dt); pair.b.update(dt);
    compareStatus(dt);
  } else if (who === 'crowd' && crowd) {
    crowd.update(dt);
  } else if (human) {
    if ($('h-look').checked) human.lookAt(camera.position);
    human.update(dt);
  }
  controls.update();
  placeTags(); placeChairs();
  renderer.render(scene, camera);
}
function loop(t) { if (!looping) return; clock.update(t); render(clock.getDelta()); requestAnimationFrame(loop); }
const start = parseHash();
await select(start.who, start.seed).catch((e) => { $('status').textContent = 'Could not load: ' + e.message; throw e; });
loop();

window.demo = {
  get char() { return alien; }, get alien() { return alien; }, get human() { return human; }, get pair() { return pair; }, get crowd() { return crowd; }, get who() { return who; }, get seed() { return seed; },
  scene, camera, controls, renderer, render, setClip, select, setLod, home, syncHumanUi,
  stop() { looping = false; }, start() { looping = true; clock.update(); loop(); }, ready: true,
};
