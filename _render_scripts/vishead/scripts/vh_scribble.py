"""Stage 1: a pencil concept sketch of the star on paper, drawing itself stroke by stroke, and the clean element each
stroke straightens into in stage 2.

Every stroke is built from a clean target path in section coordinates (unit photospheric radius, x right, y up), so
the morph to the schematic is a per-point interpolation. The hand is modelled by: an affine error per stroke (offset,
scale, rotation), a radial drift along closed strokes (circles that do not close), low-frequency wobble along the
normal, tremor, overshoot, a pressure profile that sets width and darkness, and a speed profile (slow start and end).
Graphite deposits on the paper's tooth, so light strokes break up and overlapping strokes darken."""
import math, os
import numpy as np
from vh_geom import W, H, R_PIX, CX, CY, R_CORE, R_EPS50, R_CZ, R_COR, ROOT, RIGHT, UP, project, ray_path, model
from vh_raster import Canvas, ribbon, smooth, smoother, blur, hexc

PAPER = '#e9e3d6'; GRAPHITE = np.array([0.20, 0.20, 0.22], np.float32)
SEED = 7


def to_px(xy):
    """Section coordinates (unit radius, y up) to pixels, through the camera, so they match every later stage."""
    xy = np.asarray(xy, float)
    P = xy[..., :1] * RIGHT + xy[..., 1:2] * UP
    return project(P)[0]


# ---------------------------------------------------------------------------------------------------- paper
def paper():
    """Paper colour (H, W, 3) and tooth height (H, W) in [0, 1]. Cached."""
    f = os.path.join(ROOT, 'cache', 'paper.npz')
    if os.path.exists(f):
        z = np.load(f); return z['rgb'], z['tooth']
    rng = np.random.default_rng(11)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    n1 = blur(rng.normal(size=(H, W)).astype(np.float32), 0.7); n2 = blur(rng.normal(size=(H, W)).astype(np.float32), 2.2)
    tooth = 0.65 * n1 / n1.std() + 0.35 * n2 / n2.std()
    tooth = 0.5 + 0.18 * tooth; tooth = np.clip(tooth, 0, 1)
    m1 = blur(rng.normal(size=(H, W)).astype(np.float32), 4.0); m2 = blur(rng.normal(size=(H, W)).astype(np.float32), 14.0)
    mott = 0.6 * m1 / m1.std() + 0.4 * m2 / m2.std()
    fib = np.zeros((H, W), np.float32)
    for _ in range(900):                                     # short paper fibres
        x0, y0 = rng.uniform(0, W), rng.uniform(0, H); a = rng.uniform(0, math.pi); L = rng.uniform(6, 26)
        t = np.linspace(0, 1, 30); cu = rng.normal() * 0.6
        xs = (x0 + L * t * math.cos(a) + cu * 4 * t * t * -math.sin(a)).astype(int); ys = (y0 + L * t * math.sin(a) + cu * 4 * t * t * math.cos(a)).astype(int)
        ok = (xs >= 0) & (xs < W) & (ys >= 0) & (ys < H); fib[ys[ok], xs[ok]] += rng.uniform(0.3, 1.0)
    fib = blur(fib, 0.6)
    base = np.array(hexc(PAPER)[:3], np.float32)
    light = 1.0 + 0.035 * (1 - (xx / W) * 0.6 - (yy / H) * 0.8)          # window light from the upper left
    vig = 1 - 0.07 * (((xx - W / 2) / (W / 2)) ** 2 + ((yy - H / 2) / (H / 2)) ** 2)
    lum = light * vig * (1 + 0.006 * mott + 0.05 * (tooth - 0.5) - 0.03 * fib)
    rgb = base[None, None, :] * lum[..., None]
    rgb[..., 2] *= 0.995
    np.savez_compressed(f, rgb=rgb.astype(np.float32), tooth=tooth.astype(np.float32))
    return rgb, tooth


# ---------------------------------------------------------------------------------------------------- strokes
class Stroke:
    """One pencil stroke. target (N, 2) and sketch (N, 2) in section coordinates; t0, dur in seconds of stage 1;
    width in pixels; role names the stage-2 element it becomes (or 'fade')."""
    def __init__(self, target, sketch, t0, dur, width, role, press=None, dark=0.9):
        self.target, self.sketch, self.t0, self.dur, self.role, self.dark = target, sketch, t0, dur, role, dark
        n = len(target); s = np.linspace(0, 1, n)
        p = press if press is not None else 1.0
        self.w = 1.25 * width * p * (0.35 + 0.65 * np.clip(np.sin(np.pi * np.clip(s, 0.02, 0.98)) ** 0.35, 0, 1))

    def progress(self, t):
        u = np.clip((t - self.t0) / self.dur, 0, 1)
        return smoother(u) if u < 1 else 1.0


def arclen(P):
    d = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))]); return d / max(d[-1], 1e-9)


def normals(P):
    d = np.gradient(P, axis=0); d /= np.maximum(np.linalg.norm(d, axis=1, keepdims=True), 1e-9)
    return np.stack([-d[:, 1], d[:, 0]], 1)


def hand(target, rng, wob=1.0, drift=0.0, affine=1.0, tremor=1.0):
    """A hand-made version of a clean path (same number of points, same order)."""
    P = np.asarray(target, float); s = arclen(P); n = normals(P); c = P.mean(0)
    ang = rng.normal(0, 0.03) * affine; sc = 1 + rng.normal(0, 0.025, 2) * affine
    Rm = np.array([[math.cos(ang), -math.sin(ang)], [math.sin(ang), math.cos(ang)]])
    Q = (P - c) @ Rm.T * sc + c + rng.normal(0, 0.012, 2) * affine
    L = np.linalg.norm(np.diff(P, axis=0), axis=1).sum()          # stroke length in radii: wobble scales with it, gently
    k = min(1.0, 0.35 + L / 3)
    off = np.zeros(len(P))
    for f, a in ((1.3, 0.010), (3.7, 0.005), (9.0, 0.0018)):
        off += a * k * wob * np.sin(2 * math.pi * f * s + rng.uniform(0, 2 * math.pi))
    tr = blur(rng.normal(size=len(P)), max(len(P) / 90, 0.8)); tr = tr / max(tr.std(), 1e-9) * 0.0011 * tremor
    off += tr + drift * s
    return Q + n * off[:, None]


def circle(rho, a0, turns=1.0, n=400, cx=0.0, cy=0.0):
    a = a0 + np.linspace(0, 2 * math.pi * turns, n)
    return np.stack([cx + rho * np.cos(a), cy + rho * np.sin(a)], 1)


def seg(p, q, n=40): t = np.linspace(0, 1, n)[:, None]; return np.asarray(p) * (1 - t) + np.asarray(q) * t


def pol(rho, a): return np.array([rho * math.cos(a), rho * math.sin(a)])


def ray_bounce(ell, M=120):
    """One surface-to-surface bounce of the ray of degree ell: (rho, theta) with M samples, and the bounce angle."""
    r, t, xt, step = ray_path(ell, turns=1.0, n=4000)
    k = np.searchsorted(t, step); r1, t1 = r[:k + 1], t[:k + 1]
    s = np.linspace(0, 1, M); a = arclen(np.stack([r1 * np.cos(t1), r1 * np.sin(t1)], 1))
    return np.interp(s, a, r1), np.interp(s, a, t1), step, xt


RAY_L, RAY_N, RAY_A0 = 20, 6, math.radians(118)       # the accent ray: degree, bounces, angle of its first reflection


def accent_ray(M=120):
    """The accent ray in section coordinates: RAY_N bounces, each M points, plus the reflection angles."""
    rb, tb, step, xt = ray_bounce(RAY_L, M)
    pts, refl = [], []
    for k in range(RAY_N):
        a = RAY_A0 - (tb + k * step)                    # clockwise
        pts.append(np.stack([rb * np.cos(a), rb * np.sin(a)], 1)); refl.append(RAY_A0 - k * step)
    refl.append(RAY_A0 - RAY_N * step)
    return pts, refl, xt


def strokes():
    rng = np.random.default_rng(SEED); S = []
    D = math.radians
    # the outline: a little more than a turn, started at the upper left, drifting outward so it does not close
    tg = circle(1.0, D(112), 1.07); S.append(Stroke(tg, hand(tg, rng, 1.0, 0.035), 0.00, 0.50, 3.0, 'surface'))
    tg = circle(1.0, D(205), 0.36, 160); S.append(Stroke(tg, hand(tg, rng, 1.2, -0.015), 0.54, 0.20, 2.2, 'surface', dark=0.7))
    tg = circle(R_CZ, D(100), 1.05); S.append(Stroke(tg, hand(tg, rng, 1.3, 0.03), 0.80, 0.38, 2.5, 'cz'))
    tg = circle(R_CORE, D(80), 1.08, 240); S.append(Stroke(tg, hand(tg, rng, 1.6, -0.02), 1.24, 0.22, 2.4, 'core'))
    # the core scribbled in: a tight jittery spiral, which collapses onto the half-power circle
    n = 420; a = D(30) + np.linspace(0, 2 * math.pi * 5.5, n); rr = np.linspace(0.16, 0.025, n) * (1 + 0.12 * np.sin(np.linspace(0, 37, n)))
    sk = np.stack([rr * np.cos(a), rr * np.sin(a)], 1); sk = hand(sk, rng, 0.6, 0.0, 0.5)
    tg = np.stack([R_EPS50 * np.cos(a), R_EPS50 * np.sin(a)], 1)
    S.append(Stroke(tg, sk, 1.50, 0.34, 2.1, 'corefill', dark=0.95))
    # radiative zone: wavy arrows outward, which straighten into radial flux lines
    t = 1.90
    for k, ang in enumerate((40, 140, 222, 318)):
        a = D(ang + rng.normal(0, 4)); p0, p1 = pol(0.34, a), pol(0.64, a)
        tg = seg(p0, p1, 80); u = np.linspace(0, 1, 80)
        wav = 0.026 * np.sin(2 * math.pi * 3.2 * u) * np.sin(np.pi * u) ** 0.5
        sk = tg + np.stack([-math.sin(a), math.cos(a)]) * wav[:, None]; sk = hand(sk, rng, 0.6, 0, 0.6)
        S.append(Stroke(tg, sk, t, 0.08, 2.0, 'flux')); t += 0.09
        tip = sk[-1]; d = (sk[-1] - sk[-6]); d /= np.linalg.norm(d); nn = np.array([-d[1], d[0]])
        for sgn in (1, -1):
            hd = seg(tip - 0.05 * d + sgn * 0.03 * nn, tip, 12); S.append(Stroke(hd, hand(hd, rng, 0.3, 0, 0.2), t, 0.025, 1.9, 'fade'))
            t += 0.025
    # convective envelope: curled arrows, which close into convection cells
    t += 0.03
    for k, ang in enumerate((200, 250, 300, 345, 30)):
        a = D(ang + rng.normal(0, 3)); c = pol(0.866, a); r0 = 0.085
        sgn = 1 if k % 2 else -1
        q = a + math.pi * 0.2 + sgn * np.linspace(0, 2 * math.pi * 0.86, 140)
        sk = np.stack([c[0] + r0 * np.cos(q) * (1 + 0.08 * np.linspace(0, 1, 140)), c[1] + r0 * 0.9 * np.sin(q)], 1)
        sk = hand(sk, rng, 0.8, 0, 0.6)
        q2 = a + math.pi * 0.2 + sgn * np.linspace(0, 2 * math.pi, 140)
        tg = np.stack([c[0] + 0.105 * np.cos(q2), c[1] + 0.105 * np.sin(q2)], 1)
        S.append(Stroke(tg, sk, t, 0.085, 2.0, 'cell')); t += 0.09
        tip = sk[-1]; d = sk[-1] - sk[-5]; d /= np.linalg.norm(d); nn = np.array([-d[1], d[0]])
        hd = np.concatenate([seg(tip - 0.045 * d + 0.03 * nn, tip, 10), seg(tip, tip - 0.045 * d - 0.03 * nn, 10)])
        S.append(Stroke(hd, hand(hd, rng, 0.3, 0, 0.2), t, 0.03, 1.8, 'fade')); t += 0.03
    # the ray: an amateur's star of straight chords, which bend into the traced ray of degree 20
    t += 0.04
    pts, refl, _ = accent_ray()
    tg = np.concatenate(pts); ch = []
    for k in range(RAY_N):                              # chords bowed part of the way toward the real ray, each by hand
        a0, a1 = refl[k], refl[k + 1]; m = len(pts[k])
        st_ = seg(pol(0.985, a0), pol(0.985, a1), m)
        c = st_ * 0.62 + pts[k] * 0.38
        ch.append(hand(c, rng, 0.5, 0.0, 0.25))
    sk = np.concatenate(ch)
    S.append(Stroke(tg, sk, t, 0.48, 2.2, 'ray', dark=0.85)); t += 0.52
    # corona: sun rays round the limb, which shorten into a scale of ticks
    for k in range(12):
        a = D(15 + 30 * k + rng.normal(0, 3)); L = rng.uniform(0.14, 0.24)
        sk = seg(pol(1.10, a), pol(1.10 + L, a), 20); sk = hand(sk, rng, 0.4, 0, 0.5)
        tg = seg(pol(1.08, D(15 + 30 * k)), pol(1.15, D(15 + 30 * k)), 20)
        S.append(Stroke(tg, sk, t, 0.022, 2.1, 'tick')); t += 0.024
    # oscillation: two pairs of brackets outside the limb, which open into the dashed corona circle
    t += 0.03
    for side in (0, 180):
        for j, rho in enumerate((1.32, 1.43)):
            a = D(side) + np.linspace(-D(13 + 4 * j), D(13 + 4 * j), 50)
            sk = np.stack([rho * np.cos(a), rho * np.sin(a)], 1); sk = hand(sk, rng, 0.5, 0, 0.5)
            a2 = D(side) + np.linspace(-D(26), D(26), 50); tg = np.stack([R_COR * np.cos(a2), R_COR * np.sin(a2)], 1)
            S.append(Stroke(tg, sk, t, 0.045, 2.0, 'wave')); t += 0.05
    # a little hatching on the envelope, lower right
    t += 0.03
    for k in range(7):
        c = pol(0.86, D(-58 + 7 * k)); d = np.array([math.cos(D(35)), math.sin(D(35))]) * 0.075
        sk = seg(c - d, c + d, 16); sk = hand(sk, rng, 0.3, 0, 0.4)
        S.append(Stroke(sk, sk, t, 0.022, 1.6, 'fade', dark=0.55)); t += 0.026
    return S


STROKES = None
def get_strokes():
    global STROKES
    if STROKES is None: STROKES = strokes()
    return STROKES


def end_time(): return max(s.t0 + s.dur for s in get_strokes())


# ---------------------------------------------------------------------------------------------------- rendering
def partial(P, w, u):
    """The first fraction u of a path, with the end point interpolated."""
    n = len(P)
    if u >= 1: return P, w
    x = u * (n - 1); k = int(x); f = x - k
    if k < 1: return None, None
    end = P[k] * (1 - f) + P[min(k + 1, n - 1)] * f
    return np.concatenate([P[:k + 1], end[None]]), np.concatenate([w[:k + 1], w[k:k + 1]])


def draw_graphite(cv, t, straight=0.0, roles_alpha=None, width_to=None):
    """The pencil layer at stage time t (seconds), straightened by `straight` (0 sketch, 1 target). Returns the
    coverage mask (H, W) carrying pressure in its value."""
    for k, st in enumerate(get_strokes()):
        u = st.progress(t)
        if u <= 0: continue
        e = smoother((straight - 0.012 * (k % 9)) / 0.9) if straight > 0 else 0.0
        P = st.sketch * (1 - e) + st.target * e
        w = st.w if width_to is None else st.w * (1 - e) + width_to * e
        a = st.dark * (1 if roles_alpha is None else roles_alpha.get(st.role, 1.0))
        if a <= 0.003: continue
        Pp, wp = partial(to_px(P), w, u)
        if Pp is None: continue
        poly = ribbon(Pp, wp)
        cv.polys([poly], fc=[(1, 1, 1, float(a))])
    m = cv.grab()
    return m[..., 3]


SHEET = dict(cx=W / 2 + 4, cy=H / 2 + 8, w=1340, h=920, rot=math.radians(-0.9))   # the sheet on the dark ground
GROUND = np.array(hexc('#0c0b0a')[:3], np.float32)


def sheet(dy=0.0):
    """The sheet's coverage (H, W) and its cast shadow's opacity (H, W), shifted down by dy pixels."""
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    x, y = xx - SHEET['cx'], yy - SHEET['cy'] - dy; c, s_ = math.cos(SHEET['rot']), math.sin(SHEET['rot'])
    u, v = c * x + s_ * y, -s_ * x + c * y
    d = np.maximum(np.abs(u) - SHEET['w'] / 2, np.abs(v) - SHEET['h'] / 2)
    m = np.clip(0.5 - d, 0, 1)
    sh = blur(np.clip(0.5 - (d - 2), 0, 1), 16)
    out = np.zeros_like(sh); out[12:, 6:] = sh[:-12, :-6]; sh = out * 0.6       # shift without wrapping
    return m, sh


_sheet0 = None
def sheet_rgb(rgb_paper, dy=0.0, under=None):
    """Paper confined to the sheet, with its shadow, over `under` (default the plain ground). RGB (H, W, 3)."""
    global _sheet0
    if dy == 0.0:
        if _sheet0 is None: _sheet0 = sheet(0.0)
        m, sh = _sheet0
    else:
        m, sh = sheet(dy)
    base = np.broadcast_to(GROUND, rgb_paper.shape) if under is None else under
    base = base * (1 - sh[..., None])
    if dy != 0.0:                                        # the paper texture travels with the sheet
        k = int(round(dy)); rgb_paper = np.roll(rgb_paper, k, 0)
    return base * (1 - m[..., None]) + rgb_paper * m[..., None]


def graphite_on_paper(cov, k=1.0):
    """Composite a coverage mask onto the sheet as graphite catching on the tooth. Returns RGB (H, W, 3)."""
    rgb, tooth = paper()
    A = np.clip(cov, 0, 1)
    dep = A * np.clip(0.30 + 2.0 * (tooth - 0.5) + 0.5 * A, 0, 1) * k
    dep = np.clip(dep, 0, 0.8)
    drawn = rgb * (1 - dep[..., None]) + GRAPHITE[None, None, :] * dep[..., None]
    return sheet_rgb(drawn)
