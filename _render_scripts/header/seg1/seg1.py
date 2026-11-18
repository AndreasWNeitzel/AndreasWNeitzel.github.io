"""Research header, segment 1: the five craft come in one after another like a train, hold together turning, and leave the same way.
The video carries only the craft and the sky; names are page text, placed from the anchor tracks written here.
Usage: seg1.py layout | board | tracks | frames [i ...]"""
import glob, json, math, os, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont
Image.MAX_IMAGE_PIXELS = None
C = '/home/aneitzel/projects/AndreasWNeitzel.github.io/_local/renders/carousel'
sys.path.insert(0, C); _cwd = os.getcwd(); os.chdir(C); import carousel as K; os.chdir(_cwd)
T = '/home/aneitzel/projects/AndreasWNeitzel.github.io/_local/renders/header/turntables'
SRC = {c: sorted(glob.glob(p))[::2] for c, p in {'gaia': f'{T}/gaia/f_*.png', 'plato': f'{T}/plato/rgba/f_*.png', 'tess': f'{T}/tessb/rgba/f_*.png',
       'kepler': f'{T}/../../kepler0/site/loop2/kepler/wide_*.png', 'ariel': f'{T}/ariel/rgba/f_*.png'}.items()}   # the header turntables: 300 frames a turn, every second one gives the carousel speed
W, H, FPS, TURN = 1920, 1080, 30, 150
# timing, frames: each entry slides 40 frames with an eased stop; the next starts 20 frames later, so one is always moving while
# the one before settles; one full turn of the whole group after the last has settled; exits leave in the same order and rhythm
SLIDE, STAG, HOLD = 40, 20, TURN
ORDER = ['gaia', 'plato', 'tess', 'kepler', 'ariel']
NAMES = {'gaia': 'Gaia', 'plato': 'PLATO', 'tess': 'TESS', 'kepler': 'Kepler', 'ariel': 'Ariel'}
STYLE = {'gaia': 'italic', 'plato': 'roman', 'tess': 'roman', 'kepler': 'italic', 'ariel': 'italic'}   # names that are words in italic, acronyms roman
IN0 = {c: k * STAG for k, c in enumerate(ORDER)}; SETTLE = {c: IN0[c] + SLIDE for c in ORDER}
OUT0 = {c: SETTLE['ariel'] + HOLD + k * STAG for k, c in enumerate(ORDER)}; N = OUT0['ariel'] + SLIDE
LINE, FADE = 14, 12           # leader line grows over 14 frames from settling, label fades in over 12 after it; both fade 12 before the exit
# the group, in frame fractions: centre of each craft's full-turn footprint and its height there. The page title sits on the
# left 16 percent (the plate fades the video there) and a gradient darkens the lowest 22 percent, so the group stays right and high
SLOT = {'gaia': (0.330, 0.345, 0.238), 'plato': (0.515, 0.640, 0.32), 'tess': (0.660, 0.310, 0.30), 'kepler': (0.750, 0.640, 0.38), 'ariel': (0.905, 0.320, 0.30)}
LABEL = {'gaia': (-1, -1), 'plato': (-1, 1), 'tess': (1, -1), 'kepler': (1, 1), 'ariel': (-1, -1)}   # which way the label sits from the footprint
TRAVEL = 1.25                 # frames widths travelled by an entry and an exit
def ease_out(u): u = min(max(u, 0), 1); return 1 - (1 - u) ** 3
def ease_in(u): u = min(max(u, 0), 1); return u ** 3
def rot(c, im): return im.rotate(K.TILT[c], Image.BICUBIC, expand=True) if c in K.TILT else im
_U = {}
def footprint(c):
    if c not in _U:
        u = None
        for f in SRC[c]:
            a = np.asarray(rot(c, Image.open(f).convert('RGBA')))[..., 3] > 6; u = a if u is None else u | a
        ys, xs = np.where(u); _U[c] = (u, (xs.min(), ys.min(), xs.max() + 1, ys.max() + 1))
    return _U[c]
def geom(c):
    u, b = footprint(c); s = SLOT[c][2] * H / (b[3] - b[1]); w, h = (b[2] - b[0]) * s, (b[3] - b[1]) * s
    return s, w, h, SLOT[c][0] * W - w / 2, SLOT[c][1] * H - h / 2
def dx(c, f):
    if f < IN0[c] or f >= OUT0[c] + SLIDE: return None
    if f < SETTLE[c]: return TRAVEL * W * (1 - ease_out((f - IN0[c]) / SLIDE))
    if f >= OUT0[c]: return -TRAVEL * W * ease_in((f - OUT0[c]) / SLIDE)
    return 0.0
def sprite(c, f):
    _, b = footprint(c); s, w, h, x0, y0 = geom(c); im = rot(c, Image.open(SRC[c][(f - IN0[c]) % TURN]).convert('RGBA')).crop(b)
    return im.resize((round(w), round(h)), Image.LANCZOS)
INSET = 6
def anchor(c, f, im, x, y):
    """where the leader meets the craft: the outline point nearest the label, moved INSET px into the body towards the centroid,
    so the line between it and the label crosses only sky"""
    a = np.asarray(im)[..., 3] > 128; ys, xs = np.where(a); lx, ly = label_at(c); lx, ly = lx * W - x, ly * H - y
    i = np.argmin((xs - lx) ** 2 + (ys - ly) ** 2); px, py = xs[i], ys[i]; cx, cy = xs.mean(), ys.mean(); d = math.hypot(cx - px, cy - py) or 1
    qx, qy = round(px + (cx - px) * INSET / d), round(py + (cy - py) * INSET / d)
    if 0 <= qy < a.shape[0] and 0 <= qx < a.shape[1] and a[qy, qx]: px, py = qx, qy
    return (x + px) / W, (y + py) / H
def crossings(alpha_all, tr):
    """pixels of opaque craft on each drawn leader, leaving out the first INSET + 3 px at the anchor"""
    bad = {}
    for c, ((ax, ay), (lx, ly), ln, op) in tr.items():
        if ln <= 0: continue
        ex, ey = ax + (lx - ax) * ln, ay + (ly - ay) * ln; L = math.hypot((ex - ax) * W, (ey - ay) * H)
        n = 0
        for t in np.arange((INSET + 3) / max(L, 1), 1.0, 1 / max(L, 1)):
            X, Y = round((ax + (ex - ax) * t) * W), round((ay + (ey - ay) * t) * H)
            if 0 <= X < W and 0 <= Y < H and alpha_all[Y, X] > 128: n += 1
        if n: bad[c] = n
    return bad

def label_at(c):
    s, w, h, x0, y0 = geom(c); sx, sy = LABEL[c]
    if sy < 0: return (x0 + w / 2 + sx * w * .3) / W, (y0 - 0.035 * H) / H              # above the upper row
    return ((x0 - 0.012 * W) if sx < 0 else (x0 + w + 0.012 * W)) / W, (y0 + h * .82) / H  # beside the lower row, clear of the darkened band
def alpha(c, f):
    a = (f - SETTLE[c]) / LINE; b = (f - SETTLE[c] - LINE) / FADE; e = (OUT0[c] - f) / FADE
    return max(0, min(1, a, e)), max(0, min(1, b, e))     # line grown fraction, label opacity
def layout_check():
    masks = {}
    for c in ORDER:
        u, b = footprint(c); s, w, h, x0, y0 = geom(c)
        m = Image.fromarray((u[b[1]:b[3], b[0]:b[2]] * 255).astype(np.uint8)).resize((round(w), round(h))); M = Image.new('L', (W, H)); M.paste(m, (round(x0), round(y0)))
        masks[c] = np.asarray(M) > 127; ys, xs = np.where(masks[c])
        print(f'{c:7s} footprint {xs.min()}..{xs.max()} x {ys.min()}..{ys.max()}  ({w:.0f} x {h:.0f} px)  label {tuple(round(v, 3) for v in label_at(c))}')
        assert xs.min() >= .16 * W + 20 and xs.max() <= W - 21 and ys.min() >= 20 and ys.max() <= .84 * H, (c, 'outside the clear area')
    from scipy import ndimage as ndi
    for i, a in enumerate(ORDER):
        for b_ in ORDER[i + 1:]:
            d = ndi.distance_transform_edt(~masks[a])[masks[b_]].min(); print(f'gap {a}-{b_} {d:.0f} px'); assert d >= 24, (a, b_)
    return masks
def frame(f, draw_labels=False):
    fg = Image.new('RGBA', (W, H)); tr = {}
    for c in ORDER:
        x = dx(c, f)
        if x is None: continue
        s, w, h, x0, y0 = geom(c); im = sprite(c, f); px, py = round(x0 + x), round(y0)
        if px < W and px + im.width > 0:
            big = Image.new('RGBA', (W + 2 * im.width, H)); big.alpha_composite(im, (px + im.width, py)); fg.alpha_composite(big.crop((im.width, 0, im.width + W, H)))
        tr[c] = (anchor(c, f, im, px, py), label_at(c), *alpha(c, f))
    out = K.composite(fg, BG); tr['_cross'] = crossings(np.asarray(fg)[..., 3], tr)
    if draw_labels:
        d = ImageDraw.Draw(out); ft = ImageFont.truetype('geistserif.ttf', 34)
        for c, ((ax, ay), (lx, ly), ln, op) in [kv for kv in tr.items() if kv[0] != '_cross']:
            if ln <= 0: continue
            ex, ey = ax + (lx - ax) * ln, ay + (ly - ay) * ln; d.line([(ax * W, ay * H), (ex * W, ey * H)], fill=(236, 235, 230), width=2); d.ellipse([ax * W - 4, ay * H - 4, ax * W + 4, ay * H + 4], fill=(236, 235, 230))
            if op > 0:
                g = int(236 * op); t = NAMES[c]; tw = d.textlength(t, font=ft); left = LABEL[c][0] < 0
                d.text((lx * W - tw - 8 if left else lx * W + 8, ly * H - 18), t, font=ft, fill=(g, g, int(g * .975)))
    return out, tr
def tracks():
    T = {'fps': FPS, 'frames': N, 'size': [W, H], 'coords': 'fractions of the frame, origin top left',
         'craft': {c: {'name': NAMES[c], 'anchor': [], 'label': [round(v, 4) for v in label_at(c)], 'label_side': 'left' if LABEL[c][0] < 0 else 'right', 'style': STYLE[c],
                       'line': [], 'opacity': []} for c in ORDER}}
    for f in range(N):
        for c in ORDER:
            x = dx(c, f); t = T['craft'][c]
            if x is None: t['anchor'].append(None); t['line'].append(0); t['opacity'].append(0); continue
            s, w, h, x0, y0 = geom(c); im = sprite(c, f); a = anchor(c, f, im, x0 + x, y0); ln, op = alpha(c, f)
            t['anchor'].append([round(a[0], 4), round(a[1], 4)]); t['line'].append(round(ln, 3)); t['opacity'].append(round(op, 3))
    json.dump(T, open('anchors.json', 'w'), separators=(',', ':')); print('anchors.json', N, 'frames')
if __name__ == '__main__':
    os.chdir(C); BG = K.plate('pair', W, H); os.chdir(_cwd)
    if sys.argv[1] == 'layout': layout_check()
    elif sys.argv[1] == 'board':
        layout_check()
        picks = [IN0['plato'] + 10, IN0['kepler'] + 10, SETTLE['ariel'] + 4, SETTLE['ariel'] + LINE + FADE + 40, OUT0['gaia'] - 6, OUT0['gaia'] + 22, OUT0['tess'] + 20, OUT0['ariel'] + 20]
        tiles = []
        for f in picks:
            im, tr = frame(f, True); d = ImageDraw.Draw(im); d.text((14, 12), f'frame {f} / {N}, {f / FPS:.2f} s', font=ImageFont.truetype('geistmono.ttf', 24), fill=(255, 210, 120))
            d.line([(.16 * W, 0), (.16 * W, H)], fill=(80, 200, 255), width=1); d.line([(0, .78 * H), (W, .78 * H)], fill=(80, 200, 255), width=1); tiles.append(im.resize((W // 2, H // 2), Image.LANCZOS))
        S = Image.new('RGB', (W + 10, 4 * (H // 2) + 30), (60, 60, 60))
        for i, t in enumerate(tiles): S.paste(t, ((i % 2) * (W // 2 + 10), (i // 2) * (H // 2 + 10)))
        S.save('storyboard.jpg', quality=88); print('picks', picks, 'N', N)
    elif sys.argv[1] == 'tracks': tracks()
    elif sys.argv[1] == 'frames':
        assert all(len(v) == TURN for v in SRC.values()), {c: len(v) for c, v in SRC.items()}
        os.makedirs('frames', exist_ok=True); bad = {}
        for f in ([int(a) for a in sys.argv[2:]] or range(N)):
            im, tr = frame(f); im.save(f'frames/f_{f:04d}.png', compress_level=2); bad.update({(c, f): n for c, n in tr['_cross'].items()})
        print('frames written; leaders over a craft:', bad or 'none')
    elif sys.argv[1] == 'cross':   # every frame where any leader is drawn
        tot = {}
        for f in range(min(SETTLE.values()), max(OUT0.values())):
            if f % int(sys.argv[2] if len(sys.argv) > 2 else 1): continue
            b = frame(f)[1]['_cross']
            for c, n in b.items(): tot.setdefault(c, []).append((f, n))
        print('frames with a leader over a craft:', {c: (len(v), v[:6]) for c, v in tot.items()} or 'none')
