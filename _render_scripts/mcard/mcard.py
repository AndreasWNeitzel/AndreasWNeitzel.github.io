"""Title-card loops for Gaia and Kepler on /guide/space-missions/, made like the PLATO, TESS and Ariel loops: 1920x800, one full turn in
300 frames, the craft on the right with its whole turn centred at 64 percent of the width and 68 percent of the height tall, over the
shared ESO/S. Brunier sky plate and glow of the missions loops. Usage: mcard.py NAME"""
import glob, os, sys
import numpy as np
from PIL import Image
Image.MAX_IMAGE_PIXELS = None
R = '/home/aneitzel/projects/AndreasWNeitzel.github.io/_local/renders'
sys.path.insert(0, f'{R}/carousel'); _c = os.getcwd(); os.chdir(f'{R}/carousel'); import carousel as K; os.chdir(_c)
W, H, MARGIN = 1920, 800, 40
SKYNAME = {'gaia': 'plato', 'kepler': 'kepler'}
T = f'{R}/header/turntables'
SRC = {'gaia': sorted(glob.glob(f'{T}/gaia/f_*.png')), 'plato': sorted(glob.glob(f'{T}/plato/rgba/f_*.png')), 'tess': sorted(glob.glob(f'{T}/tessb/rgba/f_*.png')),
       'ariel': sorted(glob.glob(f'{T}/ariel/rgba/f_*.png')), 'kepler': sorted(glob.glob(f'{R}/kepler0/site/loop2/kepler/wide_*.png'))}
TILT = {'kepler': -32.0}
c = sys.argv[1]; fs = SRC[c]; assert len(fs) == 300, (c, len(fs))
rot = lambda im: im.rotate(TILT[c], Image.BICUBIC, expand=True) if c in TILT else im
u = None
for f in fs:
    im = Image.open(f).convert('RGBA'); a = np.asarray(im)[..., 3] > 6; ys, xs = np.where(a)
    assert xs.min() > 0 and ys.min() > 0 and xs.max() < a.shape[1] - 1 and ys.max() < a.shape[0] - 1, (f, 'touches its render edge')
    a = np.asarray(rot(im))[..., 3] > 6; u = a if u is None else u | a
ys, xs = np.where(u); b = (xs.min(), ys.min(), xs.max() + 1, ys.max() + 1); bw, bh = b[2] - b[0], b[3] - b[1]
CROP = ((W - H * 1.6) / 2, (W + H * 1.6) / 2)   # the row cards on /guide/space-missions/ show a centred 16:10 crop
s = min(.68 * H / bh, 2 * (CROP[1] - MARGIN - .64 * W) / bw); w, h = round(bw * s), round(bh * s); x0, y0 = round(.64 * W - w / 2), (H - h) // 2
assert min(x0 - CROP[0], y0, CROP[1] - x0 - w, H - y0 - h) >= MARGIN - 1, ('margin', x0, y0)
print(c, 'turn footprint', w, 'x', h, 'px, margins', x0, y0, W - x0 - w, H - y0 - h, 'scale', round(s, 3))
os.chdir(f'{R}/carousel'); BG = K.plate(SKYNAME[c], W, H); os.chdir(_c)
os.makedirs(f'{c}/frames', exist_ok=True)
for i, f in enumerate(fs):
    im = rot(Image.open(f).convert('RGBA')).crop(b).resize((w, h), Image.LANCZOS); fg = Image.new('RGBA', (W, H)); fg.alpha_composite(im, (x0, y0))
    K.composite(fg, BG).save(f'{c}/frames/f_{i:04d}.png', compress_level=2)
print(c, 'frames', len(fs))
