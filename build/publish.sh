#!/bin/bash
# Publish a GLB snapshot of academy-alien to Rig Studio with checks (rig-studio/checks@1 via character-toolkit check_rig).
# usage: build/publish.sh <glb> <step> "<label>" "<notes>"
set -euo pipefail
GLB=$(realpath "$1"); STEP=$2; LABEL=$3; NOTES=$4
cd "$(dirname "$0")/.."
python3 - "$GLB" .tmp/checks-$STEP.json <<'EOF'
import sys, json
import os; sys.path.insert(0, os.path.expanduser('~/dev/character-toolkit/rigging'))
import check_rig
r = check_rig.check(sys.argv[1])
json.dump(check_rig.rig_studio_summary(r), open(sys.argv[2], 'w'), indent=1)
print(check_rig.text_report(r, sys.argv[1].split('/')[-1]))
EOF
cd ~/dev/rig-studio
node scripts/publish-snapshot.ts --model academy-alien --glb "$GLB" --step "$STEP" --label "$LABEL" \
  --producer sa-1-e22ab6fa --notes "$NOTES" --checks ~/dev/avioweave-people/.tmp/checks-$STEP.json
