"""Space Missions carousel: five approved turntables, each turning at 72 degrees a second without a pause, sliding left in turn
over one fixed ESO/S. Brunier sky. Usage: carousel.py prep | frames [i ...] | sheet"""
import glob, math, os, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
Image.MAX_IMAGE_PIXELS = None
R = '/home/aneitzel/projects/AndreasWNeitzel.github.io/_local/renders'
src = open(f'{R}/missions2/loops/frozen_pt.py').read(); WORK = f'{R}/missions2'; TEX = os.path.abspath('tex'); os.makedirs(TEX, exist_ok=True)
exec(src[src.index('SKY = {'):src.index("if A.mode == 'comp'")])
W, H = 1280, 720; EDGE = 20; TURN, SL = 150, 36; SEG = TURN + SL; ORDER = ['gaia', 'plato', 'tess', 'kepler', 'ariel']; TOTAL = SEG * len(ORDER); D = 1100
BOX = (round(W * 1.31 / (W / H)), round(H * (W / H) / 3.0))        # what every card shows: 1.31 (phone) to 3.0 (tablet), centred
SRC = {'gaia': sorted(glob.glob('gaia/f_*.png'))[:150], 'plato': sorted(glob.glob('plato/rgba/f_*.png')), 'ariel': sorted(glob.glob('ariel/rgba/f_*.png')),
       'tess': sorted(glob.glob(f'{R}/kepler0/site/loop/tess/rgba/f_*.png'))[::2], 'kepler': sorted(glob.glob('kepler/wide_*.png'))}
TILT = {'kepler': -32.0}   # degrees, a roll of the camera about its axis: the tall craft lies diagonal and fits the card larger
def prep():
    for c in ORDER:
        fs = SRC[c]; assert len(fs) == TURN, (c, len(fs)); u = None; rot = lambda im: im.rotate(TILT[c], Image.BICUBIC, expand=True) if c in TILT else im
        for f in fs:
            im = Image.open(f).convert('RGBA'); a = np.asarray(im)[..., 3] > 6; ys, xs = np.where(a); h_, w_ = a.shape
            assert xs.min() > 0 and ys.min() > 0 and xs.max() < w_ - 1 and ys.max() < h_ - 1, (c, f, 'touches the frame edge')
            a = np.asarray(rot(im))[..., 3] > 6; u = a if u is None else u | a
        ys, xs = np.where(u); b = (xs.min(), ys.min(), xs.max() + 1, ys.max() + 1); s = min((BOX[0] - 2 * EDGE - 2) / (b[2] - b[0]), (BOX[1] - 2 * EDGE - 2) / (b[3] - b[1]))   # 20 px clear of the card's edge at every width
        os.makedirs(f'scaled/{c}', exist_ok=True)
        for i, f in enumerate(fs):
            im = rot(Image.open(f).convert('RGBA')).crop(b); im.resize((round(im.width * s), round(im.height * s)), Image.LANCZOS).save(f'scaled/{c}/{i:03d}.png')
        print(c, 'union', b, 'scale', round(s, 3), 'size', round((b[2] - b[0]) * s), 'x', round((b[3] - b[1]) * s), 'box', BOX, flush=True)
def ease(u): return .5 - .5 * math.cos(math.pi * min(max(u, 0), 1))
def frame(f):
    fg = Image.new('RGBA', (W, H)); placed = []
    for k, c in enumerate(ORDER):
        t = (f - k * SEG + SL) % TOTAL
        if t >= SEG + SL: continue
        x = D * (1 - ease(t / SL)) if t < SL else (-D * ease((t - SL - TURN) / SL) if t >= SL + TURN else 0.0)
        im = Image.open(f'scaled/{c}/{t % TURN:03d}.png'); px = round(W / 2 + x - im.width / 2); py = round(H / 2 - im.height / 2)
        if x == 0:   # a craft at rest in the centre: every visible pixel at least EDGE inside the box every card shows
            a = np.asarray(im)[..., 3] > 6; ys, xs = np.where(a); bx0, by0 = (W - BOX[0]) / 2, (H - BOX[1]) / 2
            assert px + xs.min() >= bx0 + EDGE and px + xs.max() <= bx0 + BOX[0] - EDGE and py + ys.min() >= by0 + EDGE and py + ys.max() <= by0 + BOX[1] - EDGE, (f, c, 'too near the card edge')
        if px < W and px + im.width > 0: fg.alpha_composite(im, (px, py)) if px >= 0 and px + im.width <= W else paste_clip(fg, im, px, py); placed.append((c, t % TURN, round(x)))
    return composite(fg, BG), placed
def paste_clip(fg, im, px, py):
    big = Image.new('RGBA', (W + 2 * im.width, H)); big.alpha_composite(im, (px + im.width, py)); fg.alpha_composite(big.crop((im.width, 0, im.width + W, H)))
if __name__ == '__main__':
    BG = plate('pair', W, H)
    if sys.argv[1] == 'prep': prep()
    elif sys.argv[1] == 'check':   # the frame after the last is frame 0: both craft and turn indices continue
        a = frame(TOTAL - 1)[1]; b = frame(0)[1]; print('last', a, 'first', b)
    elif sys.argv[1] == 'frames':
        os.makedirs('frames', exist_ok=True)
        for f in ([int(a) for a in sys.argv[2:]] or range(TOTAL)): frame(f)[0].save(f'frames/f_{f:04d}.png', compress_level=2)
    elif sys.argv[1] == 'sheet':     # each craft mid-turn and each slide midway, with the box every card shows
        picks = []
        for k in range(len(ORDER)): picks += [k * SEG + TURN // 2, k * SEG + TURN + SL // 2]
        tiles = []
        for f in picks:
            im, pl = frame(f); d = ImageDraw.Draw(im); x0, y0 = (W - BOX[0]) // 2, (H - BOX[1]) // 2
            d.rectangle((x0, y0, x0 + BOX[0], y0 + BOX[1]), outline=(80, 200, 255)); d.text((10, 10), f'frame {f}, {f / 30:.2f} s: ' + ', '.join(f'{c} turn {t} x {x}' for c, t, x in pl), fill=(255, 255, 255)); tiles.append(im)
        S = Image.new('RGB', (2 * W + 10, 5 * H + 40), (60, 60, 60))
        for i, t in enumerate(tiles): S.paste(t, ((i % 2) * (W + 10), (i // 2) * (H + 10)))
        S.save('contact_sheet.jpg', quality=88); print('picks', picks)
