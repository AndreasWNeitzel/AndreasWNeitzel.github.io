"""Shared geometry for the Visualisations header: the camera of the star-cutaway render, its projection, the layer
radii and the interior of model 4, acoustic ray paths traced through the model, and the fold that turns the flat
section into the octant cut.

Every stage draws through `project`, so the silhouette, the cut and the layer radii sit on the same pixels as the
rendered segment (figures/heroes/blender_star_cutaway.py: camera at 14 radii, 30 degrees above the equator on the
cut's bisector, photospheric radius 0.28 of the frame height, octant cut)."""
import json, math, os
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)                                   # _local/renders/vishead
H5 = '/home/aneitzel/projects/stellar-explorer-data/stellar_data_real.h5'
CACHE = os.path.join(ROOT, 'cache', 'model4.npz')

W, H, FPS = 1920, 1080, 30
CAM_EL, CAM_D, R_FRAC = math.radians(30.0), 14.0, 0.28

# layer radii, fractions of the photospheric radius (model 4, zones.json of segment 2)
R_EPS50, R_CORE, R_CZ, R_CHR, R_COR = 0.1046, 0.2785, 0.7315, 1.012, 1.62
LAYERS = (R_EPS50, R_CORE, R_CZ, 1.0, R_CHR)

# ---------------------------------------------------------------------------------------------------- camera
CAM_DIR = np.array([math.cos(CAM_EL), 0.0, math.sin(CAM_EL)])
CAM_POS = CAM_DIR * CAM_D
FWD = -CAM_DIR
RIGHT = np.cross(FWD, [0, 0, 1.0]); RIGHT /= np.linalg.norm(RIGHT)
UP = np.cross(RIGHT, FWD)
K_PIX = H * R_FRAC / math.tan(math.asin(1.0 / CAM_D))          # focal length in pixels: silhouette radius 0.28 H
R_PIX = H * R_FRAC                                              # silhouette radius in pixels (302.4)
CX, CY = W / 2, H / 2


def project(P, zoom=1.0):
    """World points (..., 3) to pixel coordinates (..., 2) and camera depth (...)."""
    P = np.asarray(P, float); d = P - CAM_POS
    x, y, z = d @ RIGHT, d @ UP, d @ FWD
    k = K_PIX * zoom
    return np.stack([CX + k * x / z, CY - k * y / z], -1), z


def disc(rho, alpha):
    """A point of the flat section: the plane through the centre facing the camera, at radius rho and screen angle
    alpha (0 to the right, counter-clockwise). Returned in world coordinates, so it projects like everything else."""
    rho, alpha = np.broadcast_arrays(np.asarray(rho, float), np.asarray(alpha, float))
    return rho[..., None] * (np.cos(alpha)[..., None] * RIGHT + np.sin(alpha)[..., None] * UP)


# ---------------------------------------------------------------------------------------------------- the octant cut
def e_phi(ph): return np.array([math.cos(ph), math.sin(ph), 0.0])
Z = np.array([0.0, 0.0, 1.0])
Q = math.pi / 4
# three quarter-disc faces as (a, b): points rho (cos t a + sin t b), t in [0, pi/2]; same orientation as the render
FACES = {'left': (Z, e_phi(-Q)), 'right': (Z, e_phi(Q)), 'floor': (e_phi(-Q), e_phi(Q))}


def face_pt(face, rho, t):
    a, b = FACES[face]; rho, t = np.broadcast_arrays(np.asarray(rho, float), np.asarray(t, float))
    return rho[..., None] * (np.cos(t)[..., None] * a + np.sin(t)[..., None] * b)


def in_cut(D):
    """True for unit directions inside the removed octant (upper hemisphere, within 45 degrees of the camera's azimuth)."""
    D = np.asarray(D); return (D[..., 2] > 0) & (np.abs(np.arctan2(D[..., 1], D[..., 0])) < Q)


def screen_angle(P):
    p, _ = project(P); c, _ = project(np.zeros(3))
    return math.atan2(-(p[1] - c[1]), p[0] - c[0])


# The screen directions of the three creases seen from the core: the pole (up), the left and the right equator points.
# Between consecutive creases lies one face, so the flat section splits into three sectors that fold onto the faces.
A_POLE = screen_angle(Z); A_LEFT = screen_angle(e_phi(-Q)); A_RIGHT = screen_angle(e_phi(Q))


def fold(rho, alpha, s):
    """The flat section folded by s (0 flat, 1 on the faces). Each point keeps its radius and its fraction of the way
    across its sector; its direction turns from the section plane onto the face along the great circle between them.
    Returns world points."""
    rho = np.asarray(rho, float); alpha = np.mod(np.asarray(alpha, float), 2 * math.pi)
    rho, alpha = np.broadcast_arrays(rho, alpha)
    out = np.zeros(rho.shape + (3,))
    p = np.mod(A_POLE, 2 * math.pi); l = np.mod(A_LEFT, 2 * math.pi); r = np.mod(A_RIGHT, 2 * math.pi)
    # left sector: from the pole counter-clockwise to the left equator point
    span_l = np.mod(l - p, 2 * math.pi); span_f = np.mod(r - l, 2 * math.pi); span_r = np.mod(p - r, 2 * math.pi)
    da = np.mod(alpha - p, 2 * math.pi)
    for face, lo, span, flip in (('left', 0.0, span_l, False), ('floor', span_l, span_f, False),
                                 ('right', span_l + span_f, span_r, True)):
        m = (da >= lo) & (da < lo + span) if face != 'right' else (da >= lo)
        if not m.any(): continue
        u = (da[m] - lo) / span
        t = (1 - u) * math.pi / 2 if flip else u * math.pi / 2       # the right face is entered from its equator end
        d1 = face_pt(face, 1.0, t)
        d0 = disc(1.0, alpha[m])
        d = slerp(d0, d1, s)
        out[m] = d * rho[m][:, None]
    return out


def slerp(a, b, s):
    a = a / np.linalg.norm(a, axis=-1, keepdims=True); b = b / np.linalg.norm(b, axis=-1, keepdims=True)
    c = np.clip((a * b).sum(-1), -1, 1); om = np.arccos(c)[..., None]
    so = np.sin(om); small = so < 1e-6
    w0 = np.where(small, 1 - s, np.sin((1 - s) * om) / np.where(small, 1, so))
    w1 = np.where(small, s, np.sin(s * om) / np.where(small, 1, so))
    return w0 * a + w1 * b


# ---------------------------------------------------------------------------------------------------- the model
def model():
    """Radius grid, sound speed, photospheric radius and the GYRE eigenfunction of the l = 2 mode nearest nu_max."""
    if os.path.exists(CACHE):
        z = np.load(CACHE); return {k: z[k] for k in z.files}
    import h5py
    h = h5py.File(H5, 'r'); p = h['profiles']['4']; g = h['gyre']['4']
    x = p['x'][:]; o = np.argsort(x)
    l, f = g['l'][:], g['freq_uHz'][:]
    out = dict(x=x[o], c=p['c_sound'][:][o], R=np.array(6.957e10 * 10 ** h['track']['log_R'][4]),
               numax=np.array(3427.7), gx=g['x_profile'][:])
    for L in (0, 1, 2):
        i = np.where(l == L)[0]; j = i[np.argmin(abs(f[i] - 3427.7))]
        out[f'xi{L}'] = g['modes'][str(j)]['xi_r'][:]; out[f'nu{L}'] = np.array(f[j])
    os.makedirs(os.path.dirname(CACHE), exist_ok=True); np.savez(CACHE, **out)
    return out


def ray_path(ell, nu_uHz=3427.7, turns=1.0, n=900):
    """A ray of an acoustic mode of degree ell at frequency nu through model 4, in the section plane: (rho, theta)
    arrays. Rays refract by the sound-speed gradient, turn where c / r = omega / sqrt(l (l + 1)) and are reflected at
    the surface (Christensen-Dalsgaard 2002, Rev. Mod. Phys. 74, 1073, doi:10.1103/RevModPhys.74.1073, section 3)."""
    m = model(); x, c, R = m['x'], m['c'], float(m['R'])
    om = 2 * math.pi * nu_uHz * 1e-6; L = math.sqrt(ell * (ell + 1))
    xs = np.linspace(1e-4, 1.0, 20000); cs = np.exp(np.interp(xs, x, np.log(c)))
    g = cs / (xs * R) * L / om                          # sin of the angle to the radius direction times ... ; < 1 where the ray travels
    k = np.where(g < 1)[0]; i0 = k[0]; xt = xs[i0]       # inner turning point
    # dtheta/dr = (L c / omega) / (r^2 sqrt(1 - L^2 c^2 / (omega^2 r^2))), in x units; substitute to tame the root at xt
    xx = xt + (1 - xt) * np.linspace(0, 1, 4000) ** 2
    cc = np.exp(np.interp(xx, x, np.log(c))); gg = np.clip(cc / (xx * R) * L / om, 0, 0.999999)
    dth = gg / (xx * np.sqrt(1 - gg ** 2))
    th = np.concatenate([[0], np.cumsum(0.5 * (dth[1:] + dth[:-1]) * np.diff(xx))])
    half = th[-1]                                        # surface to turning point
    # one bounce: surface -> turning point -> surface, then repeat with rotation 2 half
    down_r, down_t = xx[::-1], half - th[::-1]
    up_r, up_t = xx, half + th
    br = np.concatenate([down_r, up_r[1:]]); bt = np.concatenate([down_t, up_t[1:]])
    nb = int(math.ceil(turns * 2 * math.pi / (2 * half)))
    rr = np.concatenate([br] + [br[1:]] * (nb - 1)); tt = np.concatenate([bt] + [bt[1:] + 2 * half * i for i in range(1, nb)])
    keep = tt <= turns * 2 * math.pi + 1e-9
    s = np.linspace(0, 1, n); arc = np.concatenate([[0], np.cumsum(np.hypot(np.diff(rr), rr[1:] * np.diff(tt)))])
    arc /= arc[keep][-1]; m_ = keep
    return np.interp(s, arc[m_], rr[m_]), np.interp(s, arc[m_], tt[m_]), xt, 2 * half


if __name__ == '__main__':
    import sys
    print('pole, left, right screen angles (deg):', [round(math.degrees(a), 1) for a in (A_POLE, A_LEFT, A_RIGHT)])
    print('centre', project(np.zeros(3))[0], 'pole', project(Z)[0], 'silhouette radius', R_PIX)
    for ell in (2, 20, 75):
        r, t, xt, step = ray_path(ell); print('l', ell, 'turning radius', round(xt, 3), 'bounce angle deg', round(math.degrees(step), 1))
