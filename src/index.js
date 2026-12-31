// AvioWeave People: load and drive the Saucer Academy alien and the customizable humans in any three.js app.
// Plain ES module. Peer dependency: three (bring your own; the import map must resolve 'three' and 'three/addons/').
import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';

/**
 * Set one logical shape weight on a mesh. Shapes with in-between keys (targets named "<shape>@<percent>", e.g.
 * eyeBlinkLeft@50 on the Eyelids mesh) are played piecewise between keys, so lids sliding over the round eyeball
 * follow their arc instead of cutting straight through it. Other shapes are plain linear morphs.
 */
export function applyShape(mesh, dict, inf, name, value) {
  const i = dict[name];
  if (i === undefined) return;
  let keys = mesh.userData._inb?.[name];
  if (keys === undefined) {
    keys = Object.keys(dict).filter((n) => n.startsWith(name + '@')).map((n) => [+n.slice(name.length + 1) / 100, dict[n]])
      .sort((a, b) => a[0] - b[0]);
    (mesh.userData._inb ||= {})[name] = keys;
  }
  if (!keys.length) { inf[i] += value; return; }
  const w = Math.min(Math.max(value, 0), 1);
  const ks = [[0, -1], ...keys, [1, i]];
  let j = 0; while (j < ks.length - 2 && w > ks[j + 1][0]) j++;
  const f = (w - ks[j][0]) / (ks[j + 1][0] - ks[j][0]);
  if (ks[j][1] >= 0) inf[ks[j][1]] += 1 - f;
  inf[ks[j + 1][1]] += f;
}

export const VERSION = '0.3.1';

// The humans (Pilot, Worker, random people, crowds): see src/humans.js
export * from './humans.js';

const HERE = new URL('..', import.meta.url).href; // repo root (works from Pages or a vendored copy)

/** Characters in this package. Paths are relative to the package root. */
export const CHARACTERS = {
  'academy-alien': {
    name: 'Saucer Academy alien',
    files: { high: 'dist/academy-alien.glb', medium: 'dist/academy-alien-medium.glb', low: 'dist/academy-alien-low.glb' },
    heightM: 0.914,
    outfit: ['Jumpsuit', 'Belt', 'Collar', 'Cuffs', 'KneeRings', 'Boots', 'Emblem'],
    colors: { skin: '#9ee18b', innerEar: '#c6df66', suit: '#1d2c4e', trim: '#ff9a11', boot: '#253454', blush: '#ff7c6d' },
    blushStrength: 0.85,
    // spring reactions: clip time (0..1) at which the body jolts the antennae
    clipEvents: { hop: [{ t: 0.62, boing: 1.0 }], walkStop: [{ t: 0.58, boing: 0.45 }] },
  },
};

/** The 52 ARKit names (Apple's exact spelling), the speech set and the named expressions in every face mesh. */
export const ARKIT_52 = ['eyeBlinkLeft', 'eyeLookDownLeft', 'eyeLookInLeft', 'eyeLookOutLeft', 'eyeLookUpLeft', 'eyeSquintLeft', 'eyeWideLeft',
  'eyeBlinkRight', 'eyeLookDownRight', 'eyeLookInRight', 'eyeLookOutRight', 'eyeLookUpRight', 'eyeSquintRight', 'eyeWideRight',
  'jawForward', 'jawLeft', 'jawRight', 'jawOpen', 'mouthClose', 'mouthFunnel', 'mouthPucker', 'mouthLeft', 'mouthRight',
  'mouthSmileLeft', 'mouthSmileRight', 'mouthFrownLeft', 'mouthFrownRight', 'mouthDimpleLeft', 'mouthDimpleRight',
  'mouthStretchLeft', 'mouthStretchRight', 'mouthRollLower', 'mouthRollUpper', 'mouthShrugLower', 'mouthShrugUpper',
  'mouthPressLeft', 'mouthPressRight', 'mouthLowerDownLeft', 'mouthLowerDownRight', 'mouthUpperUpLeft', 'mouthUpperUpRight',
  'browDownLeft', 'browDownRight', 'browInnerUp', 'browOuterUpLeft', 'browOuterUpRight', 'cheekPuff', 'cheekSquintLeft',
  'cheekSquintRight', 'noseSneerLeft', 'noseSneerRight', 'tongueOut'];
export const SPEECH = ['REST', 'MBP', 'A', 'E', 'O', 'OO', 'FV', 'TH', 'L', 'SSH', 'R', 'W'];
export const EXPRESSIONS = ['happy', 'surprised', 'curious', 'sad', 'blink'];

/** Lively by default: antennae are a personality feature. Scales apply on top of the file's VRMC_springBone values. */
export const DEFAULT_JIGGLE = { enabled: true, stiffness: 1.0, damping: 1.0, gravity: 1.0, tipWeight: 1.0 };

/**
 * Load a character. Returns a Character you add to your scene (`character.root`) and update every frame.
 * @param {object} [o]
 * @param {string} [o.id='academy-alien']
 * @param {'high'|'medium'|'low'} [o.lod='high']
 * @param {string} [o.url] full URL to a .glb (overrides id/lod)
 * @param {string} [o.base] package root URL (default: this module's repo root)
 */
export async function loadCharacter({ id = 'academy-alien', lod = 'high', url, base = HERE, loader } = {}) {
  const def = CHARACTERS[id];
  const src = url || new URL(def.files[lod] || def.files.high, base).href;
  const gltf = await (loader || new GLTFLoader()).loadAsync(src);
  return new Character(gltf, def);
}
export const loadAcademyAlien = (o = {}) => loadCharacter({ ...o, id: 'academy-alien' });

const _v = new THREE.Vector3(), _v2 = new THREE.Vector3(), _q = new THREE.Quaternion(), _q2 = new THREE.Quaternion(), _m = new THREE.Matrix4();

export class Character {
  constructor(gltf, def) {
    this.gltf = gltf; this.def = def;
    this.root = new THREE.Group(); this.root.name = 'AcademyAlienRoot';
    this.root.add(gltf.scene);
    this.extras = gltf.parser.json.asset?.extras?.academyAlien || {};
    this.meshes = []; this.morphMeshes = []; this.materials = new Map();
    gltf.scene.traverse((o) => {
      if (o.isMesh) {
        this.meshes.push(o);
        o.frustumCulled = false;
        if (o.morphTargetDictionary) this.morphMeshes.push(o);
        const mats = Array.isArray(o.material) ? o.material : [o.material];
        for (const m of mats) this.materials.set(m.name, m);
        if (o.material.transparent) o.renderOrder = o.material.name === 'SA_Cornea' ? 3 : 2;
      }
    });
    this.anchors = {};
    for (const n of this.extras.anchors || ['seat', 'handSocket_L', 'handSocket_R', 'headTop', 'lookTarget']) this.anchors[n] = gltf.scene.getObjectByName(n);
    this.bones = {}; gltf.scene.traverse((o) => { if (o.isBone) this.bones[o.name] = o; });
    this.mixer = new THREE.AnimationMixer(gltf.scene);
    this.clips = Object.fromEntries(gltf.animations.map((c) => [c.name, c]));
    this.action = null; this.clipName = null; this._lastClipT = 0;
    this.shapes = {}; // user-set shape values
    this.autoBlink = true; this._blinkT = 2 + Math.random() * 2; this._blinkV = 0;
    this.lookTarget = null;
    this.jiggle = { ...DEFAULT_JIGGLE };
    this._initSprings();
    this._initFaceShader();
  }

  // ---------------------------------------------------------------- animation
  /** Play a clip by name ('idle', 'wave', 'sit', 'point', 'talk', 'walk', 'walkStop', 'hop'); null = rest A-pose. */
  play(name, { fade = 0.25, loop } = {}) {
    const clip = name && this.clips[name];
    const prev = this.action;
    if (!clip) { if (prev) prev.fadeOut(fade); this.action = null; this.clipName = null; return null; }
    const a = this.mixer.clipAction(clip);
    const loops = loop ?? !['wave', 'point', 'walkStop', 'hop'].includes(name);
    a.reset(); a.setLoop(loops ? THREE.LoopRepeat : THREE.LoopOnce, Infinity); a.clampWhenFinished = true;
    a.enabled = true; a.play();
    if (prev && prev !== a) { a.crossFadeFrom(prev, fade, false); }
    this.action = a; this.clipName = name; this._lastClipT = 0;
    return a;
  }

  // ---------------------------------------------------------------- face
  /** Set a shape key (ARKit, speech or expression name) on every face mesh that has it. */
  setShape(name, value) {
    this.shapes[name] = value;
    if (name === 'surprised' && value > 0.5 && !(this._surprisedWas > 0.5)) this.boing(1.0);
    if (name === 'surprised') this._surprisedWas = value;
  }
  setShapes(obj) { for (const [k, v] of Object.entries(obj)) this.setShape(k, v); }
  resetShapes() { this.shapes = {}; this._surprisedWas = 0; }
  _applyShapes() {
    const vals = { ...this.shapes };
    if (this._blinkV > 0) vals.blink = Math.max(vals.blink || 0, this._blinkV);
    for (const m of this.morphMeshes) {
      const d = m.morphTargetDictionary, inf = m.morphTargetInfluences;
      inf.fill(0);
      for (const [k, v] of Object.entries(vals)) applyShape(m, d, inf, k, v);
    }
  }

  /** Aim the eyes at a world point (null = straight ahead). The whole eyeball turns rigidly on its eye bone (up to ~15 deg). */
  lookAt(target) { this.lookTarget = target ? target.clone() : null; }

  // ---------------------------------------------------------------- colors and outfit
  /** Runtime colors: { skin, innerEar, suit, trim, boot, blush, blushStrength }. */
  setLook(c = {}) {
    const col = (x) => new THREE.Color(x);
    const set = (name, color, dropMap = true) => {
      const m = this.materials.get(name); if (!m) return;
      if (dropMap) m.map = null; // the kit's base-color tiles are flat color; grain stays in the normal map
      m.color = col(color); m.needsUpdate = true;
    };
    if (c.skin) {
      set('SA_Skin', c.skin);
      { const lip = this.materials.get('SA_Lip'); if (lip) { lip.needsUpdate = true; } }
      const inner = c.innerEar || col(c.skin).lerp(col('#f2f07a'), 0.45).getStyle();
      set('SA_InnerEar', inner);
      this._face.uSkin.value.set(c.skin);
    }
    if (c.innerEar) set('SA_InnerEar', c.innerEar);
    if (c.suit) set('SA_Suit', c.suit);
    if (c.trim) set('SA_Trim', c.trim);
    if (c.boot) { set('SA_Boot', c.boot); set('SA_Sole', col(c.boot).multiplyScalar(0.55).getStyle()); }
    if (c.blush) this._face.uBlush.value.set(c.blush);
    if (c.blushStrength !== undefined) this._face.uStrength.value = c.blushStrength;
  }
  /** Show or hide the flight suit pieces (the green body underneath shows when off). */
  setOutfit(on = true, pieces = this.def.outfit) {
    for (const m of this.meshes) {
      const top = m.parent && m.parent.isGroup && !m.parent.isBone ? m.parent : m;
      const nm = top.name || m.name;
      if (pieces.includes(nm) || pieces.includes(m.name)) (top === m ? m : top).visible = on;
    }
  }
  _initFaceShader() {
    const d = this.def;
    this._face = {
      uSkin: { value: new THREE.Color(d.colors.skin) }, uBlush: { value: new THREE.Color(d.colors.blush) }, uStrength: { value: d.blushStrength },
      uSkin0: { value: new THREE.Color(d.colors.skin) }, uBlush0: { value: new THREE.Color(d.colors.blush) }, uStrength0: { value: d.blushStrength },
    };
    const m = this.materials.get('SA_SkinFace'); if (!m) return;
    m.color.set(0xffffff);
    m.onBeforeCompile = (sh) => {
      Object.assign(sh.uniforms, this._face);
      sh.fragmentShader = sh.fragmentShader.replace('#include <common>', `#include <common>
uniform vec3 uSkin; uniform vec3 uBlush; uniform float uStrength; uniform vec3 uSkin0; uniform vec3 uBlush0; uniform float uStrength0;`)
        .replace('#include <map_fragment>', `#ifdef USE_MAP
  vec4 faceTex = texture2D( map, vMapUv );
  float bm = faceTex.a;
  vec3 base0 = mix( uSkin0, uBlush0, bm * uStrength0 );
  vec3 grain = faceTex.rgb / max( base0, vec3( 1e-3 ) );
  diffuseColor.rgb *= grain * mix( uSkin, uBlush, bm * uStrength );
#endif`);
    };
    m.needsUpdate = true;
  }

  // ---------------------------------------------------------------- spring bones (VRMC_springBone, small built-in solver)
  _initSprings() {
    const ext = this.gltf.parser.json.extensions?.VRMC_springBone;
    this.springs = [];
    if (!ext) return;
    const nodeObj = (i) => this.gltf.parser.associations ? null : null;
    const byIndex = new Map();
    this.gltf.scene.traverse((o) => {
      const a = this.gltf.parser.associations.get(o);
      if (a && a.nodes !== undefined) byIndex.set(a.nodes, o);
    });
    this.colliders = (ext.colliders || []).map((c) => ({ node: byIndex.get(c.node), offset: new THREE.Vector3(...(c.shape.sphere?.offset || [0, 0, 0])), radius: c.shape.sphere?.radius || 0 }));
    const groups = (ext.colliderGroups || []).map((g) => g.colliders);
    this.gltf.scene.updateMatrixWorld(true);
    for (const sp of ext.springs || []) {
      const joints = sp.joints.map((j) => ({ ...j, obj: byIndex.get(j.node) }));
      const cols = (sp.colliderGroups || []).flatMap((g) => groups[g] || []).map((i) => this.colliders[i]);
      const chain = [];
      for (let k = 0; k < joints.length - 1; k++) {
        const j = joints[k], child = joints[k + 1].obj;
        const bone = j.obj;
        const restLocal = bone.quaternion.clone();
        const axis = child.position.clone().normalize();
        const len = child.position.length() * bone.getWorldScale(_v).x;
        const tail = child.getWorldPosition(new THREE.Vector3());
        chain.push({ bone, child, restLocal, axis, len, tail: tail.clone(), prev: tail.clone(), set: j, isTip: /_tip$/.test(bone.name) });
      }
      this.springs.push({ name: sp.name, chain, cols, phase: Math.random() });
    }
    // remember each antenna tip's offset in its head frame (for the "where would it be without physics" readout)
    this._tipRest = this.springs.filter((s) => s.name.startsWith('antenna')).map((s) => {
      const tipJ = s.chain[s.chain.length - 1];
      const head = this.bones.head;
      const w = tipJ.child.getWorldPosition(new THREE.Vector3());
      return { spring: s, local: head.worldToLocal(w.clone()) };
    });
  }
  /** Kick the antenna tips (overshoot and wobble). */
  boing(strength = 1) {
    for (const s of this.springs) {
      if (!s.name.startsWith('antenna')) continue;
      const side = s.name.endsWith('L') ? 1 : -1;
      s.chain.forEach((c, k) => {
        const f = (k + 1) / s.chain.length;
        c.prev.add(_v.set(0.010 * side, -0.018, 0.006 * side).multiplyScalar(strength * f));
      });
    }
  }
  /** Antenna tip lag (metres between the simulated tip and where it would sit with springs off), per side. */
  tipStats() {
    return (this._tipRest || []).map(({ spring, local }) => {
      const tipJ = spring.chain[spring.chain.length - 1];
      const sim = tipJ.child.getWorldPosition(new THREE.Vector3());
      const kin = this.bones.head.localToWorld(local.clone());
      return { name: spring.name, lag: sim.distanceTo(kin), sim: sim.toArray(), kin: kin.toArray() };
    });
  }
  _stepSprings(dt) {
    const J = this.jiggle;
    const sadW = this.shapes.sad || 0;
    for (const s of this.springs) {
      const isAnt = s.name.startsWith('antenna');
      for (const c of s.chain) {
        const st = c.set;
        let stiff = st.stiffness, drag = st.dragForce, grav = st.gravityPower;
        if (isAnt) {
          stiff *= J.stiffness * (1 - 0.35 * sadW); drag = Math.min(0.95, drag * J.damping); grav = grav * J.gravity + 0.25 * sadW;
          if (c.isTip) { stiff /= 0.5 + 0.5 * J.tipWeight; grav += 0.12 * (J.tipWeight - 1); }
        }
        const head = c.bone.getWorldPosition(_v2);
        const parent = c.bone.parent;
        parent.getWorldQuaternion(_q);
        const inertia = _v.copy(c.tail).sub(c.prev).multiplyScalar(1 - drag);
        const restDir = c.axis.clone().applyQuaternion(_q2.copy(_q).multiply(c.restLocal));
        const next = c.tail.clone().add(inertia).add(restDir.multiplyScalar(stiff * dt)).add(new THREE.Vector3(...(st.gravityDir || [0, -1, 0])).multiplyScalar(grav * dt));
        next.sub(head).normalize().multiplyScalar(c.len).add(head);
        for (const col of s.cols) {
          if (!col.node) continue;
          const cp = col.node.localToWorld(col.offset.clone());
          const r = col.radius + (st.hitRadius || 0);
          const d = next.clone().sub(cp); const L = d.length();
          if (L < r) { next.copy(cp).add(d.multiplyScalar(r / Math.max(L, 1e-6))); next.sub(head).normalize().multiplyScalar(c.len).add(head); }
        }
        c.prev.copy(c.tail); c.tail.copy(next);
        // rotate the bone so its child points at the new tail
        const worldRest = _q2.copy(_q).multiply(c.restLocal);
        const from = c.axis.clone().applyQuaternion(worldRest);
        const to = next.clone().sub(head).normalize();
        const delta = new THREE.Quaternion().setFromUnitVectors(from, to);
        const world = delta.multiply(worldRest);
        c.bone.quaternion.copy(_q.invert().multiply(world));
        c.bone.updateMatrixWorld(true);
      }
    }
  }
  _resetSprings() {
    for (const s of this.springs) for (const c of s.chain) {
      c.bone.quaternion.copy(c.restLocal); c.bone.updateMatrixWorld(true);
      c.child.getWorldPosition(c.tail); c.prev.copy(c.tail);
    }
  }

  // ---------------------------------------------------------------- per frame
  update(dt) {
    dt = Math.min(dt, 0.1);
    this.mixer.update(dt);
    // clip events (hop landing, stop)
    if (this.action && this.clipName) {
      const dur = this.action.getClip().duration;
      const t = (this.action.time % dur) / dur;
      for (const ev of this.def.clipEvents[this.clipName] || []) {
        if ((this._lastClipT < ev.t && t >= ev.t)) this.boing(ev.boing);
      }
      this._lastClipT = t;
    }
    // eyes
    for (const side of ['leftEye', 'rightEye']) {
      const b = this.bones[side]; if (!b) continue;
      if (!b.userData.rest) b.userData.rest = b.quaternion.clone();
      b.quaternion.copy(b.userData.rest);
      if (this.lookTarget) {
        b.parent.updateMatrixWorld(true);
        const p = b.getWorldPosition(_v); const dir = _v2.copy(this.lookTarget).sub(p);
        const head = this.bones.head; head.getWorldQuaternion(_q);
        dir.applyQuaternion(_q.invert()).normalize();
        const yaw = THREE.MathUtils.clamp(Math.atan2(dir.x, dir.z), -0.26, 0.26), pitch = THREE.MathUtils.clamp(Math.asin(dir.y) - 0.05, -0.2, 0.2);
        // eye bones rest along the eye's own forward; turn about the head's axes
        _q.setFromEuler(new THREE.Euler(-pitch, yaw, 0, 'YXZ'));
        const pr = b.parent.getWorldQuaternion(new THREE.Quaternion());
        const hw = head.getWorldQuaternion(new THREE.Quaternion());
        const local = pr.clone().invert().multiply(hw).multiply(_q).multiply(hw.clone().invert()).multiply(pr);
        b.quaternion.premultiply(local);
      }
    }
    // blink
    if (this.autoBlink) {
      this._blinkT -= dt;
      if (this._blinkT < 0) { this._blinkT = 2.2 + Math.random() * 3.5; this._blinkPhase = 0; }
      if (this._blinkPhase !== undefined) {
        this._blinkPhase += dt / 0.16;
        this._blinkV = this._blinkPhase < 1 ? Math.sin(Math.PI * this._blinkPhase) : 0;
        if (this._blinkPhase >= 1) this._blinkPhase = undefined;
      }
    } else this._blinkV = 0;
    this._applyShapes();
    this.root.updateMatrixWorld(true);
    if (this.jiggle.enabled && this.springs.length) {
      const h = 1 / 60; this._acc = (this._acc || 0) + dt;
      let n = 0; while (this._acc >= h && n < 6) { this._stepSprings(h); this._acc -= h; n++; }
    } else if (this._springsWereOn) this._resetSprings();
    this._springsWereOn = this.jiggle.enabled;
  }
}
