"""A header segment from one full-frame loop: the picture slides in from the right with an eased stop, holds while its own
animation runs, and slides out to the left with an eased start, as the craft do in segment 1. The film starts and ends on
black; the moving picture's side edges fade to black over FEATHER px so no hard edge crosses the frame.
Usage: slide_seg.py SRC_GLOB OUTDIR IN HOLD OUT [--loop N] [--ping]   source frames index: during the slide in the
first frame stands, then the frames play in order through the hold, and the last stands during the slide out; with --loop N
the source simply keeps running modulo N throughout (for loops that never stop, like the hall)."""
import argparse, glob, math, os
import numpy as np
from PIL import Image
ap = argparse.ArgumentParser(); ap.add_argument('src'); ap.add_argument('out'); ap.add_argument('i', type=int); ap.add_argument('h', type=int); ap.add_argument('o', type=int)
ap.add_argument('--loop', type=int, default=0); ap.add_argument('--travel', type=float, default=1.0); ap.add_argument('--feather', type=int, default=160)
A = ap.parse_args(); fs = sorted(glob.glob(A.src)); W, H = 1920, 1080; N = A.i + A.h + A.o
def ease_out(u): u = min(max(u, 0), 1); return 1 - (1 - u) ** 3
def ease_in(u): u = min(max(u, 0), 1); return u ** 3
fe = np.ones(W, np.float32); r = np.arange(A.feather) / A.feather; fe[:A.feather] = r * r * (3 - 2 * r); fe[-A.feather:] = fe[:A.feather][::-1]
os.makedirs(A.out, exist_ok=True); print('source frames', len(fs), 'segment frames', N)
for f in range(N):
    if A.loop: k = f % A.loop
    else: k = min(max(f - A.i, 0), len(fs) - 1)
    if f < A.i: x = W * A.travel * (1 - ease_out(f / A.i))
    elif f >= A.i + A.h: x = -W * A.travel * ease_in((f - A.i - A.h + 1) / A.o)
    else: x = 0.0
    im = np.asarray(Image.open(fs[k]).convert('RGB').resize((W, H), Image.LANCZOS) if Image.open(fs[k]).size != (W, H) else Image.open(fs[k]).convert('RGB'), np.float32)
    s_ = min(abs(x) / 300, 1.0); im = im * (1 - s_ * (1 - fe))[None, :, None]   # the feather fades in with the motion, so the rest has none and nothing pops
    out = np.zeros((H, W, 3), np.float32); xi = int(round(x))
    a0, a1 = max(0, xi), min(W, W + xi)
    if a1 > a0: out[:, a0:a1] = im[:, a0 - xi:a1 - xi]
    Image.fromarray(out.clip(0, 255).astype(np.uint8)).save(f'{A.out}/f_{f:04d}.png', compress_level=2)
print('wrote', N)
