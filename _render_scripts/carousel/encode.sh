#!/bin/bash
cd /home/aneitzel/projects/AndreasWNeitzel.github.io/_local/renders/carousel
U="uv run --with numpy --with pillow python"
$U carousel.py prep | tail -5 && $U carousel.py check && rm -rf frames && $U carousel.py frames && $U carousel.py sheet | tail -1 || exit 1
cd frames; N=missions; C=42
while :; do ffmpeg -y -loglevel error -framerate 30 -start_number 0 -i f_%04d.png -vf format=yuv420p -c:v libsvtav1 -crf $C -preset 5 -g 930 -movflags +faststart ../$N.av1.mp4 2>/dev/null
 s=$(stat -c %s ../$N.av1.mp4); [ $s -lt 9000000 ] && break; C=$((C+4)); done
ffmpeg -y -loglevel error -framerate 30 -start_number 0 -i f_%04d.png -vf format=yuv420p -c:v libx264 -crf 28 -preset slow -g 930 -keyint_min 930 -sc_threshold 0 -movflags +faststart ../$N.h264.mp4
python3 -c "from PIL import Image; Image.open('f_0075.png').convert('RGB').save('../$N.poster.webp', quality=80)"
cd ..; echo crf $C; ls -la $N.*; mkdir -p check; rm -f check/*
for x in av1 h264; do echo $x $(ffprobe -v error -count_frames -select_streams v -show_entries stream=codec_name,width,height,nb_read_frames,r_frame_rate -of csv=p=0 $N.$x.mp4)
 ffmpeg -y -loglevel error -i $N.$x.mp4 -vf "select='eq(n,0)+eq(n,1)+eq(n,100)+eq(n,101)+eq(n,929)'" -vsync 0 check/${x}_%d.png
 python3 - check/$x <<'P'
import sys, numpy as np
from PIL import Image
p=sys.argv[1]; g=lambda i: np.asarray(Image.open(f'{p}_{i}.png').convert('RGB'),float)
print('seam 929->0',round(abs(g(5)-g(1)).mean(),3),'step 0->1',round(abs(g(2)-g(1)).mean(),3),'step 100->101',round(abs(g(4)-g(3)).mean(),3))
P
done
