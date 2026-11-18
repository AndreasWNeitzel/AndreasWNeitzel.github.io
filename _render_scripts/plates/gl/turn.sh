#!/bin/bash
# the Gaia turntable in one Blender process, then the composite and the encode
R=/home/aneitzel/projects/AndreasWNeitzel.github.io; P=$R/_local/renders/plates; cd $R
rm -rf $P/gaia $P/gaia_comp; mkdir -p $P/gaia $P/gaia_comp
export CYCLES_DEVICE=GPU
flock _local/renders/gpu.lock uv run --quiet --python 3.11 --with bpy==4.2.0 --with pillow python figures/heroes/blender_gaia.py $P/gaia anim480 32 1920 1080 2>&1 | grep -E 'Traceback|rror:|^wrote' | tail -3
echo RENDERED $(ls $P/gaia | wc -l)
python3 - <<'P'
import sys,glob,os
sys.argv=['x','none']; src=open('_local/renders/plates/gl/comp.py').read().split("tag=sys.argv[1]")[0]; exec(src)
B=bg(1920,1080).convert('RGBA'); B.convert('RGB').save('_local/renders/plates/gl/bg.png')
for f in sorted(glob.glob('_local/renders/plates/gaia/f_*.png')):
    c=B.copy(); c.alpha_composite(Image.open(f).convert('RGBA')); c.convert('RGB').save('_local/renders/plates/gaia_comp/'+os.path.basename(f),compress_level=1)
print('COMPOSITED')
P
cd $P
ffmpeg -y -loglevel error -framerate 30 -start_number 1 -i gaia_comp/f_%04d.png -vf format=yuv420p -c:v libx264 -crf 33 -preset slow -g 480 -movflags +faststart gaia-hd.h264.mp4
ffmpeg -y -loglevel error -framerate 30 -start_number 1 -i gaia_comp/f_%04d.png -vf format=yuv420p -c:v libsvtav1 -crf 46 -preset 5 -g 480 -movflags +faststart gaia-hd.av1.mp4
ls -la gaia-hd.*.mp4; echo TURN_DONE
