// AvioWeave People: the data side of the humans (sliders, wardrobe, presets, seeded random looks). No three.js here,
// so it runs anywhere (Node tests, workers, servers that store looks).

// ------------------------------------------------------------------------------------------------ sliders
// [name, group, label]. Groups: body (proportions), face, pose (stance and resting expression).
export const HUMAN_SLIDERS = [
  ['body_height', 'body', 'Taller'], ['body_shorter', 'body', 'Shorter'], ['body_leg_length', 'body', 'Leg length'],
  ['body_arm_length', 'body', 'Arm length'], ['body_neck_length', 'body', 'Neck length'], ['body_neck_thickness', 'body', 'Neck thickness'],
  ['body_head_size', 'body', 'Head size'], ['body_hand_size', 'body', 'Hand size'], ['body_foot_size', 'body', 'Foot size'],
  ['body_shoulder_width', 'body', 'Shoulder width'], ['body_waist', 'body', 'Waist'], ['body_hips', 'body', 'Hips'],
  ['body_belly', 'body', 'Belly'], ['body_butt', 'body', 'Seat'], ['body_bust', 'body', 'Bust'], ['body_chest', 'body', 'Chest'],
  ['body_weight', 'body', 'Weight'], ['body_muscle', 'body', 'Muscle'], ['body_masculine', 'body', 'Masculine shape'],
  ['body_feminine', 'body', 'Feminine shape'], ['body_age', 'body', 'Age'],
  ['face_head_width', 'face', 'Head width'], ['face_head_length', 'face', 'Head length'], ['face_jaw_width', 'face', 'Jaw width'],
  ['face_chin_length', 'face', 'Chin length'], ['face_chin_width', 'face', 'Chin width'], ['face_chin_point', 'face', 'Chin point'],
  ['face_cheekbones', 'face', 'Cheekbones'], ['face_cheek_fullness', 'face', 'Cheek fullness'], ['face_eye_size', 'face', 'Eye size'],
  ['face_eye_spacing', 'face', 'Eye spacing'], ['face_eye_tilt', 'face', 'Eye tilt'], ['face_lid_crease', 'face', 'Lid crease'],
  ['face_lid_hood', 'face', 'Lid hood'], ['face_brow_height', 'face', 'Brow height'], ['face_brow_ridge', 'face', 'Brow ridge'],
  ['face_nose_bridge_width', 'face', 'Nose bridge'], ['face_nose_tip_size', 'face', 'Nose tip size'], ['face_nose_tip_up', 'face', 'Nose tip up'],
  ['face_nose_tip_down', 'face', 'Nose tip down'], ['face_nose_width', 'face', 'Nose width'], ['face_nose_length', 'face', 'Nose length'],
  ['face_mouth_width', 'face', 'Mouth width'], ['face_lip_upper', 'face', 'Upper lip'], ['face_lip_lower', 'face', 'Lower lip'],
  ['face_ear_size', 'face', 'Ear size'], ['face_ear_angle', 'face', 'Ear angle'],
  ['body_arm_rest', 'pose', 'Arms down'], ['body_frame_slim', 'body', 'Slim frame'], ['body_neck_short', 'body', 'Short neck'],
  ['body_foot_width', 'body', 'Foot width'], ['body_stature_toon', 'body', 'Cartoon proportions'], ['face_jaw_taper', 'face', 'Jaw taper'],
  ['face_chin_projection', 'face', 'Chin forward'], ['face_mid_projection', 'face', 'Mid-face forward'], ['face_nose_projection', 'face', 'Nose projection'],
  ['face_brow_density', 'face', 'Brow thickness'], ['face_eye_relax', 'face', 'Relaxed lids'], ['face_neck_forward', 'pose', 'Head forward'],
  ['face_lower_compact', 'face', 'Short lower face'], ['face_jaw_round', 'face', 'Round jaw'], ['face_temple_slim', 'face', 'Slim temples'],
  ['face_brow_arch', 'face', 'Brow arch'], ['face_nose_round', 'face', 'Round nose'], ['face_eye_almond', 'face', 'Almond eyes'],
  ['face_mouth_compact', 'face', 'Small mouth'], ['body_pelvis_slim', 'body', 'Slim pelvis'], ['body_calf_slim', 'body', 'Slim calves'],
  ['body_neck_slim', 'body', 'Slim neck'], ['body_upperarm_slim', 'body', 'Slim upper arms'], ['body_stance_narrow', 'pose', 'Feet together'],
  ['face_brow_bold', 'face', 'Bold brows'], ['face_iris_size', 'face', 'Iris size'],
  ['face_jaw_slim', 'face', 'Heart-shaped jaw'], ['body_arm_thick', 'body', 'Arm thickness'], ['body_leg_thick', 'body', 'Leg thickness'],
  ['body_shoulder_slope', 'body', 'Sloped shoulders'], ['body_posture_s', 'pose', 'S-curve posture'], ['face_smile_ready', 'pose', 'Gentle smile'],
  ['face_eye_open', 'face', 'Open eyes'], ['face_nostril_soft', 'face', 'Soft nostrils'], ['face_nose_soft', 'face', 'Soft nose'],
  ['face_lash_bold', 'face', 'Bold lashes'],
].map(([name, group, label]) => ({ name, group, label }));
// body_hand_relax (the 84th key in the files) is baked into the base mesh in 0.2.0: its morph normals shaded the
// curled fingers with gray blotches in real time. A later rig poses the fingers with bones instead.
export const SLIDER_NAMES = HUMAN_SLIDERS.map((s) => s.name);
export const SLIDER_GROUPS = { body: 'Body', face: 'Face', pose: 'Pose and expression' };

/** For the soft-tissue pass (jiggle): sliders that add fat/soft tissue vs ones that set muscle or frame. */
export const SOFT_TISSUE_SLIDERS = ['body_weight', 'body_belly', 'body_butt', 'body_bust', 'body_waist', 'body_hips', 'face_cheek_fullness', 'body_age'];
export const FRAME_SLIDERS = ['body_muscle', 'body_chest', 'body_shoulder_width', 'body_shoulder_slope', 'body_arm_thick', 'body_leg_thick',
  'body_masculine', 'body_feminine', 'body_frame_slim', 'body_pelvis_slim', 'body_calf_slim', 'body_upperarm_slim', 'body_neck_thickness', 'body_neck_slim'];

// ------------------------------------------------------------------------------------------------ soft tissue
/**
 * Soft-tissue (jiggle) joints in the human skeleton and how each region reads the sliders. `fat` lists the soft-tissue
 * sliders that make a region softer (weights add up); muscle and frame sliders firm it up (see jiggleParams).
 * limit: largest offset in metres at full softness.
 */
export const JIGGLE_REGIONS = {
  belly: { joints: ['bellyJiggle'], fat: { body_weight: 0.55, body_belly: 0.9, body_waist: 0.25, body_age: 0.2 }, gain: 1.5, limit: 0.05 },
  chest: { joints: ['leftChestJiggle', 'rightChestJiggle'], fat: { body_weight: 0.45, body_bust: 0.9, body_age: 0.15 }, gain: 1.1, limit: 0.03 },
  glute: { joints: ['leftGluteJiggle', 'rightGluteJiggle'], fat: { body_weight: 0.5, body_butt: 0.8, body_hips: 0.35, body_age: 0.1 }, gain: 1.0, limit: 0.03 },
  thigh: { joints: ['leftThighJiggle', 'rightThighJiggle'], fat: { body_weight: 0.6, body_hips: 0.25, body_butt: 0.15, body_age: 0.1 }, gain: 0.6, limit: 0.02 },
  upperArm: { joints: ['leftUpperArmJiggle', 'rightUpperArmJiggle'], fat: { body_weight: 0.6, body_age: 0.25 }, gain: 0.55, limit: 0.015 },
};
// how much each frame slider firms the tissue (body_muscle counts most)
const FIRM = { body_muscle: 0.8, body_arm_thick: 0.08, body_leg_thick: 0.08, body_chest: 0.06, body_frame_slim: 0.1, body_masculine: 0.05 };

/**
 * Spring parameters per soft-tissue region for a slider state (pure: same sliders and outfit = same numbers).
 * softness = (0.1 + fat) * (1 - firmness): a heavy belly wobbles slowly and far, a muscular body stays firm.
 * Returns { region: { softness, freq (Hz), damping (ratio), gain, limit (m) } }. Garments that hold tissue in
 * (the vest over chest and belly, a belt over the belly) lower the limit and the gain.
 */
export function jiggleParams(sliders = {}, outfit = {}, strength = 1) {
  const s = (k) => Math.max(0, Math.min(1, +sliders[k] || 0));
  let firm = 0; for (const [k, w] of Object.entries(FIRM)) firm += w * s(k);
  firm = Math.min(0.9, firm);
  const vest = !!outfit?.vest, belt = !!outfit?.belt;
  const out = {};
  for (const [region, r] of Object.entries(JIGGLE_REGIONS)) {
    let fat = 0; for (const [k, w] of Object.entries(r.fat)) fat += w * s(k);
    const softness = Math.min(1.4, (0.1 + fat) * (1 - firm));
    const t = Math.min(1, softness);
    let limit = r.limit * Math.max(0.15, t), gain = r.gain * softness * Math.max(0, +strength || 0);
    if (vest && (region === 'belly' || region === 'chest')) { limit *= 0.55; gain *= 0.7; }
    if (belt && region === 'belly') { limit *= 0.85; gain *= 0.9; }
    out[region] = { softness, freq: 7.5 + (2.4 - 7.5) * t, damping: 0.6 + (0.14 - 0.6) * t, gain, limit };
  }
  return out;
}

// ------------------------------------------------------------------------------------------------ wardrobe
// Every item fits either preset. `node` is the mesh in the GLB; `color` names the material a color picker tints.
export const WARDROBE_SLOTS = {
  top: { label: 'Top', required: true }, bottom: { label: 'Trousers', required: true }, vest: { label: 'Vest' },
  tie: { label: 'Tie' }, shoulders: { label: 'Shoulder boards' }, belt: { label: 'Belt' }, shoes: { label: 'Shoes', required: true },
  headwear: { label: 'Headset' },
};
export const WARDROBE = {
  shirt_white: { slot: 'top', label: 'Short-sleeve shirt', node: 'shirt_short_sleeve_white', color: 'Pilot_Shirt', default: '#f5f2f0', layer: 1 },
  polo_navy: { slot: 'top', label: 'Polo shirt', node: 'polo_navy', color: 'Crew_Polo', default: '#152a4c', layer: 1 },
  trousers_slim: { slot: 'bottom', label: 'Slim trousers', node: 'trousers_navy', color: 'Pilot_Uniform', default: '#202a42', layer: 1 },
  trousers_cargo: { slot: 'bottom', label: 'Cargo trousers', node: 'trousers_cargo_navy', color: 'Crew_Uniform', default: '#24304a', layer: 1 },
  vest_hivis: { slot: 'vest', label: 'Safety vest', node: 'vest_hivis', color: 'Crew_YellowMesh', default: '#f2f128', layer: 4 },
  tie_navy: { slot: 'tie', label: 'Tie', node: 'tie_navy', color: 'Pilot_Tie', default: '#172745', layer: 3 },
  epaulettes: { slot: 'shoulders', label: 'Shoulder boards', node: 'epaulettes_captain', layer: 4 },
  belt_dress: { slot: 'belt', label: 'Dress belt', node: 'belt_dress', layer: 3 },
  belt_work: { slot: 'belt', label: 'Work belt', node: 'belt_work', layer: 3 },
  shoes_black: { slot: 'shoes', label: 'Dress shoes', node: 'shoes_black', layer: 0 },
  boots_work: { slot: 'shoes', label: 'Work boots', node: 'boots_work', layer: 0 },
  headset: { slot: 'headwear', label: 'Headset', node: 'headset_boom', layer: 2 },
};
export const HAIR_STYLES = { bun_low: { label: 'Low bun', node: 'hair_bun_low' }, short_curly: { label: 'Short curls, faded sides', node: 'hair_short_curly' }, none: { label: 'Bald', node: null } };
export const BEARDS = { full_short: { label: 'Short full beard', node: 'beard_full_short' }, none: { label: 'None', node: null } };
// garments that hide the body skin they cover (bit order of the cover mask in the GLB)
export const COVERING = ['shirt_short_sleeve_white', 'polo_navy', 'trousers_navy', 'trousers_cargo_navy', 'vest_hivis', 'shoes_black', 'boots_work'];
// small push along the normal per layer (metres) so stacked garments don't z-fight or cross
export const LAYER_INFLATE = [0, 0.0012, 0.0028, 0.0045, 0.0065];

// ------------------------------------------------------------------------------------------------ colors
/** A curated skin-tone range, light to deep (index 0..1 via setSkinTone(number)). */
export const SKIN_TONES = ['#f6dcc8', '#efc9ab', '#e3b08c', '#d99469', '#c58357', '#ad6c46', '#945036', '#7a4129', '#5e321f', '#432417'];
export const EYE_COLORS = { 'dark brown': '#3b2016', brown: '#68351f', hazel: '#8a6534', amber: '#a8742a', green: '#4f7a45', blue: '#4a78b0', gray: '#7d8a95' };
export const HAIR_COLORS = { black: '#1c1516', 'dark brown': '#301c17', brown: '#5a3a26', auburn: '#7a3420', red: '#a8482a', blonde: '#c9a46a', 'light blonde': '#e2cc95', gray: '#9a958f', white: '#e6e2dc' };
const CLOTH_COLORS = {
  top: ['#f5f2f0', '#152a4c', '#dfe7ef', '#2b3a2f', '#7a1f2b', '#3d4a5c', '#e8e0cc'],
  bottom: ['#202a42', '#24304a', '#2d2f33', '#4a4f3a', '#5b4a36', '#1d1e22'],
  vest: ['#f2f128', '#ff8a1a', '#c8f23a'],
  tie: ['#172745', '#7a1f2b', '#1d1e22', '#2f4f3a'],
};

// ------------------------------------------------------------------------------------------------ presets
// The r5F recipes (captain.json / crew.json of the source pass); body_hand_relax is ignored (baked, see above).
const PILOT_SLIDERS = { body_shorter: 0.85, body_leg_length: 0.99, body_arm_length: 0.4, body_head_size: 0.98, body_hand_size: 0.98, body_foot_size: 0.18, body_shoulder_width: 0.45, body_waist: 0.04, body_hips: 0.6, body_butt: 0.35, body_bust: 0.195, body_feminine: 1, face_head_width: 0.11, face_chin_point: 0.4, face_cheekbones: 0.19, face_cheek_fullness: 0.55, face_eye_size: 0.95, face_eye_spacing: 0.03, face_eye_tilt: 0.35, face_brow_height: 0.3, face_nose_tip_size: 0.5, face_nose_width: 0.55, face_lip_upper: 0.91, face_lip_lower: 0.72, body_arm_rest: 0.7, body_frame_slim: 0.99, body_neck_short: 0.5, body_foot_width: 0.08, body_stature_toon: 1, face_jaw_taper: 0.9, face_chin_projection: 0.09, face_mid_projection: 0.3, face_nose_projection: 0.35, face_brow_density: 0.61, face_neck_forward: 0.43, face_lower_compact: 0.55, face_jaw_round: 0.3, face_temple_slim: 0.1, face_brow_arch: 0.33, face_nose_round: 0.7, face_eye_almond: 0.48, face_mouth_compact: 1, body_pelvis_slim: 0.03, body_calf_slim: 0.29, body_stance_narrow: 0.83, body_hand_relax: 1, face_brow_bold: 1, face_iris_size: 0.8, face_eye_open: 1, face_nostril_soft: 1, face_lash_bold: 1, face_smile_ready: 1, face_jaw_slim: 1, face_nose_soft: 1, body_posture_s: 1, body_arm_thick: 0.7 };
const WORKER_SLIDERS = { body_height: 0.1, body_leg_length: 0.8, body_arm_length: 0.65, body_neck_thickness: 1, body_head_size: 0.75, body_hand_size: 1, body_foot_size: 0.46, body_shoulder_width: 0.55, body_hips: 0.3, body_belly: 0.5, body_butt: 0.2, body_chest: 1, body_weight: 0.08, body_muscle: 0.6, body_masculine: 0.86, face_head_length: 0.71, face_jaw_width: 0.06, face_cheekbones: 0.3, face_cheek_fullness: 0.07, face_eye_size: 0.56, face_eye_spacing: 0.19, face_lid_hood: 0.2, face_brow_height: 0.19, face_brow_ridge: 0.63, face_nose_bridge_width: 0.58, face_nose_tip_size: 0.8, face_nose_width: 0.9, face_mouth_width: 0.26, face_lip_upper: 0.98, face_lip_lower: 0.94, face_ear_size: 0.71, face_ear_angle: 0.15, body_arm_rest: 0.58, body_neck_short: 0.91, body_foot_width: 0.66, body_stature_toon: 0.94, face_jaw_taper: 0.68, face_chin_projection: 0.47, face_mid_projection: 0.92, face_nose_projection: 0.37, face_brow_density: 1, face_eye_relax: 0.25, face_neck_forward: 0.77, face_lower_compact: 0.17, face_jaw_round: 0.08, face_temple_slim: 0.93, face_brow_arch: 0.42, face_nose_round: 0.71, face_eye_almond: 0.28, face_mouth_compact: 0.11, body_pelvis_slim: 0.1, body_calf_slim: 0.22, body_upperarm_slim: 0.2, body_hand_relax: 1, face_brow_bold: 0.8, face_iris_size: 0.2, body_arm_thick: 0.8, body_leg_thick: 0.3, body_shoulder_slope: 1, face_eye_open: 0.6, face_nostril_soft: 0.6, face_lash_bold: 0.3, face_nose_soft: 0.7, body_posture_s: 0.7 };

export const fullSliders = (part) => Object.fromEntries(SLIDER_NAMES.map((n) => [n, +(part[n] || 0)]));

/** The two designed characters as saved looks (the same format toJSON() returns). */
export const HUMAN_PRESETS = {
  pilot: {
    name: 'Pilot', sliders: fullSliders(PILOT_SLIDERS), bodyType: 1, skin: '#d99469', freckles: 0.87, eyes: '#68351f',
    hair: { style: 'bun_low', color: '#301c17' }, beard: 'none',
    outfit: { top: { item: 'shirt_white', color: '#f5f2f0' }, bottom: { item: 'trousers_slim', color: '#202a42' }, vest: null, tie: { item: 'tie_navy', color: '#172745' }, shoulders: { item: 'epaulettes' }, belt: { item: 'belt_dress' }, shoes: { item: 'shoes_black' }, headwear: { item: 'headset' } },
  },
  worker: {
    name: 'Worker', sliders: fullSliders(WORKER_SLIDERS), bodyType: -1, skin: '#945036', freckles: 0, eyes: '#48261b',
    hair: { style: 'short_curly', color: '#1c1516' }, beard: 'full_short',
    outfit: { top: { item: 'polo_navy', color: '#152a4c' }, bottom: { item: 'trousers_cargo', color: '#24304a' }, vest: { item: 'vest_hivis', color: '#f2f128' }, tie: null, shoulders: null, belt: { item: 'belt_work' }, shoes: { item: 'boots_work' }, headwear: null },
  },
};

// The comparison the demo shows: the same Worker face and clothes (no vest, so the belly shows) on a heavy, soft body
// and on a muscular, lean one. Both walk; the heavy belly wobbles, the muscular body stays firm.
const COMPARE_OUTFIT = { top: { item: 'polo_navy', color: '#2b3a2f' }, bottom: { item: 'trousers_cargo', color: '#24304a' }, vest: null, tie: null, shoulders: null, belt: { item: 'belt_work' }, shoes: { item: 'boots_work' }, headwear: null };
export const COMPARE_LOOKS = {
  heavy: { ...HUMAN_PRESETS.worker, name: 'Heavy', outfit: COMPARE_OUTFIT,
    sliders: fullSliders({ ...WORKER_SLIDERS, body_weight: 1, body_belly: 1, body_waist: 0.7, body_butt: 0.6, body_hips: 0.5, body_muscle: 0, body_chest: 0.3, body_arm_thick: 0.5, face_cheek_fullness: 0.6, body_hand_relax: 0 }) },
  muscular: { ...HUMAN_PRESETS.worker, name: 'Muscular', outfit: COMPARE_OUTFIT,
    sliders: fullSliders({ ...WORKER_SLIDERS, body_weight: 0, body_belly: 0, body_waist: 0, body_butt: 0.15, body_muscle: 1, body_chest: 1, body_shoulder_width: 0.8, body_arm_thick: 1, body_leg_thick: 0.6, body_hand_relax: 0 }) },
};

// Body type: a blend of existing body and face shapes, anchored on the two designed characters (no new morphs).
// -1 = the Worker's masculine shapes, 0 = in between, +1 = the Pilot's feminine shapes.
const BODY_TYPE_KEYS = ['body_bust', 'body_chest', 'body_hips', 'body_shoulder_width', 'body_shoulder_slope', 'body_frame_slim', 'body_neck_thickness',
  'body_waist', 'body_arm_thick', 'body_upperarm_slim', 'face_jaw_width', 'face_jaw_slim', 'face_jaw_taper', 'face_jaw_round', 'face_brow_ridge',
  'face_brow_density', 'face_lash_bold', 'face_lip_upper', 'face_lip_lower', 'face_mouth_compact', 'face_chin_point', 'face_chin_projection',
  'face_cheek_fullness', 'face_temple_slim', 'face_eye_tilt', 'face_nose_width', 'face_nose_bridge_width', 'face_mid_projection'];

/** Slider values for a body type t in [-1, 1] (only the keys the blend owns, plus body_masculine / body_feminine). */
export function bodyTypeSliders(t) {
  t = Math.max(-1, Math.min(1, +t || 0));
  const out = { body_masculine: 0.86 * Math.max(0, -t), body_feminine: Math.max(0, t) };
  const P = HUMAN_PRESETS.pilot.sliders, W = HUMAN_PRESETS.worker.sliders;
  for (const k of BODY_TYPE_KEYS) {
    const mid = (P[k] + W[k]) / 2;
    out[k] = t >= 0 ? mid + (P[k] - mid) * t : mid + (W[k] - mid) * -t;
  }
  return out;
}

// ------------------------------------------------------------------------------------------------ seeded random
/** Seeds: any integer or string (strings are hashed). */
export function seedToInt(seed) {
  if (typeof seed === 'number' && Number.isFinite(seed)) return seed >>> 0;
  let h = 2166136261 >>> 0;
  for (const ch of String(seed)) { h ^= ch.codePointAt(0); h = Math.imul(h, 16777619) >>> 0; }
  return h;
}
/** mulberry32: small, fast, deterministic. Returns () => [0, 1). */
export function mulberry32(seed) {
  let a = seedToInt(seed);
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}
/** The i-th member's seed of a crowd seed (pure arithmetic, independent of how many draws a person uses). */
export function crowdMemberSeed(seed, i) {
  let h = (seedToInt(seed) ^ Math.imul(i + 1, 0x9e3779b1)) >>> 0;
  h = Math.imul(h ^ (h >>> 16), 0x85ebca6b) >>> 0; h = Math.imul(h ^ (h >>> 13), 0xc2b2ae35) >>> 0;
  return (h ^ (h >>> 16)) >>> 0;
}

// random range per slider ([lo, hi]); anything not listed stays at 0. Pose sliders are fixed (see below).
const RANDOM_RANGES = {
  body_leg_length: [0.6, 1], body_arm_length: [0.35, 0.7], body_head_size: [0.72, 1], body_hand_size: [0.85, 1], body_foot_size: [0.1, 0.5],
  body_belly: [0, 0.6], body_butt: [0, 0.45], body_weight: [0, 0.45], body_muscle: [0, 0.6], body_age: [0, 0.5], body_neck_short: [0.4, 0.95],
  body_foot_width: [0, 0.6], body_stature_toon: [0.9, 1], body_calf_slim: [0, 0.35], body_pelvis_slim: [0, 0.2], body_leg_thick: [0, 0.4],
  face_head_width: [0, 0.3], face_head_length: [0, 0.7], face_chin_length: [0, 0.4], face_chin_width: [0, 0.4], face_cheekbones: [0, 0.5],
  face_eye_size: [0.55, 0.95], face_eye_spacing: [0, 0.25], face_lid_crease: [0, 0.4], face_lid_hood: [0, 0.15], face_brow_height: [0.1, 0.4],
  face_nose_tip_size: [0.3, 0.8], face_nose_length: [0, 0.4], face_mouth_width: [0, 0.3], face_ear_size: [0, 0.7], face_ear_angle: [0, 0.3],
  face_nose_projection: [0.2, 0.45], face_eye_relax: [0, 0.2], face_lower_compact: [0.1, 0.6], face_brow_arch: [0.2, 0.5],
  face_nose_round: [0.4, 0.8], face_eye_almond: [0.2, 0.5], face_brow_bold: [0.6, 1], face_iris_size: [0.2, 0.8], face_eye_open: [0.6, 1],
  face_nostril_soft: [0.6, 1], face_nose_soft: [0.6, 1], face_smile_ready: [0, 1],
};

/** A whole random look for a seed (pure data; same seed = same look). */
export function randomLook(seed) {
  const r = mulberry32(seed);
  const pick = (a) => a[Math.floor(r() * a.length)];
  const range = (lo, hi) => lo + (hi - lo) * r();
  const s = Object.fromEntries(SLIDER_NAMES.map((n) => [n, 0]));
  for (const n of SLIDER_NAMES) { const g = RANDOM_RANGES[n]; if (g) s[n] = range(g[0], g[1]); }
  const tall = range(-1, 1);
  if (tall > 0) s.body_height = tall * 0.6; else s.body_shorter = -tall * 0.9;
  const tip = range(-1, 1);
  if (tip > 0.4) s.face_nose_tip_up = (tip - 0.4); else if (tip < -0.4) s.face_nose_tip_down = (-tip - 0.4);
  const bodyType = Math.round(range(-1, 1) * 100) / 100;
  Object.assign(s, bodyTypeSliders(bodyType));
  // pose: the shared A-pose with relaxed hands
  Object.assign(s, { body_arm_rest: range(0.58, 0.7), body_posture_s: range(0.6, 1), face_neck_forward: range(0.4, 0.75),
    body_stance_narrow: bodyType > 0 ? 0.8 * bodyType : 0 });
  for (const k of SLIDER_NAMES) s[k] = Math.round(s[k] * 1000) / 1000;
  const fem = bodyType > 0;
  const hairStyle = r() < 0.12 ? 'none' : (r() < (fem ? 0.7 : 0.3) ? 'bun_low' : 'short_curly');
  const beard = !fem && r() < 0.5 ? 'full_short' : 'none';
  const skinT = r();
  const skin = toneAt(skinT);
  const top = r() < 0.5 ? 'shirt_white' : 'polo_navy';
  const bottom = r() < 0.5 ? 'trousers_slim' : 'trousers_cargo';
  const colorFor = (slot, def) => (r() < 0.55 ? def : pick(CLOTH_COLORS[slot]));
  const outfit = {
    top: { item: top, color: colorFor('top', WARDROBE[top].default) },
    bottom: { item: bottom, color: colorFor('bottom', WARDROBE[bottom].default) },
    vest: r() < 0.35 ? { item: 'vest_hivis', color: colorFor('vest', '#f2f128') } : null,
    tie: top === 'shirt_white' && r() < 0.45 ? { item: 'tie_navy', color: colorFor('tie', '#172745') } : null,
    shoulders: null,
    belt: r() < 0.8 ? { item: bottom === 'trousers_slim' ? 'belt_dress' : 'belt_work' } : null,
    shoes: { item: r() < 0.5 ? 'shoes_black' : 'boots_work' },
    headwear: r() < 0.3 ? { item: 'headset' } : null,
  };
  if (top === 'shirt_white' && !outfit.vest && r() < 0.3) outfit.shoulders = { item: 'epaulettes' };
  const greyChance = s.body_age > 0.4 ? 0.5 : 0.04;
  const hairColor = r() < greyChance ? pick([HAIR_COLORS.gray, HAIR_COLORS.white]) : pick(Object.values(HAIR_COLORS).slice(0, 7));
  return {
    name: 'Random', seed: typeof seed === 'string' ? seed : seedToInt(seed), sliders: s, bodyType, skin,
    freckles: skinT < 0.45 && r() < 0.35 ? Math.round(range(0.3, 1) * 100) / 100 : 0,
    eyes: pick(Object.values(EYE_COLORS)), hair: { style: hairStyle, color: hairColor }, beard, outfit,
  };
}

/** A color along SKIN_TONES for t in 0..1 (sRGB hex, blended in sRGB). */
export function toneAt(t) {
  t = Math.max(0, Math.min(1, +t || 0)) * (SKIN_TONES.length - 1);
  const i = Math.min(SKIN_TONES.length - 2, Math.floor(t)), f = t - i;
  const rgb = (h) => [1, 3, 5].map((k) => parseInt(h.slice(k, k + 2), 16));
  const A = rgb(SKIN_TONES[i]), B = rgb(SKIN_TONES[i + 1]);
  return '#' + A.map((x, k) => Math.round(x + (B[k] - x) * f).toString(16).padStart(2, '0')).join('');
}
