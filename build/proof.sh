#!/bin/bash
# Proof sheets: reference vs model (front/side/back + head), Astra-before vs after (hands, face), expressions.
# Sheets that contain Lewis's reference images or the Astra base stay private (refs/ is git-ignored).
# usage: build/proof.sh <glb> <tag>
set -euo pipefail
cd "$(dirname "$0")/.."
GLB=$1; TAG=$2; O=refs/proof/$TAG; mkdir -p $O
R=refs/2026-12-28; A=.tmp/astra-web.glb
python3 - "$GLB" "$O" "$A" <<'EOF'
import json, sys
glb, o, a = sys.argv[1:4]
J = []
for v in ("front", "side", "back"):
    J.append({"q": f"glb=../{glb}&view={v}", "out": f"{o}/body-{v}.png", "w": 1024, "h": 1536})
for v in ("headfront", "headside", "headback"):
    J.append({"q": f"glb=../{glb}&view={v}", "out": f"{o}/{v}.png", "w": 1254, "h": 1254})
for nm, g in (("astra", a), ("mine", glb)):
    J.append({"q": f"glb=../{g}&view=front&span=0.2&cx=0.31&cy=0.29", "out": f"{o}/hand-{nm}.png", "w": 600, "h": 600})
    J.append({"q": f"glb=../{g}&view=front&span=0.36&cx=0&cy=0.69", "out": f"{o}/face-{nm}.png", "w": 600, "h": 600})
J.append({"q": f"glb=../{glb}&view=front&span=0.36&cx=0&cy=0.69&morph=happy:1", "out": f"{o}/face-mine-happy.png", "w": 600, "h": 600})
json.dump(J, open(f"{o}/jobs.json", "w"))
EOF
NODE_PATH=/home/ai/dev/anywhere-store/node_modules timeout 300 node test/shots.mjs http://127.0.0.1:18931 $O/jobs.json | grep -v "^shot" || true
python3 build/compose.py $O/compare-body.jpg "reference | model ($TAG)" $R/A-Pose-front.png $O/body-front.png $R/A-Pose-side.png $O/body-side.png $R/A-Pose-back.png $O/body-back.png --h 640
python3 build/compose.py $O/compare-head.jpg "reference | model head ($TAG)" $R/Head-front.png $O/headfront.png $R/Head-side.png $O/headside.png $R/Head-back.png $O/headback.png --h 420
python3 build/compose.py $O/before-after.jpg "Astra base (before) | mine (after): hands, rest face, happy shape" $O/hand-astra.png $O/hand-mine.png $O/face-astra.png $O/face-mine.png $O/face-mine-happy.png --h 400
build/sheets.sh "$GLB" "$TAG" >/dev/null
cp .tmp/shots/$TAG/sheet*.jpg $O/
ls $O/*.jpg
