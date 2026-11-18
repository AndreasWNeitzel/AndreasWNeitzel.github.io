#!/bin/bash
# site encodes of segment 3 (concept B) from the PNG frames in full_b/, matching the other loops in assets/video:
# AV1 (libsvtav1, Main) and H.264 (libx264, High), yuv420p, faststart, one keyframe per loop; posters as webp at the video size
# usage: encode_b.sh AV1_CRF H264_CRF  (raised until each file is under its cap)
set -e; cd "$(dirname "$0")"; mkdir -p site_b; A=${1:-46}; X=${2:-30}
enc() {  # name frames width cap_mb
  n=$1; N=$2; w=$3; cap=$(( $4 * 1000000 )); a=$A; x=$X; vf="scale=$w:-2:flags=lanczos,format=yuv420p"
  while :; do ffmpeg -loglevel error -y -framerate 30 -i full_b/f_%04d.png -frames:v $N -vf "$vf" -c:v libsvtav1 -crf $a -preset 5 -g $N -movflags +faststart site_b/$n.av1.mp4
    [ $(stat -c %s site_b/$n.av1.mp4) -lt $cap ] && break; a=$((a + 2)); [ $a -gt 60 ] && { echo "$n av1 over cap at crf 60"; break; }; done
  while :; do ffmpeg -loglevel error -y -framerate 30 -i full_b/f_%04d.png -frames:v $N -vf "$vf" -c:v libx264 -profile:v high -crf $x -preset slow -g $N -keyint_min $N -sc_threshold 0 -movflags +faststart site_b/$n.h264.mp4
    [ $(stat -c %s site_b/$n.h264.mp4) -lt $cap ] && break; x=$((x + 1)); [ $x -gt 40 ] && { echo "$n h264 over cap at crf 40"; break; }; done
  python3 -c "
from PIL import Image; im=Image.open('full_b/f_0000.png').convert('RGB'); im.resize(($w, round($w*1080/1920)), Image.LANCZOS).save('site_b/$n.poster.webp', quality=82)"
  echo "$n av1 crf $a $(stat -c %s site_b/$n.av1.mp4)  h264 crf $x $(stat -c %s site_b/$n.h264.mp4)  poster $(stat -c %s site_b/$n.poster.webp)"
}
enc seg3b_card 450 1280 4
enc seg3b_header 480 1920 6
ffmpeg -loglevel error -y -framerate 30 -i full_b/f_%04d.png -frames:v 480 -vf format=yuv420p -c:v libx264 -profile:v high -crf 20 -preset slow -movflags +faststart site_b/seg3b_header_preview_1920.mp4
echo "preview $(stat -c %s site_b/seg3b_header_preview_1920.mp4)"
