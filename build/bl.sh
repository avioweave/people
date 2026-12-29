#!/bin/bash
# Every Blender call: one at a time (shared lock), nice 10, 4 threads, background.
exec flock $HOME/.hermes/cache/scratch/blender.lock nice -n 10 $HOME/opt/blender-4.5.17-linux-x64/blender -b -t 4 "$@"
