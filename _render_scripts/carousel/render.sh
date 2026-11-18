#!/bin/bash
# one Blender process per craft, each through gpu.lock: Gaia 150 frames, PLATO and Ariel every second frame of their 300
R=/home/aneitzel/projects/AndreasWNeitzel.github.io; M=$R/_local/renders/missions2; C=$R/_local/renders/carousel; cd $R
UV="uv run --quiet --python 3.11 --with bpy==4.2.0 --with pillow python"
s=$(date +%s); mkdir -p $C/gaia
[ $(ls $C/gaia | wc -l) -ge 150 ] || CYCLES_DEVICE=GPU flock $R/_local/renders/gpu.lock $UV figures/heroes/blender_gaia.py $C/gaia anim150 32 1920 1080 > $C/gaia.log 2>&1
echo gaia $(ls $C/gaia | wc -l) $(( $(date +%s) - s )) s; s=$(date +%s)
mkdir -p $C/plato/rgba; [ $(ls $C/plato/rgba | wc -l) -ge 150 ] || STEP=2 CYCLES_DEVICE=GPU flock $R/_local/renders/gpu.lock $UV $M/loops/frozen_pt.py loop plato $C/plato --samples 32 --frames 0,299 --w 1920 --h 800 --work $M > $C/plato.log 2>&1
echo plato $(ls $C/plato/rgba | wc -l) $(( $(date +%s) - s )) s; s=$(date +%s)
mkdir -p $C/ariel/rgba; [ $(ls $C/ariel/rgba | wc -l) -ge 150 ] || AHL=-0.85,0.15,0.5,0.6,0.95,1.4 AFILM=0.12 AH=4.2,0.45,0.51,0.85 AFL=0.05 KEY=4.0 ARIEL2=1 APHASE=0 STEP=2 CYCLES_DEVICE=GPU flock $R/_local/renders/gpu.lock $UV $C/pa_s23.py loop ariel $C/ariel --samples 32 --frames 0,299 --w 1920 --h 800 --az 36.7 --el 15.9 --work $M > $C/ariel.log 2>&1
echo ariel $(ls $C/ariel/rgba | wc -l) $(( $(date +%s) - s )) s
