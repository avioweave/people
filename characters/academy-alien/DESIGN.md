# Saucer Academy alien: design notes

Measured from Lewis's A-pose and head sheets (look-only; 1046 px per metre on the 1024×1536 A-pose sheets, ground at
y 1331 px) and from Astra 6.3's base mesh, which Lewis chose as the starting point.

## Look

- Chibi, about 2.5 heads tall: head top 0.914 m, antenna balls to 1.02 m; round head 0.49 m wide.
- Mint/lime soft skin (#9ee18b), lighter yellow-green inner ears, rosy cheek blush (blush is the alpha of the face
  texture so it can be recoloured).
- Two antennae: curved stalks with ball tips, leaning out from the top of the head.
- Big glossy dark-blue eyes with large white catchlights, black lash line, thin dark arched brows.
- Pointed, elf-like ears that sweep out and slightly back.
- Every sheet shows a wide open smile with a tongue. The **rest face is neutral with the mouth closed**; that smile is
  the `happy` shape (Astra's sculpt).
- Navy jumpsuit (#1d2c4e) with orange trim (#ff9a11): collar ring, chest ring emblem, curved front piping, belt with a
  round gold buckle, cuff rings at the wrists, rings at knee height above navy boots. Back: plain suit and the belt.
- Hands: green, **thumb + three fingers** in every sheet; the rig keeps that count (index, middle, little).
- Friendly cartoon: soft and appealing, never creepy. Toon-bouncy antennae, but never limp or detached-looking.

## Landmarks used for joints (metres, glTF axes)

| Joint | Position |
| --- | --- |
| hips | (0, 0.215, 0) |
| upper legs | (±0.087, 0.235, 0) → knees (±0.095, 0.135) → ankles (±0.105, 0.052) |
| shoulders / upper arms | (±0.10, 0.442) → elbows (±0.181, 0.379) → wrists (±0.262, 0.316) |
| neck / head | 0.45 / 0.50; jaw pivot (0, 0.655, 0.02) |
| eyes | (±0.0745, 0.7075, 0.1507) (eyeball sphere centre, radius 86.8 mm; v0.1.1) |
| antenna stalks | (±0.059, 0.876) → (±0.144, 1.023); ball centre (±0.18, 1.00) |
| mouth line | y 0.630, half-width 0.046 |

## Decisions

- Base: Astra 6.3's mesh (Lewis's pick) over my earlier parametric body; my hands, eyes and head topology replaced
  Astra's mitten palms, fixed lens and sculpted-in smile.
- Joined the duplicate `Milk tooth` / `Tongue` objects: they are mirrored halves, not leftovers.
- No ring finger, no distal finger bones (VRM optional bones); no upper chest (the torso is short).
- Spring solver: the GLB carries standard `VRMC_springBone`; the demo runs its own small solver with tunable jiggle.
  Antenna gravity is kept low so three-vrm (Rig Studio) shows the same upright curve.
