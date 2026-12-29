#!/bin/bash
# Full build: Astra base -> stages A-D -> high/medium/low GLBs in dist/ (post-processed). Every Blender call is short
# and runs under the shared lock (build/bl.sh).
set -euo pipefail
cd "$(dirname "$0")/.."
build/quick.sh a && build/quick.sh b && build/quick.sh c && build/quick.sh d
mkdir -p dist
python3 build/post.py .tmp/stageD.glb dist/academy-alien.glb --lod high
for L in medium low; do
  timeout 300 build/bl.sh .tmp/stageD.blend --python build/export_glb.py -- "$PWD/.tmp/stageD-$L.glb" $L --anim > .tmp/ex-$L.log 2>&1
  grep -q EXPORTED .tmp/ex-$L.log || { tail -20 .tmp/ex-$L.log; exit 1; }
  python3 build/post.py .tmp/stageD-$L.glb dist/academy-alien-$L.glb --lod $L
done
ls -la dist
