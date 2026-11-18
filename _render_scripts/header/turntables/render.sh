#!/bin/bash
# header turntables, one full turn in 300 frames (every second frame gives the carousel's speed), one Blender process each, gpu.lock per craft
R=/home/aneitzel/projects/AndreasWNeitzel.github.io; M=$R/_local/renders/missions2; T=$R/_local/renders/header/turntables; cd $R
UV="uv run --quiet --python 3.11 --with bpy==4.2.0 --with pillow python"; L=$R/_local/renders/gpu.lock; export CYCLES_DEVICE=GPU
n(){ ls $1 2>/dev/null | wc -l; }
s=$(date +%s); mkdir -p $T/gaia; [ $(n $T/gaia) -ge 300 ] || flock $L $UV figures/heroes/blender_gaia.py $T/gaia anim300 32 1920 1080 > $T/gaia.log 2>&1; echo gaia $(n $T/gaia) $(( $(date +%s) - s )) s
for c in tessb plato; do s=$(date +%s); mkdir -p $T/$c/rgba; [ $(n $T/$c/rgba) -ge 300 ] || flock $L $UV $M/loops/frozen_pt.py loop $c $T/$c --samples 32 --frames 0,299 --w 2560 --h 1067 --work $M > $T/$c.log 2>&1; echo $c $(n $T/$c/rgba) $(( $(date +%s) - s )) s; done
s=$(date +%s); mkdir -p $T/ariel/rgba; [ $(n $T/ariel/rgba) -ge 300 ] || AHL=-0.85,0.15,0.5,0.6,0.95,1.4 AFILM=0.12 AH=4.2,0.45,0.51,0.85 AFL=0.05 KEY=4.0 ARIEL2=1 APHASE=0 flock $L $UV $R/_local/renders/carousel/pa_s23.py loop ariel $T/ariel --samples 32 --frames 0,299 --w 2560 --h 1067 --az 36.7 --el 15.9 --work $M > $T/ariel.log 2>&1; echo ariel $(n $T/ariel/rgba) $(( $(date +%s) - s )) s
mkdir -p $T/kepler; [ $(n $T/kepler) -ge 300 ] || cp $R/_local/renders/kepler0/site/loop2/kepler/wide_*.png $T/kepler/; echo kepler $(n $T/kepler) reused from the pair loop, 300 frames one turn
