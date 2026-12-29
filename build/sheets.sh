#!/bin/bash
# Expression/eye proof sheets for a GLB. usage: build/sheets.sh <glb> <tag>
set -euo pipefail
cd "$(dirname "$0")/.."
GLB=$1; TAG=$2; O=.tmp/shots/$TAG; mkdir -p $O
python3 - "$GLB" "$O" <<'EOF'
import json, sys
glb, o = sys.argv[1], sys.argv[2]
rel = '../' + glb
jobs = []
for nm, m in [("neutral", ""), ("happy", "happy:1"), ("surprised", "surprised:1"), ("sad", "sad:1"), ("curious", "curious:1"), ("blink", "blink:1"),
              ("A", "A:1"), ("O", "O:1"), ("MBP", "MBP:1"), ("jawOpen", "jawOpen:1"), ("lookIn", "eyeLookInRight:1,eyeLookInLeft:1"),
              ("lookUpOut", "eyeLookOutLeft:1,eyeLookUpLeft:1,eyeLookOutRight:1,eyeLookUpRight:1")]:
    jobs.append({"q": f"glb={rel}&view=front&span=0.36&cx=0&cy=0.69&morph={m}", "out": f"{o}/{nm}.png", "w": 600, "h": 600})
jobs.append({"q": f"glb={rel}&view=front&span=0.2&cx=0.1&cy=0.72&morph=blink:1", "out": f"{o}/blink-eye.png", "w": 700, "h": 700})
jobs.append({"q": f"glb={rel}&view=front&span=0.09&cx=0&cy=0.63", "out": f"{o}/mouth.png", "w": 700, "h": 700})
json.dump(jobs, open(f"{o}/jobs.json", "w"))
EOF
NODE_PATH=/home/ai/dev/anywhere-store/node_modules timeout 300 node test/shots.mjs http://127.0.0.1:18931 $O/jobs.json | grep -v "^shot" || true
python3 build/compose.py $O/sheet1.jpg "expressions ($TAG)" $O/neutral.png $O/happy.png $O/surprised.png $O/sad.png $O/curious.png $O/blink.png --h 420
python3 build/compose.py $O/sheet2.jpg "speech + eyes ($TAG)" $O/A.png $O/O.png $O/MBP.png $O/jawOpen.png $O/lookIn.png $O/lookUpOut.png --h 420
python3 build/compose.py $O/sheet3.jpg "blink eye + closed mouth ($TAG)" $O/blink-eye.png $O/mouth.png --h 500
