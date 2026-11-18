"""Research header, segment 3: Dense Stellar Fields. A drawn illustration of what a sharper point spread function does in a
crowded field. The globular cluster M13 twinkles; a circular aperture closes on its core; the core is blown up and seen
under a broad point spread function, every star a soft mound of light merging with its neighbours ("Before"); a diagonal
wipe uncovers the same field under a narrow one, where the stars stand apart and each one rings ("After"); the view
zooms back out, and in the header the cluster slides away. Labels and the caption are page text, placed from tracks.json.

What is real: the position on the sky, G magnitude and BP-RP colour of each of the 31,035 Gaia members of M13 in the
JANUS cluster table (_local/renders/research/data/m13.npz); stars without a BP-RP value are drawn neutral white.
What is drawn: both point spread functions, the twinkle and the oscillations. The oscillations are stylised, each star
a sum of a few modes at frequencies spread about a common centre with random phases, so they beat and do not pulse
together; no amplitude, frequency or noise figure is taken from any simulation, and none is shown.

Usage: seg3.py board | tracks | frames [i ...]   (writes into this folder)
"""
import json, math, os, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter
from scipy.signal import fftconvolve as _fft_cpu
try:      # the convolutions run on the graphics card when cupy is present (under the shared GPU lock); the result is the same
    import cupy as _cp; from cupyx.scipy.signal import fftconvolve as _fft_gpu
    def fftconvolve(a, k, mode='same'): return _cp.asnumpy(_fft_gpu(_cp.asarray(a, dtype=_cp.float32), _cp.asarray(k, dtype=_cp.float32), mode=mode))
except Exception:
    fftconvolve = _fft_cpu

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, 'm13.npz') if os.path.exists(os.path.join(HERE, 'm13.npz')) else os.path.join(HERE, '..', '..', 'research', 'data', 'm13.npz')
W, H, FPS = 1920, 1080, 30
# timing in frames (30 fps): cluster, aperture, blow-up, before, wipe, after, zoom out, slide (header only)
T = dict(cluster=(0, 45), aperture=(45, 100), zoomin=(100, 160), before=(160, 185), wipe=(185, 225), after=(225, 290), zoomout=(290, 350), hold=(350, 360), slide=(360, 390))
N_HEADER, N_CARD = 390, 360
CX, CY = 0.60 * W, 0.50 * H          # the cluster's centre on screen, right of the page title
R_FULL = 0.30                        # degrees on the sky shown to the frame's half height in the full view
R_AP0, R_AP1 = 0.30, 0.06
R_Z = R_AP1 * 1.05                   # the view when zoomed in: the closed aperture just fills the frame height
FW_SHARP, FW_BROAD = 0.00045, 0.0045  # PSF FWHM in degrees on the sky: one size in sky units, so on screen it grows and shrinks with the zoom           # aperture radius on the sky, opening and closed
SEED = 3

d = np.load(DATA); XI, ETA, G, BPRP = d['xi'], d['eta'], d['g'], d['bprp']
rng = np.random.default_rng(SEED)
FLUX = 10 ** (-0.4 * (G - 14.0))
def colour(bprp):
    c = np.ones((len(bprp), 3))
    ok = np.isfinite(bprp); t = np.clip((bprp[ok] - 0.4) / 1.2, 0, 1)[:, None]
    blue, gold = np.array((0.70, 0.80, 1.0)), np.array((1.0, 0.80, 0.52))
    c[ok] = blue * (1 - t) + gold * t; return c
COL = colour(BPRP)
# twinkle: a smooth random series per star, a few per cent
TW_PH = rng.uniform(0, 2 * np.pi, (len(G), 3)); TW_F = rng.uniform(0.6, 2.2, (len(G), 3))
TW_F = np.maximum(np.round(TW_F * 12.0), 1) / 12.0      # whole cycles in 12 s (360 frames), so the card version loops without a seam
def twinkle(f):
    t = f / FPS; return 1 + 0.06 * np.sin(2 * np.pi * TW_F * t + TW_PH).sum(1) / 3
# oscillations, stylised: five modes per star about a common centre, random phases and slightly different frequencies, so they beat
OS_F = 0.55 * (1 + rng.normal(0, 0.18, (len(G), 5))); OS_PH = rng.uniform(0, 2 * np.pi, (len(G), 5)); OS_A = rng.uniform(0.3, 1.0, (len(G), 5))
OS_A *= np.exp(-0.5 * ((OS_F / 0.55 - 1) / 0.12) ** 2)
def ring(f):
    t = f / FPS; return (OS_A * np.sin(2 * np.pi * OS_F * t + OS_PH)).sum(1) / OS_A.sum(1).clip(1e-6)

def ease(u): u = min(max(u, 0.0), 1.0); return u * u * (3 - 2 * u)
def phase(f, k): a, b = T[k]; return (f - a) / (b - a)

def view(f):
    """sky radius shown to the frame's half height: one eased zoom in after the aperture closes, one eased zoom out, log scale"""
    zi0, zi1 = T['zoomin']; zo0, zo1 = T['zoomout']
    if f < zi0 or f >= zo1: return R_FULL
    if f < zi1: u = ease((f - zi0) / (zi1 - zi0)); return math.exp(math.log(R_FULL) * (1 - u) + math.log(R_Z) * u)
    if f < zo0: return R_Z
    u = ease((f - zo0) / (zo1 - zo0)); return math.exp(math.log(R_Z) * (1 - u) + math.log(R_FULL) * u)

def aperture(f):
    """the reticle: centre and radius on screen, opacity, how much of the stroke is drawn, how far it has closed.
    Its radius is fixed on the sky once closed, so during the zoom in it grows with the field; it fades over the zoom's second half"""
    s = H / 2 / view(f); a0, a1 = T['aperture']; zi0, zi1 = T['zoomin']
    if f < a0 or f >= zi1: return None
    if f < a1:
        draw = ease((f - a0) / 18.0); close = ease((f - a0 - 8) / (a1 - a0 - 8)); r = math.exp(math.log(R_AP0 * 0.92) * (1 - close) + math.log(R_AP1) * close); a = 1.0
    else:
        draw, close, r = 1.0, 1.0, R_AP1; a = 1 - ease((f - zi0 - 0.5 * (zi1 - zi0)) / (0.5 * (zi1 - zi0)))
    return (CX, CY, r * s, a, draw, close)

INK = (238, 230, 212)      # pale white with a hint of brass
def reticle(out, ap):
    """an instrument reticle drawn at twice the size and reduced, so hairlines stay crisp: a stroke that draws itself, a fainter
    second ring, a graticule of fine ticks with longer ones every 30 degrees, a crosshair open at the centre, a soft glow"""
    x, y, r, a, draw, close = ap; S = 2; Wd, Hd = W * S, H * S; cx, cy, R = x * S, y * S, r * S
    lay = Image.new('L', (Wd, Hd)); dr = ImageDraw.Draw(lay); lw = max(2, int(1.4 * S))
    def arc(rr, frac, width, val):
        if frac <= 0: return
        dr.arc((cx - rr, cy - rr, cx + rr, cy + rr), -90, -90 + 360 * frac, fill=val, width=width)
    arc(R, draw, lw, 255)                                  # the main ring, drawn clockwise from the top
    arc(R * 1.075, max(0.0, (draw - 0.25) / 0.75), max(1, lw // 2), 120)    # the fainter outer ring follows it
    nt = 120
    for k in range(int(nt * draw)):                        # ticks appear behind the moving stroke
        t = math.radians(-90 + 360 * k / nt); major = k % 10 == 0; mid = k % 5 == 0
        L = R * (0.055 if major else 0.032 if mid else 0.018); r0 = R * 0.985
        dr.line((cx + r0 * math.cos(t), cy + r0 * math.sin(t), cx + (r0 - L) * math.cos(t), cy + (r0 - L) * math.sin(t)), fill=230 if major else 170, width=lw if major else max(1, lw - 1))
    if draw > 0.6:                                         # crosshair: four short strokes, open at the centre
        g, L = R * 0.06, R * 0.16; v = int(200 * min(1, (draw - 0.6) / 0.4))
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            dr.line((cx + dx * g, cy + dy * g, cx + dx * (g + L), cy + dy * (g + L)), fill=v, width=max(1, lw - 1))
    lay = lay.resize((W, H), Image.LANCZOS)
    glow = lay.filter(ImageFilter.GaussianBlur(6)); m = np.clip(np.asarray(lay, np.float32) / 255 + 0.55 * np.asarray(glow, np.float32) / 255, 0, 1) * a
    # outside the aperture the field dims a little as it closes
    yy, xx = np.mgrid[:H, :W]; inside = np.clip((r - np.hypot(xx - x, yy - y)) / 2.0 + 0.5, 0, 1)
    base = np.asarray(out, np.float32) / 255; base *= (1 - 0.38 * close * a * (1 - inside))[..., None]
    ink = np.array(INK, np.float32) / 255; img = base * (1 - m[..., None]) + ink * m[..., None]
    return Image.fromarray((np.clip(img, 0, 1) * 255 + 0.5).astype(np.uint8))      # rounded, so a vanishing reticle leaves the frame exactly as it was

def after_weight(f, header=True):
    """how much of each pixel shows the After layer: 0 before the wipe, the side the line has swept during it, 1 from then on"""
    if f < T['wipe'][0]: return 0.0
    if f < T['wipe'][1]:
        (x1, y1), (x2, y2) = wipe(f)[0]; yy, xx = np.mgrid[:H, :W]
        side = (x2 - x1) * (yy - y1) - (y2 - y1) * (xx - x1)
        return np.clip(side / 6.0 + 0.5, 0, 1)
    return 1.0

def broadness(f):
    """0 for the sharp PSF, 1 for the broad one, in the Before layer: it ramps in during the zoom in, never switched"""
    zi0, zi1 = T['zoomin']
    if f < zi0: return 0.0
    return ease((f - zi0) / (zi1 - zi0))

def ring_weight(f):
    """the After layer's oscillations: on from the wipe, easing away over the zoom out so the last frame matches frame 0"""
    if f < T['wipe'][0]: return 0.0
    if f < T['zoomout'][0]: return 1.0
    return 1 - ease(phase(f, 'zoomout'))

def wipe(f):
    """the wipe line: a diagonal across the frame, moving from left to right; returns two end points and progress"""
    if f < T['wipe'][0]: u = 0.0
    elif f < T['wipe'][1]: u = ease(phase(f, 'wipe'))
    else: u = 1.0
    if not (T['wipe'][0] <= f < T['wipe'][1]): return None, u
    tilt = 0.35 * H; x = -tilt + (W + 2 * tilt) * u
    return ((x + tilt, 0.0), (x - tilt, float(H))), u

def psf_kernel(fwhm, beta=2.5, size=None):
    a = fwhm / (2 * math.sqrt(2 ** (1 / beta) - 1)); size = size or int(fwhm * 6) | 1
    y, x = np.mgrid[:size, :size] - size // 2; k = (1 + (x * x + y * y) / a ** 2) ** (-beta); return k / k.sum()

def deposit(f, scale, sel=None, amp=None):
    """bilinear deposit of star fluxes (rgb) at screen positions"""
    x = CX + XI * scale; y = CY - ETA * scale; ok = (x > -39) & (x < W + 38) & (y > -39) & (y < H + 38)
    if sel is not None: ok &= sel
    fl = FLUX * (amp if amp is not None else 1)
    img = np.zeros((H + 80, W + 80, 3), np.float32)
    xx, yy = x[ok] + 40, y[ok] + 40; x0, y0 = np.floor(xx).astype(int), np.floor(yy).astype(int); fx, fy = xx - x0, yy - y0
    for dx_, dy_, w_ in ((0, 0, (1 - fx) * (1 - fy)), (1, 0, fx * (1 - fy)), (0, 1, (1 - fx) * fy), (1, 1, fx * fy)):
        for c in range(3): np.add.at(img[..., c], (y0 + dy_, x0 + dx_), fl[ok] * COL[ok, c] * w_)
    return img

def shade(field, q, light=(-0.55, -0.65, 0.52), height=1.0, spec=0.35):
    """a light image read as a surface, lit from the upper left, so each blob is a mound; q sets where the surface saturates"""
    lum = field.sum(2); h = height * 6 * lum / (lum + q)      # saturating: faint light stays flat, each bright star a rounded mound
    gy, gx = np.gradient(h); n = np.dstack([-gx, -gy, np.ones_like(h)]); n /= np.linalg.norm(n, axis=2, keepdims=True)
    L = np.array(light); L = L / np.linalg.norm(L); lam = np.clip((n * L).sum(2), 0, 1)
    hv = L + np.array((0, 0, 1.0)); hv /= np.linalg.norm(hv); sp = np.clip((n * hv).sum(2), 0, 1) ** 24
    w = (lum / (lum + q))[..., None]      # faint light stays unshaded, so the empty field never turns to terrain
    return field * (1 - w) + w * (field * (0.55 + 0.75 * lam)[..., None] + spec * sp[..., None] * field.max())

def stretch(img):
    L = img.sum(2, keepdims=True) / 3 + 1e-12; y = np.arcsinh(L / X0) / np.arcsinh(XW / X0)
    return np.clip(img / L * y, 0, 1)

def roll(img, gain, knee=1.2):
    # a soft highlight roll-off on luminance: linear in the faint stars, compressing towards white so the core keeps its structure
    x = img * gain; L = x.sum(2, keepdims=True) / 3 + 1e-9; Ln = np.arcsinh(L * knee) / np.arcsinh(knee * 6); return np.clip(x / L * Ln, 0, 1)

def tone(img, gain):
    x = img * gain; return np.clip(1 - np.exp(-x), 0, 1)

def background():
    y, x = np.mgrid[:H, :W]; r = np.hypot(x - CX, y - CY) / H
    bg = np.zeros((H, W, 3), np.float32); bg[...] = (0.012, 0.013, 0.02); bg += (0.025 * np.exp(-r * 3))[..., None] * np.array((0.6, 0.65, 1.0))
    return bg

BG = background()
X0, XW = 0.0008, 0.06      # one tone curve for every frame, as a camera with fixed exposure: an arcsinh stretch, X0 its knee, XW its white point
def layer(f, scale, b, rw, amp):
    """one rendering of the field: PSF width interpolated in sky units between sharp and broad, one tone curve"""
    fw = max((FW_SHARP * (1 - b) + FW_BROAD * b) * scale, 1.3)
    wb = np.clip((15.5 - G) / 2.5, 0.35, 1.0); a2 = amp * (1 + rw * 0.22 * wb * ring(f) / 0.6)
    pts = deposit(f, scale, amp=a2)
    k = psf_kernel(fw, size=min(int(fw * 7) | 1, 401))
    hk = psf_kernel(fw * (2.6 + 0.4 * b), beta=2.2 - 0.6 * b, size=min(int(fw * (16 + 5 * b)) | 1, 801))
    img = np.dstack([fftconvolve(pts[..., c], k, mode='same') + (0.175 + 0.075 * b) * fftconvolve(pts[..., c], hk, mode='same') for c in range(3)])[40:-40, 40:-40]
    if b > 0: img = img * (1 - b) + shade(img, 3 * 0.004, height=1.6, spec=0.3) * b      # mounds ramp in with the broad PSF
    return stretch(img) + BG

def render(f, header=True):
    R = view(f); scale = H / 2 / R; amp = twinkle(f)
    wA = after_weight(f, header)
    if np.isscalar(wA) and wA == 1: img = layer(f, scale, 0.0, ring_weight(f), amp)
    elif np.isscalar(wA) and wA == 0: img = layer(f, scale, broadness(f), 0.0, amp)
    else:
        w3 = wA[..., None]; img = layer(f, scale, 0.0, ring_weight(f), amp) * w3 + layer(f, scale, broadness(f), 0.0, amp) * (1 - w3)
    out = Image.fromarray((np.clip(img, 0, 1) * 255).astype(np.uint8))
    if header and f >= T['slide'][0]:
        u = ease(phase(f, 'slide')); dx = int(round(-1.1 * W * u)); c = Image.new('RGB', (W, H), tuple(int(v * 255) for v in BG[0, 0])); c.paste(out, (dx, 0)); out = c
    ap = aperture(f)
    if ap: out = reticle(out, ap)
    return out

def tracks(header=True):
    n = N_HEADER if header else N_CARD; tr = {'fps': FPS, 'frames': n, 'size': [W, H], 'coords': 'pixels, origin top left', 'aperture': [], 'wipe': [], 'phases': T}
    for f in range(n):
        ap = aperture(f); tr['aperture'].append(None if ap is None else {'cx': round(ap[0], 1), 'cy': round(ap[1], 1), 'r': round(ap[2], 1), 'r_outer': round(ap[2] * 1.075, 1), 'opacity': round(ap[3], 3), 'drawn': round(ap[4], 3), 'closed': round(ap[5], 3)})
        line, u = wipe(f); tr['wipe'].append(None if line is None else {'p1': [round(v, 1) for v in line[0]], 'p2': [round(v, 1) for v in line[1]], 'progress': round(u, 3), 'after_side': 'left of p1 to p2, the side already swept'})
        w = after_weight(f, header); tr.setdefault('after_fraction', []).append(round(float(np.mean(w)), 4))
    json.dump(tr, open(os.path.join(HERE, 'tracks_header.json' if header else 'tracks_card.json'), 'w'), separators=(',', ':'))

SERIF = os.path.join(HERE, '..', '..', '..', '..', 'assets', 'fonts', 'geist-serif-wght-normal.woff2')
def mock(im, f):
    # the page's overlay text, mocked in the site serif for the storyboard only; the film carries no text
    im = im.copy(); dr = ImageDraw.Draw(im); fl = ImageFont.truetype(SERIF, 54); fc = ImageFont.truetype(SERIF, 76)
    line, u = wipe(f)
    if T['zoomin'][1] <= f < T['zoomout'][0]:
        if u < 1: dr.text((90, 80), 'Before', font=fl, fill=(236, 228, 214))
        if u > 0: dr.text((W - 330, H - 150), 'After', font=fl, fill=(236, 228, 214))
    if f >= T['zoomout'][0]: dr.text((90, H - 190), 'Dense Stellar Fields', font=fc, fill=(236, 228, 214))
    return im

def board():
    keys = [(30, 'full cluster, twinkling'), (100, 'aperture closing on the core'), (165, 'blown up: Before, broad PSF'), (202, 'mid wipe'),
            (250, 'After: resolved, ringing (1)'), (262, 'After: resolved, ringing (2)'), (330, 'zooming out'), (375, 'sliding out (header only)')]
    f_ = ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf', 22); tw = 640; th = 360
    S = Image.new('RGB', (2 * tw + 30, 4 * (th + 44) + 10), (22, 22, 24)); dr = ImageDraw.Draw(S)
    for i, (f, lab) in enumerate(keys):
        im = render(f); im.save(os.path.join(HERE, f'key_{f:03d}.png')); im = mock(im, f)
        x = 10 + (i % 2) * (tw + 10); y = 10 + (i // 2) * (th + 44); S.paste(im.resize((tw, th), Image.LANCZOS), (x, y + 32)); dr.text((x + 4, y + 4), f'frame {f}: {lab}', fill=(225, 225, 225), font=f_)
    S.save(os.path.join(HERE, 'storyboard.png')); print('storyboard.png')

if __name__ == '__main__':
    cmd = sys.argv[1] if len(sys.argv) > 1 else 'board'
    if cmd == 'board': board()
    elif cmd == 'tracks': tracks(True); tracks(False)
    elif cmd == 'check':      # the After fraction never falls from the wipe's start to the end of the zoom out (and, in the header, to the end)
        bad = []
        for hdr, n in ((True, N_HEADER), (False, N_CARD)):
            fr = [float(np.mean(after_weight(f, hdr))) for f in range(n)]; end = n if hdr else T['zoomout'][1]
            bad += [(hdr, f) for f in range(T['wipe'][0] + 1, end) if fr[f] < fr[f - 1] - 1e-9]
        print('CHECK', 'OK' if not bad else 'FAIL', bad[:10]); sys.exit(1 if bad else 0)
    elif cmd == 'diffcheck':      # diffcheck DIR: frame-to-frame difference over the zoom in and the zoom out; no spike above 3 times its local median
        d_ = sys.argv[2]; g = lambda i: np.asarray(Image.open(os.path.join(d_, f'f_{i:04d}.png')).convert('RGB'), np.float32)
        worst = (0, None); bad = []
        for k, (a, b) in (('zoom in', (T['zoomin'][0] - 6, T['zoomin'][1] + 6)), ('zoom out', (T['zoomout'][0] - 6, min(T['zoomout'][1] + 6, N_CARD)))):
            prev = g(a); dd = {}
            for f in range(a + 1, b):
                cur = g(f); dd[f] = float(np.abs(cur - prev).mean()); prev = cur
            for f in dd:
                nb = [dd[j] for j in range(f - 5, f + 6) if j != f and j in dd]; med = float(np.median(nb)); r = dd[f] / max(med, 0.02)
                if r > worst[0]: worst = (r, (k, f, round(dd[f], 3), round(med, 3)))
                if r > 3: bad.append((k, f, round(dd[f], 3), round(med, 3), round(r, 2)))
        print('DIFFCHECK', 'OK' if not bad else 'FAIL', 'max ratio', round(worst[0], 2), 'at', worst[1], bad[:10]); sys.exit(1 if bad else 0)
    elif cmd == 'imgcheck':      # the same on rendered frames: share of 40 px tiles that read as resolved, from the wipe to the zoom out's end
        # scale aware: a difference of Gaussians matched to the sharp PSF's width on screen in this frame, relative to the tile's mean
        # brightness; calibrated on frame 175 (all Before, ratios at most 0.02) and frame 240 (all After, at least 0.2), threshold 0.08
        from scipy import ndimage as ndi
        d_ = sys.argv[2]; prev = -1.0; bad = []; trace = []
        for f in range(T['wipe'][0], T['zoomout'][1]):
            a_ = np.asarray(Image.open(os.path.join(d_, f'f_{f:04d}.png')).convert('L'), np.float32)
            sg = max(FW_SHARP * H / 2 / view(f), 1.3) / 2.355
            dog = ndi.gaussian_filter(a_, sg) - ndi.gaussian_filter(a_, 3 * sg)
            hp = (dog ** 2).reshape(H // 40, 40, W // 40, 40).mean((1, 3)) ** 0.5; mu = a_.reshape(H // 40, 40, W // 40, 40).mean((1, 3)) + 2
            lit = mu - 2 > float(np.asarray(BG).mean()) * 255 + 4      # only tiles that hold light: empty sky around the cluster is neither Before nor After
            v = float((hp / mu > 0.08)[lit].mean()) if lit.any() else 1.0; trace.append((f, round(v, 3)))
            if v < prev - 0.02: bad.append((f, round(prev, 3), round(v, 3)))
            prev = max(prev, v)
        print('IMGCHECK', 'OK' if not bad else 'FAIL', 'start', trace[0], 'wipe end', [t for t in trace if t[0] == T['wipe'][1]], 'min after wipe', min(v for f, v in trace if f >= T['wipe'][1]), bad[:10])
    elif cmd == 'cardrange':      # cardrange OUTDIR A B: the HAYDN card version, frames A to B-1 (no slide; frame 360 is frame 0)
        out, a, b = sys.argv[2], int(sys.argv[3]), int(sys.argv[4]); os.makedirs(out, exist_ok=True)
        for f in range(a, b):
            p = os.path.join(out, f'f_{f:04d}.png')
            if not os.path.exists(p): render(f, header=False).save(p)
    elif cmd == 'range':      # range OUTDIR A B: frames A to B-1, skipping frames already written
        out, a, b = sys.argv[2], int(sys.argv[3]), int(sys.argv[4]); os.makedirs(out, exist_ok=True)
        for f in range(a, b):
            p = os.path.join(out, f'f_{f:04d}.png')
            if not os.path.exists(p): render(f).save(p)
    elif cmd == 'frames':
        os.makedirs(os.path.join(HERE, 'frames'), exist_ok=True)
        for f in (int(v) for v in sys.argv[2:]): render(f).save(os.path.join(HERE, 'frames', f'f_{f:04d}.png'))
