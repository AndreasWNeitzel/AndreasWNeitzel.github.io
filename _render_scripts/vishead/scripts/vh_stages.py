"""Stages 2 to 4 of the Visualisations header, drawn through the render's camera.

Stage 2, the 2D schematic: the star's section facing the viewer, in the site's figure grammar (construction hairlines,
filled marks for the layers of model 4, rays of three acoustic modes traced through the model, the accent ray as
flowing dashes with square nodes where it reflects).
Stage 3, the 3D schematic: the section folds into the octant cut; the sphere gains a graticule and stepped outline
shading, the faces carry the layer loops and, in each face's plane, the traced ray.
Stage 4, the simulation look of Tellurion's oscillation playgrounds: a depth-sorted quad mesh, the surface coloured
by signed displacement on the RdBu map with depth shading and faint dark edges, white nodal lines, and the faces
coloured by the mode's GYRE eigenfunction on a dark-centred diverging map (as in the p- and g-mode cavity page).

All drawing goes through vh_geom.fold and vh_geom.project, so stage 3 and stage 4 sit exactly on the render."""
import math
import numpy as np
from matplotlib import colormaps
from vh_geom import (W, H, R_PIX, CX, CY, R_EPS50, R_CORE, R_CZ, R_CHR, R_COR, CAM_POS, CAM_DIR, RIGHT, UP, Z,
                     A_POLE, A_LEFT, A_RIGHT, FACES, project, fold, face_pt, in_cut, e_phi, model, ray_path)
from vh_raster import hexc, smooth, smoother
import vh_scribble as SC

# ---------------------------------------------------------------------------------------------------- palette (dark)
C = {k: np.array(hexc(v)) for k, v in dict(
    ink='#e8e6e2', ink2='#b4b0ab', muted='#95928d', line='#32302d', lstr='#4a4744', fig='#cdc9c3', mark='#7cb8ff',
    flow='#d8b768', raised='#221f1d', alt='#1a1816', base='#131210', deep='#0c0b0a', red='#ff8462', white='#f5f7ff').items()}


def col(name, a=1.0):
    c = C[name].copy(); c[3] = a; return tuple(c)


def mix(a, b, t):
    a, b = np.asarray(a, float), np.asarray(b, float); return a * (1 - t) + b * t


TAU = 2 * math.pi
DASH = (7.0, 9.0)                       # the accent's dashes in pixels (the site's 3 5 at the figure scale)
DASH_V = 26.0                           # flow speed, pixels per second

# ---------------------------------------------------------------------------------------------------- sectors and meshes
def sectors():
    p = A_POLE % TAU; l = A_LEFT % TAU; r = A_RIGHT % TAU
    sl = (l - p) % TAU; sf = (r - l) % TAU; sr = (p - r) % TAU
    return [('left', p, sl), ('floor', p + sl, sf), ('right', p + sl + sf, sr)]


SECT = sectors()
RROWS = np.unique(np.round(np.concatenate([np.linspace(0, 1, 121), [R_EPS50, R_CORE, R_CZ, 1.0]]), 5))
NCOL = 18


def section_quads():
    """Quads of the section in (rho, alpha), sector by sector: corners (n, 4, 2), centre radius, face index."""
    Q, rc, fi = [], [], []
    for k, (face, a0, span) in enumerate(SECT):
        al = a0 + span * np.linspace(0, 1, NCOL + 1)
        for i in range(len(RROWS) - 1):
            r0, r1 = RROWS[i], RROWS[i + 1]
            for j in range(NCOL):
                Q.append([(r0, al[j]), (r0, al[j + 1]), (r1, al[j + 1]), (r1, al[j])]); rc.append(0.5 * (r0 + r1)); fi.append(k)
    return np.array(Q), np.array(rc), np.array(fi)


SQ, SQ_R, SQ_F = section_quads()
NLAT, NLON = 36, 72


def sphere_quads():
    th = np.radians(np.arange(NLAT + 1) * 5.0); ph = np.radians(-180 + np.arange(NLON + 1) * 5.0)
    T, P = np.meshgrid(th, ph, indexing='ij')
    V = np.stack([np.sin(T) * np.cos(P), np.sin(T) * np.sin(P), np.cos(T)], -1)
    Q = np.stack([V[:-1, :-1], V[:-1, 1:], V[1:, 1:], V[1:, :-1]], 2).reshape(-1, 4, 3)
    cen = Q.mean(1); cen /= np.linalg.norm(cen, axis=1, keepdims=True)
    keep = ~in_cut(cen)
    return Q[keep], cen[keep]


SPH, SPH_C = sphere_quads()


def facing(D):
    """Cosine between the outward normal and the direction to the camera."""
    v = CAM_POS[None] - D; v /= np.linalg.norm(v, axis=-1, keepdims=True); return (D * v).sum(-1)


# ---------------------------------------------------------------------------------------------------- the mode (stage 4)
_m = None
def mode():
    """The l = 2 GYRE mode of model 4 nearest nu_max: radial eigenfunction on the section's radii, and a real
    spherical harmonic of degree 2 about a tilted axis."""
    global _m
    if _m is None:
        M = model(); x, xi = M['gx'], M['xi2']; o = np.argsort(x)
        _m = dict(x=x[o], xi=xi[o] / np.abs(xi).max(), nu=float(M['nu2']))
        a = np.array([0.35, -0.45, 0.82]); a /= np.linalg.norm(a); b = np.cross(a, [0, 0, 1.0]); b /= np.linalg.norm(b)
        _m['a'], _m['b'] = a, b
    return _m


def Y(D):
    m = mode(); da = D @ m['a']; db = D @ m['b']
    return 2.2 * da * db + 0.45 * (3 * da ** 2 - 1) / 2


def xi_disp(r):
    """The radial eigenfunction divided by its local envelope, so its nodes read at every depth (the interior
    amplitude is orders of magnitude below the surface's); faded below the inner turning point, where the mode is
    evanescent."""
    m = mode()
    if 'env' not in m:
        x, xi = m['x'], m['xi']; a = np.abs(xi); env = np.zeros_like(a)
        for i in range(len(x)):
            k = (x > x[i] - 0.06) & (x < x[i] + 0.06); env[i] = a[k].max()
        m['env'] = np.maximum(env, 1e-6)
        m['rt'] = ray_path(2, turns=0.2)[2]
    v = np.interp(r, m['x'], m['xi'] / m['env'])
    return v * smooth((np.asarray(r) - 0.5 * m['rt']) / (1.5 * m['rt']))


RDBU = colormaps['RdBu_r']


def div_dark(v):
    """Diverging map with a dark centre, cool blue to warm red (the cavity page's section)."""
    v = np.clip(v, -1, 1)[..., None]; m = np.abs(v) ** 0.8
    neg = np.array([0.12, 0.42, 0.85]); pos = np.array([0.80, 0.16, 0.20]); mid = np.array([0.075, 0.08, 0.10])
    return np.where(v < 0, mid + (neg - mid) * m, mid + (pos - mid) * m)


# ---------------------------------------------------------------------------------------------------- helpers
def px_section(rho, alpha, s):
    return project(fold(rho, alpha, s))[0]


def loop_alpha(n=720):
    """Section angles for a closed loop running through the three sectors in order."""
    return np.concatenate([a0 + span * np.linspace(0, 1, n // 3, endpoint=False) for _, a0, span in SECT] + [[SECT[0][1] + TAU]])


def visible_runs(P, ok):
    """Split a polyline into runs where ok is True."""
    out, cur = [], []
    for p, k in zip(P, ok):
        if k: cur.append(p)
        elif len(cur) > 1: out.append(np.array(cur)); cur = []
        else: cur = []
    if len(cur) > 1: out.append(np.array(cur))
    return out


def draw_on(P, u):
    if u >= 1: return P
    n = len(P); k = max(2, int(u * (n - 1)) + 1); return P[:k] if u > 0 else P[:0]


def light_dir():
    L = 0.55 * CAM_DIR + 0.62 * UP - 0.55 * RIGHT; return L / np.linalg.norm(L)


LDIR = light_dir()

# section elements, in (rho, alpha)
CELLS = [(0.866, math.radians(a)) for a in (200, 250, 300, 345, 30, 75, 120, 160, 225, 275)]
FLUX = [math.radians(a) for a in (40, 140, 222, 318, 90, 180, 270, 0)]
TICKS = [math.radians(5 + 10 * k) for k in range(36)]


def ray_xy(ell, turns, a0, n=1400, cw=True):
    r, t, xt, step = ray_path(ell, turns=turns, n=n)
    a = a0 - t if cw else a0 + t
    return r, a, xt, step


RAYS2 = {}
def rays2():
    if not RAYS2:
        pts, refl, xt = SC.accent_ray(160)
        acc = np.concatenate(pts); RAYS2['acc'] = (np.hypot(acc[:, 0], acc[:, 1]), np.arctan2(acc[:, 1], acc[:, 0]))
        RAYS2['refl'] = refl; RAYS2['xt'] = xt
        r, a, _, _ = ray_xy(2, 1.15, math.radians(200)); RAYS2['l2'] = (r, a)
        r, a, _, _ = ray_xy(75, 1.0, math.radians(60), 2400, cw=False); RAYS2['l75'] = (r, a)
    return RAYS2


# ---------------------------------------------------------------------------------------------------- one frame of stages 2 to 4
def zone_fill(rc):
    """Flat fills of the layers, stage 2 and 3: gold core, warm radiative zone, darker envelope."""
    out = np.zeros((len(rc), 4))
    out[:] = mix(C['raised'], C['ink'], 0.07)
    out[rc < R_CORE] = mix(C['raised'], C['flow'], 0.28)
    out[rc < R_EPS50] = mix(C['raised'], C['flow'], 0.85)
    env = (rc > R_CZ) & (rc < 1.0); out[env] = mix(C['raised'], C['ink'], 0.025)
    out[:, 3] = 1.0
    return out


def scene(cv, P):
    """Draw stages 2 to 4 into the canvas and return the layer. P holds:
    fold     0 section, 1 octant cut
    fills    opacity of the section's fills (rise at the end of the ink-to-schematic transition)
    k2       opacity of the section-only marks (rays, cells, flux, construction)
    k3       opacity of the 3D-only marks (sphere, graticule, creases, face rays, axis)
    tell     0 schematic, 1 simulation look (quad by quad, sweeping down)
    amp, ph  oscillation amplitude (radii) and phase
    t        seconds, for dash flow
    draw2    draw-on of the section's extra rays (0..1); draw3 draw-on of the face rays
    natives  dict role -> opacity of the native counterparts of the pencil strokes (0 while the strokes stand in)"""
    s = P.get('fold', 0.0); k2 = P.get('k2', 1.0); k3 = P.get('k3', 0.0); te = P.get('tell', 0.0)
    amp = P.get('amp', 0.0); ph = P.get('ph', 0.0); t = P.get('t', 0.0); fills = P.get('fills', 1.0)
    nat = P.get('natives', {}); natk = lambda role: nat.get(role, 1.0)
    flow_off = -DASH_V * t
    osc = amp * math.cos(ph)

    # ---- quads: sphere (from the fold onward) and section/faces, with per-quad blend to the simulation look
    allq, allc, alld, alle = [], [], [], []
    if k3 > 0 or te > 0:
        D = SPH; Dc = SPH_C
        f = facing(Dc); vis = f > 0.0
        yv = Y(Dc[vis]); disp = (1 + osc * yv * np.sign(mode()['xi'][-1]) * -1)
        Qw = D[vis] * (1 + osc * Y(D[vis].reshape(-1, 3)).reshape(-1, 4))[..., None]
        Qp, dep = project(Qw); dep = dep.mean(1)
        # stage 3 tone: stepped Lambert bands between raised and ink
        lam = np.clip((Dc[vis] @ LDIR), 0, 1)
        tone3 = mix(C['raised'][None, :3], C['ink'][None, :3], (0.02 + 0.10 * lam)[:, None])
        # stage 4: RdBu of the signed displacement with Tellurion's depth shade
        val = yv * math.cos(ph) * (1 if amp > 0 else 0) * 1.1
        rgb4 = RDBU(0.5 + 0.5 * np.clip(val, -1, 1))[:, :3]
        z = Dc[vis] @ CAM_DIR; shade = 0.5 + 0.5 * np.clip((z + 1.25) / 2.5, 0, 1)
        rgb4 = rgb4 * shade[:, None]
        yy = Qp[:, :, 1].mean(1); v = np.clip((yy - (CY - R_PIX)) / (2 * R_PIX), 0, 1)
        m = smooth((te - 0.6 * v) / 0.4) if te > 0 else np.zeros(len(yy))
        rgb = tone3 * (1 - m[:, None]) + rgb4 * m[:, None]
        a = np.full(len(rgb), min(1.0, k3 + te))
        allq += list(Qp); allc += list(np.c_[rgb, a]); alld += list(dep); alle += list(np.c_[np.zeros((len(m), 3)), 0.16 * m * a])
    nsph = len(allq)

    # section / faces
    rq = SQ[..., 0]; aq = SQ[..., 1]
    W3 = fold(rq, aq, s)
    if amp > 0:
        Dn = W3 / np.maximum(np.linalg.norm(W3, axis=-1, keepdims=True), 1e-9)
        W3 = W3 * (1 + osc * Y(Dn.reshape(-1, 3)).reshape(Dn.shape[:-1]) * np.minimum(rq, 1) ** 6)[..., None]
    Qp, dep = project(W3); dep = dep.mean(1)
    base = zone_fill(SQ_R)
    fb = np.array([1.0, 1.45, 1.22])[SQ_F]                       # face tones: left, floor (lit from above), right
    fb = 1 + (fb - 1) * s
    rgb3 = np.clip(base[:, :3] * fb[:, None], 0, 1)
    Dc = W3.mean(1); Dc = Dc / np.maximum(np.linalg.norm(Dc, axis=-1, keepdims=True), 1e-9)
    val = xi_disp(SQ_R) * Y(Dc) * math.cos(ph) * 1.25
    rgb4 = div_dark(val)
    z = (W3.mean(1) @ CAM_DIR); shade = 0.62 + 0.38 * np.clip((z + 1.0) / 2.0, 0, 1)
    rgb4 = rgb4 * shade[:, None] * fb[:, None] ** 0.5
    yy = Qp[:, :, 1].mean(1); v = np.clip((yy - (CY - R_PIX)) / (2 * R_PIX), 0, 1)
    m = smooth((te - 0.6 * v) / 0.4) if te > 0 else np.zeros(len(yy))
    rgb = rgb3 * (1 - m[:, None]) + rgb4 * m[:, None]
    allq += list(Qp); allc += list(np.c_[rgb, np.full(len(rgb), fills)]); alld += list(dep + 100)   # faces after the sphere
    alle += list(np.zeros((len(m), 4)))                           # the section is drawn smooth, without mesh edges
    order = np.argsort(-np.array(alld)) if te > 0 else np.arange(len(allq))
    if te > 0:                                                    # Tellurion sorts by depth; keep faces after the sphere
        sph = [i for i in order if i < nsph]; fac = [i for i in order if i >= nsph]; order = sph + fac
    allq = [allq[i] for i in order]; allc = [allc[i] for i in order]; alle = [alle[i] for i in order]
    # fill: the quads with their own colour as a hairline edge too, so no seams show between them
    cv.polys(allq, fc=allc, ec=[tuple(c) for c in allc], lw=0.6)
    if te > 0:
        ne = sum(1 for i in order if i < nsph)
        cv.polys(allq[:ne], fc=[(0, 0, 0, 0)] * ne, ec=alle[:ne], lw=1.0)

    # ---- sphere lines (stage 3): graticule, silhouette, axis
    k3l = k3 * (1 - smooth(te / 0.6))
    if k3l > 0:
        segs = []
        for th in np.radians(np.arange(15, 180, 15)):
            ph_ = np.linspace(-math.pi, math.pi, 721); D = np.stack([np.sin(th) * np.cos(ph_), np.sin(th) * np.sin(ph_), np.full_like(ph_, math.cos(th))], 1)
            segs += visible_runs(project(D)[0], (facing(D) > 0.01) & ~in_cut(D))
        for p_ in np.radians(np.arange(-180, 180, 15)):
            th_ = np.linspace(0.001, math.pi - 0.001, 361); D = np.stack([np.sin(th_) * math.cos(p_), np.sin(th_) * math.sin(p_), np.cos(th_)], 1)
            segs += visible_runs(project(D)[0], (facing(D) > 0.01) & ~in_cut(D))
        cv.lines(segs, col('muted', 0.30 * k3l * smooth((s - 0.3) / 0.7)), lw=0.8)
        a = np.linspace(0, TAU, 900); sil = CX + R_PIX * np.cos(a), CY - R_PIX * np.sin(a)
        cv.lines([np.stack(sil, 1)], col('ink', 0.95 * k3l), lw=1.5)
        # the rotation axis beyond the poles
        top = project(np.array([[0, 0, 1.0], [0, 0, 1.36]]))[0]
        bot = project(np.array([[0, 0, -1.0], [0, 0, -1.40]]))[0]
        bot_ok = np.hypot(bot[:, 0] - CX, bot[:, 1] - CY) > R_PIX
        bseg = project(np.array([[0, 0, -z_] for z_ in np.linspace(1.0, 1.40, 40)]))[0]
        bseg = bseg[np.hypot(bseg[:, 0] - CX, bseg[:, 1] - CY) > R_PIX + 2]
        cv.lines([top] + ([bseg] if len(bseg) > 1 else []), col('muted', 0.7 * k3l), lw=0.8, dashes=(12, 3, 2, 3))

    # ---- section lines: layer loops (fold with the section)
    kl = 1 - smooth(te / 0.5)
    al = loop_alpha()
    for rho, cname, lw, a, role in ((R_EPS50, 'flow', 1.0, 0.9, 'corefill'), (R_CORE, 'flow', 1.1, 0.95, 'core'),
                                    (R_CZ, 'fig', 1.0, 0.9, 'cz'), (1.0, 'ink', 1.5, 1.0, 'surface'), (R_CHR, 'red', 0.9, 0.55, None)):
        k = kl * (natk(role) if role else fills)
        if k <= 0: continue
        Pp = px_section(np.full_like(al, rho), al, s)
        cv.lines([Pp], col(cname, a * k), lw=lw)
    # creases (3D)
    if k3l > 0:
        segs = [project(np.linspace([0, 0, 0], d, 60))[0] for d in (Z, e_phi(-math.pi / 4), e_phi(math.pi / 4))]
        cv.lines(segs, col('ink2', 0.85 * k3l), lw=1.0)

    # ---- section-only marks (fade during the fold)
    k2e = k2 * (1 - smooth(s / 0.45))
    if k2e > 0:
        # cells and flux (fold with the section)
        segs = []
        for i, (rc, ac) in enumerate(CELLS):
            c = np.array([rc * math.cos(ac), rc * math.sin(ac)]); q = np.linspace(0, TAU, 120)
            xy = c + 0.105 * np.stack([np.cos(q), np.sin(q)], 1)
            segs.append(px_section(np.hypot(xy[:, 0], xy[:, 1]), np.arctan2(xy[:, 1], xy[:, 0]), s))
        cv.lines(segs[:5], col('fig', 0.42 * k2e * natk('cell')), lw=0.85); cv.lines(segs[5:], col('fig', 0.42 * k2e * fills), lw=0.85)
        segs = [px_section(np.linspace(0.34, 0.64, 30), np.full(30, a), s) for a in FLUX]
        cv.lines(segs[:4], col('muted', 0.6 * k2e * natk('flux')), lw=0.9); cv.lines(segs[4:], col('muted', 0.6 * k2e * fills), lw=0.9)
        # rays
        R2 = rays2(); u = P.get('draw2', 1.0)
        for key, a_ in (('l2', 0.32),):
            r, a = R2[key]; Pp = px_section(r, a, s)
            if u > 0: cv.lines([draw_on(Pp, u)], col('fig', a_ * k2e * fills), lw=0.8)
        r, a = R2['acc']; Pp = px_section(r, a, s); ka = k2e * natk('ray')
        gap = P.get('gap', 1.0)
        cv.lines([Pp], col('flow', 0.95 * ka), lw=1.7, dashes=(DASH[0], max(0.01, DASH[1] * gap)), offset=flow_off)
        # the turning circle of the accent ray and the reflection nodes
        at = loop_alpha(); Pp = px_section(np.full_like(at, R2['xt']), at, s)
        cv.lines([Pp], col('mark', 0.75 * k2e * fills), lw=0.9, dashes=(4, 5))
        sq = []
        for i, a in enumerate(R2['refl']):
            pop = smooth((u * 1.3 - i * 0.12) / 0.2)
            if pop <= 0: continue
            c = px_section(np.array([1.0]), np.array([a]), s)[0]; h = 3.6 * pop
            sq.append([(c[0] - h, c[1] - h), (c[0] + h, c[1] - h), (c[0] + h, c[1] + h), (c[0] - h, c[1] + h)])
        cv.polys(sq, fc=[col('flow', ka * fills)] * len(sq))
        # construction: axes, radial dimension ticks, angular scale, corona circle (flat on the screen)
        kc = k2e
        L = 1.32 * R_PIX
        cv.lines([np.array([[CX - L, CY], [CX + L, CY]]), np.array([[CX, CY - L], [CX, CY + L]])], col('muted', 0.5 * kc * fills), lw=0.8, dashes=(12, 3, 2, 3))
        ticks = [np.array([[CX + r * R_PIX, CY - 7], [CX + r * R_PIX, CY + 7]]) for r in (R_EPS50, R_CORE, R_CZ, 1.0)]
        cv.lines(ticks, col('ink2', 0.8 * kc * fills), lw=1.0)
        tk = [np.array([[CX + 1.08 * R_PIX * math.cos(a), CY - 1.08 * R_PIX * math.sin(a)], [CX + 1.15 * R_PIX * math.cos(a), CY - 1.15 * R_PIX * math.sin(a)]]) for a in TICKS]
        on = [abs(((math.degrees(a) - 15) % 30)) < 1 for a in TICKS]
        cv.lines([x for x, o in zip(tk, on) if o], col('muted', 0.7 * kc * natk('tick')), lw=0.9)
        cv.lines([x for x, o in zip(tk, on) if not o], col('muted', 0.55 * kc * fills), lw=0.8)
        a = np.linspace(0, TAU, 900)
        cv.lines([np.stack([CX + R_COR * R_PIX * np.cos(a), CY - R_COR * R_PIX * np.sin(a)], 1)], col('muted', 0.45 * kc * natk('wave')), lw=0.8, dashes=(2, 6))

    # ---- 3D-only marks: the ray in each face's plane and its turning arc
    k3r = k3 * (1 - smooth(te / 0.35)) * smooth((s - 0.8) / 0.2)
    if k3r > 0:
        R2 = rays2(); xt = R2['xt']; u = P.get('draw3', 1.0)
        r, th, _, _ = ray_path(SC.RAY_L, turns=1.0, n=3000)
        segs, arcs = [], []
        for face, off in (('left', 0.30), ('right', 0.85), ('floor', 0.55)):
            tt = th - off; ok = (tt >= 0) & (tt <= math.pi / 2)
            Wp = face_pt(face, r, tt)
            for run in visible_runs(project(Wp)[0], ok): segs.append(draw_on(run, u))
            tq = np.linspace(0, math.pi / 2, 90); arcs.append(project(face_pt(face, np.full_like(tq, xt), tq))[0])
        cv.lines(segs, col('flow', 0.95 * k3r), lw=1.6, dashes=DASH, offset=flow_off)
        cv.lines(arcs, col('mark', 0.7 * k3r), lw=0.9, dashes=(4, 5))

    # ---- simulation look: white nodal lines on the surface and on the faces
    if te > 0:
        kn = smooth((te - 0.5) / 0.5)
        segs = nodal_lines(osc)
        cv.lines(segs, col('white', 0.9 * kn), lw=1.4)
        segs = radial_nodes()
        cv.lines(segs, col('white', 0.22 * kn), lw=0.8)
    return cv.grab()


_nod = {}
def nodal_lines(osc):
    """Y = 0 on the visible surface and along the faces."""
    import matplotlib.pyplot as plt
    if 'surf' not in _nod:
        th = np.linspace(0, math.pi, 361); ph = np.linspace(-math.pi, math.pi, 721); T, P = np.meshgrid(th, ph, indexing='ij')
        D = np.stack([np.sin(T) * np.cos(P), np.sin(T) * np.sin(P), np.cos(T)], -1)
        fig = plt.figure(); cs = plt.contour(P, T, Y(D.reshape(-1, 3)).reshape(T.shape), levels=[0.0]); plt.close(fig)
        paths = []
        for seg_ in cs.allsegs[0]:
            p_, t_ = seg_[:, 0], seg_[:, 1]
            paths.append(np.stack([np.sin(t_) * np.cos(p_), np.sin(t_) * np.sin(p_), np.cos(t_)], 1))
        _nod['surf'] = paths
        fl = []
        for face in FACES:
            tq = np.linspace(0, math.pi / 2, 2000); D = face_pt(face, 1.0, tq); v = Y(D)
            for i in np.where(np.diff(np.sign(v)) != 0)[0]:
                fl.append(np.linspace([0, 0, 0], D[i], 40))
        _nod['face'] = fl
    segs = []
    for Pp in _nod['surf']:
        ok = (facing(Pp) > 0.02) & ~in_cut(Pp)
        segs += visible_runs(project(Pp * 1.002)[0], ok)
    segs += [project(Pp)[0] for Pp in _nod['face']]
    return segs


def radial_nodes():
    if 'rad' not in _nod:
        m = mode(); x, xi = m['x'], m['xi']; roots = x[:-1][np.diff(np.sign(xi)) != 0]
        out = []
        for r in roots:
            if r < 0.05: continue
            for face in FACES:
                tq = np.linspace(0, math.pi / 2, 60); out.append(project(face_pt(face, np.full_like(tq, r), tq))[0])
        _nod['rad'] = out
    return _nod['rad']
