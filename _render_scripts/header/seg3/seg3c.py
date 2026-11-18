"""Research header, segment 3, merged concept: the aperture and the broad-to-sharp wipe of seg3.py (v4) with the
giants, oscillation humps and colour magnitude diagram of seg3b.py. No grid, no splits, no text in the film.

  0 to 45      the whole cluster, twinkling
  45 to 100    the reticle draws itself and closes on the core
  100 to 160   one eased zoom into the core, landing at 4 arcsec = 60 px; the PSF ramps from HAYDN's to a broad one
  150 to 195   Before: a 4 arcsec hairline grid draws over the broad field and the cells fill with their light; one pixel is
               outlined and its blended light curve shows on a plate
  195 to 235   the diagonal wipe is the split: ahead of the line 4 arcsec pixels and the broad PSF; behind it a band of 2, 1,
               0.5 and 0.25 arcsec, about 90 px each, every finer pixel with a sharper PSF; behind the band 0.25 arcsec and the
               sharp PSF. Cells nest on the cluster centre and flip one by one with a short crossfade as the line passes
  235 to 245   the 0.25 arcsec blocks melt into the smooth sharp field
  245 to 270   the camera eases out to the giants' framing
  262 to 300   resolved: six giants get rings, leaders and oscillation humps; the stars pulse at their own rates
  300 to 360   the members fly into the colour magnitude diagram
  360 to 435   the diagram holds, twinkling gently
  435 to 480   the points fly back to their stars as the view widens; frame 480 is frame 0
  480 to 510   header only: the cluster slides out

Real: the Gaia members of M13 (positions, G, BP-RP). Drawn: the two PSFs, the twinkle, the light curve, the humps and the
pulse rates (stylised, ordered by brightness only). Nothing from HAYDNsim is used or shown.
Usage: seg3c.py board | range OUTDIR A B | loopcheck | diffcheck DIR [N] | tracks
"""
import json, math, os, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import seg3 as S
import seg3b as B
from seg3 import W, H, CX, CY, XI, ETA, G, BPRP, FLUX, BG, ease

S.TW_F[:] = np.maximum(np.round(S.TW_F * 16.0), 1) / 16.0      # twinkle repeats every 16 s, so the 480-frame card loops
S.X0 = 0.00015      # the one tone curve's knee for this film: low enough that the 4 arcsec cells read; fixed for every frame
T = dict(wide=(0, 45), aperture=(45, 100), zoomin=(100, 160), grid=(150, 168), fill=(156, 180), blend=(172, 205), wipe=(195, 235),
         melt=(235, 245), easeout=(245, 270), resolved=(262, 300), cmd=(300, 360), hold=(360, 435), back=(435, 480), slide=(480, 510))
R_LAND = 540 / (60 / (4 / 3600))      # 4 arcsec = 60 px
R_GIANT = B.R_CORE                    # the giants' framing, 4 arcsec = 30 px
PSF_SHARP, PSF_BROAD = 0.4, 6.0       # arcsec FWHM: HAYDN-like and Kepler-like, illustrative
SC = [4.0, 2.0, 1.0, 0.5, 0.25]       # the pixel scales of the split, arcsec
BAND = 90.0                           # px per sub-band behind the wipe line
def optics(pix): return max(1.5 * pix, PSF_SHARP)
N, N_HEADER = 480, 510
R_FULL, R_AP0, R_AP1, R_Z = S.R_FULL, S.R_AP0, S.R_AP1, S.R_Z
ARC = 1 / 3600.0
def ph(f, k): a, b = T[k]; return min(max((f - a) / (b - a), 0.0), 1.0)

def lerp_log(a, b, u): return math.exp(math.log(a) * (1 - u) + math.log(b) * u)
def view(f):
    if f < T['zoomin'][0] or f >= T['back'][1]: return R_FULL
    if f < T['zoomin'][1]: return lerp_log(R_FULL, R_LAND, ease(ph(f, 'zoomin')))
    if f < T['easeout'][0]: return R_LAND
    if f < T['easeout'][1]: return lerp_log(R_LAND, R_GIANT, ease(ph(f, 'easeout')))
    if f < T['back'][0]: return R_GIANT
    return lerp_log(R_GIANT, R_FULL, ease(ph(f, 'back')))

def aperture(f):
    """the v4 reticle: draws and closes during the aperture beat, fixed on the sky so it grows with the zoom, fading in its second half"""
    s = H / 2 / view(f); a0, a1 = T['aperture']; zi0, zi1 = T['zoomin']
    if f < a0 or f >= zi1: return None
    if f < a1:
        draw = ease((f - a0) / 18.0); close = ease((f - a0 - 8) / (a1 - a0 - 8)); r = math.exp(math.log(R_AP0 * 0.92) * (1 - close) + math.log(R_AP1) * close); a = 1.0
    else:
        draw, close, r = 1.0, 1.0, R_AP1; a = 1 - ease((f - zi0 - 0.5 * (zi1 - zi0)) / (0.5 * (zi1 - zi0)))
    return (CX, CY, r * s, a, draw, close)

def zoom_psf(f):
    """the PSF before the wipe: HAYDN's until the zoom, ramping to the broad one as the zoom lands"""
    return PSF_SHARP if f < T['zoomin'][0] else lerp_log(PSF_SHARP, PSF_BROAD, ease(ph(f, 'zoomin')))

TILT = 0.35 * H; LEN = math.hypot(2 * TILT, H); NX, NY = H / LEN, 2 * TILT / LEN      # the line's unit normal, pointing to the swept side (left, down)
REACH = 4 * BAND + 200                # how far behind the line the band and the grid's fade reach
def line_x(f):
    """x of the line's midpoint at mid height: starts with every pixel ahead, ends with every pixel past REACH behind"""
    u = ease(ph(f, 'wipe')); x0 = -TILT - 10; x1 = W + TILT + REACH / NX + 10; return x0 + (x1 - x0) * u
def sdist(f, x, y):
    """signed perpendicular distance in px behind the line (positive: already swept); the line runs from (xm + TILT, 0) to (xm - TILT, H)"""
    xm = line_x(f); return (xm - (y - H / 2) * (2 * TILT / H) - x) * NX

def pulse(f, amp):
    """each star pulses at its own stylised rate (brighter giants slower), from the wipe's end, easing away over the flight into the diagram"""
    if not (T['melt'][1] <= f < T['cmd'][1]): return amp
    pw = ease((f - T['melt'][1]) / 20.0) * (1 - ease(ph(f, 'cmd')))
    return amp * (1 + 0.25 * pw * np.clip((15.5 - G) / 2.5, 0.2, 1) * np.sin(2 * math.pi * B.NU * f / 30.0))

def blend_spot():
    """a blob in the zoomed Before view made of several comparably bright stars inside the broad PSF, near the centre"""
    sg = S.FW_BROAD / 2.355; best = None
    cand = np.where((np.hypot(XI, ETA) < 0.025) & (G < 16.0))[0]
    for k in cand:
        dd = np.hypot(XI - XI[k], ETA - ETA[k]); m = dd < 1.2 * sg
        fl = np.sort(FLUX[m])[::-1]
        if len(fl) >= 3:
            sc = fl[1:4].sum() / fl[0]
            if best is None or sc > best[0]: best = (sc, k, np.where(dd < 2.0 * sg)[0])
    return best[1], best[2]
SPOT, SPOT_STARS = blend_spot()

def glyph_blend(d, x, y, w, h):
    """the light curve of the blended spot: every star under the broad PSF, weighted by it, each at its own rate; no clean rhythm"""
    t = np.linspace(0, 6, 240); s = np.zeros_like(t); rng = np.random.default_rng(7); sg = S.FW_BROAD / 2.355
    for k in SPOT_STARS:
        wk = FLUX[k] * math.exp(-0.5 * (math.hypot(XI[k] - XI[SPOT], ETA[k] - ETA[SPOT]) / sg) ** 2)
        for m in range(4): s += wk * np.sin(2 * math.pi * B.NU[k] * (1 + 0.07 * (m - 1.5)) * t + rng.uniform(0, 6))
    s += 0.3 * np.abs(s).max() * rng.normal(0, 1, len(t)); s = (s - s.mean()) / (np.abs(s).max() + 1e-9)
    d.line([(x + w * u / t[-1], y + h / 2 - h * 0.42 * v) for u, v in zip(t, s)], fill=(238, 230, 212, 255), width=3, joint='curve')

# the colour magnitude diagram: colours by BP-RP, pushed further apart than the sky's
def cmd_colour(bprp):
    c = np.ones((len(bprp), 3)) * 0.85; ok = np.isfinite(bprp); t = np.clip((bprp[ok] - 0.35) / 1.0, 0, 1)[:, None]
    c[ok] = np.array((0.55, 0.70, 1.0)) * (1 - t) + np.array((1.0, 0.70, 0.38)) * t; return c
CMDCOL = cmd_colour(BPRP)
CMDX, CMDY, CMDOK = B.CMDX, B.CMDY, B.CMDOK
CMD_ORDER = np.argsort(-G)      # faint first, so the bright giants sit on top

# the reticle of seg3.py v4 with two changes for the zoom: ticks and crosshair keep a fixed size on screen, and the crosshair fades
# out by frame 115 while the ring carries on
def reticle(out, ap, xa=1.0):
    """an instrument reticle drawn at twice the size and reduced, so hairlines stay crisp: a stroke that draws itself, a fainter
    second ring, a graticule of fine ticks with longer ones every 30 degrees, a crosshair open at the centre, a soft glow"""
    x, y, r, a, draw, close = ap; S = 2; Wd, Hd = W * S, H * S; cx, cy, R = x * S, y * S, r * S      # S is the supersampling factor here
    lay = Image.new('L', (Wd, Hd)); dr = ImageDraw.Draw(lay); lw = max(2, int(1.4 * S))
    def arc(rr, frac, width, val):
        if frac <= 0: return
        dr.arc((cx - rr, cy - rr, cx + rr, cy + rr), -90, -90 + 360 * frac, fill=val, width=width)
    arc(R, draw, lw, 255)                                  # the main ring, drawn clockwise from the top
    arc(R * 1.075, max(0.0, (draw - 0.25) / 0.75), max(1, lw // 2), 120)    # the fainter outer ring follows it
    nt = 120
    for k in range(int(nt * draw)):                        # ticks appear behind the moving stroke
        t = math.radians(-90 + 360 * k / nt); major = k % 10 == 0; mid = k % 5 == 0
        L = min(R * (0.055 if major else 0.032 if mid else 0.018), (44 if major else 26 if mid else 14) * S); r0 = R * 0.985      # tick length capped on screen, so a growing ring never throws long lines
        dr.line((cx + r0 * math.cos(t), cy + r0 * math.sin(t), cx + (r0 - L) * math.cos(t), cy + (r0 - L) * math.sin(t)), fill=230 if major else 170, width=lw if major else max(1, lw - 1))
    if draw > 0.6 and xa > 0:                              # crosshair: four short strokes, open at the centre, a fixed size on screen
        g, L = min(R * 0.06, 28 * S), min(R * 0.16, 74 * S); v = int(200 * min(1, (draw - 0.6) / 0.4) * xa)
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            dr.line((cx + dx * g, cy + dy * g, cx + dx * (g + L), cy + dy * (g + L)), fill=v, width=max(1, lw - 1))
    lay = lay.resize((W, H), Image.LANCZOS)
    glow = lay.filter(ImageFilter.GaussianBlur(6)); m = np.clip(np.asarray(lay, np.float32) / 255 + 0.55 * np.asarray(glow, np.float32) / 255, 0, 1) * a
    # outside the aperture the field dims a little as it closes
    yy, xx = np.mgrid[:H, :W]; inside = np.clip((r - np.hypot(xx - x, yy - y)) / 2.0 + 0.5, 0, 1)
    base = np.asarray(out, np.float32) / 255; base *= (1 - 0.38 * close * a * (1 - inside))[..., None]
    ink_ = np.array((238, 230, 212), np.float32) / 255; img = base * (1 - m[..., None]) + ink_ * m[..., None]
    return Image.fromarray((np.clip(img, 0, 1) * 255 + 0.5).astype(np.uint8))      # rounded, so a vanishing reticle leaves the frame exactly as it was

RAMP = 40.0                            # px of line travel over which one cell crossfades to the next scale
INK = np.array((238, 230, 212), np.float32) / 255
_GRID = {}
def gridmask(scale, arcsec):
    """hairline coverage (0 to 1) of the pixel grid of the given size, drawn at twice the size and reduced; cached per view"""
    key = (round(scale, 3), arcsec)
    if key not in _GRID:
        c = arcsec * ARC * scale * 2; L = Image.new('L', (W * 2, H * 2)); d = ImageDraw.Draw(L)
        for x in np.arange((CX * 2) % c, W * 2, c): d.line((x, 0, x, H * 2), fill=255, width=1)
        for y in np.arange((CY * 2) % c, H * 2, c): d.line((0, y, W * 2, y), fill=255, width=1)
        dens = min(1.0, max(0.0, (c / 2 - 3) / 14))      # a dense grid is drawn fainter, so hairlines never wash the picture grey
        _GRID[key] = np.asarray(L.resize((W, H), Image.LANCZOS), np.float32) / 255 * dens
    return _GRID[key]
def ink(img, m, a):
    w = (m * a)[..., None]; return img * (1 - w) + INK * w
_YY, _XX = np.mgrid[:H, :W].astype(np.float32)
def cell_centres(scale, arcsec):
    c = arcsec * ARC * scale; return CX + (np.floor((_XX + 0.5 - CX) / c) + 0.5) * c, CY + (np.floor((_YY + 0.5 - CY) / c) + 0.5) * c

E4 = 15.0      # exposure lift of the 4 arcsec cells, falling as pixel**(log) to 1 at 0.25 arcsec: the blended blocks glow, the sharp field is unchanged
def expo(pix): return E4 ** (math.log(pix / 0.25) / math.log(16.0))

def zoom_lift(f):
    """the Before field's lift: 1 until the zoom is half done, E4 by the time it lands, held until the wipe"""
    return E4 ** ease((f - T['zoomin'][0] - 0.5 * (T['zoomin'][1] - T['zoomin'][0])) / (0.5 * (T['zoomin'][1] - T['zoomin'][0])))

def pixels(f, scale, amp, pix):
    """detector pixels of the given size, hard square cells holding the light that falls in them, through the PSF that goes with them"""
    return S.stretch(B.pixelate(B.field(f, scale, amp, optics(pix)), scale, pix) * expo(pix)) + BG

GRID_A = 0.55
def render(f):
    R = view(f); scale = H / 2 / R; amp = pulse(f, S.twinkle(f))
    if f < T['grid'][0]:                                   # wide, reticle, zoom with the PSF broadening
        img = S.stretch(B.field(f, scale, amp, zoom_psf(f)) * zoom_lift(f)) + BG
    elif f < T['wipe'][0]:                                 # Before: the 4 arcsec grid draws and its cells fill
        u = ease(ph(f, 'fill')); img = S.stretch(B.field(f, scale, amp, zoom_psf(f)) * zoom_lift(f)) + BG
        if u > 0: img = img * (1 - u) + pixels(f, scale, amp, 4.0) * u
        img = ink(img, gridmask(scale, 4.0), GRID_A * ease(ph(f, 'grid')))
    elif f < T['wipe'][1]:                                 # the wipe is the split: nested bands of finer pixels behind the line
        Ls = [pixels(f, scale, amp, p) for p in SC]; w = []
        for j in range(4):                                 # each boundary is judged at the centres of the coarser cells, so no cell is cut
            xc, yc = cell_centres(scale, SC[j]); w.append(np.clip((sdist(f, xc, yc) - j * BAND) / RAMP + 0.5, 0, 1)[..., None])
        img = Ls[4]
        for j in (3, 2, 1, 0): img = Ls[j] * (1 - w[j]) + img * w[j]
        reach = np.ones((H, W, 1), np.float32)
        for j in range(5):                                 # each band draws its own grid; the finest fades past the band's trailing end
            g = reach[..., 0] * ((1 - w[j][..., 0]) if j < 4 else (1 - np.clip((sdist(f, _XX, _YY) - 4 * BAND) / 200.0, 0, 1)))
            img = ink(img, gridmask(scale, SC[j]), GRID_A * g)
            if j < 4: reach = reach * w[j]
    elif f < T['melt'][1]:                                 # the 0.25 arcsec cells melt into the smooth sharp field
        u = ease(ph(f, 'melt')); img = pixels(f, scale, amp, 0.25) * (1 - u) + (S.stretch(B.field(f, scale, amp, PSF_SHARP)) + BG) * u
    else:
        img = S.stretch(B.field(f, scale, amp, PSF_SHARP)) + BG
    out = Image.fromarray((np.clip(img, 0, 1) * 255 + 0.5).astype(np.uint8))
    ap = aperture(f)
    if ap: out = reticle(out, ap, 1 - ease((f - T['zoomin'][0]) / 15.0))
    def fade(a, b, k=10): return min(1.0, max(0.0, (f - a) / k), max(0.0, (b - f) / k))
    O = Image.new('RGBA', (W, H)); d = ImageDraw.Draw(O); oa = 0.0
    if T['blend'][0] <= f < T['blend'][1]:                 # one outlined 4 arcsec pixel near the core and its blended light curve, 360 by 120
        oa = fade(T['blend'][0], T['blend'][1])
        c = 4 * ARC * scale; x0 = CX + B.CELL[0] * c; y0 = CY - (B.CELL[1] + 1) * c; gx, gy = min(x0 + c + 110, W - 420), max(y0 - 230, 60)
        d.rectangle((x0, y0, x0 + c, y0 + c), outline=(238, 230, 212, 255), width=3)
        d.line((x0 + c, y0, gx - 14, gy + 134), fill=(200, 195, 185, 255), width=2)
        B.plate(d, gx, gy, 360, 120); B.glyph_curve(d, gx, gy, 360, 120, B.CELL_STARS, f)
    if T['resolved'][0] + 6 <= f < T['cmd'][0] + 20:       # six giants chosen in the giants' framing, two fixed columns, humps 220 by 110
        oa = fade(T['resolved'][0] + 6, T['cmd'][0] + 20)
        gs = GIANTS; xs_ = CX + XI[gs] * scale; ys_ = CY - ETA[gs] * scale; order = np.argsort(xs_)
        for side, idx in ((0, order[:3]), (1, order[3:])):
            idx = idx[np.argsort(ys_[idx])]
            for r, n in enumerate(idx):
                k = gs[n]; x, y = xs_[n], ys_[n]; gx = 70 if side == 0 else W - 70 - 220; gy = 110 + r * 330
                axx = gx + 220 + 14 if side == 0 else gx - 14
                d.line((x, y, axx, gy + 55), fill=(200, 195, 185, 255), width=2); d.ellipse((x - 11, y - 11, x + 11, y + 11), outline=(238, 230, 212, 255), width=2)
                B.plate(d, gx, gy, 220, 110); B.glyph_hump(d, gx, gy, 220, 110, B.NU[k], B.NU[gs].min(), B.NU[gs].max())
    if oa > 0:
        A = np.asarray(O, np.float32) / 255; a_ = A[..., 3:4] * oa; base = np.asarray(out, np.float32) / 255
        out = Image.fromarray((np.clip(base * (1 - a_) + A[..., :3] * a_, 0, 1) * 255 + 0.5).astype(np.uint8))
    if T['cmd'][0] <= f < T['back'][1]:                    # the members fly into the diagram, hold, and fly back as the view widens
        u = ease(ph(f, 'cmd')); v = ease(ph(f, 'back'))
        x = CX + XI * scale; y = CY - ETA * scale
        base = np.asarray(out, np.float32) / 255 * (1 - 0.85 * u * (1 - v))
        px = (x * (1 - u) + CMDX * u) * (1 - v) + x * v; py = (y * (1 - u) + CMDY * u) * (1 - v) + y * v
        tw = 1 + 2.5 * (S.twinkle(f) - 1)
        L = Image.new('RGB', (W, H)); dl = ImageDraw.Draw(L); vis = CMDOK & (px > -4) & (px < W + 4) & (py > -4) & (py < H + 4)
        for k in CMD_ORDER[vis[CMD_ORDER]]:
            r = max(1.2, 3.2 - 0.25 * (G[k] - 12)); col = tuple(int(255 * min(1.0, c_ * tw[k])) for c_ in CMDCOL[k])
            dl.ellipse((px[k] - r, py[k] - r, px[k] + r, py[k] + r), fill=col)
        a = np.asarray(L, np.float32) / 255 * (u * (1 - v))
        out = Image.fromarray((np.clip(base + a, 0, 1) * 255 + 0.5).astype(np.uint8))
    return out

GIANTS = B.giants_in_view(H / 2 / R_GIANT)

def render_header(f):
    if f < T['slide'][0]: return render(f)
    im = render(f); u = ease(ph(f, 'slide')); c = Image.new('RGB', (W, H), tuple(int(v * 255 + 0.5) for v in BG[0, 0])); c.paste(im, (int(round(-1.1 * W * u)), 0)); return c

def diffcheck(d_, n):
    g = lambda i: np.asarray(Image.open(os.path.join(d_, f'f_{i:04d}.png')).convert('RGB'), np.float32)
    dd = {}; prev = g(0)
    for f in range(1, n):
        cur = g(f); dd[f] = float(np.abs(cur - prev).mean()); prev = cur
    dd[N] = float(np.abs(g(0) - g(N - 1)).mean())
    worst = (0, None); bad = []
    for f in dd:
        nb = [dd[j] for j in range(f - 5, f + 6) if j != f and j in dd]; med = float(np.median(nb)); r = dd[f] / max(med, 0.05)
        if r > worst[0]: worst = (r, f, round(dd[f], 3), round(med, 3))
        if r > 3: bad.append((f, round(dd[f], 3), round(med, 3), round(r, 2)))
    print('DIFFCHECK', 'OK' if not bad else 'FAIL', 'max ratio', round(worst[0], 2), 'at', worst[1:], 'card seam 479->0', round(dd[N], 3), bad[:12])
    return not bad

def board():
    keys = [(30, 'wide'), (75, 'reticle closing'), (130, 'zoom in, PSF broadening'), (162, 'the 4 arcsec grid draws'),
            (185, 'Before: 4 arcsec pixels, one blended light curve'), (205, 'wipe: the band entering'), (213, 'wipe: mid'),
            (222, 'wipe: trailing band'), (240, 'melt to the sharp field'), (285, 'resolved: giants and humps'),
            (330, 'flying into the CMD'), (400, 'CMD held'), (458, 'flying back'), (495, 'header slide')]
    fl = ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf', 22); tw, th = 640, 360
    Bd = Image.new('RGB', (2 * tw + 30, 7 * (th + 44) + 10), (22, 22, 24)); dr = ImageDraw.Draw(Bd)
    os.makedirs(os.path.join(HERE, 'v5'), exist_ok=True)
    for i, (f, lab) in enumerate(keys):
        im = render_header(f); im.save(os.path.join(HERE, 'v5', f'f_{f:04d}.png'))
        x = 10 + (i % 2) * (tw + 10); y = 10 + (i // 2) * (th + 44)
        Bd.paste(im.resize((tw, th), Image.LANCZOS), (x, y + 32)); dr.text((x + 4, y + 4), f'frame {f} ({f / 30:.1f} s): {lab}', fill=(225, 225, 225), font=fl)
    Bd.save(os.path.join(HERE, 'v5', 'storyboard_c.png')); print('storyboard_c.png')

if __name__ == '__main__':
    cmd = sys.argv[1] if len(sys.argv) > 1 else 'board'
    if cmd == 'board': board()
    elif cmd == 'range':
        out_, a, b = sys.argv[2], int(sys.argv[3]), int(sys.argv[4]); os.makedirs(out_, exist_ok=True)
        for f in range(a, b):
            p = os.path.join(out_, f'f_{f:04d}.png')
            if not os.path.exists(p): render_header(f).save(p)
    elif cmd == 'loopcheck':
        a = np.asarray(render(0), np.float32); b = np.asarray(render(N), np.float32); print('LOOPCHECK', 'OK' if np.abs(a - b).max() <= 1 else 'FAIL', 'max', float(np.abs(a - b).max()))
    elif cmd == 'diffcheck': sys.exit(0 if diffcheck(sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else N_HEADER) else 1)
    elif cmd == 'tracks':
        json.dump({'fps': 30, 'frames_card': N, 'frames_header': N_HEADER, 'size': [W, H], 'phases': T, 'text': 'none in the film'}, open(os.path.join(HERE, 'tracks_c.json'), 'w'), indent=1)
