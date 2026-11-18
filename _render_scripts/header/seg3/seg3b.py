"""Research header, segment 3, second concept: what finer pixels do for a globular cluster. Storyboard stills only.

The sequence, on the same M13 members and renderer as seg3.py:
  1 wide      the whole cluster, twinkling
  2 today     a camera zoom into the core; a hairline grid of 4 arcsecond pixels (Kepler's scale) fades in, then each pixel
              fills with the summed light of the stars inside it; one pixel is ringed and its light curve, a blend of the
              stars inside it, is drawn beside it
  3 HAYDN     the grid splits in steps to 2, 1, 0.5 and 0.25 arcseconds (the white paper's pixel scale), each split rebinning
              the light, until the blocks become the stars
  4 resolved  the sharp field; six of the brightest giants by G get a leader to a small hump of oscillation power whose place
              is set by the star's brightness (brighter giants lower in frequency); the stars pulse at matching rates
  5 payoff    the stars lift off and fly into a colour magnitude diagram of the members' own Gaia BP-RP and G, which form
              the giant branch; one thin ridge line runs along it
  6 return    the points fly back to the wide cluster, and the loop closes on frame 0

Real: positions, G and BP-RP of the Gaia members (Gaia is incomplete in the crowded core, so the field holds fewer stars
than the cluster does). The two pixel scales: 4 arcseconds for Kepler and about 0.25 for HAYDN, from the Voyage 2050
white paper (Miglio et al. 2021). Drawn: the PSFs, the twinkle, the light curve, the oscillation humps and their rates
(stylised, ordered only by brightness), and the ridge line (a running median of the members' own giant branch, not a model).
No figure from HAYDNsim is used or shown.
Usage: seg3b.py board
"""
import json, math, os, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import seg3 as S
from seg3 import W, H, CX, CY, XI, ETA, G, BPRP, FLUX, COL, BG, ease

R_WIDE, R_CORE = 0.30, 0.02                     # sky radius to half height: wide view, and the core view where 4 arcsec is about 30 px
ARC = 1 / 3600.0
SCALES = [4.0, 2.0, 1.0, 0.5, 0.25]             # arcseconds: Kepler, then the splits down to HAYDN's
T = dict(wide=(0, 45), zoom=(45, 90), grid=(90, 105), fill=(105, 130), blend=(130, 165), split=(165, 245), sharpen=(245, 255),
         resolved=(255, 320), cmd=(320, 410), back=(410, 450))
N = 450                                         # the card loop; frame 450 is frame 0
N_HEADER = 480                                  # the header adds the slide
T['slide'] = (450, 480)
S.TW_F[:] = np.maximum(np.round(S.TW_F * 15.0), 1) / 15.0      # twinkle repeats every 15 s, so the card loops
INK = np.array((238, 230, 212)) / 255.0
def ph(f, k): a, b = T[k]; return min(max((f - a) / (b - a), 0.0), 1.0)

def view(f):
    if f < T['zoom'][0] or f >= T['back'][1]: return R_WIDE
    if f < T['zoom'][1]: u = ease(ph(f, 'zoom')); return math.exp(math.log(R_WIDE) * (1 - u) + math.log(R_CORE) * u)
    if f >= T['back'][0]: u = ease(ph(f, 'back')); return math.exp(math.log(R_CORE) * (1 - u) + math.log(R_WIDE) * u)
    return R_CORE

# stylised oscillation frequency of each star: brighter (lower G) giants lower; a common factor so the pulse rates read on screen
NU = 1.6 * 10 ** (0.4 * 0.6 * (G - 14.5))       # illustrative units, ordered by brightness only

def optics(arcsec):
    """the PSF width that goes with a pixel scale: about 1.5 pixels, never sharper than 0.35 arcseconds (illustrative)"""
    return max(1.5 * arcsec, 0.35)

def field(f, scale, amp, psf_arcsec):
    """the star light through a PSF of the given FWHM on the sky, with a faint halo; linear"""
    fw = max(psf_arcsec * ARC * scale, 1.3); pts = S.deposit(f, scale, amp=amp)
    k = S.psf_kernel(fw, size=min(int(fw * 7) | 1, 401)); hk = S.psf_kernel(fw * 2.6, beta=2.2, size=min(int(fw * 16) | 1, 801))
    return np.dstack([S.fftconvolve(pts[..., c], k, mode='same') + 0.175 * S.fftconvolve(pts[..., c], hk, mode='same') for c in range(3)])[40:-40, 40:-40]

def pixelate(img, scale, arcsec):
    """block average the image into detector pixels of the given size on the sky, aligned on the cluster centre"""
    c = arcsec * ARC * scale
    if c < 1.5: return img
    ix = np.floor((np.arange(W) + 0.5 - CX) / c).astype(int); iy = np.floor((np.arange(H) + 0.5 - CY) / c).astype(int)
    ix -= ix.min(); iy -= iy.min(); lab = iy[:, None] * (ix.max() + 1) + ix[None, :]; n = np.bincount(lab.ravel())
    out = np.empty_like(img)
    for ch in range(3): out[..., ch] = (np.bincount(lab.ravel(), img[..., ch].ravel()) / n)[lab]
    return out

E4 = 7.0      # exposure lift at 4 arcsec; it falls to 1 at 0.25 arcsec as the pixels shrink (log scale), shared by every stage
def expo(arcsec): return E4 ** (math.log(arcsec / 0.25) / math.log(16.0))

def stage(f, scale, amp, arcsec):
    """detector pixels of the given size, each a flat square holding the summed light of the stars inside it"""
    return pixelate(field(f, scale, amp, optics(0.25)), scale, arcsec) * expo(arcsec)

def gridlines(img, scale, arcsec, alpha):
    """a hairline pixel grid, drawn at twice the size and reduced"""
    if alpha <= 0: return img
    c = arcsec * ARC * scale * 2; alpha *= min(1.0, (c / 2 - 3) / 14)      # a dense grid fades: hairlines must not become a grey wash
    if alpha <= 0: return img
    L = Image.new('L', (W * 2, H * 2)); d = ImageDraw.Draw(L)
    x0 = (CX * 2) % c; y0 = (CY * 2) % c
    for x in np.arange(x0, W * 2, c): d.line((x, 0, x, H * 2), fill=255, width=1)
    for y in np.arange(y0, H * 2, c): d.line((0, y, W * 2, y), fill=255, width=1)
    m = np.asarray(L.resize((W, H), Image.LANCZOS), np.float32)[..., None] / 255 * alpha * 0.55
    return img * (1 - m) + INK * m

def blend_cell():
    """the 4 arcsec pixel near the core holding the most comparably bright stars"""
    c = 4 * ARC; r = np.hypot(XI, ETA) < 0.006; i = np.floor(XI / c).astype(int); j = np.floor(ETA / c).astype(int)
    best = None
    for key in set(zip(i[r], j[r])):
        m = (i == key[0]) & (j == key[1]); fl = np.sort(FLUX[m])[::-1]
        if len(fl) >= 3:
            sc = fl[1:4].sum() / fl[0]
            if best is None or sc > best[0]: best = (sc, key, np.where(m)[0])
    return best[1], best[2]
CELL, CELL_STARS = blend_cell()

def glyph_curve(d, x, y, w, h, stars, t0):
    """a small light curve: the stars' stylised oscillations summed, as one pixel records them"""
    t = np.linspace(0, 6, 220); s = np.zeros_like(t)
    rng = np.random.default_rng(7); c0 = np.array((XI[stars].mean(), ETA[stars].mean())); near = np.where(np.hypot(XI - c0[0], ETA - c0[1]) < 6 * ARC)[0]
    for k in near:      # the stars inside and the light spilled from neighbours, each at its own rate: no clean rhythm
        wk = FLUX[k] * math.exp(-0.5 * (np.hypot(XI[k] - c0[0], ETA[k] - c0[1]) / (2.5 * ARC)) ** 2)
        for m in range(4): s += wk * np.sin(2 * math.pi * NU[k] * (1 + 0.07 * (m - 1.5)) * t + rng.uniform(0, 6))
    s += 0.35 * np.abs(s).max() * rng.normal(0, 1, len(t))
    s = (s - s.mean()) / (np.abs(s).max() + 1e-9)
    pts = [(x + w * u / t[-1], y + h / 2 - h * 0.42 * v) for u, v in zip(t, s)]
    d.line(pts, fill=(238, 230, 212, 255), width=3, joint='curve')

def plate(d, x, y, w, h, pad=14):
    """a soft dark backing plate, so a glyph reads over the stars: its edge feathered, so no box shows in the field"""
    r = pad * 1.4; m = int(3 * r) + pad      # the canvas reaches past the blur's tail, so the feather is never cut into a box edge
    P = Image.new('L', (int(w + 2 * m), int(h + 2 * m))); ImageDraw.Draw(P).rounded_rectangle((m - pad, m - pad, w + m + pad, h + m + pad), radius=16, fill=200)
    P = P.filter(ImageFilter.GaussianBlur(r)); d._image.paste((6, 7, 10, 255), (int(x - m), int(y - m)), P)

def glyph_hump(d, x, y, w, h, nu, lo, hi):
    """a small oscillation power spectrum: a comb of peaks under a hump whose centre is set by nu, placed within the range
    of the giants shown (lo to hi), its spacing shrinking as nu**0.75 as the large separation does; no axis numbers"""
    d.line((x, y + h, x + w, y + h), fill=(150, 145, 135, 255), width=2)
    u = (math.log(nu) - math.log(lo)) / max(1e-6, math.log(hi) - math.log(lo))
    pos = (0.24 + 0.52 * u) * w; dnu = w * 0.05 * (nu / hi) ** 0.75
    for k in range(-5, 6):
        px = x + pos + k * dnu; amp = math.exp(-0.5 * (k / 2.2) ** 2) * (1.0 if k % 2 == 0 else 0.55)
        d.line((px, y + h, px, y + h - h * 0.9 * amp), fill=(238, 230, 212, 255), width=3)

def giants_in_view(scale, n=6):
    x = CX + XI * scale; y = CY - ETA * scale; ok = (x > 360) & (x < W - 360) & (y > 90) & (y < H - 90)      # clear of the glyph columns
    idx = np.where(ok)[0]; return idx[np.argsort(G[idx])[:n]]

def cmd_xy():
    ok = np.isfinite(BPRP); x = np.full(len(G), np.nan); y = np.full(len(G), np.nan)
    x[ok] = 0.47 * W + (BPRP[ok] + 0.2) / 1.8 * 0.46 * W; y[ok] = 0.08 * H + (G[ok] - 11.2) / 9.8 * 0.86 * H
    return x, y, ok
CMDX, CMDY, CMDOK = cmd_xy()
def ridge():
    """a running median of BP-RP along G for the giant branch: the members' own ridge, standing in for an isochrone"""
    sel = CMDOK & (G < 17.2) & (BPRP > 0.65) & (BPRP < 1.8); out = []
    for g0 in np.arange(11.6, 17.2, 0.2):
        m = sel & (np.abs(G - g0) < 0.25)
        if m.sum() > 15: out.append((float(np.median(BPRP[m])), g0))
    return out
RIDGE = ridge()

def render(f):
    R = view(f); scale = H / 2 / R; amp = S.twinkle(f)
    if T['resolved'][0] <= f < T['cmd'][1]:      # each star pulses at its own stylised rate; easing in, and away by the CMD's end
        pw = ease(ph(f, 'resolved') * 4) * (1 - ease(ph(f, 'cmd')))
        amp = amp * (1 + 0.25 * pw * np.clip((15.5 - G) / 2.5, 0.2, 1) * np.sin(2 * math.pi * NU * f / 30.0))
    # before the grid and after the last split: the field through HAYDN's optics, unpixelated
    if f < T['grid'][0] or f >= T['sharpen'][1]:
        img = S.stretch(field(f, scale, amp, optics(0.25))) + BG
    elif f < T['split'][0]:      # the grid draws and the pixels fill together: the sharp field becomes the blocky 4 arcsec view
        u = ease((f - T['grid'][0]) / (T['fill'][1] - T['grid'][0])); a = S.stretch(field(f, scale, amp, optics(0.25))) + BG
        b = S.stretch(stage(f, scale, amp, 4.0)) + BG
        img = gridlines(a * (1 - u) + b * u, scale, 4.0, ease(ph(f, 'grid')))
    elif f < T['split'][1]:      # each split: the finer grid draws over the blocks, then the light rebins into it
        k = (f - T['split'][0]) / (T['split'][1] - T['split'][0]) * 4; i_ = min(int(k), 3); u = ease(min(1.0, max(0.0, (k - i_) * 1.6 - 0.3)))
        a = S.stretch(stage(f, scale, amp, SCALES[i_])) + BG; b = S.stretch(stage(f, scale, amp, SCALES[i_ + 1])) + BG
        img = gridlines(gridlines(a * (1 - u) + b * u, scale, SCALES[i_], 1 - u), scale, SCALES[i_ + 1], min(1.0, (k - i_) * 3))
    else:                        # the 0.25 arcsec blocks melt into the smooth field and the grid fades
        u = ease(ph(f, 'sharpen')); a = S.stretch(stage(f, scale, amp, 0.25)) + BG; b = S.stretch(field(f, scale, amp, optics(0.25))) + BG
        img = gridlines(a * (1 - u) + b * u, scale, 0.25, 1 - u)
    out = Image.fromarray((np.clip(img, 0, 1) * 255 + 0.5).astype(np.uint8))
    def fade(a, b, k=10): return min(1.0, max(0.0, (f - a) / k), max(0.0, (b - f) / k))
    O = Image.new('RGBA', (W, H)); d = ImageDraw.Draw(O); oa = 0.0
    if T['blend'][0] <= f < T['split'][0] + 10:      # the outlined pixel and its blended light curve, 360 by 120 on a dark plate
        oa = fade(T['blend'][0], T['split'][0] + 10)
        c = 4 * ARC * scale; x0 = CX + CELL[0] * c; y0 = CY - (CELL[1] + 1) * c; gx, gy = x0 + c + 90, y0 - 190
        d.rectangle((x0, y0, x0 + c, y0 + c), outline=(238, 230, 212, 255), width=3)
        d.line((x0 + c, y0, gx - 14, gy + 134), fill=(200, 195, 185, 255), width=2)
        plate(d, gx, gy, 360, 120); glyph_curve(d, gx, gy, 360, 120, CELL_STARS, f)
    if T['resolved'][0] <= f < T['cmd'][0] + 20:      # six giants, three to a column at each side, ordered by height; humps 220 by 110 on plates
        oa = fade(T['resolved'][0] + 8, T['cmd'][0] + 20)
        gs = giants_in_view(scale); xs_ = CX + XI[gs] * scale; ys_ = CY - ETA[gs] * scale; order = np.argsort(xs_)
        for side, idx in ((0, order[:3]), (1, order[3:])):
            idx = idx[np.argsort(ys_[idx])]
            for r, n in enumerate(idx):
                k = gs[n]; x, y = xs_[n], ys_[n]; gx = 70 if side == 0 else W - 70 - 220; gy = 110 + r * 330
                ax = gx + 220 + 14 if side == 0 else gx - 14
                d.line((x, y, ax, gy + 55), fill=(200, 195, 185, 255), width=2); d.ellipse((x - 11, y - 11, x + 11, y + 11), outline=(238, 230, 212, 255), width=2)
                plate(d, gx, gy, 220, 110); glyph_hump(d, gx, gy, 220, 110, NU[k], NU[gs].min(), NU[gs].max())
    if oa > 0:
        A = np.asarray(O, np.float32) / 255; a_ = A[..., 3:4] * oa; base = np.asarray(out, np.float32) / 255
        out = Image.fromarray((np.clip(base * (1 - a_) + A[..., :3] * a_, 0, 1) * 255 + 0.5).astype(np.uint8))
    if f >= T['cmd'][0]:
        u = ease(ph(f, 'cmd')); v = ease(ph(f, 'back')) if f >= T['back'][0] else 0.0
        x = CX + XI * scale; y = CY - ETA * scale; xw, yw = x, y      # on the way back the points land where their stars are in the widening view
        base = np.asarray(out, np.float32) / 255 * (1 - 0.85 * u * (1 - v))
        ok = CMDOK; px = (x * (1 - u) + CMDX * u) * (1 - v) + xw * v; py = (y * (1 - u) + CMDY * u) * (1 - v) + yw * v
        L = Image.new('RGB', (W, H)); dl = ImageDraw.Draw(L); vis = ok & (px > 0) & (px < W) & (py > 0) & (py < H)
        for k in np.where(vis)[0][np.argsort(-G[vis])]:
            r = max(0.8, 2.6 - 0.25 * (G[k] - 12)); col = tuple(int(255 * min(1, c_ * 0.95)) for c_ in COL[k])
            dl.ellipse((px[k] - r, py[k] - r, px[k] + r, py[k] + r), fill=col)
        if u > 0.9 and v < 0.5:
            pts = [(0.47 * W + (b + 0.2) / 1.8 * 0.46 * W, 0.08 * H + (g - 11.2) / 9.8 * 0.86 * H) for b, g in RIDGE]
            dl.line(pts, fill=(222, 184, 112), width=3)
        a = np.asarray(L, np.float32) / 255 * (u * (1 - v) if f < T['back'][0] else (1 - v))
        out = Image.fromarray((np.clip(base + a, 0, 1) * 255 + 0.5).astype(np.uint8))
    return out

SERIF = os.path.join(HERE, '..', '..', '..', '..', 'assets', 'fonts', 'geist-serif-wght-normal.woff2')
def board():
    keys = [(30, 'wide: the whole cluster'), (100, 'today: the grid draws as the pixels fill'), (140, 'today: 4″ pixels, one blended light curve'),
            (185, 'HAYDN: split to 2″'), (225, 'HAYDN: split to 0.5″'), (250, 'HAYDN: 0.25″, the stars'),
            (290, 'resolved: giants and their humps'), (370, 'payoff: into the CMD'),
            (405, 'payoff: one giant branch, one age'), (432, 'return to the wide cluster')]
    fs = ImageFont.truetype(SERIF, 54); fl = ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf', 22); tw, th = 640, 360
    B = Image.new('RGB', (2 * tw + 30, 5 * (th + 44) + 10), (22, 22, 24)); dr = ImageDraw.Draw(B)
    for i, (f, lab) in enumerate(keys):
        im = render(f); im.save(os.path.join(HERE, 'v4', f'f_{f:04d}.png'))
        x = 10 + (i % 2) * (tw + 10); y = 10 + (i // 2) * (th + 44)
        B.paste(im.resize((tw, th), Image.LANCZOS), (x, y + 32)); dr.text((x + 4, y + 4), f'frame {f} ({f / 30:.1f} s): {lab}', fill=(225, 225, 225), font=fl)
    B.save(os.path.join(HERE, 'v4', 'storyboard_b.png')); print('storyboard_b.png')

def render_header(f):
    if f < T['slide'][0]: return render(f)
    im = render(f); u = ease(ph(f, 'slide')); c = Image.new('RGB', (W, H), tuple(int(v * 255 + 0.5) for v in BG[0, 0])); c.paste(im, (int(round(-1.1 * W * u)), 0)); return c

def diffcheck(d_, n):
    """frame-to-frame difference over the whole sequence: no spike above 3 times its local median; and the card's loop seam"""
    g = lambda i: np.asarray(Image.open(os.path.join(d_, f'f_{i:04d}.png')).convert('RGB'), np.float32)
    dd = {}; prev = g(0)
    for f in range(1, n):
        cur = g(f); dd[f] = float(np.abs(cur - prev).mean()); prev = cur
    dd[N] = float(np.abs(g(0) - g(N - 1)).mean())      # the card's seam, 449 to 0
    worst = (0, None); bad = []
    for f in dd:
        nb = [dd[j] for j in range(f - 5, f + 6) if j != f and j in dd]; med = float(np.median(nb)); r = dd[f] / max(med, 0.05)
        if r > worst[0]: worst = (r, f, round(dd[f], 3), round(med, 3))
        if r > 3: bad.append((f, round(dd[f], 3), round(med, 3), round(r, 2)))
    print('DIFFCHECK', 'OK' if not bad else 'FAIL', 'max ratio', round(worst[0], 2), 'at', worst[1:], 'card seam 449->0', round(dd[N], 3), bad[:12])
    return not bad

def tracks():
    tr = {'fps': 30, 'frames_header': N_HEADER, 'frames_card': N, 'size': [W, H], 'phases': T,
          'text': 'none in the film; the page shows only the segment caption, Dense Stellar Fields, and the credit line, Stars as Gaia separates them, in its usual caption and credit places'}
    json.dump(tr, open(os.path.join(HERE, 'tracks_b.json'), 'w'), indent=1)

if __name__ == '__main__':
    os.makedirs(os.path.join(HERE, 'v4'), exist_ok=True)
    cmd = sys.argv[1] if len(sys.argv) > 1 else 'board'
    if cmd == 'board': board()
    elif cmd == 'tracks': tracks()
    elif cmd == 'range':      # range OUTDIR A B: header frames A to B-1 (the card loop is frames 0 to 449 of the same render)
        out_, a, b = sys.argv[2], int(sys.argv[3]), int(sys.argv[4]); os.makedirs(out_, exist_ok=True)
        for f in range(a, b):
            p = os.path.join(out_, f'f_{f:04d}.png')
            if not os.path.exists(p): render_header(f).save(p)
    elif cmd == 'diffcheck': sys.exit(0 if diffcheck(sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else N_HEADER) else 1)
    elif cmd == 'loopcheck':      # frame 450 rendered as if the card went on must equal frame 0
        a = np.asarray(render(0), np.float32); b = np.asarray(render(N), np.float32); print('LOOPCHECK', 'OK' if np.abs(a - b).max() <= 1 else 'FAIL', 'max', float(np.abs(a - b).max()))
