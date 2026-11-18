#!/bin/bash
# usage: make.sh NAME [POSTERFRAME]; frames, encode, seam check
cd /home/aneitzel/projects/AndreasWNeitzel.github.io/_local/renders/mcard; c=$1; P=${2:-0}; N=mcard-$c
uv run --with numpy --with pillow python mcard.py $c || exit 1
cd $c/frames
ffmpeg -y -loglevel error -framerate 30 -start_number 0 -i f_%04d.png -vf format=yuv420p -c:v libsvtav1 -crf 40 -preset 5 -g 300 -movflags +faststart ../$N.av1.mp4 2>/dev/null
ffmpeg -y -loglevel error -framerate 30 -start_number 0 -i f_%04d.png -vf format=yuv420p -c:v libx264 -crf 26 -preset slow -g 300 -keyint_min 300 -sc_threshold 0 -movflags +faststart ../$N.h264.mp4
python3 -c "from PIL import Image; Image.open('f_%04d.png' % $P).convert('RGB').save('../$N.poster.webp', quality=82)"
cd ..; mkdir -p check; for x in av1 h264; do ffmpeg -y -loglevel error -i $N.$x.mp4 -vf "select='eq(n,0)+eq(n,1)+eq(n,100)+eq(n,101)+eq(n,299)'" -vsync 0 check/${x}_%d.png
 python3 - check/$x $N $x <<'P'
import sys, numpy as np
from PIL import Image
p=sys.argv[1]; g=lambda i: np.asarray(Image.open(f'{p}_{i}.png').convert('RGB'),float)
seam=abs(g(5)-g(1)).mean(); s0=abs(g(2)-g(1)).mean(); s1=abs(g(4)-g(3)).mean(); print(sys.argv[2],sys.argv[3],'seam',round(seam,3),'steps',round(s0,3),round(s1,3),'OK' if seam<2*max(s0,s1) else 'BAD')
P
done; ls -la $N.*
