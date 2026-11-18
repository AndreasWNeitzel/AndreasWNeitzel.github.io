"""The Visualisations header: one star through five media, 19 s at 30 fps, 1920 x 1080, looping.

    python vh_film.py board            storyboard stills and the contact sheet (stage 5 from the segment-2 still)
    python vh_film.py frames A B [DIR] frames A..B-1 as PNG (stage 5 needs the rendered sequence in --render DIR)

Timeline (seconds): see TL below and PLAN.md."""
import argparse, json, math, os, sys, time
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from vh_geom import W, H, FPS, R_PIX, CX, CY, ROOT
from vh_raster import Canvas, over, solid, to8, smooth, smoother, blur, hexc
import vh_scribble as SC
import vh_stages as ST

GROUND = '#0c0b0a'
SCR_SPEED = 1.14                       # the sketch is drawn this much faster than vh_scribble's stroke times
TL = [  # (name, start, end) in seconds
    ('sketch', 0.0, 4.0), ('ink', 4.0, 5.4), ('section', 5.4, 7.2), ('fold', 7.2, 9.0), ('cut', 9.0, 10.8),
    ('shade', 10.8, 12.0), ('sim', 12.0, 14.2), ('develop', 14.2, 15.4), ('render', 15.4, 17.8), ('close', 17.8, 19.0)]
DUR = TL[-1][2]; NFRAMES = int(round(DUR * FPS))
OSC_PERIOD = 1.4                       # seconds per oscillation in the simulation look
STILL = os.path.join(ROOT, '..', 'header', 'seg2', 'r205', 'stills', 'f_0230.png')
STILL_ZOOM = 1 + 0.05 * smooth(230 / 359)    # segment 2's push-in at that frame, removed so the framing matches

ROLE_DARK = {  # pencil role -> colour, width, opacity on the dark ground
    'surface': ('ink', 1.5, 1.0), 'cz': ('fig', 1.0, 0.9), 'core': ('flow', 1.1, 0.95), 'corefill': ('flow', 1.0, 0.9),
    'flux': ('muted', 0.9, 0.6), 'cell': ('fig', 0.85, 0.42), 'ray': ('flow', 1.7, 0.95), 'tick': ('muted', 0.9, 0.7),
    'wave': ('muted', 0.8, 0.45), 'fade': ('ink2', 0.8, 0.0)}


def stage_at(t):
    for name, a, b in TL:
        if a <= t < b: return name, (t - a) / (b - a), t - a
    return TL[-1][0], 1.0, TL[-1][2] - TL[-1][1]


_cv = None
def canvas():
    global _cv
    if _cv is None: _cv = Canvas()
    return _cv


_paper = None
def paper_rgb():
    global _paper
    if _paper is None: _paper = SC.paper()[0]
    return _paper


def rgb_of(layer, ground=GROUND):
    g = np.array(hexc(ground)[:3], np.float32); return layer[..., :3] + g * (1 - layer[..., 3:4])


def iris(radius, feather=45.0):
    """1 inside a soft disc about the star's centre."""
    yy, xx = np.ogrid[0:H, 0:W]; d = np.hypot(xx - CX, yy - CY)
    return np.clip((radius - d) / feather + 0.5, 0, 1).astype(np.float32)[..., None]


def strokes_dark(cv, t_s, straight):
    """The pencil strokes in their schematic style on the dark ground, straightening."""
    for k, st in enumerate(SC.get_strokes()):
        u = st.progress(t_s)
        if u <= 0: continue
        e = smoother((straight - 0.012 * (k % 9)) / 0.9) if straight > 0 else 0.0
        cname, wd, a = ROLE_DARK[st.role]
        a = a * (1 - e) if st.role == 'fade' else a
        if a <= 0.003: continue
        P = st.sketch * (1 - e) + st.target * e
        w = st.w * (1 - e) * 0.8 + wd * e + 0.0 * st.w
        Pp, wp = SC.partial(SC.to_px(P), np.maximum(w, 0.6), u)
        if Pp is None: continue
        from vh_raster import ribbon
        c = ST.col(cname, a); cv.polys([ribbon(Pp, wp)], fc=[c])
    return cv.grab()


_still = None
def render_layer(f=None, render_dir=None):
    """Stage 5 as a premultiplied layer: a frame of the rendered sequence, or the segment-2 still for the board."""
    global _still
    if render_dir:
        p = os.path.join(render_dir, f'f_{f:04d}.png'); im = Image.open(p).convert('RGBA')
    else:
        if _still is None:
            im = Image.open(STILL).convert('RGBA'); s = 1 / STILL_ZOOM
            w, h = int(round(W * s)), int(round(H * s)); im = im.resize((w, h), Image.LANCZOS)
            canvas_ = Image.new('RGBA', (W, H), (0, 0, 0, 0)); canvas_.paste(im, ((W - w) // 2, (H - h) // 2)); _still = canvas_
        im = _still
    a = np.asarray(im, np.float32) / 255; a[..., :3] *= a[..., 3:4]; return a


_noise = None
def dissolve_noise():
    global _noise
    if _noise is None:
        rng = np.random.default_rng(5); n = blur(rng.normal(size=(H, W)).astype(np.float32), 38); _noise = n / n.std()
    return _noise


def frame(fi, render_dir=None):
    t = fi / FPS; name, u, tl = stage_at(t); cv = canvas()
    ph = 2 * math.pi * t / OSC_PERIOD
    if name == 'sketch':
        cov = SC.draw_graphite(cv, tl * SCR_SPEED); return SC.graphite_on_paper(cov)
    if name == 'ink':
        tS = 99.0; straight = smoother(u / 0.65)
        cov = SC.draw_graphite(cv, tS, straight=straight); paper = SC.graphite_on_paper(cov)
        fills = smooth((u - 0.55) / 0.45)
        natives = {r: 0.0 for r in ROLE_DARK}
        L = ST.scene(cv, dict(fold=0, k2=1, k3=0, fills=fills, natives=natives, gap=0.0, draw2=0.0, t=0))
        L = over(L, strokes_dark(cv, tS, straight))
        dark = rgb_of(L)
        m = iris(smooth((u - 0.10) / 0.90) ** 1.3 * 1140, feather=10)
        return paper * (1 - m) + dark * m
    if name == 'section':
        L = ST.scene(cv, dict(fold=0, k2=1, k3=0, fills=1, gap=smooth(tl / 0.5), draw2=smooth(tl / 1.1), t=tl))
        return rgb_of(L)
    if name == 'fold':
        s = smoother(u)                                   # 1.8 s, eased; the sphere arrives in the second half
        L = ST.scene(cv, dict(fold=s, k2=1, k3=smooth((u - 0.4) / 0.55), fills=1, t=tl + 1.8, draw2=1, draw3=0))
        return rgb_of(L)
    if name == 'cut':
        L = ST.scene(cv, dict(fold=1, k2=0, k3=1, t=tl + 3.6, draw3=smooth(tl / 1.0)))
        return rgb_of(L)
    if name == 'shade':
        L = ST.scene(cv, dict(fold=1, k2=0, k3=1, tell=smoother(u), amp=0.03 * smooth(u), ph=ph, t=tl + 5.4))
        return rgb_of(L)
    if name == 'sim':
        L = ST.scene(cv, dict(fold=1, k2=0, k3=1, tell=1, amp=0.03, ph=ph, t=tl))
        return rgb_of(L)
    if name == 'develop':
        L = ST.scene(cv, dict(fold=1, k2=0, k3=1, tell=1, amp=0.03 * (1 - smooth(u / 0.8)), ph=ph, t=tl))
        R = render_layer(int(round(tl * FPS)), render_dir)
        yy, xx = np.ogrid[0:H, 0:W]; d = np.hypot(xx - CX, yy - CY) / (1.9 * R_PIX) + 0.035 * dissolve_noise()
        m = smooth((smoother(u) * 1.25 - d) / 0.18)[..., None]
        return rgb_of(L) * (1 - m) + rgb_of(R) * m
    if name == 'render':
        return rgb_of(render_layer(int(round((t - 14.2) * FPS)), render_dir))
    if name == 'close':
        R = rgb_of(render_layer(int(round((t - 14.2) * FPS)), render_dir))
        dy = (1 - smoother(u)) * H * 0.97                 # a fresh sheet slides up over the star and settles
        return SC.sheet_rgb(paper_rgb(), dy, under=R)
    raise ValueError(name)


def save(rgb, path):
    Image.fromarray((np.clip(rgb, 0, 1) * 255 + 0.5).astype(np.uint8)).save(path)


BOARD = [  # (seconds, caption)
    (2.2, '1  sketch, drawing itself'), (3.95, '1  sketch, complete'), (4.75, '1 to 2  ink straightens, the ground turns'),
    (6.9, '2  section: layers, traced rays'), (8.1, '2 to 3  the section folds into the cut'), (10.2, '3  octant cut, outline shading'),
    (11.4, '3 to 4  shading sweeps in, the star starts to ring'), (13.1, '4  simulation look: mode on mesh and section'),
    (14.8, '4 to 5  the render develops from the core'), (16.6, '5  render (segment-2 still as stand-in)'),
    (18.4, '5 to 1  a fresh sheet slides over it'), (0.25, 'loop point: blank paper, first stroke')]


def board(out):
    os.makedirs(out, exist_ok=True); tiles = []
    for k, (sec, cap) in enumerate(BOARD):
        fi = int(round(sec * FPS)); t0 = time.time(); rgb = frame(fi)
        p = os.path.join(out, f'sb{k + 1:02d}_f{fi:04d}.png'); save(rgb, p); tiles.append((p, sec, cap))
        print(f'{p}  {time.time() - t0:.1f} s', flush=True)
    sheet(tiles, os.path.join(out, 'storyboard.jpg'))


def sheet(tiles, path, cols=4, tw=640):
    th = tw * H // W; pad = 18; capH = 34
    rows = math.ceil(len(tiles) / cols)
    S = Image.new('RGB', (cols * tw + (cols + 1) * pad, rows * (th + capH) + (rows + 1) * pad), (19, 18, 16))
    fpath = os.path.join(ROOT, '..', 'header', 'seg2', 'geist-serif.ttf')
    try: font = ImageFont.truetype(fpath, 17)
    except Exception: font = ImageFont.load_default()
    d = ImageDraw.Draw(S)
    for i, (p, sec, cap) in enumerate(tiles):
        r, c = divmod(i, cols); x = pad + c * (tw + pad); y = pad + r * (th + capH + pad)
        S.paste(Image.open(p).resize((tw, th), Image.LANCZOS), (x, y))
        d.text((x, y + th + 8), f'{sec:5.2f} s   {cap}', fill=(205, 201, 195), font=font)
    S.save(path, quality=92)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('cmd'); ap.add_argument('a', nargs='?', type=int); ap.add_argument('b', nargs='?', type=int)
    ap.add_argument('--out', default=os.path.join(ROOT, 'board')); ap.add_argument('--render')
    A = ap.parse_args()
    if A.cmd == 'board': board(A.out)
    elif A.cmd == 'frames':
        os.makedirs(A.out, exist_ok=True)
        for fi in range(A.a, A.b): save(frame(fi, A.render), os.path.join(A.out, f'f_{fi:04d}.png'))
    print('frames', NFRAMES, 'seconds', DUR)
