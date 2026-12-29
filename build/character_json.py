"""Write characters/academy-alien/character.json from the built GLB (system Python).
Bone map (VRM 1.0 -> Mixamo / UE5 / Unity / Rigify), shape-key list, colours, anchors, clips, LODs and springs.
usage: python3 build/character_json.py
"""
import json, os, sys, hashlib
HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(HERE, "lib"))
from gltf import read_glb

MAPS = json.load(open(os.path.expanduser("~/dev/character-toolkit/rigging/standards/name_maps.json")))["maps"]
RIGIFY = {"hips": "torso", "spine": "spine_fk.001", "chest": "spine_fk.002", "neck": "neck", "head": "head", "jaw": "jaw_master",
          "leftEye": "eye.L", "rightEye": "eye.R"}
for s, S in (("left", "L"), ("right", "R")):
    RIGIFY.update({s + "Shoulder": "shoulder." + S, s + "UpperArm": "upper_arm_fk." + S, s + "LowerArm": "forearm_fk." + S, s + "Hand": "hand_fk." + S,
                   s + "UpperLeg": "thigh_fk." + S, s + "LowerLeg": "shin_fk." + S, s + "Foot": "foot_fk." + S, s + "Toes": "toe_fk." + S,
                   s + "ThumbMetacarpal": "thumb.01." + S, s + "ThumbProximal": "thumb.02." + S,
                   s + "IndexProximal": "f_index.01." + S, s + "IndexIntermediate": "f_index.02." + S,
                   s + "MiddleProximal": "f_middle.01." + S, s + "MiddleIntermediate": "f_middle.02." + S,
                   s + "LittleProximal": "f_pinky.01." + S, s + "LittleIntermediate": "f_pinky.02." + S})

dist = os.path.join(REPO, "dist")
j, _ = read_glb(os.path.join(dist, "academy-alien.glb"))
bones = sorted({j["nodes"][i]["name"] for sk in j["skins"] for i in sk["joints"]})
ex = j["asset"]["extras"]["academyAlien"]
head = next(m for m in j["meshes"] if m["name"] == "Head")
keys = head.get("extras", {}).get("targetNames", [])
humanoid = [b for b in bones if b in MAPS["mixamo"] or b == "jaw"]
extra = [b for b in bones if b not in humanoid]
bonemap = {b: {"mixamo": MAPS["mixamo"].get(b), "ue5": MAPS["ue5"].get(b), "unity": MAPS["unity"].get(b), "rigify": RIGIFY.get(b)} for b in humanoid}

lods = {}
for lod, fn in (("high", "academy-alien.glb"), ("medium", "academy-alien-medium.glb"), ("low", "academy-alien-low.glb")):
    p = os.path.join(dist, fn)
    jj, _ = read_glb(p)
    tris = sum(jj["accessors"][pr["indices"]]["count"] // 3 for m in jj["meshes"] for pr in m["primitives"])
    lods[lod] = {"file": "dist/" + fn, "bytes": os.path.getsize(p), "triangles": tris,
                 "sha256": hashlib.sha256(open(p, "rb").read()).hexdigest()}

springs = json.load(open(os.path.join(REPO, "characters", "academy-alien", "springs.json")))
clips = {a["name"]: None for a in j.get("animations", [])}
cj = json.load(open(os.path.join(REPO, ".tmp", "clips.json")))
for k in clips:
    clips[k] = cj.get(k)

doc = {
    "$schema": "avioweave-people/character@1",
    "id": "academy-alien",
    "name": "Saucer Academy alien",
    "note": "Made-up fun: a friendly cartoon alien pilot for the Ground School saucer courses. Not a real species or person.",
    "units": "metres, glTF axes (+Y up, +Z forward = the character faces +Z, +X = the character's left)",
    "heightM": 1.023,
    "headTopM": 0.914,
    "restPose": "A-pose, neutral closed mouth",
    "lods": lods,
    "skeleton": {
        "standard": "VRM 1.0 humanoid names (bones named exactly as the VRM humanoid keys)",
        "maxInfluences": 4,
        "fingers": "thumb + 3 fingers per hand (index, middle, little); no ring finger, no distal bones (two segments per finger)",
        "boneCount": len(bones),
        "humanoid": humanoid,
        "extra": extra,
        "map": bonemap,
        "missingVrmOptional": ["upperChest", "*Distal", "*Ring*"],
    },
    "shapeKeys": {
        "meshes": [m["name"] for m in j["meshes"] if m.get("extras", {}).get("targetNames")],
        "count": len(keys),
        "arkit52": keys[:52], "speech": [k for k in keys if k in ("REST", "MBP", "A", "E", "O", "OO", "FV", "TH", "L", "SSH", "R", "W")],
        "expressions": [k for k in keys if k in ("happy", "surprised", "curious", "sad", "blink")],
        "all": keys,
        "notes": {"happy": "Astra's sculpted open smile (the original reference smile) as a blend from the closed rest face",
                  "eyes": "eyeLook* shapes slide the iris on the lens; the leftEye/rightEye bones also aim the eyes (Character.lookAt)"},
    },
    "colors": {"skin": "#9ee18b", "innerEar": "#c6df66", "suit": "#1d2c4e", "trim": "#ff9a11", "boot": "#253454", "blush": "#ff7c6d",
               "materials": {"skin": ["SA_Skin", "SA_SkinFace"], "innerEar": ["SA_InnerEar"], "suit": ["SA_Suit"], "trim": ["SA_Trim", "SA_Gold"],
                             "boot": ["SA_Boot", "SA_Sole"], "blush": "alpha of the SA_SkinFace base-colour texture"}},
    "outfit": {"pieces": ["Jumpsuit", "Belt", "Collar", "Cuffs", "KneeRings", "Boots", "Emblem"], "body": "Body (green, under the suit)",
               "rule": "every piece is its own skinned mesh on the same skeleton; hide or swap pieces freely"},
    "anchors": {"seat": "seat contact under the hips; the sit clip puts it at the model origin, so parent the root to a vehicle seatMount",
                "handSocket_L": "left palm, for held props", "handSocket_R": "right palm, for held props",
                "headTop": "top of the head (name tags, hats)", "lookTarget": "a point in front of the eyes (camera framing)"},
    "anchorNodes": ex.get("anchors"),
    "clips": clips,
    "springs": {"format": "VRMC_springBone 1.0 (in the GLB)", "source": "characters/academy-alien/springs.json", "chains": [s["name"] for s in springs["springs"]]},
    "later": ["Second Life / Bento export (not in v0.1.0)", "ring finger and distal bones if a pipeline needs five-finger hands"],
}
out = os.path.join(REPO, "characters", "academy-alien", "character.json")
json.dump(doc, open(out, "w"), indent=1)
print("wrote", out, len(bones), "bones", len(keys), "keys", {k: v["triangles"] for k, v in lods.items()})
