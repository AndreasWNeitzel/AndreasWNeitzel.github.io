"""Research header, segment 4: Galactic Archaeology. The all-sky render slides in, fades through maps of measured
quantities, fades back and slides out. Pure numpy and Pillow: every frame is a blend of prepared layers (layers/*.png,
built from the catalogues by prep.py), a slow push-in, and the slide. No text in the picture; tracks.json carries
what the page overlay needs (map box, which map shows, its colour bar, the caption's opacity).

Usage:
  python seg4.py range OUTDIR A B [--third lz] [--alpha alpha|alpha_janus]   frames A..B-1 as OUTDIR/f_0000.png ..., skipping those already there
  python seg4.py still F OUT.png [--third lz]
  python seg4.py tracks OUT.json [--third lz]"""
import argparse, json, os, sys
import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__)); LAY = os.path.join(HERE, 'layers')
W, H, FPS = 1920, 1080, 30
EW = 1560; CX, CY = 1110, 470            # the ellipse in the frame: 1560 x 780 px about (1110, 470), clear of x < 0.16 and y > 0.84
DRIFT = 0.03                              # push-in over the whole segment, 1.00 to 1.03
FEATHER = 160; BG = np.array([3, 3, 5], np.float32)

# timeline, frames [start, end)
IN, OUT_START, N = 40, 470, 510
STEPS = [  # (layer, start of fade in, end of fade in); each layer stays until the next one has faded in
    ('base', 0, 0), ('mh', 70, 100), ('alpha', 160, 190), ('third', 250, 280), ('numax', 340, 370), ('base', 430, 460)]
PHASES = [('slide_in', 0, 40), ('base', 40, 70), ('fade', 70, 100), ('mh', 100, 160), ('fade', 160, 190), ('alpha', 190, 250),
          ('fade', 250, 280), ('third', 280, 340), ('fade', 340, 370), ('numax', 370, 430), ('fade', 430, 460), ('base', 460, 470),
          ('slide_out', 470, 510)]

def smooth(u): u = min(max(u, 0.0), 1.0); return u * u * (3 - 2 * u)
def ease_out(u): u = min(max(u, 0.0), 1.0); return 1 - (1 - u) ** 3
def ease_in(u): u = min(max(u, 0.0), 1.0); return u ** 3

def weights(f):
    """Weight of each step's layer at frame f; they sum to 1."""
    w = [1.0] + [0.0] * (len(STEPS) - 1)
    for i in range(1, len(STEPS)):
        a = smooth((f - STEPS[i][1]) / (STEPS[i][2] - STEPS[i][1]))
        w = [x * (1 - a) for x in w]; w[i] = a
    return w

def slide_x(f):
    if f < IN: return W * (1 - ease_out(f / IN))
    if f >= OUT_START: return -W * ease_in((f - OUT_START + 1) / (N - OUT_START))
    return 0.0

def scale(f): return 1.0 + DRIFT * f / (N - 1)

def box(f):
    s = scale(f); w = EW * s; h = w / 2
    return [CX - w / 2 + slide_x(f), CY - h / 2, w, h]

_cache = {}
PW = 2 * int(round(EW * (1 + DRIFT) / 2)); PH = PW // 2    # layers are reduced once to the largest size the push-in reaches
def layer(name, third):
    key = third if name == 'third' else (ALPHA if name == 'alpha' else name)
    if key not in _cache:
        im = Image.open(os.path.join(LAY, key + '.png')).convert('RGB').resize((PW, PH), Image.LANCZOS)
        a = np.asarray(im, np.float32) / 255
        _cache[key] = np.where(a <= 0.04045, a / 12.92, ((a + 0.055) / 1.055) ** 2.4)    # blend in linear light
    return _cache[key]

ALPHA = 'alpha'                           # the [alpha/M] layer
_FE = None
def frame(f, third):
    """One affine map per frame from the fixed reduced canvas to the film: float scale and float offset, slide included,
    so neither size nor position snaps to whole pixels."""
    global _FE
    w = weights(f); acc = None
    for (name, _, _), wi in zip(STEPS, w):
        if wi < 1e-4: continue
        L = layer(name, third); acc = L * wi if acc is None else acc + L * wi
    srgb = np.where(acc <= 0.0031308, acc * 12.92, 1.055 * np.power(np.maximum(acc, 0), 1 / 2.4) - 0.055)
    im = Image.fromarray((np.clip(srgb, 0, 1) * 255 + 0.5).astype(np.uint8))
    xb, yb, bw, bh = box(f)                      # float box in the frame, slide included
    k = bw / PW                                  # frame px per canvas px
    out = im.transform((W, H), Image.AFFINE, (1 / k, 0, -xb / k, 0, 1 / k, -yb / k), resample=Image.BICUBIC,
                       fillcolor=tuple(int(c) for c in BG))
    out = np.asarray(out, np.float32)
    dx = slide_x(f)
    if abs(dx) > 0:                              # the side edges feather to black while moving, fixed to the picture
        if _FE is None:
            fe = np.ones(W, np.float32); r = np.arange(FEATHER) / FEATHER; fe[:FEATHER] = r * r * (3 - 2 * r); fe[-FEATHER:] = fe[:FEATHER][::-1]; _FE = fe
        X = np.arange(W) + 0.5 - dx
        fe = np.interp(X, np.arange(W) + 0.5, _FE, left=0.0, right=0.0)
        s_ = min(abs(dx) / 300, 1.0); out = BG + (out - BG) * (1 - s_ * (1 - fe))[None, :, None]
    return Image.fromarray(np.clip(out + 0.5, 0, 255).astype(np.uint8))

def tracks(third):
    meta = json.load(open(os.path.join(LAY, 'layers.json')))
    names = [third if s[0] == 'third' else (ALPHA if s[0] == 'alpha' else s[0]) for s in STEPS]
    maps = {}
    for n in dict.fromkeys(names):
        m = meta[n]; maps[n] = {k: m.get(k) for k in ('label', 'label_note', 'unit', 'value_range', 'log10', 'ticks', 'stops', 'colormap', 'n_stars', 'source')}
        lo, hi = m['value_range'] if m.get('value_range') else (None, None)
        if m.get('log10'):                       # ticks as values, placed on the log scale
            vals = [v * 10 ** e for e in range(-1, 5) for v in (1, 2, 3, 5) if lo <= np.log10(v * 10 ** e) <= hi]
            maps[n]['ticks'] = [float(v) for v in vals]; maps[n]['value_range'] = [round(10 ** lo, 3), round(10 ** hi, 3)]
            maps[n]['tick_positions'] = [round((np.log10(v) - lo) / (hi - lo), 4) for v in vals]
        elif lo is not None:
            maps[n]['tick_positions'] = [round((v - lo) / (hi - lo), 4) for v in m['ticks']]
    per = []
    for f in range(N):
        w = weights(f); lw = {}
        for n, wi in zip(names, w): lw[n] = round(lw.get(n, 0) + wi, 4)
        legend = {n: round(smooth((v - 0.5) / 0.4), 4) for n, v in lw.items() if n != 'base'}   # a bar shows once its map dominates
        cap = smooth((f - IN) / 15) * (1 - smooth((f - (OUT_START - 12)) / 12))
        per.append(dict(map_box=[round(v, 2) for v in box(f)], weights=lw, legend=legend, caption=round(cap, 4)))
    return dict(fps=FPS, frames=N, size=[W, H], coords='pixels, origin top left',
                caption=dict(text='Galactic Archaeology', font='Geist Serif'),
                colour_bar_box=[1536, 838, 330, 10], colour_bar_note='suggested: under the ellipse at lower right, label above the bar, ticks below',
                phases=[dict(name=p, start=a, end=b) for p, a, b in PHASES], maps=maps, frame=per)

if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('mode'); ap.add_argument('args', nargs='*'); ap.add_argument('--third', default='lz'); ap.add_argument('--alpha', default='alpha')
    A = ap.parse_args(); ALPHA = A.alpha
    if A.mode == 'range':
        out, a, b = A.args[0], int(A.args[1]), int(A.args[2]); os.makedirs(out, exist_ok=True)
        for f in range(a, b):
            p = os.path.join(out, f'f_{f:04d}.png')
            if os.path.exists(p): continue
            frame(f, A.third).save(p + '.tmp.png', compress_level=2); os.replace(p + '.tmp.png', p); print(f, flush=True)
    elif A.mode == 'still':
        frame(int(A.args[0]), A.third).save(A.args[1])
    elif A.mode == 'tracks':
        json.dump(tracks(A.third), open(A.args[0], 'w'), ensure_ascii=False)
    else: sys.exit(__doc__)
