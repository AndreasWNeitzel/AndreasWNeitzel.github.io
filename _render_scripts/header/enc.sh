#!/bin/bash
# usage: enc.sh DIR NAME POSTERFRAME; DIR/frames -> DIR/NAME.av1.mp4, .h264.mp4, .poster.webp; prints sizes and first/last frame black check
cd "$1/frames"; N=$2; n=$(ls f_*.png | wc -l)
ffmpeg -y -loglevel error -framerate 30 -start_number 0 -i f_%04d.png -vf format=yuv420p -c:v libsvtav1 -crf 40 -preset 5 -g $n -movflags +faststart ../$N.av1.mp4 2>/dev/null
ffmpeg -y -loglevel error -framerate 30 -start_number 0 -i f_%04d.png -vf format=yuv420p -c:v libx264 -crf 26 -preset slow -g $n -keyint_min $n -sc_threshold 0 -movflags +faststart ../$N.h264.mp4
python3 -c "from PIL import Image; Image.open('f_%04d.png' % $3).convert('RGB').save('../$N.poster.webp', quality=82)"
cd ..; ls -la $N.*; for x in av1 h264; do echo $x $(ffprobe -v error -count_frames -select_streams v -show_entries stream=codec_name,width,height,nb_read_frames,r_frame_rate -of csv=p=0 $N.$x.mp4); done
python3 -c "
from PIL import Image; import numpy as np
for i in (0, $n - 1): a=np.asarray(Image.open('frames/f_%04d.png' % i)).astype(int); print('frame', i, 'max value', a.max(), '(black)' if a.max() <= 2 else '')"
