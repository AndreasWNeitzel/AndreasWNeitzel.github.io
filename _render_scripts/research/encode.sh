#!/bin/bash
# joins the segments in order, encodes AV1 and H.264 at 1920 wide, poster, seam check at full size
cd /home/aneitzel/projects/AndreasWNeitzel.github.io/_local/renders/research
rm -rf full/all; mkdir -p full/all
for s in star sats lc psd gaia xp janus fold mw; do for f in full/$s/f_*.png; do ln -sf ../$s/$(basename $f) full/all/; done; done
n=$(ls full/all/f_*.png | wc -l); echo frames $n
[ "$n" -eq 1756 ] || { echo INCOMPLETE; exit 1; }
cp -L full/all/f_01755.png full/check_last.png; rm full/all/f_01755.png
python3 - <<'P'
import numpy as np
from PIL import Image
L=lambda f:np.asarray(Image.open(f).convert('RGB'),float)
a,b,c,d=L('full/all/f_00000.png'),L('full/all/f_00001.png'),L('full/all/f_01754.png'),L('full/check_last.png')
print('seam frame N vs 0 %.4f; 0 to 1 %.4f; 1754 to 0 %.4f; 1754 to N %.4f'%(abs(d-a).mean(),abs(b-a).mean(),abs(c-a).mean(),abs(c-d).mean()))
P
CRF=${1:-38}
ffmpeg -y -loglevel error -framerate 30 -i full/all/f_%05d.png -frames:v 1755 -vf format=yuv420p -c:v libsvtav1 -crf $CRF -preset 4 -g 240 -svtav1-params tune=0 -movflags +faststart research.av1.mp4
ffmpeg -y -loglevel error -framerate 30 -i full/all/f_%05d.png -frames:v 1755 -vf format=yuv420p -c:v libx264 -crf ${2:-27} -preset slow -g 240 -movflags +faststart research.h264.mp4
ls -la research.av1.mp4 research.h264.mp4
for x in av1 h264; do ffprobe -v error -count_frames -select_streams v -show_entries stream=codec_name,width,height,nb_read_frames,r_frame_rate -show_entries format=duration -of csv=p=0 research.$x.mp4; done
echo ENCODED
