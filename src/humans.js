// AvioWeave People: customizable humans (Pilot, Worker, random people and crowds) on one shared body.
// Plain ES module. Peer dependency: three (the import map must resolve 'three' and 'three/addons/').
//
// Every human is the same base body with 83 named shape sliders (0..1). Hair, beard and every clothing item carry the
// same morph names, so any item fits any body the sliders make. Since 0.3.0 every human is rigged: a VRM 1.0-named
// humanoid skeleton (fingers included) plus soft-tissue joints, skinned on the body and on every wardrobe item. The
// skeleton is fitted to the slider-shaped body (per-shape-key joint offsets stored in the GLB), the clips (idle,
// walk, wave, sit) play on any body, and the soft tissue jiggles with springs scaled by the fat and muscle sliders.
import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { clone as cloneSkinned } from 'three/addons/utils/SkeletonUtils.js';

const HERE = new URL('..', import.meta.url).href; // repo root (works from Pages or a vendored copy)

export const HUMAN_FILES = { high: 'dist/human.glb', medium: 'dist/human-medium.glb', low: 'dist/human-low.glb' };

import {
  HUMAN_SLIDERS, SLIDER_NAMES, SLIDER_GROUPS, SOFT_TISSUE_SLIDERS, FRAME_SLIDERS, WARDROBE_SLOTS, WARDROBE, HAIR_STYLES, BEARDS,
  COVERING, LAYER_INFLATE, SKIN_TONES, EYE_COLORS, HAIR_COLORS, HUMAN_PRESETS, bodyTypeSliders, seedToInt, mulberry32, crowdMemberSeed,
  randomLook, toneAt, fullSliders, JIGGLE_REGIONS, jiggleParams, COMPARE_LOOKS,
} from './human-looks.js';
export {
  HUMAN_SLIDERS, SLIDER_NAMES, SLIDER_GROUPS, SOFT_TISSUE_SLIDERS, FRAME_SLIDERS, WARDROBE_SLOTS, WARDROBE, HAIR_STYLES, BEARDS,
  SKIN_TONES, EYE_COLORS, HAIR_COLORS, HUMAN_PRESETS, bodyTypeSliders, seedToInt, mulberry32, crowdMemberSeed, randomLook, toneAt,
  JIGGLE_REGIONS, jiggleParams, COMPARE_LOOKS,
};

/** The humans' clips (in every human GLB). */
export const HUMAN_CLIPS = ['idle', 'walk', 'wave', 'sit'];
/** Default soft-tissue settings: on at High and Medium, off at Low (crowds). */
export const DEFAULT_HUMAN_JIGGLE = { enabled: true, strength: 1 };

const clamp01 = (v) => Math.max(0, Math.min(1, Number.isFinite(+v) ? +v : 0));
const hex = (c) => '#' + new THREE.Color(c).getHexString();
const _v = new THREE.Vector3(), _v2 = new THREE.Vector3(), _q = new THREE.Quaternion(), _q2 = new THREE.Quaternion(), _m = new THREE.Matrix4();
const IDQ = new THREE.Quaternion();

// ------------------------------------------------------------------------------------------------ loading
const _gltfCache = new Map();
function loadGltf(url, loader) {
  if (!_gltfCache.has(url)) _gltfCache.set(url, (loader || new GLTFLoader()).loadAsync(url).catch((e) => { _gltfCache.delete(url); throw e; }));
  return _gltfCache.get(url);
}

/**
 * Load a human. Geometry is loaded once per level of detail and shared by every human you make.
 * @param {object} [o]
 * @param {'pilot'|'worker'|'random'} [o.preset='pilot']
 * @param {number|string} [o.seed] seed for preset 'random' (default: a random seed)
 * @param {'high'|'medium'|'low'} [o.lod='high']
 * @param {object} [o.look] a saved look (toJSON() output); overrides preset
 * @param {string} [o.url] a .glb URL (overrides lod)
 * @param {string} [o.base] package root URL
 */
export async function loadHuman({ preset = 'pilot', seed, lod = 'high', look, url, base = HERE, loader } = {}) {
  const src = url || new URL(HUMAN_FILES[lod] || HUMAN_FILES.high, base).href;
  const gltf = await loadGltf(src, loader);
  const h = new Human(gltf, lod);
  if (look) h.fromJSON(look);
  else if (preset === 'random') h.randomize(seed ?? Math.floor(Math.random() * 1e9));
  else h.fromJSON(HUMAN_PRESETS[preset] || HUMAN_PRESETS.pilot);
  return h;
}

export class Human {
  constructor(gltf, lod) {
    this.gltf = gltf; this.lod = lod;
    this.info = gltf.parser.json.asset?.extras?.avioweaveHumans || {};
    this.root = new THREE.Group(); this.root.name = 'HumanRoot';
    Object.defineProperty(this.root.userData, 'human', { value: this, enumerable: false }); // not copied by clone()
    this.scene = cloneSkinned(gltf.scene); // shares geometry; materials are cloned below; own bones
    this.root.add(this.scene);
    this.nodes = {}; this.morphMeshes = []; this.skinnedMeshes = [];
    this._mats = []; // [{ mesh, material, name, node }]
    for (const o of [...this.scene.children]) {
      if (o.isBone) continue;
      const name = o.userData.part || o.userData.name || o.name;
      this.nodes[name] = o;
      o.traverse((m) => {
        if (!m.isMesh) return;
        m.frustumCulled = false;
        if (m.isSkinnedMesh) this.skinnedMeshes.push(m);
        if (m.morphTargetDictionary) { m.morphTargetInfluences = m.morphTargetInfluences.slice(); this.morphMeshes.push(m); }
        const mat = m.material.clone(); mat.name = m.material.name; m.material = mat;
        mat.userData.detailMean = this.info.detailMean?.[mat.name] ?? 1;
        if (mat.transparent) { mat.depthWrite = false; m.renderOrder = /Cornea/.test(mat.name) ? 3 : 2; }
        this._mats.push({ mesh: m, material: mat, name: mat.name, node: name });
      });
    }
    this._initRig();
    this._initCover();
    this._initLayers();
    this.state = structuredClone(HUMAN_PRESETS.pilot);
    this.lookTarget = null;
  }

  // ------------------------------------------------------------------ skeleton
  _initRig() {
    const rig = this.info.rig || {};
    this.bones = {};
    this.scene.traverse((o) => { if (o.isBone) this.bones[o.name] = o; });
    const names = rig.joints || [];
    this.jointNames = names;
    const bones = names.map((n) => this.bones[n]);
    this.skeleton = new THREE.Skeleton(bones, bones.map(() => new THREE.Matrix4()));
    for (const m of this.skinnedMeshes) { m.bind(this.skeleton, new THREE.Matrix4()); m.bindMode = THREE.AttachedBindMode; }
    // per-shape-key joint offsets, flattened: offsets[key] = [[jointIndex, dx, dy, dz], ...]
    this._rest0 = names.map((n) => new THREE.Vector3(...(rig.rest?.[n] || [0, 0, 0])));
    this._parent = (rig.parents || []).map((p) => names.indexOf(p));
    this._offsets = {};
    for (const [k, o] of Object.entries(rig.offsets || {})) this._offsets[k] = Object.entries(o).map(([j, d]) => [names.indexOf(j), ...d]);
    this.rest = names.map(() => new THREE.Vector3());
    this.mixer = new THREE.AnimationMixer(this.scene);
    this.clips = Object.fromEntries(this.gltf.animations.map((c) => [c.name, c]));
    this.action = null; this.clipName = null;
    // limbs whose rest angle comes from a pose slider (arms down, feet together): clips are authored on the base body
    this._limbs = [['leftUpperArm', 'leftLowerArm'], ['rightUpperArm', 'rightLowerArm'], ['leftUpperLeg', 'leftLowerLeg'], ['rightUpperLeg', 'rightLowerLeg']]
      .filter(([a, b]) => this.bones[a] && this.bones[b]).map(([a, b]) => ({ bone: this.bones[a], i: names.indexOf(a), c: names.indexOf(b), fix: new THREE.Quaternion() }));
    this.jiggle = { ...DEFAULT_HUMAN_JIGGLE, enabled: this.lod !== 'low' };
    this._springs = (rig.jiggle || []).filter((j) => this.bones[j.joint]).map((j) => ({
      ...j, bone: this.bones[j.joint], parentBone: this.bones[j.parent], i: names.indexOf(j.joint),
      restLocal: new THREE.Vector3(), y: new THREE.Vector3(), v: new THREE.Vector3(), target: new THREE.Vector3(), prevTarget: new THREE.Vector3(),
      offset: new THREE.Vector3(), started: false, peak: 0,
    }));
    this._legScale = 1;
  }

  /** Fit the joints to the slider-shaped body: rest = base rest + sum(slider * that slider's joint offset). */
  _fitSkeleton() {
    if (!this.jointNames.length) return;
    const s = this.state.sliders;
    for (let i = 0; i < this.rest.length; i++) this.rest[i].copy(this._rest0[i]);
    for (const [k, list] of Object.entries(this._offsets)) {
      const w = s[k] || 0; if (!w) continue;
      for (const [i, dx, dy, dz] of list) { const r = this.rest[i]; r.x += w * dx; r.y += w * dy; r.z += w * dz; }
    }
    // rest rotations are identity: local position = rest - parent rest; inverse bind = translate(-rest)
    this.jointNames.forEach((n, i) => {
      const b = this.bones[n], p = this._parent[i];
      const local = _v.copy(this.rest[i]); if (p >= 0) local.sub(this.rest[p]);
      if (n === 'root') { this.skeleton.boneInverses[i].identity(); return; }
      b.position.copy(local);
      this.skeleton.boneInverses[i].makeTranslation(-this.rest[i].x, -this.rest[i].y, -this.rest[i].z);
    });
    for (const sp of this._springs) { sp.restLocal.copy(sp.bone.position); sp.started = false; }
    const hips = this.jointNames.indexOf('hips');
    this._legScale = hips >= 0 ? this.rest[hips].y / this._rest0[hips].y : 1;
    for (const L of this._limbs) {
      const dh = _v.copy(this.rest[L.c]).sub(this.rest[L.i]).normalize();
      const db = _v2.copy(this._rest0[L.c]).sub(this._rest0[L.i]).normalize();
      L.fix.setFromUnitVectors(dh, db);
    }
  }

  // ------------------------------------------------------------------ animation
  /** Play a clip by name ('idle', 'walk', 'wave', 'sit'); null = the rest A-pose. */
  play(name, { fade = 0.3, loop } = {}) {
    const clip = name && this.clips[name];
    const prev = this.action;
    if (!clip) { if (prev) { if (fade > 0) prev.fadeOut(fade); else prev.stop(); } this.action = null; this.clipName = null; return null; }
    const a = this.mixer.clipAction(clip);
    const loops = loop ?? name !== 'wave';
    a.reset(); a.setLoop(loops ? THREE.LoopRepeat : THREE.LoopOnce, Infinity); a.clampWhenFinished = true;
    a.enabled = true; a.setEffectiveWeight(1); a.play();
    if (prev && prev !== a) { if (fade > 0) a.crossFadeFrom(prev, fade, false); else prev.stop(); }
    this.action = a; this.clipName = name;
    return a;
  }

  /** Soft-tissue springs: { enabled, strength (0..2, 1 = default) }. Amplitude also follows the sliders (jiggleParams). */
  setJiggle({ enabled, strength } = {}) {
    if (enabled !== undefined) { this.jiggle.enabled = !!enabled; if (!enabled) this._resetSprings(); }
    if (strength !== undefined) this.jiggle.strength = Math.max(0, Math.min(2, +strength || 0));
    return this;
  }
  /** The spring parameters this human uses now (from its sliders, outfit and strength). */
  jiggleParams() { return jiggleParams(this.state.sliders, this.state.outfit, this.jiggle.strength); }
  /** Per soft-tissue joint: current and peak offset in metres (peak since resetJiggleStats). */
  jiggleStats() { return Object.fromEntries(this._springs.map((s) => [s.joint, { offset: s.offset.length(), peak: s.peak }])); }
  resetJiggleStats() { for (const s of this._springs) s.peak = 0; }

  _resetSprings() {
    for (const s of this._springs) { s.bone.position.copy(s.restLocal); s.offset.set(0, 0, 0); s.v.set(0, 0, 0); s.started = false; }
  }

  _stepSprings(dt) {
    const P = this.jiggleParams();
    for (const s of this._springs) {
      const p = P[s.region]; if (!p) continue;
      s.parentBone.updateWorldMatrix(true, false);
      // where the joint would be without springs (its rest offset in the animated parent)
      s.prevTarget.copy(s.target);
      s.target.copy(s.restLocal).applyMatrix4(s.parentBone.matrixWorld);
      if (!s.started) { s.y.copy(s.target); s.v.set(0, 0, 0); s.prevTarget.copy(s.target); s.started = true; }
      const w = 2 * Math.PI * p.freq, z = p.damping;
      // fixed small sub-steps (<= 1/240 s): the same motion at 30, 60 or 144 fps
      const n = Math.max(1, Math.ceil(dt * 240)), h = dt / n;
      const vt = _v2.copy(s.target).sub(s.prevTarget).divideScalar(Math.max(dt, 1e-6));
      for (let k = 1; k <= n; k++) {
        const T = _v.copy(s.prevTarget).lerp(s.target, k / n);
        // a = -w^2 (y - T) - 2 z w (v - vT)   (semi-implicit Euler)
        const ax = -w * w * (s.y.x - T.x) - 2 * z * w * (s.v.x - vt.x);
        const ay = -w * w * (s.y.y - T.y) - 2 * z * w * (s.v.y - vt.y);
        const az = -w * w * (s.y.z - T.z) - 2 * z * w * (s.v.z - vt.z);
        s.v.x += ax * h; s.v.y += ay * h; s.v.z += az * h;
        s.y.x += s.v.x * h; s.y.y += s.v.y * h; s.y.z += s.v.z * h;
      }
      if (![s.y.x, s.y.y, s.y.z, s.v.x, s.v.y, s.v.z].every(Number.isFinite)) { s.started = false; s.offset.set(0, 0, 0); s.bone.position.copy(s.restLocal); continue; }
      // lag behind the target, scaled by the region's gain, softly limited, in the parent's frame
      const off = _v.copy(s.y).sub(s.target).multiplyScalar(p.gain);
      const L = off.length();
      if (L > 1e-9) off.multiplyScalar((p.limit * Math.tanh(L / p.limit)) / L);
      s.parentBone.getWorldQuaternion(_q).invert();
      const sc = s.parentBone.getWorldScale(_v2).x || 1;
      off.applyQuaternion(_q).divideScalar(sc);
      s.offset.copy(off);
      s.peak = Math.max(s.peak, off.length());
      s.bone.position.copy(s.restLocal).add(off);
    }
  }

  /** Advance clips, eyes and soft tissue. Call every frame with the frame time in seconds. */
  update(dt) {
    dt = Math.min(Math.max(+dt || 0, 0), 0.1);
    this.mixer.update(dt);
    let w = 0;
    for (const a of this.mixer._actions || []) if (a.isScheduled()) w += a.getEffectiveWeight();
    w = Math.min(1, w);
    // The mixer only writes a property when its value changes, so these per-person corrections must start from the
    // clip's own value each frame (remembered in raw), never from last frame's corrected value.
    const root = this.bones.root;
    if (root) {
      const R = this._rootFix ||= { raw: new THREE.Vector3(), last: null };
      if (w > 0) {
        if (!R.last || !root.position.equals(R.last)) R.raw.copy(root.position);
        root.position.copy(R.raw).multiplyScalar(this._legScale); (R.last ||= new THREE.Vector3()).copy(root.position);
      } else { root.position.set(0, 0, 0); R.last = null; }
    }
    for (const L of this._limbs) {
      if (w > 0) {
        if (!L.last || !L.bone.quaternion.equals(L.last)) (L.raw ||= new THREE.Quaternion()).copy(L.bone.quaternion);
        L.bone.quaternion.copy(L.raw).multiply(_q.copy(IDQ).slerp(L.fix, w)); (L.last ||= new THREE.Quaternion()).copy(L.bone.quaternion);
      } else L.last = null;
    }
    this._placeEyes();
    this.root.updateMatrixWorld(true);
    if (this.jiggle.enabled && this._springs.length && dt > 0) {
      this._stepSprings(dt);
      for (const s of this._springs) s.bone.updateMatrixWorld(true);
    }
  }

  // ------------------------------------------------------------------ cover masks: hide skin under worn garments
  _initCover() {
    const body = this.nodes.Body;
    const skin = body && (body.isMesh ? body : body.children.find((c) => c.isMesh && /Skin/.test(c.material.name)));
    this._skin = skin;
    if (!skin) return;
    const geo = skin.geometry;
    if (!geo.getAttribute('aCover')) {
      const n = geo.getAttribute('position').count;
      const cover = new Float32Array(n);
      COVERING.forEach((item, bit) => {
        const b64 = this.info.cover?.[item]; if (!b64) return;
        const bytes = Uint8Array.from(atob(b64), (c) => c.charCodeAt(0));
        for (let v = 0; v < n; v++) if (bytes[v >> 3] & (1 << (v & 7))) cover[v] += 1 << bit;
      });
      geo.setAttribute('aCover', new THREE.BufferAttribute(cover, 1));
    }
    this._hide = { value: 0 };
    const mat = skin.material, hideU = this._hide;
    mat.onBeforeCompile = (sh) => {
      sh.uniforms.uHide = hideU;
      sh.vertexShader = sh.vertexShader.replace('#include <common>', '#include <common>\nattribute float aCover;\nuniform int uHide;\nvarying float vHide;')
        .replace('#include <begin_vertex>', '#include <begin_vertex>\nvHide = ( ( int( aCover + 0.5 ) & uHide ) != 0 ) ? 1.0 : 0.0;');
      sh.fragmentShader = sh.fragmentShader.replace('#include <common>', '#include <common>\nvarying float vHide;')
        .replace('void main() {', 'void main() {\n  if ( vHide > 0.999 ) discard;');
    };
    mat.customProgramCacheKey = () => 'avioweave-human-skin';
    mat.needsUpdate = true;
  }
  _initLayers() {
    for (const [id, it] of Object.entries(WARDROBE)) {
      const node = this.nodes[it.node]; if (!node) continue;
      const amount = LAYER_INFLATE[it.layer || 0];
      if (!amount) continue;
      node.traverse((m) => {
        if (!m.isMesh) return;
        const mat = m.material;
        mat.onBeforeCompile = (sh) => {
          sh.uniforms.uInflate = { value: amount };
          sh.vertexShader = sh.vertexShader.replace('#include <common>', '#include <common>\nuniform float uInflate;')
            .replace('#include <morphtarget_vertex>', '#include <morphtarget_vertex>\n#ifndef FLAT_SHADED\ntransformed += normalize( objectNormal ) * uInflate;\n#endif');
        };
        mat.customProgramCacheKey = () => 'avioweave-human-layer';
        mat.needsUpdate = true;
        m.userData.inflate = amount; m.userData.item = id;
      });
    }
  }

  // ------------------------------------------------------------------ sliders
  /** Set any of the 83 shape sliders ({ name: 0..1 }); unknown names are ignored; values are clamped to 0..1. */
  setSliders(values = {}) {
    for (const [k, v] of Object.entries(values)) if (k in this.state.sliders) this.state.sliders[k] = clamp01(v);
    this._applyMorphs();
    return this;
  }
  getSliders() { return { ...this.state.sliders }; }
  /** Body type: -1 masculine ... 0 ... +1 feminine. A blend of existing body and face shapes (see README). */
  setBodyType(t) {
    t = Math.max(-1, Math.min(1, +t || 0));
    this.state.bodyType = t;
    return this.setSliders(bodyTypeSliders(t));
  }
  _applyMorphs() {
    const s = this.state.sliders;
    for (const m of this.morphMeshes) {
      const d = m.morphTargetDictionary, inf = m.morphTargetInfluences;
      for (const [k, i] of Object.entries(d)) inf[i] = s[k] || 0;
    }
    this._fitSkeleton();
    this._placeEyes();
  }

  // ------------------------------------------------------------------ colors
  _tint(match, color, mul = 1) {
    const c = new THREE.Color(color);
    for (const e of this._mats) {
      if (!match(e)) continue;
      const k = mul / (e.material.map ? (e.material.userData.detailMean || 1) : 1);
      e.material.color.copy(c).multiplyScalar(k);
    }
  }
  /** Skin tone: a color ('#rrggbb') or a number 0..1 along SKIN_TONES (light to deep). Tints skin, lips, nostrils, freckles. */
  setSkinTone(tone) {
    const c = typeof tone === 'number' ? toneAt(tone) : hex(tone);
    this.state.skin = c;
    const lin = new THREE.Color(c);
    this._tint((e) => e.name === 'Pilot_Skin' || e.name === 'Crew_Skin', c);
    for (const e of this._mats) {
      if (e.name === 'Pilot_Lip' || e.name === 'Crew_Lip') e.material.color.setRGB(lin.r * 0.58, lin.g * 0.34, lin.b * 0.38);
      if (e.name === 'Nostril') e.material.color.copy(lin).multiplyScalar(0.28);
    }
    this.setFreckles(this.state.freckles ?? 0);
    return this;
  }
  /** Freckles 0..1 (High detail only: the freckles are tiny surface patches on the face). */
  setFreckles(v) {
    v = clamp01(v); this.state.freckles = v;
    const skin = new THREE.Color(this.state.skin || '#d99469');
    const dark = skin.clone().multiply(new THREE.Color(0.48, 0.32, 0.26));
    const node = this.nodes.FreckleDetail;
    if (node) { node.visible = v > 0.01; node.traverse((m) => { if (m.isMesh) m.material.color.copy(skin).lerp(dark, v); }); }
    return this;
  }
  setEyeColor(color) { this.state.eyes = hex(color); this._tint((e) => /_Iris$/.test(e.name), this.state.eyes); return this; }
  setHairColor(color) {
    const c = hex(color); this.state.hair.color = c;
    this._tint((e) => ['Pilot_Hair', 'Crew_Hair', 'Crew_Beard'].includes(e.name), c);
    this._tint((e) => ['Crew_HairFade', 'Crew_BeardFade'].includes(e.name), c, 0.75);
    this._tint((e) => /_Brow$/.test(e.name), c, 0.8);
    this._tint((e) => e.name === 'Hairline', new THREE.Color(c).lerp(new THREE.Color('#120c0b'), 0.6), 1);
    return this;
  }
  /** Hair style: 'bun_low' | 'short_curly' | 'none'. */
  setHair(style) {
    if (!HAIR_STYLES[style]) style = 'none';
    this.state.hair.style = style;
    for (const [k, v] of Object.entries(HAIR_STYLES)) if (v.node && this.nodes[v.node]) this.nodes[v.node].visible = k === style;
    return this;
  }
  /** Beard: 'full_short' | 'none'. */
  setBeard(beard) {
    if (!BEARDS[beard]) beard = 'none';
    this.state.beard = beard;
    for (const [k, v] of Object.entries(BEARDS)) if (v.node && this.nodes[v.node]) this.nodes[v.node].visible = k === beard;
    return this;
  }

  // ------------------------------------------------------------------ wardrobe
  /**
   * Dress by slot: { top: 'polo_navy' | { item, color }, vest: null, ... }. Slots not named keep their item.
   * Required slots (top, bottom, shoes) can't be emptied (null keeps the current item).
   */
  setOutfit(slots = {}) {
    const o = this.state.outfit;
    for (const [slot, val] of Object.entries(slots)) {
      if (!(slot in WARDROBE_SLOTS)) continue;
      if (val === null || val === undefined || val === 'none') { if (!WARDROBE_SLOTS[slot].required) o[slot] = null; continue; }
      const v = typeof val === 'string' ? { item: val } : { ...val };
      const it = WARDROBE[v.item];
      if (!it || it.slot !== slot) continue;
      if (!v.color && it.color) v.color = o[slot]?.item === v.item && o[slot].color ? o[slot].color : it.default;
      o[slot] = it.color ? { item: v.item, color: hex(v.color) } : { item: v.item };
    }
    const worn = new Set(Object.values(o).filter(Boolean).map((v) => v.item));
    for (const [id, it] of Object.entries(WARDROBE)) if (this.nodes[it.node]) this.nodes[it.node].visible = worn.has(id);
    for (const v of Object.values(o)) {
      if (!v?.color) continue;
      const it = WARDROBE[v.item];
      this._tint((e) => e.node === it.node && e.name === it.color, v.color);
    }
    // belt loops follow the trousers' color
    const pants = o.bottom && WARDROBE[o.bottom.item];
    if (pants) this._tint((e) => (e.node === 'belt_dress' || e.node === 'belt_work') && /_Uniform$/.test(e.name), o.bottom.color || pants.default);
    // skin hidden under what is worn
    let mask = 0;
    COVERING.forEach((node, bit) => { const id = Object.keys(WARDROBE).find((k) => WARDROBE[k].node === node); if (worn.has(id)) mask |= 1 << bit; });
    if (this._hide) this._hide.value = mask;
    return this;
  }
  /** Ids of the items worn now. */
  worn() { return Object.values(this.state.outfit).filter(Boolean).map((v) => v.item); }

  // ------------------------------------------------------------------ eyes (the eye layers are skinned to leftEye / rightEye)
  lookAt(target) { this.lookTarget = target ? target.clone() : null; this._placeEyes(); }
  _placeEyes() {
    const head = this.bones.head;
    let yaw = 0, pitch = 0;
    if (this.lookTarget && head) {
      head.updateWorldMatrix(true, false);
      const eye = this.bones.leftEye;
      const p = eye ? eye.getWorldPosition(_v) : head.getWorldPosition(_v);
      const d = _v2.copy(this.lookTarget).sub(p).applyQuaternion(head.getWorldQuaternion(_q).invert()).normalize();
      yaw = THREE.MathUtils.clamp(Math.atan2(d.x, d.z), -0.35, 0.35); pitch = THREE.MathUtils.clamp(Math.asin(d.y), -0.25, 0.25);
    }
    _q2.setFromEuler(new THREE.Euler(-pitch, yaw, 0, 'YXZ'));
    for (const n of ['leftEye', 'rightEye']) if (this.bones[n]) this.bones[n].quaternion.copy(_q2);
  }

  // ------------------------------------------------------------------ looks
  /** A random person for a seed: same seed = same person (at any level of detail). */
  randomize(seed = Math.floor(Math.random() * 1e9)) { return this.fromJSON(randomLook(seed)); }
  /** The whole look as plain JSON (sliders, body type, colors, hair, beard, outfit, seed). */
  toJSON() { return structuredClone(this.state); }
  /** Apply a saved look (missing parts fall back to the Pilot). */
  fromJSON(look = {}) {
    const base = structuredClone(HUMAN_PRESETS.pilot);
    const L = { ...base, ...structuredClone(look) };
    L.sliders = { ...fullSliders({}), ...(look.sliders || {}) };
    for (const k of Object.keys(L.sliders)) if (!SLIDER_NAMES.includes(k)) delete L.sliders[k]; else L.sliders[k] = clamp01(L.sliders[k]);
    L.hair = { ...base.hair, ...(look.hair || {}) };
    L.outfit = { ...Object.fromEntries(Object.keys(WARDROBE_SLOTS).map((k) => [k, null])), ...(look.outfit || base.outfit) };
    for (const k of ['top', 'bottom', 'shoes']) if (!L.outfit[k]) L.outfit[k] = base.outfit[k];
    if (look.seed === undefined) delete L.seed;
    this.state = { name: L.name, ...(L.seed !== undefined ? { seed: L.seed } : {}), sliders: L.sliders, bodyType: +L.bodyType || 0, skin: hex(L.skin),
      freckles: clamp01(L.freckles), eyes: hex(L.eyes), hair: { style: L.hair.style, color: hex(L.hair.color) }, beard: L.beard || 'none',
      outfit: Object.fromEntries(Object.keys(WARDROBE_SLOTS).map((k) => [k, null])) };
    this._applyMorphs();
    this.setSkinTone(this.state.skin).setEyeColor(this.state.eyes).setHair(this.state.hair.style).setHairColor(this.state.hair.color).setBeard(this.state.beard);
    this.setOutfit(L.outfit);
    return this;
  }

  /** Draw calls and triangles this human costs now (visible meshes; hidden skin triangles still count as drawn). */
  stats() {
    let calls = 0, tris = 0;
    this.root.traverseVisible((m) => { if (m.isMesh) { calls++; tris += (m.geometry.index ? m.geometry.index.count : m.geometry.getAttribute('position').count) / 3; } });
    return { drawCalls: calls, triangles: Math.round(tris), bones: this.jointNames.length };
  }

  /**
   * Bake the current look AND pose into one static, vertex-colored geometry (morphs and skinning applied, skin under
   * clothes removed, see-through parts dropped). Best at Low detail (flat colors). Used by makeCrowd for one draw call
   * per crowd.
   */
  bake() {
    this.root.updateMatrixWorld(true);
    const inv = this.root.matrixWorld.clone().invert();
    const parts = [];
    const v = new THREE.Vector3(), n = new THREE.Vector3(), nm = new THREE.Matrix3(), t = new THREE.Vector3(), tn = new THREE.Vector3();
    const boneMats = this.skeleton.bones.map((b, i) => new THREE.Matrix4().multiplyMatrices(inv, b.matrixWorld).multiply(this.skeleton.boneInverses[i]));
    const boneNrm = boneMats.map((M) => new THREE.Matrix3().getNormalMatrix(M));
    this.root.traverseVisible((m) => {
      if (!m.isMesh || m.material.transparent || m.material.name === 'EyeGlint') return;
      const g = m.geometry, pos = g.getAttribute('position'), nor = g.getAttribute('normal');
      const mp = g.morphAttributes.position || [], mn = g.morphAttributes.normal || [], inf = m.morphTargetInfluences || [];
      const si = m.isSkinnedMesh ? g.getAttribute('skinIndex') : null, sw = m.isSkinnedMesh ? g.getAttribute('skinWeight') : null;
      const mat = new THREE.Matrix4().multiplyMatrices(inv, m.matrixWorld); nm.getNormalMatrix(mat);
      const P = new Float32Array(pos.count * 3), N = new Float32Array(pos.count * 3);
      const inflate = m.userData.inflate || 0;
      for (let i = 0; i < pos.count; i++) {
        v.fromBufferAttribute(pos, i); n.fromBufferAttribute(nor, i);
        for (let k = 0; k < mp.length; k++) {
          const w = inf[k]; if (!w) continue;
          v.x += mp[k].getX(i) * w; v.y += mp[k].getY(i) * w; v.z += mp[k].getZ(i) * w;
          if (mn[k]) { n.x += mn[k].getX(i) * w; n.y += mn[k].getY(i) * w; n.z += mn[k].getZ(i) * w; }
        }
        n.normalize(); if (inflate) v.addScaledVector(n, inflate);
        if (si) {
          let ax = 0, ay = 0, az = 0, bx = 0, by = 0, bz = 0;
          for (let k = 0; k < 4; k++) {
            const w = sw.getComponent(i, k); if (!w) continue;
            const b = si.getComponent(i, k);
            t.copy(v).applyMatrix4(boneMats[b]); tn.copy(n).applyMatrix3(boneNrm[b]);
            ax += t.x * w; ay += t.y * w; az += t.z * w; bx += tn.x * w; by += tn.y * w; bz += tn.z * w;
          }
          v.set(ax, ay, az); n.set(bx, by, bz).normalize();
        } else { v.applyMatrix4(mat); n.applyMatrix3(nm).normalize(); }
        P.set([v.x, v.y, v.z], i * 3); N.set([n.x, n.y, n.z], i * 3);
      }
      let idx = g.index ? Array.from(g.index.array) : [...Array(pos.count).keys()];
      if (m === this._skin && this._hide.value) {
        const cov = g.getAttribute('aCover').array, h = this._hide.value, out = [];
        const hid = (i) => ((cov[i] + 0.5) | 0) & h;
        for (let t3 = 0; t3 < idx.length; t3 += 3) if (!(hid(idx[t3]) && hid(idx[t3 + 1]) && hid(idx[t3 + 2]))) out.push(idx[t3], idx[t3 + 1], idx[t3 + 2]);
        idx = out;
      }
      const c = m.material.color.clone().multiplyScalar(m.material.map ? (m.material.userData.detailMean || 0.5) : 1);
      parts.push({ P, N, idx, c });
    });
    let nv = 0, ni = 0; for (const p of parts) { nv += p.P.length / 3; ni += p.idx.length; }
    const P = new Float32Array(nv * 3), N = new Float32Array(nv * 3), C = new Float32Array(nv * 3), I = new Uint32Array(ni);
    let ov = 0, oi = 0;
    for (const p of parts) {
      const k = p.P.length / 3; P.set(p.P, ov * 3); N.set(p.N, ov * 3);
      for (let i = 0; i < k; i++) C.set([p.c.r, p.c.g, p.c.b], (ov + i) * 3);
      for (const x of p.idx) I[oi++] = x + ov;
      ov += k;
    }
    const geo = new THREE.BufferGeometry();
    geo.setAttribute('position', new THREE.BufferAttribute(P, 3)); geo.setAttribute('normal', new THREE.BufferAttribute(N, 3));
    geo.setAttribute('color', new THREE.BufferAttribute(C, 3)); geo.setIndex(new THREE.BufferAttribute(I, 1));
    return geo;
  }
}

// ------------------------------------------------------------------------------------------------ crowds
/**
 * A deterministic crowd: member i is randomLook(crowdMemberSeed(seed, i)), placed on a jittered grid.
 * With bake (default) the whole crowd is ONE static mesh and one draw call (optionally posed: `clip` and a
 * per-member clip time); without it, every member is a live, animated Human (call crowd.update(dt) every frame).
 * @returns {Promise<{ root: THREE.Group, looks: object[], humans: Human[], stats: { people, drawCalls, triangles }, update(dt) }>}
 */
export async function makeCrowd({ seed = 1, count = 24, spacing = 0.9, columns, lod = 'low', bake = true, clip = null, base = HERE, loader } = {}) {
  const r = mulberry32(seedToInt(seed) ^ 0x5bd1e995);
  const cols = columns || Math.ceil(Math.sqrt(count * 1.6));
  const rows = Math.ceil(count / cols);
  const root = new THREE.Group(); root.name = 'Crowd';
  const looks = [], humans = [], geos = [];
  const worker = await loadHuman({ lod, base, loader });
  for (let i = 0; i < count; i++) {
    const look = randomLook(crowdMemberSeed(seed, i));
    looks.push(look);
    const row = Math.floor(i / cols), col = i % cols;
    const x = (col - (cols - 1) / 2) * spacing + (r() - 0.5) * spacing * 0.35 + (row % 2) * spacing * 0.5;
    const z = (row - (rows - 1) / 2) * spacing * 1.1 + (r() - 0.5) * spacing * 0.3;
    const yaw = (r() - 0.5) * 0.7;
    const phase = (crowdMemberSeed(seed, i) % 1000) / 1000;   // per-member clip time (pure arithmetic, see the seed rules)
    if (bake) {
      worker.fromJSON(look);
      worker.mixer.stopAllAction(); worker.action = null; worker.clipName = null;
      if (clip && worker.clips[clip]) { const a = worker.play(clip); a.time = phase * a.getClip().duration; }
      worker.update(0);
      const g = worker.bake();
      g.applyMatrix4(new THREE.Matrix4().compose(new THREE.Vector3(x, 0, z), new THREE.Quaternion().setFromEuler(new THREE.Euler(0, yaw, 0)), new THREE.Vector3(1, 1, 1)));
      geos.push(g);
    } else {
      const h = i === 0 ? worker : await loadHuman({ lod, base, loader });
      h.fromJSON(look); h.root.position.set(x, 0, z); h.root.rotation.y = yaw;
      if (clip && h.clips[clip]) { const a = h.play(clip); a.time = phase * a.getClip().duration; }
      root.add(h.root); humans.push(h);
    }
  }
  let stats;
  if (bake) {
    const { mergeGeometries } = await import('three/addons/utils/BufferGeometryUtils.js');
    const merged = mergeGeometries(geos, false);
    geos.forEach((g) => g.dispose());
    const mesh = new THREE.Mesh(merged, new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 0.62, metalness: 0 }));
    mesh.name = 'CrowdBaked'; mesh.castShadow = true; mesh.receiveShadow = true;
    root.add(mesh);
    stats = { people: count, drawCalls: 1, triangles: merged.index.count / 3 };
  } else {
    stats = humans.reduce((a, h) => { const s = h.stats(); a.drawCalls += s.drawCalls; a.triangles += s.triangles; return a; }, { people: count, drawCalls: 0, triangles: 0 });
  }
  return { root, looks, humans, stats, update(dt) { for (const h of humans) h.update(dt); } };
}
