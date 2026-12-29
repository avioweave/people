import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';
import { loadAcademyAlien, VERSION, ARKIT_52, SPEECH, EXPRESSIONS, DEFAULT_JIGGLE, CHARACTERS } from '../src/index.js';

const q = new URLSearchParams(location.search);
const $ = (id) => document.getElementById(id);
$('ver').textContent = 'v' + VERSION;
const canvas = $('c');
const renderer = new THREE.WebGLRenderer({ canvas, antialias: true });
renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
renderer.toneMapping = THREE.NeutralToneMapping;
const scene = new THREE.Scene();
scene.background = new THREE.Color('#1b3a52');   // the Ground School course scenes' blue (plane3d.js BACKGROUND)
const pm = new THREE.PMREMGenerator(renderer);
scene.environment = pm.fromScene(new RoomEnvironment(), 0.04).texture;
scene.environmentIntensity = 0.9;
const key = new THREE.DirectionalLight(0xffffff, 1.6); key.position.set(-1.2, 2.4, 2.5); key.castShadow = true;
key.shadow.mapSize.set(1024, 1024); key.shadow.camera.left = -2; key.shadow.camera.right = 2; key.shadow.camera.top = 2; key.shadow.camera.bottom = -2;
renderer.shadowMap.enabled = true;
scene.add(key);
const fill = new THREE.DirectionalLight(0xffffff, 0.45); fill.position.set(1.5, 1, 1); scene.add(fill);
// soft cool rim from behind so the navy suit separates from the dark blue background
const rim = new THREE.DirectionalLight(0xcfe4ff, 1.1); rim.position.set(0.6, 2.0, -2.6); scene.add(rim);
const floor = new THREE.Mesh(new THREE.CircleGeometry(2.4, 64), new THREE.MeshStandardMaterial({ color: '#2b5576', roughness: 0.9 }));
floor.rotation.x = -Math.PI / 2; floor.receiveShadow = true; scene.add(floor);
const ring = new THREE.Mesh(new THREE.RingGeometry(2.38, 2.42, 64), new THREE.MeshBasicMaterial({ color: '#ff9a11' }));
ring.rotation.x = -Math.PI / 2; ring.position.y = 0.001; scene.add(ring);

const camera = new THREE.PerspectiveCamera(32, 1, 0.05, 50);
const HOME = { pos: new THREE.Vector3(0.9, 0.85, 2.2), target: new THREE.Vector3(0, 0.5, 0) };
camera.position.copy(HOME.pos);
const controls = new OrbitControls(camera, canvas);
controls.target.copy(HOME.target); controls.enableDamping = true; controls.screenSpacePanning = true;
canvas.addEventListener('dblclick', () => { camera.position.copy(HOME.pos); controls.target.copy(HOME.target); });
canvas.addEventListener('contextmenu', (e) => e.preventDefault());

function resize() {
  const r = canvas.parentElement.getBoundingClientRect();
  renderer.setSize(r.width, r.height, false); camera.aspect = r.width / r.height; camera.updateProjectionMatrix();
}
addEventListener('resize', resize); resize();

const lod = ['high', 'medium', 'low'].includes(q.get('lod')) ? q.get('lod') : 'high';
const char = await loadAcademyAlien({ lod }).catch((e) => { $('status').textContent = 'Could not load: ' + e.message; throw e; });
char.root.traverse((o) => { if (o.isMesh) { o.castShadow = true; } });
scene.add(char.root);
$('status').textContent = `${CHARACTERS['academy-alien'].name}: ${lod} detail, ${char.meshes.length} meshes, ${Object.keys(char.clips).length} animations`;

// ---------------------------------------------------------------- animations
let clip = null;
const clipNames = [null, 'idle', 'walk', 'walkStop', 'hop', 'wave', 'point', 'talk', 'sit'];
const labels = { null: 'A-pose (rest)', idle: 'Idle', walk: 'Walk', walkStop: 'Walk, then stop', hop: 'Hop', wave: 'Wave', point: 'Point', talk: 'Talk', sit: 'Sit (pilot seat)' };
const seat = new THREE.Group(); // a stand-in seat cushion for the sit clip (vehicles use their own seatMount)
const cushion = new THREE.Mesh(new THREE.BoxGeometry(0.42, 0.06, 0.4), new THREE.MeshStandardMaterial({ color: '#33415f', roughness: 0.7 }));
cushion.position.y = -0.03; seat.add(cushion);
const legs = new THREE.Mesh(new THREE.CylinderGeometry(0.05, 0.07, 0.42, 16), new THREE.MeshStandardMaterial({ color: '#8893a8', metalness: 0.6, roughness: 0.4 }));
legs.position.y = -0.27; seat.add(legs);
seat.position.y = 0.48; seat.visible = false; scene.add(seat);
function setClip(name) {
  clip = name;
  if (name === 'sit') { seat.visible = true; seat.add(char.root); char.root.position.set(0, 0, 0); char.root.rotation.set(0, 0, 0); }
  else if (char.root.parent === seat) { seat.visible = false; scene.add(char.root); char.root.position.set(0, 0, 0); }
  if (name === 'walkStop' && walking.active) walking.stopping = true;
  if (name !== 'walk' && name !== 'walkStop') { walking.active = false; }
  if (name === 'walk') walking.active = true;
  char.play(name);
  for (const b of $('clips').children) b.classList.toggle('on', b.dataset.clip === String(name));
}
for (const n of clipNames) {
  const b = document.createElement('button'); b.textContent = labels[n]; b.dataset.clip = String(n);
  b.onclick = () => setClip(n); $('clips').appendChild(b);
}
const walking = { active: false, stopping: false, dir: 1, speed: 0.42 };

// ---------------------------------------------------------------- antenna jiggle
const JIG = [['stiffness', 'Stiffness', 0.3, 2.5], ['damping', 'Damping', 0.3, 3], ['gravity', 'Gravity', 0, 3], ['tipWeight', 'Tip weight', 0.4, 3]];
function slider(parent, label, min, max, step, value, onInput) {
  const row = document.createElement('div'); row.className = 'slider';
  const l = document.createElement('span'); l.textContent = label;
  const r = document.createElement('input'); r.type = 'range'; r.min = min; r.max = max; r.step = step; r.value = value;
  const v = document.createElement('span'); v.textContent = (+value).toFixed(2);
  r.oninput = () => { v.textContent = (+r.value).toFixed(2); onInput(+r.value); };
  row.append(l, r, v); parent.appendChild(row); return r;
}
const jigInputs = {};
for (const [k, label, min, max] of JIG) jigInputs[k] = slider($('jiggle'), label, min, max, 0.01, char.jiggle[k], (v) => { char.jiggle[k] = v; });
$('jig-on').onchange = (e) => { char.jiggle.enabled = e.target.checked; };
$('boing').onclick = () => char.boing(1.2);
$('jig-reset').onclick = () => { Object.assign(char.jiggle, DEFAULT_JIGGLE); for (const [k] of JIG) { jigInputs[k].value = char.jiggle[k]; jigInputs[k].oninput(); } $('jig-on').checked = true; };

// ---------------------------------------------------------------- face
const groups = { expr: EXPRESSIONS, speech: SPEECH, arkit: [...ARKIT_52].sort((a, b) => a.toLowerCase().localeCompare(b.toLowerCase())) };
const faceInputs = {};
let tab = 'expr';
function showTab(t) {
  tab = t; $('sliders').innerHTML = '';
  for (const n of groups[t]) faceInputs[n] = slider($('sliders'), n, 0, 1, 0.01, char.shapes[n] || 0, (v) => { char.setShape(n, v); });
  for (const b of document.querySelectorAll('.tab')) b.classList.toggle('on', b.dataset.tab === t);
}
for (const b of document.querySelectorAll('.tab')) b.onclick = () => showTab(b.dataset.tab);
showTab('expr');
$('face-reset').onclick = () => { char.resetShapes(); showTab(tab); };
$('autoblink').onchange = (e) => { char.autoBlink = e.target.checked; };
let lookCam = false; $('lookcam').onchange = (e) => { lookCam = e.target.checked; if (!lookCam) char.lookAt(null); };
const DEMO = [['happy', 1], ['surprised', 1], ['curious', 1], ['sad', 1], ['A', 1], ['E', 1], ['O', 1], ['OO', 1], ['MBP', 1], ['FV', 1], ['TH', 1], ['L', 1],
  ['mouthSmileLeft', 1], ['browInnerUp', 1], ['eyeLookOutLeft', 1], ['tongueOut', 1], ['jawOpen', 1], ['cheekPuff', 1], ['blink', 1]];
let demoT = 0, demoOn = false;
$('autodemo').onchange = (e) => { demoOn = e.target.checked; demoT = 0; if (!demoOn) char.resetShapes(); };
function runDemo(dt) {
  demoT += dt;
  const per = 1.4, i = Math.floor(demoT / per) % DEMO.length, f = (demoT % per) / per;
  const w = Math.sin(Math.PI * Math.min(1, f * 1.25));
  char.resetShapes();
  const [n, v] = DEMO[i]; char.setShape(n, v * w);
  $('status').textContent = `Auto demo: ${n}`;
}

// ---------------------------------------------------------------- colours and outfit
const defaults = { ...CHARACTERS['academy-alien'].colors };
const colInputs = {};
for (const [k, label] of [['skin', 'Skin'], ['suit', 'Suit'], ['trim', 'Trim'], ['boot', 'Boots'], ['blush', 'Blush']]) {
  const row = document.createElement('div'); row.className = 'color';
  const l = document.createElement('span'); l.textContent = label;
  const c = document.createElement('input'); c.type = 'color'; c.value = defaults[k];
  const h = document.createElement('span'); h.className = 'mono'; h.textContent = defaults[k];
  c.oninput = () => { h.textContent = c.value; char.setLook({ [k]: c.value }); };
  row.append(l, c, h); $('colors').appendChild(row); colInputs[k] = c;
}
$('blush-s').oninput = (e) => char.setLook({ blushStrength: +e.target.value });
$('outfit').onchange = (e) => char.setOutfit(e.target.checked);
$('col-reset').onclick = () => { char.setLook({ ...defaults, blushStrength: 0.85 }); for (const k in colInputs) { colInputs[k].value = defaults[k]; colInputs[k].oninput(); } $('blush-s').value = 0.85; };
for (const l of ['high', 'medium', 'low']) {
  const b = document.createElement('button'); b.textContent = l; b.classList.toggle('on', l === lod);
  b.onclick = () => { const u = new URL(location.href); u.searchParams.set('lod', l); location.href = u.href; };
  $('lods').appendChild(b);
}

// ---------------------------------------------------------------- loop
const clock = new THREE.Clock();
let looping = !q.has('noloop');
function moveWalker(dt) {
  if (!walking.active || !$('walkabout').checked || char.root.parent !== scene) return;
  let sp = walking.speed;
  if (clip === 'walkStop') { const a = char.action; const t = a ? a.time / a.getClip().duration : 1; sp *= Math.max(0, 1 - t / 0.55); }
  const r = char.root;
  r.position.z += Math.cos(r.rotation.y) * sp * dt; r.position.x += Math.sin(r.rotation.y) * sp * dt;
  const d = Math.hypot(r.position.x, r.position.z);
  if (d > 1.6) r.rotation.y += dt * 2.2; // circle round near the edge
}
let tipFrame = 0;
function render(dt) {
  if (demoOn) runDemo(dt);
  if (lookCam) char.lookAt(camera.position);
  moveWalker(dt);
  char.update(dt);
  controls.update();
  renderer.render(scene, camera);
  if (++tipFrame % 10 === 0) $('tips').textContent = char.tipStats().map((s) => `${s.name}: tip lag ${(s.lag * 100).toFixed(1)} cm`).join('\n');
}
function loop() { if (!looping) return; render(clock.getDelta()); requestAnimationFrame(loop); }
setClip('idle');
loop();

window.demo = { char, scene, camera, controls, renderer, render, setClip, stop() { looping = false; }, start() { looping = true; clock.getDelta(); loop(); }, ready: true };
