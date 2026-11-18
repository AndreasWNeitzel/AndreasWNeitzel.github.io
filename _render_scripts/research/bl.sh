#!/bin/bash
# one Blender run of the research loop through the GPU lock
R=/home/aneitzel/projects/AndreasWNeitzel.github.io
cd $R; export CYCLES_DEVICE=GPU
while :; do a=$(free -m | awk '/^Mem:/{print $7}'); [ "$a" -ge 2560 ] && break; sleep 5; done
exec flock $R/_local/renders/gpu.lock uv run --quiet --python 3.11 --with bpy==4.2.0 python figures/heroes/blender_research.py "$@"
