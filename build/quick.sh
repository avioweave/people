#!/bin/bash
# Quick loop: stage A -> GLB -> proof shots. Usage: build/quick.sh <stage-letter> [jobs.json]
set -euo pipefail
cd "$(dirname "$0")/.."
ASTRA=~/files/private/academy-alien-reference/20261228-astra/Saucer-Academy-Pilot.blend
S=${1:-a}
case $S in
  a) timeout 300 build/bl.sh "$ASTRA" --python build/stage_a.py -- "$PWD/.tmp/stageA.blend" > .tmp/stageA.log 2>&1; grep -q "STAGE A OK" .tmp/stageA.log || { tail -20 .tmp/stageA.log; exit 1; }
     grep -E "^eye|STAGE|Error|Traceback" .tmp/stageA.log || true
     timeout 300 build/bl.sh .tmp/stageA.blend --python build/export_glb.py -- "$PWD/.tmp/stageA.glb" > .tmp/exA.log 2>&1 || { tail -20 .tmp/exA.log; exit 1; } ;;
  b) timeout 300 build/bl.sh .tmp/stageA.blend --python build/stage_b.py -- "$PWD/.tmp/stageB.blend" > .tmp/stageB.log 2>&1; grep -q "STAGE B OK" .tmp/stageB.log || { tail -20 .tmp/stageB.log; exit 1; }
     grep -E "STAGE|Error|Traceback" .tmp/stageB.log || true
     timeout 300 build/bl.sh .tmp/stageB.blend --python build/export_glb.py -- "$PWD/.tmp/stageB.glb" > .tmp/exB.log 2>&1 || { tail -20 .tmp/exB.log; exit 1; } ;;
  c) timeout 400 build/bl.sh .tmp/stageB.blend --python build/stage_c.py -- "$PWD/.tmp/stageC.blend" > .tmp/stageC.log 2>&1; grep -q "STAGE C OK" .tmp/stageC.log || { tail -30 .tmp/stageC.log; exit 1; }
     grep -E "STAGE|Error|Traceback|shapes" .tmp/stageC.log || true
     timeout 300 build/bl.sh .tmp/stageC.blend --python build/export_glb.py -- "$PWD/.tmp/stageC.glb" > .tmp/exC.log 2>&1 || { tail -20 .tmp/exC.log; exit 1; } ;;
  d) timeout 400 build/bl.sh .tmp/stageC.blend --python build/stage_d.py -- "$PWD/.tmp/stageD.blend" > .tmp/stageD.log 2>&1; grep -q "STAGE D OK" .tmp/stageD.log || { tail -30 .tmp/stageD.log; exit 1; }
     grep -E "STAGE|Error|Traceback" .tmp/stageD.log || true
     timeout 300 build/bl.sh .tmp/stageD.blend --python build/export_glb.py -- "$PWD/.tmp/stageD.glb" high --anim > .tmp/exD.log 2>&1 || { tail -20 .tmp/exD.log; exit 1; } ;;
esac
if [ $# -ge 2 ]; then
  NODE_PATH=/home/ai/dev/anywhere-store/node_modules timeout 300 node test/shots.mjs http://127.0.0.1:18931 "$2"
fi
