"""Spin loops and stills of four photometry and spectroscopy spacecraft: PLATO, Ariel, TESS and Kepler.

Each loop lasts ten seconds. PLATO, TESS and Kepler turn once about the line of sight, so the instrument faces the viewer through
the whole loop; Ariel rocks 35 degrees either way about the axis through its decks, which keeps it upright and its mouth in view. The variant pair shows the NASA models
of TESS and Kepler together at their true relative size, each turning on its own axis.
One hard sun from the upper left, 55 degrees from the camera axis, lights every craft, with a cool soft fill at an eighth of its
strength. Foil reflects the sky; a narrow strip gives a glint and a low band a rim. Craft finished under a hall's soft panels keep
them in their reflections only, at a floor set per craft. The backdrop is fixed.

Geometry. TESS and Kepler use the official NASA models from NASA 3D Resources (github.com/nasa/NASA-3D-Resources), free and
without copyright by that repository's statement: TESS is model (A) with the four hoods and barrels of model (B), plus a feed
tripod added from flight photographs; Kepler is model (A). No official model of PLATO or Ariel was found, so both are built
here as schematics after public ESA material; no agency image, drawing or model enters the output.
Real: the backdrop, the ESO Milky Way panorama eso0932a, credit ESO/S. Brunier, licence CC BY 4.0, slightly darkened, softened by half a pixel and
rotated, https://www.eso.org/public/images/eso0932a/. Stated dimensions below are from the sources named.
Kepler's atlas holds hardware photographs; a technician's glove on one is covered with a patch of the same atlas. Big foil folds are mesh
displacement, as on Gaia's shield, with reflections from a world only glossy rays see; PLATO's wing creases and Ariel's chrome are built the same way.
Schematic: all surface finishes, the lamp direction, which is chosen for legibility and is not the true Sun direction of any
craft, and for PLATO and Ariel every part not given a number below.

  plato : 26 cameras, 24 in four groups of six, each group 9.2 degrees off the common axis, two fast cameras; three panels on
          the body and four on two wings, span about 9 metres, about 31 square metres; payload wedge tilted about 30 degrees,
          read from a flight photograph. After ESA's Plato factsheet and Cosmos spacecraft page, eoPortal, ESA/ATG medialab
          drawings, ESA flight photographs of 2025, and Rauer et al. 2025 (arXiv:2406.05447). Panel sizes are derived from the
          stated span and area, not published.
  ariel : three V groove shells, elliptical primary of 1.1 by 0.7 metres, three pairs of bipods, service module with the array
          underneath. After ESA's Ariel spacecraft page and ESA images of 2021 and 2024. Proportions are read from those
          images and are estimates.
  tess  : scaled to the 3.9 metre span; the model's dish then measures the stated 0.7 metres. After NASA's models and the TESS
          telescope information page. Cell colour follows the flight photographs of NASA SVS 12749.
  kepler: scaled to the 4.7 metre height. Copper insulation follows flight photograph PIA11188. After NASA's models, Koch et
          al. 2010 (arXiv:1001.0268) and the Delta II mission booklet.

Usage, with bpy 4.2 and pillow:
  blender_missions.py still NAME OUT.png [--samples n] [--w n] [--h n] [--phase deg] [--work DIR]
  blender_missions.py sheet NAME OUT.png [as still]                                     eight phases, 45 degrees apart
  blender_missions.py loop NAME DIR [--samples n] [--frames first,last] [--work DIR]    transparent frames into DIR/rgba
  blender_missions.py comp NAME DIR [--work DIR]                                        DIR/rgba over the sky into DIR/f_NNNN.png
WORK holds bg/eso0932a_large.jpg and models/ (the NASA models decoded to arrays); plates and textures are cached beside it. CYCLES_DEVICE=GPU renders on the graphics card.
"""
import argparse, glob, json, math, os, random
import numpy as np
from PIL import Image, ImageFilter

ap = argparse.ArgumentParser()
ap.add_argument('mode'); ap.add_argument('name'); ap.add_argument('out')
ap.add_argument('--samples', type=int, default=64); ap.add_argument('--w', type=int, default=1920); ap.add_argument('--h', type=int, default=800)
ap.add_argument('--phase', type=float, default=0.0); ap.add_argument('--frames', default='0,299'); ap.add_argument('--work', default='')
ap.add_argument('--clay', action='store_true'); ap.add_argument('--theta', type=float); ap.add_argument('--roll', type=float); ap.add_argument('--wing', type=float); ap.add_argument('--sun'); ap.add_argument('--az', type=float); ap.add_argument('--el', type=float)
if __name__ == '__main__': A = ap.parse_args()
else: A = argparse.Namespace(mode='import', name='', out='', samples=64, w=1920, h=1080, phase=0.0, frames='0,359', work=os.environ.get('MISSIONS_WORK', ''), clay=False, theta=None, roll=None, wing=None, sun=None, az=None, el=None)
WORK = os.path.abspath(A.work or (os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '_local', 'renders', 'missions2') if A.mode == 'import' else os.path.dirname(A.out) if A.mode in ('still', 'sheet', 'views', 'match', 'dump') else A.out + '/..'))
TEX = WORK + '/tex'; os.makedirs(TEX, exist_ok=True)
NFR = 300
Image.MAX_IMAGE_PIXELS = None

# ------------------------------------------------------------------- the sky: a fixed plate from the panorama
SKY = {  # galactic longitude at the frame's centre, latitude, width in degrees, roll, gain
    'plato':  dict(l=-46, b=0.0, width=118, roll=-15, gain=1.2),
    'ariel':  dict(l=-30, b=-1.0, width=118, roll=-15, gain=1.0),
    'tess':   dict(l=-16, b=0.0, width=118, roll=-21, gain=1.0),
    'pair':   dict(l=-20, b=0.0, width=118, roll=-18, gain=1.1),
    'tessb':  dict(l=-16, b=0.0, width=118, roll=-21, gain=1.0),
    'kepler': dict(l=32, b=0.0, width=118, roll=-14, gain=1.3),
}
def plate(name, W, H):
    path = f'{TEX}/plate_{name}_{W}x{H}.png'
    if os.path.exists(path): return Image.open(path).convert('RGB')
    s = SKY[name]; im = Image.open(WORK + '/bg/eso0932a_large.jpg').convert('RGB'); pw, ph = im.size; ppd = pw / 360
    half_w = s['width'] / 2 * ppd; half_h = half_w * H / W; r = math.hypot(half_w, half_h) + 4
    # the panorama is centred on the Galactic centre with longitude rising to the left; roll the part of the band we need
    cx = (pw / 2 - s['l'] * ppd) % pw; cy = ph / 2 - s['b'] * ppd
    wide = Image.new('RGB', (pw * 2, ph)); wide.paste(im, (0, 0)); wide.paste(im, (pw, 0))
    box = (int(cx - r), int(cy - r), int(cx + r), int(cy + r))
    if box[0] < 0: box = (box[0] + pw, box[1], box[2] + pw, box[3])
    c = wide.crop(box).rotate(s['roll'], Image.BICUBIC); q = c.width / 2
    c = c.crop((int(q - half_w), int(q - half_h), int(q + half_w), int(q + half_h))).resize((W, H), Image.LANCZOS)
    a = np.asarray(c.filter(ImageFilter.GaussianBlur(0.55)), dtype=np.float32) / 255
    a = np.clip(a - 0.014, 0, 1) ** 1.3 * s['gain'] * 1.2
    y, x = np.mgrid[0:H, 0:W]; u, v = x / W, y / H
    # dark corner at the lower left, for the title; a slight fall off everywhere
    t = np.clip(1 - np.hypot((u - 0.0) / 0.62, (v - 1.0) / 0.5), 0, 1) ** 1.2
    a = a * (1 - 0.72 * t)[..., None] * (1 - 0.24 * np.clip(np.hypot(u - .5, v - .5) / .75, 0, 1) ** 2)[..., None]
    out = Image.fromarray((np.clip(a, 0, 1) * 255 + np.random.default_rng(1).random(a.shape)).astype(np.uint8))
    out.save(path); return out

def composite(fg, bg):
    # the craft, straight alpha, over the sky, with a small photographic glow from the brightest parts
    f = np.asarray(fg.convert('RGBA'), dtype=np.float32) / 255; b = np.asarray(bg, dtype=np.float32) / 255
    al = f[..., 3:4]; o = f[..., :3] * al + b * (1 - al)
    hi = np.clip((f[..., :3] * al - 0.72) / 0.28, 0, 1)
    h = Image.fromarray((hi * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(fg.width / 110))
    o = 1 - (1 - o) * (1 - 0.5 * np.asarray(h, dtype=np.float32) / 255)
    return Image.fromarray((np.clip(o, 0, 1) * 255 + 0.5).astype(np.uint8))

if A.mode == 'comp':
    bg = plate(A.name, A.w, A.h)
    for f in sorted(glob.glob(A.out + '/rgba/f_*.png')):
        composite(Image.open(f), bg).save(A.out + '/' + os.path.basename(f), compress_level=2)
    raise SystemExit

import bpy, bmesh
from mathutils import Matrix, Quaternion, Vector

random.seed(11)
if A.mode != 'import': bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
if A.mode != 'import':
    sc.render.engine = 'CYCLES'; sc.cycles.samples = A.samples; sc.cycles.use_denoising = True; sc.cycles.device = 'CPU'
    sc.cycles.use_adaptive_sampling = True; sc.cycles.adaptive_threshold = float(os.environ.get('NOISE', '0.02'))
    if os.environ.get('CYCLES_DEVICE') == 'GPU':
        pr = bpy.context.preferences.addons['cycles'].preferences
        for kind in ('OPTIX', 'CUDA'):      # the faster backend when the driver offers it
            pr.compute_device_type = kind; pr.get_devices(); gpus = [d for d in pr.devices if d.type == kind]
            if gpus: break
        for dv in pr.devices: dv.use = dv.type == kind
        print('BACKEND', kind, [d.name for d in gpus], flush=True)
        sc.cycles.device = 'GPU'; sc.cycles.denoising_use_gpu = True
    sc.render.resolution_x, sc.render.resolution_y = A.w, A.h; sc.render.resolution_percentage = 100
    sc.render.film_transparent = True
    sc.view_settings.view_transform = 'AgX'; sc.view_settings.look = 'AgX - Medium High Contrast'
    sc.render.image_settings.file_format = 'PNG'; sc.render.image_settings.color_mode = 'RGBA'; sc.render.image_settings.color_depth = '8'
    sc.render.image_settings.compression = 30
    sc.cycles.max_bounces = 7; sc.cycles.glossy_bounces = 5; sc.cycles.diffuse_bounces = 2; sc.cycles.transmission_bounces = 2
    sc.cycles.caustics_reflective = False; sc.cycles.caustics_refractive = False; sc.cycles.sample_clamp_indirect = 8.0
    sc.cycles.texture_limit_render = '2048'; sc.render.use_persistent_data = True

# ------------------------------------------------------------------- textures made here: tiled cells and mirrors
def srgb(x): return np.where(x <= 0.0031308, 12.92 * x, 1.055 * np.maximum(x, 1e-6) ** (1 / 2.4) - 0.055)
def save8(a, p): Image.fromarray((np.clip(a, 0, 1) * 255 + 0.5).astype(np.uint8)).save(p)

def cell_tile(name, nx=8, ny=8, pw=128, ph=88, string=4, base=(0.012, 0.021, 0.085), seed=3, sub=(0.2, 0.19, 0.17), dots=False, faint=False):
    # a tile of nx by ny cells: corners cropped, silver fingers and busbars, cells in strings, each cell's cover glass
    # very slightly out of plane, which is what makes a real array glitter in the Sun
    p = f'{TEX}/{name}'
    if os.path.exists(p + '_a.png'): return p
    rg = np.random.default_rng(seed); W, H = nx * pw, ny * ph
    col = np.zeros((H, W, 3), np.float32); rough = np.zeros((H, W), np.float32); nrm = np.zeros((H, W, 3), np.float32)
    sub = np.array(sub, np.float32); gapx, gapy = max(3, pw // 26), max(3, ph // 20); ch = pw // 9
    strtint = 1 + 0.10 * rg.normal(size=ny // string + 1)
    Y, X = np.mgrid[0:ph, 0:pw]
    for j in range(ny):
        lane = j // string; gy = gapy * (3 if (j + 1) % string == 0 else 1)
        for i in range(nx):
            c = np.array(base, np.float32) * strtint[lane] * (1 + 0.14 * rg.normal()) * np.array((1 + 0.1 * rg.normal(), 1, 1 + 0.06 * rg.normal()))
            x, y = X - gapx, Y; w, h = pw - 2 * gapx, ph - gy
            ins = (x >= 0) & (x < w) & (y >= 0) & (y < h)
            cor = np.minimum(x, w - 1 - x) + np.minimum(y, h - 1 - y) < ch
            cell = ins & ~cor
            t = np.broadcast_to(sub, (ph, pw, 3)).copy()
            t[cell] = c
            fingers = cell & ((x % max(4, pw // 14)) < 1); bus = cell & ((y % (h // 2)) < 2)
            t[fingers] = t[fingers] * 0.7 + (0.008 if faint else 0.09); t[bus] = 0.1 if faint else 0.4
            link = (~ins) & (np.abs((y % (h // 2)) - h // 4) < 3) & (y < h)
            t[link] = (0.2, 0.2, 0.2) if faint else (0.55, 0.55, 0.55)
            if dots: t[cell & (np.hypot(x - w * 0.5, y - h * 0.5) < 5)] = 0.5
            ty, tx = j * ph, i * pw
            col[ty:ty + ph, tx:tx + pw] = t
            rough[ty:ty + ph, tx:tx + pw] = np.where(cell, 0.42, 0.62)
            n = rg.normal(size=2) * 0.011
            nrm[ty:ty + ph, tx:tx + pw] = np.where(cell[..., None], (0.5 + n[0], 0.5 + n[1], 1.0), (0.5, 0.5, 1.0))
    save8(srgb(col), p + '_a.png'); save8(rough, p + '_r.png'); save8(nrm, p + '_n.png'); return p

def mirror_tile(name, nx=6, ny=6, px=96, seed=5):
    # optical solar reflectors: small glued mirror tiles, each a little out of plane, dark lines between
    p = f'{TEX}/{name}'
    if os.path.exists(p + '_a.png'): return p
    rg = np.random.default_rng(seed); W, H = nx * px, ny * px
    col = np.full((H, W, 3), 0.72, np.float32); rough = np.full((H, W), 0.34, np.float32); nrm = np.zeros((H, W, 3), np.float32); nrm[...] = (.5, .5, 1)
    for j in range(ny):
        for i in range(nx):
            n = rg.normal(size=2) * 0.004; b = 1 + 0.012 * rg.normal()
            col[j * px:(j + 1) * px, i * px:(i + 1) * px] *= b; nrm[j * px:(j + 1) * px, i * px:(i + 1) * px, :2] = (.5 + n[0], .5 + n[1])
    m = (np.arange(W) % px < 3)[None, :] | (np.arange(H) % px < 3)[:, None]
    col[m] = 0.03; rough[m] = 0.6
    save8(srgb(col), p + '_a.png'); save8(rough, p + '_r.png'); save8(nrm, p + '_n.png'); return p

# ------------------------------------------------------------------- materials
def gfoil(name, base, rough=0.075, tint=0.2, crease=0.1, metal=1.0, swell=0.0, folds=None, wrink=None):
    # near mirror foil, as on Gaia's shield: its big folds are in the mesh, its fine creases a faint bump, with a slight wander in tone
    m, nt, b, N, L = _base(name); b.inputs['Metallic'].default_value = metal; b.inputs['Roughness'].default_value = rough
    tc = N('ShaderNodeTexCoord'); nz = N('ShaderNodeTexNoise'); nz.inputs['Scale'].default_value = 0.8; nz.inputs['Detail'].default_value = 2.0; L(tc.outputs['Object'], nz.inputs['Vector'])
    mx = N('ShaderNodeMix'); mx.data_type = 'RGBA'; mx.inputs['Factor'].default_value = tint; mx.inputs['A'].default_value = (*base, 1); L(nz.outputs['Color'], mx.inputs['B']); L(mx.outputs['Result'], b.inputs['Base Color'])
    mp = N('ShaderNodeMapping'); mp.inputs['Scale'].default_value = ((wrink[0],) * 3 if wrink else (1.2, 1.2, 1.2)); L(tc.outputs['Object'], mp.inputs['Vector'])
    im = N('ShaderNodeTexImage'); im.image = height_img(crumple_tile); im.projection = 'BOX'; im.projection_blend = 0.3; L(mp.outputs['Vector'], im.inputs['Vector'])
    bp = N('ShaderNodeBump'); bp.inputs['Strength'].default_value = crease; bp.inputs['Distance'].default_value = wrink[1] if wrink else 0.006; L(im.outputs['Color'], bp.inputs['Height']); L(bp.outputs['Normal'], b.inputs['Normal'])
    if folds:      # long soft folds along the craft's axis, stretched noise used as a height, so reflections sweep and do not blotch
        sc_, st_, dist_ = folds; mf = N('ShaderNodeMapping'); mf.inputs['Scale'].default_value = (sc_, sc_ / st_, sc_); L(tc.outputs['Object'], mf.inputs['Vector'])
        nf = N('ShaderNodeTexNoise'); nf.inputs['Scale'].default_value = 1.0; nf.inputs['Detail'].default_value = 1.5; nf.inputs['Roughness'].default_value = 0.35; L(mf.outputs[0], nf.inputs['Vector'])
        bf = N('ShaderNodeBump'); bf.inputs['Strength'].default_value = 1.0; bf.inputs['Distance'].default_value = dist_; L(nf.outputs['Fac'], bf.inputs['Height']); L(bp.outputs['Normal'], bf.inputs['Normal']); L(bf.outputs['Normal'], b.inputs['Normal'])
    if swell:      # a gentle low frequency swell in the blanket, only enough to break the reflections
        ns = N('ShaderNodeTexNoise'); ns.inputs['Scale'].default_value = 3.2; ns.inputs['Detail'].default_value = 2.0; ns.inputs['Roughness'].default_value = 0.45; L(tc.outputs['Object'], ns.inputs['Vector'])
        b2_ = N('ShaderNodeBump'); b2_.inputs['Strength'].default_value = 1.0; b2_.inputs['Distance'].default_value = swell; L(ns.outputs['Fac'], b2_.inputs['Height']); L(bp.outputs['Normal'], b2_.inputs['Normal']); L(b2_.outputs['Normal'], b.inputs['Normal'])
    return m

def _base(name):
    m = bpy.data.materials.new(name); m.use_nodes = True; nt = m.node_tree
    return m, nt, nt.nodes['Principled BSDF'], nt.nodes.new, nt.links.new

def solid(name, base, metal=0.0, rough=0.4, coat=0.0, spec=0.5):
    m, nt, b, N, L = _base(name)
    b.inputs['Base Color'].default_value = (*base, 1); b.inputs['Metallic'].default_value = metal; b.inputs['Roughness'].default_value = rough
    b.inputs['Coat Weight'].default_value = coat; b.inputs['Specular IOR Level'].default_value = spec
    return m

def _save16(h, p):
    h = (h - h.min()) / (h.max() - h.min()); Image.fromarray((h * 65535).astype(np.uint16)).save(p)

def crumple_tile(n=2048, folds=700, seed=7):
    # general blanket crumple: many local folds, each a crease, so facets meet in ridges; tiles
    p = f'{TEX}/crumple2.png'
    if os.path.exists(p): return p
    rg = np.random.default_rng(seed); h = np.zeros((n, n), np.float32); Y, X = np.mgrid[0:n, 0:n].astype(np.float32) / n
    for i in range(folds):
        cx, cy = rg.random(2); t = rg.random() * math.pi; w = rg.uniform(0.03, 0.12); amp = rg.uniform(0.3, 1.0) * rg.choice((-1, 1))
        dx = (X - cx + 0.5) % 1 - 0.5; dy = (Y - cy + 0.5) % 1 - 0.5
        h += amp * np.abs(math.cos(t) * dx + math.sin(t) * dy) * np.exp(-(dx * dx + dy * dy) / (2 * w * w))
    _save16(h, p); return p

def streak_tile(n=2048, strokes=3400, seed=5):
    # taped insulation as on PLATO's wings and Ariel's decks: thin creases following a slow flow field, in loose clusters, on a
    # nearly flat sheet. Height stays at 0.5 away from a crease
    p = f'{TEX}/streak4.png'
    if os.path.exists(p): return p
    from PIL import ImageDraw
    rg = np.random.default_rng(seed); im = Image.new('L', (n, n), 128); d = ImageDraw.Draw(im); tau = 2 * math.pi
    ph = rg.random(8) * tau
    def flow(x, y): return 1.1 * math.sin(tau * x + ph[0]) + 0.9 * math.sin(tau * y + ph[1]) + 0.7 * math.sin(tau * (2 * x + y) + ph[2]) + 0.5 * math.sin(tau * (x - 2 * y) + ph[3])
    def dens(x, y): return 0.5 + 0.25 * math.sin(tau * 2 * x + ph[4]) + 0.25 * math.sin(tau * 3 * y + ph[5])
    k = 0
    while k < strokes:
        x, y = rg.random(2)
        if rg.random() > dens(x, y): continue
        k += 1; t = flow(x, y) + rg.normal(0, 0.14); L = rg.uniform(50, 260) / n; amp = float(rg.uniform(0.4, 1.0) * rg.choice((-1, 1))); w = int(rg.integers(2, 5))
        pts = []; c, e = x, y
        for j in range(5):
            pts.append((c, e)); t2 = flow(c, e) * 0.3 + t * 0.7; c += math.cos(t2) * L / 4; e += math.sin(t2) * L / 4
        for ox in (-1, 0, 1):
            for oy in (-1, 0, 1): d.line([((u + ox) * n, (v + oy) * n) for u, v in pts], fill=int(128 + 127 * amp), width=w)
    h = np.asarray(im.filter(ImageFilter.GaussianBlur(1.1)), dtype=np.float32) / 255
    Image.fromarray((h * 65535).astype(np.uint16)).save(p); return p

def star_tile(n=2048, grid=5, seed=5):
    # the blanket on PLATO's wings in the flight photographs: tied at tack points, with straight ridges of uneven length running out
    # from each. A ridge is a tent that narrows to nothing at its tip, so the facets either side are flat and meet in a sharp line
    p = f'{TEX}/star4.png'
    if os.path.exists(p): return p
    rg = np.random.default_rng(seed); h = np.zeros((n, n), np.float32); Y, X = np.mgrid[0:n, 0:n].astype(np.float32)
    for gx in range(grid):
        for gy in range(grid):
            cx = (gx + 0.5 + rg.uniform(-0.3, 0.3)) / grid * n; cy = (gy + 0.5 + rg.uniform(-0.3, 0.3)) / grid * n
            k = int(rg.integers(5, 9)); a0 = rg.random() * 6.283
            for j in range(k):
                t = a0 + 6.283 * j / k + rg.normal(0, 0.3); L = rg.uniform(0.14, 0.34) * n; W = rg.uniform(0.07, 0.13) * n; amp = rg.uniform(0.5, 1.0) * rg.choice((-1, 1), p=(0.25, 0.75))
                c, d = math.cos(t), math.sin(t); dx = (X - cx + n / 2) % n - n / 2; dy = (Y - cy + n / 2) % n - n / 2
                u = c * dx + d * dy; v = np.abs(-d * dx + c * dy); w = W * np.clip(1 - u / L, 0, 1) * (u > -W)
                h += amp * W * np.clip(1 - v / np.maximum(w, 1e-3), 0, 1) * (w > 0)
    _save16(h, p); return p

def facet_tile(n=2048, seeds=46, seed=11):
    # foil facets as a tiling normal tile: Voronoi cells around tack points, each cut into sectors running out from the tack, each
    # sector one flat tilt. The tilts alternate, so neighbours meet in sharp ridges and flash at different angles
    p = f'{TEX}/facet1.png'
    if os.path.exists(p): return p
    rg = np.random.default_rng(seed); Y, X = np.mgrid[0:n, 0:n].astype(np.float32) / n; pts = rg.random((seeds, 2)).astype(np.float32)
    best = np.full((n, n), 9.0, np.float32); out = np.zeros((n, n, 3), np.float32) + 0.5
    for sx, sy in pts:
        dx = (X - sx + 0.5) % 1 - 0.5; dy = (Y - sy + 0.5) % 1 - 0.5; r = dx * dx + dy * dy; m = r < best; best[m] = r[m]
        k = int(rg.integers(5, 9)); ph = rg.random() * 6.283; th = (np.arctan2(dy[m], dx[m]) + ph) % 6.283; sec = (th / 6.283 * k).astype(np.int32)
        mid = (sec + 0.5) * 6.283 / k - ph; sg = (sec % 2) * 2 - 1
        amp = rg.uniform(0.45, 1.0) * np.ones(k, np.float32)[sec] * (0.75 + 0.25 * rg.random(k).astype(np.float32)[sec])
        tx = -np.sin(mid) * sg * amp + np.cos(mid) * amp * 0.5; ty = np.cos(mid) * sg * amp + np.sin(mid) * amp * 0.5
        out[m, 0] = 0.5 + 0.5 * tx; out[m, 1] = 0.5 + 0.5 * ty; out[m, 2] = 0.5 + 0.25 * (sg * amp)
    Image.fromarray((np.clip(out, 0, 1) * 255 + 0.5).astype(np.uint8)).save(p); return p

def fold_tile(n=2048, folds=620, seed=9):
    # long smooth folds running along v, for insulation pulled along a tube; soft shoulders and no sharp creases
    p = f'{TEX}/fold3.png'
    if os.path.exists(p): return p
    rg = np.random.default_rng(seed); h = np.zeros((n, n), np.float32); Y, X = np.mgrid[0:n, 0:n].astype(np.float32) / n
    for i in range(folds):
        cx, cy = rg.random(2); t = rg.normal(0, 0.16); su = rg.uniform(0.006, 0.03); sv = rg.uniform(0.12, 0.3); amp = rg.uniform(0.3, 1.0) * rg.choice((-1, 1))
        dx = (X - cx + 0.5) % 1 - 0.5; dy = (Y - cy + 0.5) % 1 - 0.5; c, d = math.cos(t), math.sin(t); u = c * dx - d * dy; v = d * dx + c * dy
        h += amp * np.sqrt(u * u + 0.000012) * np.exp(-(u / (3 * su)) ** 2 - (v / sv) ** 2)
    _save16(h, p); return p

_img = {}
def height_img(gen):
    if gen not in _img:
        i = bpy.data.images.load(gen()); i.colorspace_settings.name = 'Non-Color'; _img[gen] = i
    return _img[gen]

def mli(name, base, metal=1.0, rough=0.2, crinkle=1.0, tile=0.8, gen=None, stretch=(1, 1, 1), contrast=0.0, ink=0.0, back=None, facet=0.0, patch=None, patch_at=0.6):
    # foil over a blanket: a height tile, tile metres across, projected from the body so it stays fixed to the craft.
    # stretch lengthens the pattern along body axes; contrast raises roughness along the creases
    m, nt, b, N, L = _base(name)
    b.inputs['Base Color'].default_value = (*base, 1); b.inputs['Metallic'].default_value = metal
    tc = N('ShaderNodeTexCoord'); mp = N('ShaderNodeMapping'); mp.inputs['Scale'].default_value = tuple(1 / (tile * q) for q in stretch)
    im = N('ShaderNodeTexImage'); im.image = height_img(gen or crumple_tile); im.projection = 'BOX'; im.projection_blend = 0.3; im.interpolation = 'Cubic'
    L(tc.outputs['Object'], mp.inputs['Vector']); L(mp.outputs['Vector'], im.inputs['Vector'])
    if facet:      # a tilt per facet, added to the true normal, so edges stay as sharp as the tile
        im.image = height_img(facet_tile); im.interpolation = 'Closest'
        gm0 = N('ShaderNodeNewGeometry'); sb0 = N('ShaderNodeVectorMath'); sb0.operation = 'SUBTRACT'; sb0.inputs[1].default_value = (0.5, 0.5, 0.5); L(im.outputs['Color'], sb0.inputs[0])
        sc0 = N('ShaderNodeVectorMath'); sc0.operation = 'SCALE'; sc0.inputs[3].default_value = facet; L(sb0.outputs[0], sc0.inputs[0])
        ad0 = N('ShaderNodeVectorMath'); ad0.operation = 'ADD'; L(gm0.outputs['Normal'], ad0.inputs[0]); L(sc0.outputs[0], ad0.inputs[1])
        nr0 = N('ShaderNodeVectorMath'); nr0.operation = 'NORMALIZE'; L(ad0.outputs[0], nr0.inputs[0]); L(nr0.outputs[0], b.inputs['Normal'])
    else:
        bp = N('ShaderNodeBump'); bp.inputs['Strength'].default_value = 1.0; bp.inputs['Distance'].default_value = 0.09 * crinkle * tile
        L(im.outputs['Color'], bp.inputs['Height']); L(bp.outputs['Normal'], b.inputs['Normal'])
    nz = N('ShaderNodeTexNoise'); nz.inputs['Scale'].default_value = 3 / tile; nz.inputs['Detail'].default_value = 4; L(tc.outputs['Object'], nz.inputs['Vector'])
    mr = N('ShaderNodeMapRange'); mr.inputs['To Min'].default_value = rough * (0.8 - 0.3 * contrast); mr.inputs['To Max'].default_value = rough * (1.3 + 1.2 * contrast)
    L(nz.outputs['Fac'], mr.inputs['Value']); L(mr.outputs['Result'], b.inputs['Roughness'])
    col = None
    if patch:      # gold tape over parts of the silver
        nzp = N('ShaderNodeTexNoise'); nzp.inputs['Scale'].default_value = 4 / tile; nzp.inputs['Detail'].default_value = 3; L(tc.outputs['Object'], nzp.inputs['Vector'])
        rmp = N('ShaderNodeMapRange'); rmp.inputs['From Min'].default_value = patch_at; rmp.inputs['From Max'].default_value = patch_at + 0.03; L(nzp.outputs['Fac'], rmp.inputs['Value'])
        mxp = N('ShaderNodeMix'); mxp.data_type = 'RGBA'; mxp.inputs['A'].default_value = (*base, 1); mxp.inputs['B'].default_value = (*patch, 1); L(rmp.outputs[0], mxp.inputs['Factor']); col = mxp.outputs['Result']
    if back:       # the inner face of a wall shows another foil
        gm = N('ShaderNodeNewGeometry'); mx = N('ShaderNodeMix'); mx.data_type = 'RGBA'
        mx.inputs['A'].default_value = (*base, 1); mx.inputs['B'].default_value = (*back, 1); L(gm.outputs['Backfacing'], mx.inputs['Factor']); col = mx.outputs['Result']
    if ink:        # creases read in tone as well as in the normal, and go rough
        sb = N('ShaderNodeMath'); sb.operation = 'SUBTRACT'; sb.inputs[1].default_value = 0.5; L(im.outputs['Color'], sb.inputs[0])
        ab = N('ShaderNodeMath'); ab.operation = 'ABSOLUTE'; L(sb.outputs[0], ab.inputs[0])
        ml = N('ShaderNodeMath'); ml.operation = 'MULTIPLY'; ml.use_clamp = True; ml.inputs[1].default_value = ink; L(ab.outputs[0], ml.inputs[0])
        mx2 = N('ShaderNodeMix'); mx2.data_type = 'RGBA'; mx2.inputs['A'].default_value = (*base, 1); mx2.inputs['B'].default_value = tuple(c * 0.3 for c in base) + (1,)
        L(ml.outputs[0], mx2.inputs['Factor']); col = mx2.outputs['Result']
        mx3 = N('ShaderNodeMix'); mx3.data_type = 'FLOAT'; mx3.inputs['B'].default_value = 0.62; L(mr.outputs['Result'], mx3.inputs['A']); L(ml.outputs[0], mx3.inputs['Factor'])
        L(mx3.outputs['Result'], b.inputs['Roughness'])
    if col is not None: L(col, b.inputs['Base Color'])
    return m

def tiled(name, path, metal=0.0, coat=0.0, spec=0.5, nstrength=1.0, glow=0.0, rough=None, sheen=None):
    m, nt, b, N, L = _base(name)
    b.inputs['Metallic'].default_value = metal; b.inputs['Coat Weight'].default_value = coat; b.inputs['Coat Roughness'].default_value = 0.1
    b.inputs['Specular IOR Level'].default_value = spec; b.inputs['Coat IOR'].default_value = 1.55
    uv = N('ShaderNodeUVMap'); uv.uv_map = 'uv'
    def tex(suffix, cs):
        t = N('ShaderNodeTexImage'); t.image = bpy.data.images.load(path + suffix + '.png'); t.image.colorspace_settings.name = cs; t.interpolation = 'Cubic'
        L(uv.outputs['UV'], t.inputs['Vector']); return t
    ca = tex('_a', 'sRGB'); L(ca.outputs['Color'], b.inputs['Base Color'])
    if sheen: b.inputs['Specular Tint'].default_value = (*sheen, 1)      # cover glass with a blue coating: its reflections take the tint
    if rough is None: L(tex('_r', 'Non-Color').outputs['Color'], b.inputs['Roughness'])
    else: b.inputs['Roughness'].default_value = rough
    if glow:       # a faint glow from the texture itself: bright lines hold on a face turned from the lamp, black cells stay black
        L(ca.outputs['Color'], b.inputs['Emission Color']); b.inputs['Emission Strength'].default_value = glow
    nm = N('ShaderNodeNormalMap'); nm.uv_map = 'uv'; nm.inputs['Strength'].default_value = nstrength
    L(tex('_n', 'Non-Color').outputs['Color'], nm.inputs['Color']); L(nm.outputs['Normal'], b.inputs['Normal']); L(nm.outputs['Normal'], b.inputs['Coat Normal'])
    return m

GOLD = mli('gold', (0.95, 0.6, 0.15), 0.85, 0.22, 0.45, 0.9, back=(0.86, 0.87, 0.9))
SILVER = mli('silver', (0.86, 0.87, 0.9), 0.55, 0.26, 0.16, 1.2)
BLACKMLI = mli('black', (0.024, 0.025, 0.03), 0.05, 0.5, 0.35, 0.7)
WHITE = mli('white', (0.76, 0.76, 0.74), 0.0, 0.5, 0.18, 1.1)
SATIN = gfoil('satin', (0.5, 0.4, 0.31), 0.05, tint=0.12, crease=0.08)
COPPER = gfoil('copper', (0.66, 0.26, 0.05), 0.18, tint=0.1, crease=0.06)
BUSLAV = gfoil('buslav', (0.63, 0.59, 0.76), 0.16, tint=0.03, crease=0.5, metal=0.9, folds=(2.6, 3.2, 0.11), wrink=(3.5, 0.016))
CONEOUT = gfoil('coneout', (0.68, 0.66, 0.76), 0.15, tint=0.03, crease=0.5, metal=0.92, folds=(2.6, 3.2, 0.1), wrink=(3.5, 0.016))
CONEIN = gfoil('conein', (0.56, 0.56, 0.58), 0.34, tint=0.0, crease=0.0)
WALLBLK = gfoil('wallblk', (0.075, 0.075, 0.082), 0.27, tint=0.02, crease=0.05, swell=0.03)
SPOKE = solid('spoke', (0.3, 0.3, 0.32), 0.7, 0.3)
VANE = solid('vane', (0.008, 0.008, 0.009), 0.0, 0.85, spec=0.0)
CORRECTOR = solid('corrector', (0.01, 0.012, 0.016), 0.0, 0.03, coat=1.0)
TAB = mli('tab', (0.66, 0.44, 0.16), 0.9, 0.22, 0.1, 1.0)
SHIELD = gfoil('shield', (0.9, 0.9, 0.91), 0.06, tint=0.08, crease=0.08)
SHIELDAU = mli('shieldau', (0.9, 0.76, 0.5), 0.9, 0.2, 0.7, 1.0)
DECK = gfoil('deck', (0.5, 0.38, 0.28), 0.05, tint=0.12, crease=0.14)
BUSFOIL = gfoil('busfoil', (0.8, 0.8, 0.82), 0.08)
BARREL = mli('barrel', (0.9, 0.9, 0.92), 1.0, 0.12, 0.45, 0.6, patch=(0.95, 0.62, 0.16), patch_at=0.52)
SILVERC = mli('silverc', (0.92, 0.92, 0.94), 1.0, 0.14, 1.0, 0.42, facet=0.5, patch=(0.95, 0.62, 0.16))
FLOORC = mli('floorc', (0.13, 0.13, 0.14), 1.0, 0.24, 0.25, 0.8)
ALU = solid('alu', (0.66, 0.67, 0.70), 1.0, 0.3)
POLISH = solid('polish', (0.90, 0.91, 0.93), 1.0, 0.11)
INNER = solid('inner', (0.075, 0.078, 0.085), 0.5, 0.42)
DARK = solid('dark', (0.018, 0.019, 0.022), 0.2, 0.45)
CFRP = solid('cfrp', (0.05, 0.052, 0.058), 0.2, 0.34)
BENCH = solid('bench', (0.17, 0.175, 0.19), 0.4, 0.42)
PAINT = solid('paint', (0.72, 0.72, 0.70), 0.0, 0.42)
RADFACE = solid('radface', (0.86, 0.86, 0.85), 0.0, 0.32); _r = RADFACE.node_tree.nodes['Principled BSDF']; _r.inputs['Emission Color'].default_value = (0.9, 0.92, 0.95, 1); _r.inputs['Emission Strength'].default_value = 0.5
LENS = solid('lens', (0.004, 0.006, 0.012), 0.0, 0.04, coat=1.0)
MIRROR = solid('mirror', (0.95, 0.955, 0.965), 1.0, 0.035)
BAREAL = solid('bareal', (0.2, 0.19, 0.19), 0.95, 0.16)
DISH = solid('dish', (0.045, 0.046, 0.05), 0.75, 0.3)
HOOD = solid('hood', (0.11, 0.112, 0.12), 0.35, 0.4)
LENSBLUE = solid('lensblue', (0.012, 0.035, 0.11), 0.3, 0.16, coat=0.6)
LENSWARM = solid('lenswarm', (0.03, 0.012, 0.04), 0.4, 0.08, coat=1.0)
PANELS = solid('panels', (0.09, 0.092, 0.1), 0.45, 0.42)
RADIATOR = gfoil('radiator', (0.72, 0.73, 0.75), 0.17, tint=0.0, crease=0.0)
TAPE = solid('tape', (0.78, 0.74, 0.6), 0.9, 0.3)
FRAMEBLK = solid('frameblk', (0.02, 0.02, 0.022), 0.0, 0.6, spec=0.2)
BRONZE = solid('bronze', (0.5, 0.3, 0.14), 0.8, 0.4)
CFRPDK = gfoil('cfrpdk', (0.22, 0.21, 0.21), 0.3, tint=0.03, crease=0.03, metal=0.85)
FLANGE = gfoil('flange', (0.2, 0.16, 0.13), 0.1, tint=0.05, crease=0.02)
ORANGE = solid('orange', (0.8, 0.3, 0.08), 0.3, 0.4)
TITAN = solid('titan', (0.44, 0.41, 0.38), 1.0, 0.35)
BRASS = solid('brass', (0.85, 0.6, 0.2), 1.0, 0.3)
FEED = solid('feed', (0.84, 0.68, 0.38), 1.0, 0.26)

# ------------------------------------------------------------------- geometry kit
def frame(loc, zdir):
    v = Vector(zdir).normalized(); q = v.to_track_quat('Z', 'Y' if abs(v.z) < 0.99 else 'X')
    return Matrix.Translation(Vector(loc)) @ q.to_matrix().to_4x4()

class Batch:
    # many parts in one mesh per material
    def __init__(self): self.d = {}
    def bm(self, mat): return self.d.setdefault(mat.name, (bmesh.new(), mat))[0]
    def cyl(self, mat, M, r1, r2, h, segs=40, caps=True, smooth=True):
        vs = bmesh.ops.create_cone(self.bm(mat), cap_ends=caps, cap_tris=False, segments=segs, radius1=r1, radius2=r2, depth=h, matrix=M @ Matrix.Translation((0, 0, h / 2)))['verts']
        for f in {f for v in vs for f in v.link_faces}: f.smooth = smooth and len(f.verts) == 4
    def box(self, mat, M, sx, sy, sz):
        bmesh.ops.create_cube(self.bm(mat), size=1.0, matrix=M @ Matrix.Diagonal((sx, sy, sz, 1)))
    def strut(self, mat, a, b, r, segs=10):
        a, b = Vector(a), Vector(b); self.cyl(mat, frame(a, b - a), r, r, (b - a).length, segs)
    def prism(self, mat, pts, z0, z1, M=Matrix()):
        self.loft(mat, [[M @ Vector((x, y, z0)) for x, y in pts], [M @ Vector((x, y, z1)) for x, y in pts]], caps=True, smooth=False)
    def loft(self, mat, rings, caps=False, smooth=True):
        # rings of equal length joined into a closed tube
        bm = self.bm(mat); vv = [[bm.verts.new(p) for p in r] for r in rings]; n = len(rings[0])
        for a, b in zip(vv[:-1], vv[1:]):
            for i in range(n):
                f = bm.faces.new((a[i], a[(i + 1) % n], b[(i + 1) % n], b[i])); f.smooth = smooth
        if caps: bm.faces.new(vv[0][::-1]); bm.faces.new(vv[-1])
    def dish(self, mat, M, r, depth, rings=10, segs=64, ry=None):
        bm = self.bm(mat); ry = ry or r; c = bm.verts.new(M @ Vector((0, 0, 0))); prev = None
        for i in range(1, rings + 1):
            t = i / rings; row = [bm.verts.new(M @ Vector((r * t * math.cos(2 * math.pi * j / segs), ry * t * math.sin(2 * math.pi * j / segs), depth * t * t))) for j in range(segs)]
            for j in range(segs):
                k = (j + 1) % segs
                f = bm.faces.new((row[j], row[k], prev[k], prev[j])[::-1]) if prev else bm.faces.new((c, row[j], row[k]))
                f.smooth = True
            prev = row
    def build(self, parent):
        for name, (bm, mat) in self.d.items():
            me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
            ob = bpy.data.objects.new(name, me); bpy.context.collection.objects.link(ob); ob.data.materials.append(mat); ob.parent = parent
        self.d = {}

def sheet(mat, P0, P1, P2, P3, normal, fn, nu=170, nv=340, parent=None):
    # a dense smooth grid over a quad, pushed along normal by fn(a, b): the foil's folds are real geometry, as on Gaia's shield
    u = np.linspace(0, 1, nu)[:, None]; v = np.linspace(0, 1, nv)[None, :]; q = lambda c: np.array(tuple(c), float)
    G = ((1 - u) * (1 - v))[..., None] * q(P0) + (u * (1 - v))[..., None] * q(P1) + (u * v)[..., None] * q(P2) + ((1 - u) * v)[..., None] * q(P3)
    n = q(normal) / np.linalg.norm(q(normal)); W = np.linalg.norm(q(P1) - q(P0)); H = np.linalg.norm(q(P3) - q(P0))
    edge = np.clip(np.minimum(np.minimum(u, 1 - u) * W, np.minimum(v, 1 - v) * H) / 0.16, 0, 1)      # the foil lies flat at the panel's edges, so the silhouette stays straight
    G = G + (fn(G) * edge * edge * (3 - 2 * edge))[..., None] * n
    V = G.reshape(-1, 3); idx = np.arange(nu * nv).reshape(nu, nv); F = np.stack([idx[:-1, :-1], idx[1:, :-1], idx[1:, 1:], idx[:-1, 1:]], 2).reshape(-1, 4)
    me = bpy.data.meshes.new('sheet'); me.from_pydata(V.tolist(), [], F.tolist()); me.update(); me.polygons.foreach_set('use_smooth', [True] * len(me.polygons)); me.update(); me.materials.append(mat)
    ob = bpy.data.objects.new('sheet', me); bpy.context.collection.objects.link(ob); ob.parent = parent or body; return ob

def stars(seed, gx=7, gy=5, x0=(-3.0, 0.0), x1=(5.0, 3.6)):
    # tack points of an insulation blanket, each with ridges of uneven length running out from it. A ridge is a tent narrowing to its
    # tip, so the facets either side stay flat and meet along a sharp crease
    rg = np.random.default_rng(seed); R = []
    for i in range(gx):
        for j in range(gy):
            c = (x0[0] + (i + 0.5 + rg.uniform(-0.3, 0.3)) * (x1[0] - x0[0]) / gx, x0[1] + (j + 0.5 + rg.uniform(-0.3, 0.3)) * (x1[1] - x0[1]) / gy)
            k = int(rg.integers(5, 8)); t0 = rg.random() * 6.283
            for m in range(k):
                R.append((*c, t0 + 6.283 * m / k + rg.normal(0, 0.25), rg.uniform(0.3, 0.7), rg.uniform(0.08, 0.16), rg.uniform(0.025, 0.06) * (1 if rg.random() < 0.8 else -1)))
    return np.array(R)

def star_foil(seed, ax0, ax1, x0=(-4.7, -0.3), x1=(4.7, 4.0), pitch=0.82):
    # the blanket on PLATO's wings, as photographed: tied at tack points, flat sectors fan out from each and tilt alternately, so they meet in
    # sharp straight ridges and each mirrors another part of the surroundings. A second, smaller set breaks the larger stars
    rg = np.random.default_rng(seed); ax0, ax1 = np.array(ax0, float), np.array(ax1, float); Ts = []
    for pt, amp_ in ((pitch, 0.052), (pitch * 0.55, 0.022)):
        nx, ny = int((x1[0] - x0[0]) / pt), int((x1[1] - x0[1]) / pt); C = np.array([(x0[0] + (i + .5 + rg.uniform(-.28, .28)) * pt, x0[1] + (j + .5 + rg.uniform(-.28, .28)) * pt) for i in range(nx) for j in range(ny)])
        Ts.append((C, rg.integers(5, 9, len(C)), rg.random(len(C)) * 6.283, rg.uniform(0.7, 1.15, len(C)) * amp_))
    def fn(G):
        a, b = G @ ax0, G @ ax1; P_ = np.stack([a.ravel(), b.ravel()], 1); h = np.zeros(len(P_))
        for C, K_, Ph, Am in Ts:
            D = np.linalg.norm(P_[:, None, :] - C[None, :, :], axis=2); o = np.argsort(D, axis=1)[:, :2]; i0 = o[:, 0]; ii = np.arange(len(P_)); d1, d2 = D[ii, i0], D[ii, o[:, 1]]
            fade = np.clip((d2 - d1) / 0.3, 0, 1); dv = P_ - C[i0]; th = np.arctan2(dv[:, 1], dv[:, 0]) + Ph[i0]; k = K_[i0]
            th = th + 0.22 * np.sin(3 * th + Ph[i0]) ; saw = np.abs((th * k / 6.2832) % 1 - 0.5) * 4 - 1
            h += Am[i0] * saw * d1 * fade
        # long soft swell, so whole regions lean together
        return h.reshape(a.shape) + 0.012 * np.sin(1.3 * a + 0.7 * b + 1.0) * np.sin(0.9 * b - 0.6 * a + 2.0)
    return fn

def star_height(R, ax0, ax1):
    # height of the blanket at points (..., 3) measured in the plane of the two axes
    def fn(G):
        a = G @ np.array(ax0, float); b = G @ np.array(ax1, float); h = np.zeros(a.shape)
        for cx, cy, t, L_, W, amp in R:
            c, d = math.cos(t), math.sin(t); dx = a - cx; dy = b - cy; u = c * dx + d * dy; v = np.abs(-d * dx + c * dy)
            w = W * np.clip(1 - u / L_, 0, 1) * (u > -W); t_ = np.clip(1 - v / np.maximum(w, 1e-3), 0, 1); h += amp * (0.55 * t_ + 0.45 * t_ * t_ * (3 - 2 * t_)) * (w > 0)
        return h
    return fn

def uv_face(parent, M, pts, tile, mat, name='tiled'):
    # one flat polygon with its texture running in the polygon's own plane
    me = bpy.data.meshes.new(name); bm = bmesh.new(); vs = [bm.verts.new(M @ Vector((x, y, 0))) for x, y in pts]; f = bm.faces.new(vs)
    lay = bm.loops.layers.uv.new('uv')
    for lp, (x, y) in zip(f.loops, pts): lp[lay].uv = (x / tile[0], y / tile[1])
    bm.to_mesh(me); bm.free()
    ob = bpy.data.objects.new(name, me); bpy.context.collection.objects.link(ob); ob.data.materials.append(mat); ob.parent = parent; return ob

def panel(B, parent, M, w, h, tile, mat, back=CFRP, th=0.03, rim=ALU, rw=0.018):
    # a solar panel: cells on the +z face of its frame, a backing plate, an edge frame; centred on M
    uv_face(parent, M @ Matrix.Translation((0, 0, th / 2 + 0.002)), [(-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, h / 2), (-w / 2, h / 2)], tile, mat)
    B.box(back, M, w, h, th)
    for s in (-1, 1):
        B.box(rim, M @ Matrix.Translation((s * (w / 2 + rw / 2), 0, 0.002)), rw, h + 2 * rw, th + 0.008)
        B.box(rim, M @ Matrix.Translation((0, s * (h / 2 + rw / 2), 0.002)), w, rw, th + 0.008)

def ngon(r, n, rot=0.0): return [(r * math.cos(rot + 2 * math.pi * i / n), r * math.sin(rot + 2 * math.pi * i / n)) for i in range(n)]
def ring(r, z, n=64, ry=None): return [Vector((r * math.cos(2 * math.pi * i / n), (ry or r) * math.sin(2 * math.pi * i / n), z)) for i in range(n)]
def oval(a, b, n=96, p=2.6):
    # a superellipse, squarer than an ellipse, sampled at equal angles
    out = []
    for i in range(n):
        t = 2 * math.pi * i / n; c, s = math.cos(t), math.sin(t)
        r = (abs(c / a) ** p + abs(s / b) ** p) ** (-1 / p); out.append((r * c, r * s))
    return out

def thruster(B, M):
    B.cyl(TITAN, M, 0.012, 0.016, 0.03, 12); B.cyl(DARK, M @ Matrix.Translation((0, 0, 0.03)), 0.016, 0.04, 0.07, 16, caps=False)

def tracker(B, M):
    B.cyl(ALU, M, 0.05, 0.05, 0.1, 18); B.cyl(BLACKMLI, M @ Matrix.Translation((0, 0, 0.1)), 0.05, 0.085, 0.13, 24, caps=False)
    B.cyl(LENS, M @ Matrix.Translation((0, 0, 0.11)), 0.05, 0.05, 0.004, 18)

body = bpy.data.objects.new('body', None); bpy.context.collection.objects.link(body)
spin = bpy.data.objects.new('spin', None); bpy.context.collection.objects.link(spin); body.parent = spin
B = Batch()

VIEW = {}
def place(axis, pivot, up=(0, 0, 1), front=(1, 0, 0)):
    # the body is carried so that its spin axis lies along world z through the origin; up and front name the craft's own
    # axes for comparison views (--az, --el), so a render can be matched to a reference photograph
    VIEW.update(up=Vector(up).normalized(), front=Vector(front).normalized())
    q = Vector(axis).normalized().rotation_difference(Vector((0, 0, 1)))
    body.matrix_local = q.to_matrix().to_4x4() @ Matrix.Translation(-Vector(pivot)); VIEW['R'] = q.to_matrix()

PAIR = {}
MATCH = {}
def stage(theta, lens, dist, sun, shift=(0.0, 0.0), roll=0.0, sun_power=5.0, sky=0.9, sheen=None, sheen_s=0.5, floor=0.08, sun_deg=0.4, rig=True, hall=None, hl=None, strip=(0.965, 0.985, 5.0)):
    # theta: angle between the spin axis and the view. sun: towards the Sun in the camera's frame (right, up, to camera)
    if PAIR.get('skip'): return
    t = math.radians(theta); loc = Vector((0, -dist * math.sin(t), dist * math.cos(t)))
    cd = bpy.data.cameras.new('cam'); cd.lens = lens; cd.sensor_width = 36; cd.shift_x, cd.shift_y = shift; cd.clip_end = 1000; cd.clip_start = 0.5
    cam = bpy.data.objects.new('cam', cd); bpy.context.collection.objects.link(cam); sc.camera = cam
    cam.location = loc; cam.rotation_mode = 'QUATERNION'
    cam.rotation_quaternion = (-loc).to_track_quat('-Z', 'Y') @ Quaternion((0, 0, 1), math.radians(roll))
    if A.az is not None:
        R0 = VIEW['R']; a, e = math.radians(A.az), math.radians(A.el or 0.0); u, f = VIEW['up'], VIEW['front']
        d = (R0 @ (math.cos(e) * (math.cos(a) * f + math.sin(a) * u.cross(f)) + math.sin(e) * u)).normalized(); upw = (R0 @ u).normalized()
        cam.location = loc = d * dist; rt = upw.cross(d).normalized(); up2 = d.cross(rt)
        cam.rotation_quaternion = Matrix((rt, up2, d)).transposed().to_quaternion() @ Quaternion((0, 0, 1), math.radians(roll))
        cd.shift_x, cd.shift_y = 0.0, 0.0
    if MATCH:
        cam.location = MATCH['eye']; cam.rotation_quaternion = Matrix((MATCH['r'], MATCH['u'], MATCH['b'])).transposed().to_quaternion(); cd.sensor_fit = 'HORIZONTAL'; cd.lens = MATCH['lens']; cd.shift_x, cd.shift_y = MATCH['sx'], MATCH['sy']
    R = cam.rotation_quaternion.to_matrix(); right, up, back = R @ Vector((1, 0, 0)), R @ Vector((0, 1, 0)), R @ Vector((0, 0, 1))
    if rig and not MATCH: sun, sun_power = (-0.58, 0.58, 0.574), float(os.environ.get('KEY', '4.0'))      # one sun for every craft, 55 degrees from the camera axis, upper left
    if A.sun: sun = tuple(float(x) for x in A.sun.split(','))
    def vdir(v): return (right * v[0] + up * v[1] + back * v[2]).normalized()
    ld = bpy.data.lights.new('sun', 'SUN'); ld.energy = sun_power; ld.color = (1.0, 0.965, 0.92); ld.angle = math.radians(sun_deg)
    ob = bpy.data.objects.new('sun', ld); bpy.context.collection.objects.link(ob)
    ob.rotation_euler = (-vdir(sun)).to_track_quat('-Z', 'Y').to_euler()
    # world: the panorama at low strength for reflections, plus two soft lobes that only reflections see
    pano = f'{TEX}/pano_world.jpg'
    if not os.path.exists(pano): Image.open(WORK + '/bg/eso0932a_large.jpg').convert('RGB').resize((3000, 1500), Image.LANCZOS).save(pano, quality=92)
    w = bpy.data.worlds.new('w'); sc.world = w; w.use_nodes = True; nt = w.node_tree; N = nt.nodes.new; L = nt.links.new
    bg = nt.nodes['Background']; tc = N('ShaderNodeTexCoord')
    env = N('ShaderNodeTexEnvironment'); env.image = bpy.data.images.load(pano); L(tc.outputs['Generated'], env.inputs['Vector'])
    gain = N('ShaderNodeVectorMath'); gain.operation = 'SCALE'; gain.inputs[3].default_value = sky; L(env.outputs['Color'], gain.inputs[0])
    last = gain.outputs[0]
    # to reflections the world is large soft bright panels and dark sweeps, as a hall is in the flight photographs; cameras and
    # diffuse light see only the sky. Dark reflections matter as much as bright ones
    if rig:
        # space lighting: one hard sun from the side and behind, nothing else near it. Foil reflects the real sky, a faint Milky Way tinted
        # ambient lifts the shadow side a little, one narrow strip gives a specular glint and one low band a thin rim on the dark edge
        def scaled(sock, k):
            n_ = N('ShaderNodeVectorMath'); n_.operation = 'SCALE'; n_.inputs[3].default_value = k; L(sock, n_.inputs[0]); return n_.outputs[0]
        def added(a_, b_):
            n_ = N('ShaderNodeVectorMath'); n_.operation = 'ADD'; L(a_, n_.inputs[0]); L(b_, n_.inputs[1]); return n_.outputs[0]
        def lobe(d, c0, c1, col, st):
            dt = N('ShaderNodeVectorMath'); dt.operation = 'DOT_PRODUCT'; dt.inputs[1].default_value = tuple(vdir(d)); L(tc.outputs['Generated'], dt.inputs[0])
            mr_ = N('ShaderNodeMapRange'); mr_.interpolation_type = 'SMOOTHSTEP'; mr_.inputs['From Min'].default_value = c0; mr_.inputs['From Max'].default_value = c1; L(dt.outputs['Value'], mr_.inputs['Value'])
            sc_ = N('ShaderNodeVectorMath'); sc_.operation = 'SCALE'; sc_.inputs[0].default_value = tuple(q * st for q in col); L(mr_.outputs[0], sc_.inputs[3]); return sc_.outputs[0]
        amb = N('ShaderNodeVectorMath'); amb.operation = 'ADD'; amb.inputs[1].default_value = tuple(float(os.environ.get('GAMB', '1')) * q for q in (0.002, 0.0028, 0.005)); L(scaled(env.outputs['Color'], 0.7 * float(os.environ.get('GAMB', '1'))), amb.inputs[0])
        L(amb.outputs[0], bg.inputs['Color']); bg.inputs['Strength'].default_value = 1.0
        gl = added(added(scaled(env.outputs['Color'], float(os.environ.get('GSKY', '2.2'))), lobe((0.45, 0.8, 0.4), strip[0], strip[1], (1.0, 0.97, 0.92), strip[2] * float(os.environ.get('GSTRIP', '1')))), lobe((0.88, 0.1, -0.46), 0.86, 0.95, (0.62, 0.72, 1.0), float(os.environ.get('GRIM', '2.4'))))
        if floor is not None:      # foil finished under a hall's soft panels keeps them in its reflections; TESS reflects the sky alone
            nz = N('ShaderNodeTexNoise'); nz.inputs['Scale'].default_value = 1.7; nz.inputs['Detail'].default_value = 1.0; L(tc.outputs['Generated'], nz.inputs['Vector'])
            nz.inputs['Scale'].default_value = hall[0] if hall else 1.7
            mr = N('ShaderNodeMapRange'); mr.inputs['From Min'].default_value = hall[1] if hall else 0.44; mr.inputs['From Max'].default_value = hall[2] if hall else 0.58; mr.inputs['To Min'].default_value = floor * float(os.environ.get('GHALL', '1')); mr.inputs['To Max'].default_value = (hall[3] if hall else 1.15) * float(os.environ.get('GHALL', '1')); L(nz.outputs['Fac'], mr.inputs['Value'])
            sn = N('ShaderNodeVectorMath'); sn.operation = 'SCALE'; sn.inputs[0].default_value = (0.97, 0.98, 1.0); L(mr.outputs[0], sn.inputs[3]); gl = added(gl, sn.outputs[0])
            if hl: gl = added(gl, lobe(hl[0], hl[1], hl[2], (1.0, 1.0, 1.0), hl[3] * float(os.environ.get('GHL', '1'))))
            if hall and not hl: gl = added(gl, lobe((-0.25, 0.45, 0.85), -0.1, 0.95, (0.95, 0.97, 1.0), 0.22))      # one broad soft pool in the near reflections, falling away to dark
            if os.environ.get('AGLOW'):      # a broad soft glow below the horizon, which only reflections see, so the shields' undersides read as bright sheet
                sp = N('ShaderNodeSeparateXYZ'); L(tc.outputs['Generated'], sp.inputs[0]); mg = N('ShaderNodeMapRange'); mg.interpolation_type = 'SMOOTHSTEP'
                mg.inputs['From Min'].default_value = 0.05; mg.inputs['From Max'].default_value = -0.7; L(sp.outputs['Z'], mg.inputs['Value'])
                g_ = float(os.environ['AGLOW']); sg = N('ShaderNodeVectorMath'); sg.operation = 'SCALE'; sg.inputs[0].default_value = (g_ * 0.97, g_ * 0.98, g_); L(mg.outputs[0], sg.inputs[3]); gl = added(gl, sg.outputs[0])
            if os.environ.get('AGLOWUP'):      # and a broad gradient above, brightest a little over the horizon, for the shields' tops
                sp2 = N('ShaderNodeSeparateXYZ'); L(tc.outputs['Generated'], sp2.inputs[0]); mu = N('ShaderNodeMapRange'); mu.interpolation_type = 'SMOOTHSTEP'
                mu.inputs['From Min'].default_value = 0.85; mu.inputs['From Max'].default_value = 0.15; L(sp2.outputs['Z'], mu.inputs['Value'])
                gu = float(os.environ['AGLOWUP']); su = N('ShaderNodeVectorMath'); su.operation = 'SCALE'; su.inputs[0].default_value = (gu, gu * 0.99, gu * 0.97); L(mu.outputs[0], su.inputs[3]); gl = added(gl, su.outputs[0])
            if os.environ.get('AB'):      # broad soft bands across the horizon, bright beside dark, so near mirror sheets show streaks of world
                bs, bst = (float(v) for v in os.environ['AB'].split(','))
                wv = N('ShaderNodeTexWave'); wv.wave_type = 'BANDS'; wv.bands_direction = 'Z'; wv.inputs['Scale'].default_value = bs; wv.inputs['Distortion'].default_value = 1.5; wv.inputs['Detail'].default_value = 1.0
                L(tc.outputs['Generated'], wv.inputs['Vector']); mb = N('ShaderNodeMapRange'); mb.interpolation_type = 'SMOOTHSTEP'; mb.inputs['From Min'].default_value = 0.35; mb.inputs['From Max'].default_value = 0.75; L(wv.outputs['Fac'], mb.inputs['Value'])
                sb = N('ShaderNodeVectorMath'); sb.operation = 'SCALE'; sb.inputs[0].default_value = (bst, bst * 0.99, bst * 0.97); L(mb.outputs[0], sb.inputs[3]); gl = added(gl, sb.outputs[0])
        b2 = N('ShaderNodeBackground'); L(gl, b2.inputs['Color']); b2.inputs['Strength'].default_value = 1.0
        lp = N('ShaderNodeLightPath'); mx = N('ShaderNodeMixShader'); L(lp.outputs['Is Glossy Ray'], mx.inputs['Fac']); L(bg.outputs[0], mx.inputs[1]); L(b2.outputs[0], mx.inputs[2]); L(mx.outputs[0], nt.nodes['World Output'].inputs['Surface'])
        sc.view_settings.look = 'AgX - High Contrast'
        fl = bpy.data.lights.new('fill', 'SUN'); fl.energy = sun_power / 8; fl.color = (0.66, 0.76, 1.0); fl.angle = math.radians(70)      # the shadow side stays dark silver, never black
        fo = bpy.data.objects.new('fill', fl); bpy.context.collection.objects.link(fo); fo.rotation_euler = (-vdir((0.75, -0.35, 0.56))).to_track_quat('-Z', 'Y').to_euler()
        return cam
    L(last, bg.inputs['Color']); bg.inputs['Strength'].default_value = 1.0
    out = nt.nodes['World Output']; nz = N('ShaderNodeTexNoise'); nz.inputs['Scale'].default_value = 1.7; nz.inputs['Detail'].default_value = 1.0; L(tc.outputs['Generated'], nz.inputs['Vector'])
    mr = N('ShaderNodeMapRange'); mr.inputs['From Min'].default_value = 0.44; mr.inputs['From Max'].default_value = 0.58; mr.inputs['To Min'].default_value = floor; mr.inputs['To Max'].default_value = 1.15; L(nz.outputs['Fac'], mr.inputs['Value'])
    b2 = N('ShaderNodeBackground'); b2.inputs['Color'].default_value = (0.97, 0.98, 1.0, 1); L(mr.outputs[0], b2.inputs['Strength'])
    lp = N('ShaderNodeLightPath'); mx = N('ShaderNodeMixShader'); L(lp.outputs['Is Glossy Ray'], mx.inputs['Fac']); L(bg.outputs[0], mx.inputs[1]); L(b2.outputs[0], mx.inputs[2]); L(mx.outputs[0], out.inputs['Surface'])
    return cam

# ------------------------------------------------------------------- official models: decoded parts, in metres
def load_parts(name, scale=1.0):
    # the NASA GLB models decoded into plain arrays by models/glb2npz.py: positions, triangles, uv, normals, material, node
    d = np.load(f'{WORK}/models/{name}/parts.npz', allow_pickle=False); out = []
    for i in range(int(d['count'])):
        out.append(dict(V=d[f'p{i}_V'] * scale, F=d[f'p{i}_F'], U=d[f'p{i}_U'], N=d[f'p{i}_N'], m=str(d[f'p{i}_m']), n=str(d[f'p{i}_n'])))
    return out

def mesh_from(p, mats, parent, select=None, smooth=True, weld=0):
    # one decoded part as a mesh; mats a list, select(face centre, face normal) -> index into mats
    V, F = p['V'], p['F']; me = bpy.data.meshes.new(p['m']); me.from_pydata(V.tolist(), [], F.tolist()); me.update()
    if len(p['U']):
        lay = me.uv_layers.new(name='uv'); idx = F.reshape(-1); uv = p['U'][idx].copy(); uv[:, 1] = 1 - uv[:, 1]; lay.data.foreach_set('uv', uv.reshape(-1))
    for m in mats: me.materials.append(m)
    if smooth:
        me.polygons.foreach_set('use_smooth', [True] * len(me.polygons))
        if len(p['N']) == len(V): me.normals_split_custom_set_from_vertices(p['N'].tolist())
    if select:
        fn = np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]]); fc = V[F].mean(1)
        me.polygons.foreach_set('material_index', [select(c, n) for c, n in zip(fc, fn)])
    if weld:     # the model's triangles are separate: weld them, shade smooth and keep real corners sharp
        bm = bmesh.new(); bm.from_mesh(me); bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=0.0015); bm.to_mesh(me); bm.free()
        me.polygons.foreach_set('use_smooth', [True] * len(me.polygons)); me.set_sharp_from_angle(angle=math.radians(weld)); me.update()
    ob = bpy.data.objects.new(p['m'], me); bpy.context.collection.objects.link(ob); ob.parent = parent; return ob

def recolour_tess_panel():
    # the cell layout of one panel from the official model's atlas; its navy and white are recoloured to the near black
    # cells and copper interconnects of the flight panels in the deployment photographs
    p = f'{TEX}/tess_panel3'
    if os.path.exists(p + '_a.png'): return p
    box = (648, 17, 1262, 972)
    a = np.asarray(Image.open(f'{WORK}/models/dec_tess_b/img1_spec_power.png').convert('RGB').crop(box).resize((768, 1024), Image.LANCZOS), dtype=np.float32) / 255
    n = np.asarray(Image.open(f'{WORK}/models/dec_tess_b/img3_solar_norm.png').convert('RGB').crop(box).resize((768, 1024), Image.LANCZOS), dtype=np.float32) / 255
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    cell = np.clip((b - r) * 14, 0, 1); g0 = np.clip((r - b) * 8, 0, 1)
    gold = np.asarray(Image.fromarray((g0 * 255).astype(np.uint8)).filter(ImageFilter.MinFilter(9)), dtype=np.float32) / 255; cell = np.maximum(cell, g0 - gold); gap = 1 - np.maximum(cell, gold)
    rg = np.random.default_rng(3); tint = 1 + 0.25 * np.asarray(Image.fromarray((rg.random((24, 18)) * 255).astype(np.uint8)).resize((768, 1024), Image.NEAREST), dtype=np.float32) / 255
    col = cell[..., None] * np.array((0.012, 0.016, 0.05)) * tint[..., None] + gold[..., None] * np.array((0.72, 0.5, 0.16)) + gap[..., None] * np.array((0.3, 0.17, 0.07))
    save8(srgb(col.astype(np.float32)), p + '_a.png'); save8(0.1 + 0.5 * (1 - cell), p + '_r.png'); save8(n, p + '_n.png'); return p

# ===================================================================== TESS, geometry from the official NASA model
def build_tess():
    CELLS = tiled('cells', recolour_tess_panel(), spec=0.55, nstrength=0.25, rough=0.26, sheen=(0.3, 0.46, 1.0))
    parts = load_parts('dec_tess_a', 3.9 / 37.1)
    WING = math.radians(A.wing if A.wing is not None else -80.0)
    Rw = np.array([[1, 0, 0], [0, math.cos(WING), -math.sin(WING)], [0, math.sin(WING), math.cos(WING)]])
    mp = {'Tess-blackblack': DARK, 'Tess-bronze': TAB, 'Tess-dk-grey': HOOD, 'Tess-silver': ALU, 'Tess-body-white': BUSLAV, 'Tess-dish': DISH, 'Tess-lens': LENS}
    # model (A) has straight hoods; the four flared, ribbed hoods and their barrels come from NASA's model (B), as drawn, scaled so its
    # cone rim meets model (A)'s
    p = load_parts('dec_tess_b', 1.0)[1]; V, F = p['V'], p['F']; k = (V[:, 1] > 0.89) & (np.abs(V[:, 0]) < 0.89) & (np.abs(V[:, 2]) < 1.14)
    F = F[k[F].all(1)]; V = V * 0.6; V[:, 1] -= 0.27
    p.update(V=V, F=F, N=np.zeros((0, 3)))
    hoodtex = f'{TEX}/tess_hood2'
    if not os.path.exists(hoodtex + '_a.png'):
        Image.new('RGB', (64, 64), (58, 59, 62)).save(hoodtex + '_a.png'); Image.new('L', (64, 64), 110).save(hoodtex + '_r.png')
        Image.open(f'{WORK}/models/dec_tess_b/img3_solar_norm.png').convert('RGB').save(hoodtex + '_n.png')
    ob = mesh_from(p, [tiled('hoodn', hoodtex, nstrength=1.0)], body, smooth=False)
    for p in parts:
        if p['m'] == 'Default': continue
        if p['m'] in ('Tess-blackblack', 'Tess-dk-grey', 'Tess-lens'):
            k = (p['V'][:, 1] < 0.36)[p['F']].all(1); p['F'] = p['F'][k]
            if not len(p['F']): continue
        if p['n'] == 'Layer_0':       # the two wings, as drawn by NASA, lowered onto their yokes and turned on their single axis
            p['V'] = (Rw @ p['V'].T).T + np.array((0, -0.37, 0))
            if len(p['N']): p['N'] = (Rw @ p['N'].T).T
        if p['m'] == 'Tess-solar':
            # per panel uv from x and y of the undeformed panel; cells on the +z side, the dish's side, as in the photographs
            V0 = (Rw.T @ (p['V'] - np.array((0, -0.37, 0))).T).T; x, y = V0[:, 0], V0[:, 1]
            pw = 0.57; xs = np.abs(x); u = ((xs - 0.795) % 0.58 - 0.005) / pw; v = (y + 0.385) / 0.77
            q = dict(p); q['U'] = np.column_stack([u, 1 - v])
            F = p['F']; q['F'] = F
            ob = mesh_from(q, [CELLS, CFRP], body, smooth=False)
            front = V0[:, 2][F].mean(1) > 0
            ob.data.polygons.foreach_set('material_index', [0 if f else 1 for f in front])
        elif p['m'] == 'Tess-gold':
            # the cone: silver outside, white inside; its collar gold
            def pick(c, n):
                r = math.hypot(c[0], c[2])
                if c[1] < 0.07: return 2
                return 0 if n[0] * c[0] + n[2] * c[2] > 0 else 1
            def pick(c, n):
                if c[1] < 0.07: return 2
                return 0 if n[0] * c[0] + n[2] * c[2] > 0 else 1
            def pick(c, n):
                if c[1] < 0.07: return 2
                return 0 if n[0] * c[0] + n[2] * c[2] > 0 else 1
            mesh_from(p, [CONEOUT, CONEIN, TAB], body, select=pick, weld=38)
        else:
            mesh_from(p, [mp[p['m']]], body, weld=38 if p['m'] == 'Tess-body-white' else 0)
    # the feed on its tripod and the dish's gold rim, as photographed; the model carries only a block
    n = Vector((0.5, 0, 0.866)).normalized(); c = Vector((0.315, -0.39, 0.56))
    M = frame(c, n); B.cyl(GOLD, M @ Matrix.Translation((0, 0, -0.02)), 0.352, 0.352, 0.05, 72, caps=False); B.cyl(FEED, M @ Matrix.Translation((0, 0, 0.17)), 0.085, 0.085, 0.14, 32); B.cyl(FEED, M @ Matrix.Translation((0, 0, 0.31)), 0.085, 0.055, 0.03, 32)
    for k in range(3):
        a = 2 * math.pi * k / 3 + 0.5; B.strut(DARK, M @ Vector((0.33 * math.cos(a), 0.33 * math.sin(a), 0.03)), M @ Vector((0.045 * math.cos(a), 0.045 * math.sin(a), 0.24)), 0.006, 6)
    B.build(body); place((0, 1, 0), (0, -0.1, 0), up=(0, 1, 0), front=(0, 0, 1))
    stage(theta=A.theta or 54, lens=70, dist=15.5, sun=(-0.58, 0.58, 0.574), shift=(-0.13, 0.0), roll=A.roll if A.roll is not None else 0, floor=0.09, hall=(3.0, 0.42, 0.54, 0.8))

# ===================================================================== TESS after NASA's model (B), the mesh behind NASA's own view
def atlas_set():
    p = f'{TEX}/tessb'; a = Image.open(f'{WORK}/models/dec_tess_b/img1_spec_power.png').convert('RGB'); A_ = np.asarray(a, np.float32) / 255
    r, g, b = A_[..., 0], A_[..., 1], A_[..., 2]; c = np.clip((b - r) * 14, 0, 1)[..., None]; c2 = np.clip((r - b) * 25, 0, 1)[..., None]
    cell = np.array((0.03, 0.024, 0.1), np.float32)      # sampled from the reference's cells
    from PIL import ImageFilter as IF
    tile = np.zeros(c.shape[:2], np.uint8); tile[17:972, 648:1262] = 255
    non = Image.fromarray((((1 - c[..., 0]) * (A_.mean(2) > 0.45)) * 255).astype(np.uint8)); blk = np.asarray(non.filter(IF.MinFilter(9)).filter(IF.MaxFilter(11)), np.float32) / 255 * (tile / 255); c2 = np.maximum(c2, blk[..., None]); c = c * (1 - blk[..., None])
    O = A_ ** 2.2 * 0.3 * (1 - c) * (1 - c2) + cell * c + np.array((1.0, 0.64, 0.08), np.float32) * c2
    for cx, cy in ((991, 238), (991, 745)):      # the two round sensors on each panel
        Y_, X_ = np.ogrid[cy - 24:cy + 25, cx - 24:cx + 25]; d_ = np.hypot(X_ - cx, Y_ - cy); O[cy - 24:cy + 25, cx - 24:cx + 25][d_ < 21] = (0.6, 0.38, 0.06); O[cy - 24:cy + 25, cx - 24:cx + 25][d_ < 11] = (0.02, 0.02, 0.02)
    save8(srgb(O), p + '_a.png'); save8(0.5 - 0.22 * c[..., 0], p + '_r.png'); Image.open(f'{WORK}/models/dec_tess_b/img3_solar_norm.png').convert('RGB').save(p + '_n.png'); return p

def mesh_fine(p, mats, parent, select, round_cone=False, L_=0.05):
    # a coarse official surface made dense, smooth where it curves and hard at real corners. The cone is drawn with straight segments, so each
    # new vertex moves out to the true circle by the amount its segment's chord falls short; the shell's own offsets are kept
    V, F = p['V'], p['F']; me = bpy.data.meshes.new(p['m']); me.from_pydata(V.tolist(), [], F.tolist()); me.update(); lay = me.uv_layers.new(name='uv'); uv = p['U'][F.reshape(-1)].copy(); uv[:, 1] = 1 - uv[:, 1]; lay.data.foreach_set('uv', uv.reshape(-1))
    bm = bmesh.new(); bm.from_mesh(me); bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=0.0015)
    for _ in range(6):
        E = [e for e in bm.edges if e.calc_length() > L_]
        if not E: break
        bmesh.ops.subdivide_edges(bm, edges=E, cuts=1, use_grid_fill=False); bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 3])
    if round_cone:
        rim = V[(V[:, 1] > V[:, 1].max() - 0.02) & (np.hypot(V[:, 0], V[:, 2]) > 0.6)]; th = np.unique(np.round(np.arctan2(rim[:, 2], rim[:, 0]), 2)); gaps = np.diff(np.sort(th)); seg = float(np.median(gaps)); N_ = int(round(6.28318 / seg)); t0 = float(th[0]); print('CONE sides', N_, flush=True)
        for v in bm.verts:
            r = math.hypot(v.co.x, v.co.z)
            if v.co.y > 0.49 and r > 0.2:
                d = ((math.atan2(v.co.z, v.co.x) - t0) % seg) - seg / 2; k = math.cos(math.pi / N_) / math.cos(d) if abs(d) < 1.2 else 1.0; g = min(1.0, (v.co.y - 0.49) / 0.04); v.co.x /= 1 + (k - 1) * g * 1; v.co.z /= 1 + (k - 1) * g
    bm.to_mesh(me); bm.free(); me.update(); Q = np.zeros(len(me.polygons) * 3); me.polygons.foreach_get('center', Q); Q = Q.reshape(-1, 3); Nn = np.zeros_like(Q); me.polygons.foreach_get('normal', Nn.reshape(-1))
    for m in mats: me.materials.append(m)
    me.polygons.foreach_set('material_index', [select(c, n) for c, n in zip(Q, Nn)]); me.polygons.foreach_set('use_smooth', [True] * len(me.polygons)); me.set_sharp_from_angle(angle=math.radians(35)); me.update()
    ob = bpy.data.objects.new(p['m'], me); bpy.context.collection.objects.link(ob); ob.parent = parent; return ob

def foil_mat(name, base, rough, nstr, tile=1.0, inside=False, folds=None, sweep=None):
    # NASA's own crumpled foil normal map, on the model's UVs, with PLATO's finer crumple over it
    m, nt, b, N, L = _base(name); b.inputs['Base Color'].default_value = (*base, 1); b.inputs['Metallic'].default_value = 1.0; b.inputs['Roughness'].default_value = rough
    uv = N('ShaderNodeUVMap'); uv.uv_map = 'uv'; mp = N('ShaderNodeMapping'); mp.inputs['Scale'].default_value = (tile, tile, 1); L(uv.outputs['UV'], mp.inputs['Vector'])
    t = N('ShaderNodeTexImage'); t.image = bpy.data.images.load(f'{WORK}/models/dec_tess_b/img5_foil_n.png.png'); t.image.colorspace_settings.name = 'Non-Color'; t.interpolation = 'Cubic'; L(mp.outputs['Vector'], t.inputs['Vector'])
    nm = N('ShaderNodeNormalMap'); nm.uv_map = 'uv'; nm.inputs['Strength'].default_value = nstr; L(t.outputs['Color'], nm.inputs['Color'])
    tc = N('ShaderNodeTexCoord'); mq = N('ShaderNodeMapping'); mq.inputs['Scale'].default_value = (3.5, 3.5, 3.5); L(tc.outputs['Object'], mq.inputs['Vector'])
    im = N('ShaderNodeTexImage'); im.image = height_img(crumple_tile); im.projection = 'BOX'; im.projection_blend = 0.3; L(mq.outputs['Vector'], im.inputs['Vector'])
    bp = N('ShaderNodeBump'); bp.inputs['Strength'].default_value = 0.12; bp.inputs['Distance'].default_value = 0.012; L(im.outputs['Color'], bp.inputs['Height']); L(nm.outputs['Normal'], bp.inputs['Normal']); L(bp.outputs['Normal'], b.inputs['Normal'])
    if folds:      # broad soft folds along the axis, carrying the sharp highlights, with fine creases over them
        mq.inputs['Scale'].default_value = (8.0, 8.0, 8.0); bp.inputs['Strength'].default_value = 0.34; bp.inputs['Distance'].default_value = 0.006
        sc_, st_, dist_ = folds; mf = N('ShaderNodeMapping'); mf.inputs['Scale'].default_value = (sc_ / st_, sc_, sc_ / st_); L(tc.outputs['Object'], mf.inputs['Vector'])
        nf = N('ShaderNodeTexNoise'); nf.inputs['Scale'].default_value = 1.0; nf.inputs['Detail'].default_value = 1.0; nf.inputs['Roughness'].default_value = 0.3; L(mf.outputs[0], nf.inputs['Vector'])
        bf = N('ShaderNodeBump'); bf.inputs['Strength'].default_value = 1.0; bf.inputs['Distance'].default_value = dist_; L(nf.outputs['Fac'], bf.inputs['Height']); L(bp.outputs['Normal'], bf.inputs['Normal']); L(bf.outputs['Normal'], b.inputs['Normal'])
    if inside:     # soft dark patches, as the shade's inside has in the view
        nz = N('ShaderNodeTexNoise'); nz.inputs['Scale'].default_value = 3.0; nz.inputs['Detail'].default_value = 5.0; L(tc.outputs['Object'], nz.inputs['Vector'])
        mr = N('ShaderNodeMapRange'); mr.inputs['From Min'].default_value = 0.36; mr.inputs['From Max'].default_value = 0.66; mr.inputs['To Min'].default_value = 0.012; mr.inputs['To Max'].default_value = 0.075; L(nz.outputs['Fac'], mr.inputs['Value']); L(mr.outputs[0], b.inputs['Base Color'])
        if sweep:  # the bright sweep along one side of the bowl
            nm_ = N('ShaderNodeVectorMath'); nm_.operation = 'NORMALIZE'; xz = N('ShaderNodeVectorMath'); xz.operation = 'MULTIPLY'; xz.inputs[1].default_value = (1, 0, 1); L(tc.outputs['Object'], xz.inputs[0]); L(xz.outputs[0], nm_.inputs[0])
            dt = N('ShaderNodeVectorMath'); dt.operation = 'DOT_PRODUCT'; dt.inputs[1].default_value = tuple(sweep); L(nm_.outputs[0], dt.inputs[0])
            ms = N('ShaderNodeMapRange'); ms.interpolation_type = 'SMOOTHSTEP'; ms.inputs['From Min'].default_value = 0.72; ms.inputs['From Max'].default_value = 1.0; ms.inputs['To Max'].default_value = 0.32; L(dt.outputs['Value'], ms.inputs['Value'])
            mx = N('ShaderNodeMix'); mx.data_type = 'RGBA'; L(ms.outputs[0], mx.inputs['Factor']); L(mr.outputs[0], mx.inputs['A']); mx.inputs['B'].default_value = (0.42, 0.5, 0.6, 1); L(mx.outputs['Result'], b.inputs['Base Color'])
        b.inputs['Metallic'].default_value = 0.3
    return m

def build_tessb():
    sc_ = 3.9 / 7.394; ft = json.load(open(f'{WORK}/fit/fitB.json')); parts = load_parts('dec_tess_b', sc_); WY = -0.13 * sc_; W_ = math.radians(ft['wing'] + 180)       # the silhouette cannot tell a panel's two faces apart; this one shows the cells
    Rw = np.array([[1, 0, 0], [0, math.cos(W_), -math.sin(W_)], [0, math.sin(W_), math.cos(W_)]]); o = np.array((0, WY, 0))
    for p in parts:
        k = (np.abs(p['V'][:, 0]) > 0.77) & (p['V'][:, 1] < 0.03) & (np.abs(p['V'][:, 2]) < 0.5)
        p['V'] = p['V'].copy(); p['V'][k] = (p['V'][k] - o) @ Rw.T + o
        if len(p['N']): p['N'] = p['N'].copy(); p['N'][k] = p['N'][k] @ Rw.T
    AT = tiled('tessatlas', atlas_set(), spec=0.34, nstrength=1.0)
    white = f'{TEX}/tessw'
    Image.new('RGB', (8, 8), (214, 208, 204)).save(white + '_a.png'); Image.new('L', (8, 8), 120).save(white + '_r.png'); Image.open(f'{WORK}/models/dec_tess_b/img3_solar_norm.png').convert('RGB').save(white + '_n.png')
    DW = tiled('tessdish', white, spec=0.4, nstrength=0.6)
    a, e, rl = math.radians(ft['az']), math.radians(ft['el']), math.radians(ft['roll']); u = Vector((0, 1, 0)); f_ = Vector((0, 0, 1)); s_ = u.cross(f_)
    dv = math.cos(e) * (math.cos(a) * f_ + math.sin(a) * s_) + math.sin(e) * u; rt = u.cross(dv).normalized(); up_ = dv.cross(rt); R_ = math.cos(rl) * rt + math.sin(rl) * up_; U_ = -math.sin(rl) * rt + math.cos(rl) * up_
    eye = np.array(Vector((0, 0.2, 0)) + dv * ft['dist'])
    def to_px(c):
        q_ = c - eye; z_ = -(q_ @ np.array(dv)); k_ = ft['lens'] / 36 * 1600; return 800 + (q_ @ np.array(R_)) / z_ * k_ + ft['px'] * 1600, 604 - (q_ @ np.array(U_)) / z_ * k_ + ft['py'] * 1600
    sw = -(R_ + U_); sw.y = 0; sw.normalize()
    FOIL = foil_mat('tfoil', (0.72, 0.72, 0.75), 0.22, 0.3, folds=(5.0, 5.0, 0.16)); INSIDE = foil_mat('tin', (0.12, 0.12, 0.12), 0.5, 0.7, inside=True, sweep=sw)
    GB = solid('goldb', (1.0, 0.62, 0.03), 0.8, 0.3); _g = GB.node_tree.nodes['Principled BSDF']; _g.inputs['Emission Color'].default_value = (1.0, 0.6, 0.04, 1); _g.inputs['Emission Strength'].default_value = 0.12
    FD = solid('feedw', (0.5, 0.5, 0.52), 0.2, 0.4); SP = solid('spoke', (0.3, 0.3, 0.32), 0.5, 0.4); DWH = solid('dishw', (0.7, 0.68, 0.66), 0.0, 0.42); _dg = (0.3, 0.82); OSR = solid('osrm', (0.45, 0.4, 0.58), 1.0, 0.18); WHT = solid('mastw', (0.8, 0.8, 0.8), 0.0, 0.4)
    MOT, nt_, b_, N_, L_ = _base('mottle'); b_.inputs['Metallic'].default_value = 0.7; b_.inputs['Roughness'].default_value = 0.36
    tc_ = N_('ShaderNodeTexCoord'); nz_ = N_('ShaderNodeTexNoise'); nz_.inputs['Scale'].default_value = 26.0; nz_.inputs['Detail'].default_value = 6.0; L_(tc_.outputs['Object'], nz_.inputs['Vector'])
    mx_ = N_('ShaderNodeMix'); mx_.data_type = 'RGBA'; mr_ = N_('ShaderNodeMapRange'); mr_.inputs['From Min'].default_value = 0.42; mr_.inputs['From Max'].default_value = 0.62; L_(nz_.outputs['Fac'], mr_.inputs['Value']); L_(mr_.outputs[0], mx_.inputs['Factor']); mx_.inputs['A'].default_value = (0.05, 0.04, 0.05, 1); mx_.inputs['B'].default_value = (0.3, 0.24, 0.3, 1); L_(mx_.outputs['Result'], b_.inputs['Base Color'])
    dark = f'{TEX}/tesshood'
    Image.new('RGB', (8, 8), (40, 40, 42)).save(dark + '_a.png'); Image.new('L', (8, 8), 120).save(dark + '_r.png'); Image.open(f'{WORK}/models/dec_tess_b/img3_solar_norm.png').convert('RGB').save(dark + '_n.png')
    HD = tiled('tesshoodm', dark, spec=0.5, nstrength=1.6, glow=0.3)
    # every part is named by its number in the object map of the reference view (ids/legend.json), read by eye from that map
    LEG = {x['id']: x for x in json.load(open(f'{WORK}/ids/legend.json'))}
    COVER, DISH, YOKE = [3], [14], [110, 82]; FEEDS = [142, 19, 20]; LEGS = [i for i, x in LEG.items() if x['faces'] == 274]; MAST = [10, 11]; RAD = [158]; UNDER = [136, 139, 72, 100, 109, 81]
    def ids_of(part, ids): return np.array(sorted(f for i in ids if LEG[i]['part'] == part for f in LEG[i]['fidx']), int)
    pF, pT = parts[0], parts[1]; assert pF['m'] == 'foil_silver' and pT['m'] == 'TESS'
    DV = pT['V'][np.unique(pT['F'][ids_of(1, DISH)])]; o_ = DV.mean(0); nd = np.linalg.svd(DV - o_)[2][2]; nd = nd if nd @ np.array((-0.5, 0, 0.87)) > 0 else -nd; q = (DV - o_) @ nd; rr = np.linalg.norm(DV - o_ - q[:, None] * nd, axis=1); Rd = float(rr.max()); o_r = o_ + nd * float(q[rr > Rd * 0.95].mean()); depth = float(q[rr > Rd * 0.95].mean() - q[rr < Rd * 0.2].mean())
    print('DISH r', round(Rd, 3), 'depth', round(depth, 3), flush=True)
    B.dish(DWH, frame(o_r - nd * depth, nd), Rd, depth, rings=48, segs=180)
    nt_d = DWH.node_tree; Nn_ = nt_d.nodes.new; bd_ = nt_d.nodes['Principled BSDF']; tcd = Nn_('ShaderNodeTexCoord'); sbd = Nn_('ShaderNodeVectorMath'); sbd.operation = 'SUBTRACT'; sbd.inputs[1].default_value = tuple(o_r); nt_d.links.new(tcd.outputs['Object'], sbd.inputs[0])
    ddt = Nn_('ShaderNodeVectorMath'); ddt.operation = 'DOT_PRODUCT'; ddt.inputs[1].default_value = tuple(U_ / Rd); nt_d.links.new(sbd.outputs[0], ddt.inputs[0])      # down the dish as the camera sees it, sampled from the view
    mrd = Nn_('ShaderNodeMapRange'); mrd.inputs['From Min'].default_value = -1.0; mrd.inputs['From Max'].default_value = 1.0; nt_d.links.new(ddt.outputs['Value'], mrd.inputs['Value'])
    mxd = Nn_('ShaderNodeMix'); mxd.data_type = 'RGBA'; mxd.inputs['A'].default_value = (*(_dg[0] * np.array((1.0, 0.98, 0.95))), 1); mxd.inputs['B'].default_value = (*(_dg[1] * np.array((1.0, 0.98, 0.95))), 1); nt_d.links.new(mrd.outputs[0], mxd.inputs['Factor']); nt_d.links.new(mxd.outputs['Result'], bd_.inputs['Base Color'])
    for sx in (-1, 1):
        for sz in (-1, 1): B.strut(GB, (sx * 0.47, WY, sz * 0.07), (sx * 0.78, WY, sz * 0.18), 0.012, 10)
        B.strut(GB, (sx * 0.78, WY, -0.2), (sx * 0.78, WY, 0.2), 0.012, 10)
    keep = np.setdiff1d(np.arange(len(pF['F'])), ids_of(0, COVER)); assert len(keep) == len(pF['F']) - 400
    def pick(c, n): return 1 if c[1] > 0.5 and n[0] * c[0] + n[2] * c[2] < 0 else 0
    mesh_fine(dict(pF, F=pF['F'][keep]), [FOIL, INSIDE], body, pick, round_cone=True)
    V_ = pT['V'].copy()
    for i in LEGS:      # the legs are drawn too thick: each is pulled in towards its own axis
        vi = np.unique(pT['F'][ids_of(1, [i])]); P_ = V_[vi]; c_ = P_.mean(0); ax = np.linalg.svd(P_ - c_)[2][0]; d_ = P_ - c_; along = (d_ @ ax)[:, None] * ax; V_[vi] = c_ + along + (d_ - along) * 0.45
    for i in FEEDS:     # the feed is drawn too large
        vi = np.unique(pT['F'][ids_of(1, [i])]); c_ = V_[vi].mean(0); V_[vi] = c_ + (V_[vi] - c_) * 0.8
    pT = dict(pT, V=V_); used = {}; F = pT['F']
    for name, ids, mat in (('feed', FEEDS, FD), ('legs', LEGS, SP), ('mast', MAST, WHT), ('under', UNDER, GB)):
        ob_ = mesh_from(dict(pT, F=F[ids_of(1, ids)]), [mat], body); used[name] = ids
        if name in ('feed', 'legs'): ob_.visible_shadow = False      # the view has no shadow of them on the dish
    drop = set(DISH + YOKE + FEEDS + LEGS + MAST + UNDER); rest = np.setdiff1d(np.arange(len(F)), ids_of(1, [i for i in drop if LEG[i]['part'] == 1]))
    c0 = pT['V'][F[rest]].mean(1); hood = (c0[:, 1] > 0.45) & (np.abs(c0[:, 0]) < 0.5) & (np.abs(c0[:, 2]) < 0.62)
    mesh_from(dict(pT, F=F[rest[~hood]]), [AT], body); mesh_from(dict(pT, F=F[rest[hood]]), [HD], body)
    mesh_from(parts[2], [GB], body); mesh_from(parts[3], [ALU], body)
    pR = parts[4]; rr_ = ids_of(4, RAD); ot = np.setdiff1d(np.arange(len(pR['F'])), rr_); mesh_from(dict(pR, F=pR['F'][rr_]), [MOT], body); mesh_from(dict(pR, F=pR['F'][ot]), [OSR], body)
    only = os.environ.get('ONLY')
    B.build(body)
    if only:       # one part alone, to check it by eye before the full still
        for ob in bpy.data.objects:
            if ob.type == 'MESH' and not any(m and m.name in only.split(',') for m in ob.data.materials): ob.hide_render = True
    MATCH.update(eye=Vector((0, 0.2, 0)) + dv * ft['dist'], r=R_, u=U_, b=dv, lens=ft['lens'], sx=-ft['px'], sy=ft['py'])
    if A.mode != 'match':      # the hero view is NASA's view with the craft on its turning axis, the cameras' axis; fit_frame then places it in the frame
        place((0, 1, 0), (0, 0.2, 0)); R0 = VIEW['R']; MATCH.update(eye=R0 @ Vector((dv * ft['dist'])), r=R0 @ R_, u=R0 @ U_, b=R0 @ dv)
    stage(theta=54, lens=70, dist=15.5, sun=(0.05, 0.25, 0.97), floor=0.1, hall=(1.3, 0.4, 0.62, 0.32), hl=((0.847, -0.498, 0.185), 0.962, 0.99, 3.2))

_fm = {}
def crease_map(name, n_, tw, th, ang, Lr, wr, sr, seed):
    # film as photographed: one continuous sheet crossed by long crease lines. Each crease is a tent, sharp along its line and flat on both flanks, fading
    # at its ends; they add up in a height field drawn in metres, and the map holds its slopes. ang is the spread about the tube's axis, None for any direction
    if name in _fm: return _fm[name]
    n = 2048; rg = np.random.default_rng(seed); h = np.zeros((n, n), np.float32); ppx, ppy = n / tw, n / th
    for _ in range(n_):
        cx, cy = rg.random(2) * (tw, th); t = rg.uniform(0, 3.1416) if ang is None else 1.5708 + rg.normal(0, ang); L_ = rg.uniform(*Lr); w = rg.uniform(*wr); a = rg.uniform(*sr) * w * rg.choice((-1, 1), p=(0.35, 0.65)); c, d = math.cos(t), math.sin(t); ex = abs(c) * L_ + abs(d) * w * 4; ey = abs(d) * L_ + abs(c) * w * 4; k_ = rg.normal(0, 0.015) * L_
        ix = np.arange(int((cx - ex) * ppx), int((cx + ex) * ppx) + 1); iy = np.arange(int((cy - ey) * ppy), int((cy + ey) * ppy) + 1); dx = (ix / ppx - cx)[None, :].astype(np.float32); dy = (iy / ppy - cy)[:, None].astype(np.float32)
        u = c * dx + d * dy; q = np.clip(u / L_, -1, 1); v = np.abs(-d * dx + c * dy + k_ * (q * q - 0.33)); h[np.ix_(iy % n, ix % n)] += a * np.exp(-v / (0.5 * w)) * (1 - q * q) ** 2      # a sharp line, soft shoulders, a slow bend, ends that die away
    gx = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) * ppx / 2; gy = (np.roll(h, -1, 0) - np.roll(h, 1, 0)) * ppy / 2; img = bpy.data.images.new(name, n, n, alpha=True, float_buffer=True); img.colorspace_settings.name = 'Non-Color'; O = np.ones((n, n, 4), np.float32); O[..., 0] = 0.502 - 0.5 * gx; O[..., 1] = 0.502 - 0.5 * gy; O[..., 2] = 0.5; img.pixels.foreach_set(O.ravel()); img.update(); img.pack(); _fm[name] = img; return img      # float, as eight bits terrace smooth reflections

def tube_uv(ob):
    # a second map round the tube: angle across, height along, unwrapped per face so no seam smears
    me = ob.data; n = len(me.loops); vi = np.zeros(n, np.int32); me.loops.foreach_get('vertex_index', vi); nv = len(me.vertices); co = np.zeros(nv * 3); me.vertices.foreach_get('co', co); co = co.reshape(-1, 3)
    ang = np.arctan2(co[:, 2] + 0.13, co[:, 0] - 0.04); st = np.zeros(len(me.polygons), np.int32); me.polygons.foreach_get('loop_start', st); tot = np.zeros(len(me.polygons), np.int32); me.polygons.foreach_get('loop_total', tot)
    A_ = ang[vi]; first = np.repeat(st, tot); A_ = A_ + np.round((A_[first] - A_) / 6.28319) * 6.28319; lay = me.uv_layers.new(name='tube'); uv = np.stack([A_ * 0.85, co[vi, 1]], 1); lay.data.foreach_set('uv', uv.reshape(-1)); return ob

def film_mat(base, rough, name='film', maps=None, centre=0.5, base_gate=True):
    m, nt, b, N, L = _base(name); b.inputs['Base Color'].default_value = (*base, 1); b.inputs['Metallic'].default_value = 1.0; b.inputs['Roughness'].default_value = rough
    uv = N('ShaderNodeUVMap'); uv.uv_map = 'tube'; geo = N('ShaderNodeNewGeometry'); ax = N('ShaderNodeVectorTransform'); ax.vector_type = 'VECTOR'; ax.convert_from = 'OBJECT'; ax.convert_to = 'WORLD'; ax.inputs[0].default_value = (0, 1, 0)
    tang = N('ShaderNodeVectorMath'); tang.operation = 'CROSS_PRODUCT'; L(ax.outputs[0], tang.inputs[0]); L(geo.outputs['Normal'], tang.inputs[1])
    tc = N('ShaderNodeTexCoord'); sy = N('ShaderNodeSeparateXYZ'); L(tc.outputs['Object'], sy.inputs[0]); gb = N('ShaderNodeMapRange'); gb.interpolation_type = 'SMOOTHSTEP'; gb.inputs['From Min'].default_value = 0.5; gb.inputs['From Max'].default_value = -0.75; gb.inputs['To Min'].default_value = 0.0; gb.inputs['To Max'].default_value = 1.0; L(sy.outputs['Y'], gb.inputs['Value'])
    last = geo.outputs['Normal']; base_n = last
    for mapargs, gain, gated in (maps or ((('cdA', 34, 3.0, 6.0, 0.05, (0.8, 2.0), (0.05, 0.14), (0.07, 0.13), 77), 1.0, False), (('cdS', 26, 3.0, 6.0, 0.08, (0.5, 1.5), (0.012, 0.03), (0.18, 0.32), 78), 1.0, False), (('cdN', 70, 3.0, 6.0, 0.14, (0.2, 0.7), (0.005, 0.014), (0.18, 0.32), 79), 1.0, False))):
        sc_ = (1 / mapargs[2], 1 / mapargs[3])
        mp = N('ShaderNodeMapping'); mp.inputs['Scale'].default_value = (*sc_, 1); L(uv.outputs['UV'], mp.inputs['Vector']); t = N('ShaderNodeTexImage'); t.image = crease_map(*mapargs); t.interpolation = 'Linear'; L(mp.outputs['Vector'], t.inputs['Vector'])
        sp = N('ShaderNodeSeparateXYZ'); L(t.outputs['Color'], sp.inputs[0])
        for out, vec in (('X', tang.outputs[0]), ('Y', ax.outputs[0])):
            c0 = N('ShaderNodeMath'); c0.operation = 'SUBTRACT'; c0.inputs[1].default_value = 0.502; L(sp.outputs[out], c0.inputs[0]); c1 = N('ShaderNodeMath'); c1.operation = 'MULTIPLY'; c1.inputs[1].default_value = 2 * gain; L(c0.outputs[0], c1.inputs[0]); fac = c1.outputs[0]
            if gated:
                c2 = N('ShaderNodeMath'); c2.operation = 'MULTIPLY'; L(fac, c2.inputs[0]); L(gb.outputs[0], c2.inputs[1]); fac = c2.outputs[0]
            sc2_ = N('ShaderNodeVectorMath'); sc2_.operation = 'SCALE'; L(vec, sc2_.inputs[0]); L(fac, sc2_.inputs[3]); ad = N('ShaderNodeVectorMath'); ad.operation = 'ADD'; L(last, ad.inputs[0]); L(sc2_.outputs[0], ad.inputs[1]); last = ad.outputs[0]
    nr = N('ShaderNodeVectorMath'); nr.operation = 'NORMALIZE'; L(last, nr.inputs[0]); L(nr.outputs[0], b.inputs['Normal']); return m

def tube_star(seed=9, amp=1.0):
    # long folds in the film: PLATO's star foil, unrolled round the tube and stretched along it, over the soft gathered folds
    S_ = star_foil(seed, (1, 0, 0), (0, 1, 0), x0=(-3.4, -1.0), x1=(3.4, 1.0), pitch=0.5); T_ = tube_folds()
    def fn(V):
        ang = np.arctan2(V[:, 2] + 0.13, V[:, 0] - 0.04); G = np.stack([ang * 0.85, V[:, 1] / 5.0, 0 * ang], 1); return 1.0 * amp * S_(G) * np.clip((1.9 - V[:, 1]) / 0.4, 0, 1) + 0.7 * T_(V)
    return fn

def bus_creases(seed=12, n=90):
    # calm sheets with sparse straight creases: each a sharp ridge along a line, fading at its ends, over a slow swell
    rg = np.random.default_rng(seed); L_ = [(rg.uniform(-3.14, 3.14) * 1.4, rg.uniform(-2.0, -1.3), rg.uniform(0, 3.14), rg.uniform(0.35, 0.9), rg.uniform(0.03, 0.07), rg.uniform(0.012, 0.03) * rg.choice((-1, 1))) for _ in range(n)]
    def fn(V):
        ang = np.arctan2(V[:, 2], V[:, 0]) * 1.4; y = V[:, 1]; h = 0.012 * np.sin(2.3 * ang + 0.7) * np.sin(3.1 * y + 1.1)
        for x0, y0, t, ln, w, a in L_:
            c, s_ = math.cos(t), math.sin(t); dx = (ang - x0 + 4.4) % 8.8 - 4.4; dy = y - y0; u = c * dx + s_ * dy; v = np.abs(-s_ * dx + c * dy); h = h + a * np.clip(1 - v / w, 0, 1) * np.clip(1 - (u / ln) ** 2, 0, 1)
        return h
    return fn

def big_forms(seed=21):
    # the blanket's large shapes first: a swell at the collar, heavy gathers round the base, a few long soft folds down the tube
    rg = np.random.default_rng(seed); T_ = tube_folds(); ph = rg.random(4) * 6.28
    def fn(V):
        ang = np.arctan2(V[:, 2] + 0.13, V[:, 0] - 0.04); y = V[:, 1]
        collar = 0.075 * np.exp(-((y - 1.12) / 0.2) ** 2) * (1 + 0.35 * np.sin(3 * ang + ph[0]))
        base = np.clip((-0.55 - y) / 0.5, 0, 1) ** 1.5 * np.clip((y + 1.26) / 0.14, 0, 1) * (0.03 + 0.035 * np.sin(7 * ang + ph[1] + 1.4 * y) + 0.02 * np.sin(13 * ang + ph[2] - 2 * y))
        long_ = 0.03 * np.sin(4 * ang + ph[3] + 0.5 * y) * np.clip((1.9 - y) / 0.5, 0, 1)
        return collar + base + long_ + 0.5 * T_(V)
    return fn

def grid_ob(rows, mat, smooth, closed=True, parent=None):
    # a mesh from rows of points, with no displacement at all
    V = [tuple(p) for r in rows for p in r]; n = len(rows[0]); m_ = len(rows); F = [(j * n + i, j * n + (i + 1) % n, (j + 1) * n + (i + 1) % n, (j + 1) * n + i) for j in range(m_ - 1) for i in range(n if closed else n - 1)]
    me = bpy.data.meshes.new(mat.name); me.from_pydata(V, [], F); me.update(); me.polygons.foreach_set('use_smooth', [smooth] * len(me.polygons)); me.materials.append(mat); ob = bpy.data.objects.new(mat.name, me); bpy.context.collection.objects.link(ob); ob.parent = parent or body; return ob

def hull2(P):
    P = sorted(set(map(tuple, np.round(P, 3).tolist()))); cr = lambda o, a, b: (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0]); L_, U_ = [], []
    for p in P:
        while len(L_) > 1 and cr(L_[-2], L_[-1], p) <= 0: L_.pop()
        L_.append(p)
    for p in P[::-1]:
        while len(U_) > 1 and cr(U_[-2], U_[-1], p) <= 0: U_.pop()
        U_.append(p)
    return L_[:-1] + U_[:-1]

BMAPS = ((('ceB', 320, 2.0, 2.0, None, (0.07, 0.22), (0.006, 0.018), (0.08, 0.16), 80), 1.0, False),)
def kepler_box(parts_, LEG, FILM, BF):
    pG = parts_[4]; H = hull2(pG['V'][np.unique(pG['F'][LEG[26]['fidx']])][:, [0, 2]]); print('HULL', len(H), H, flush=True)
    H = np.array(H); keep = [i for i in range(len(H)) if abs(np.cross(H[i] - H[i - 1], H[(i + 1) % len(H)] - H[i])) > 0.02 * np.linalg.norm(H[i] - H[i - 1]) * np.linalg.norm(H[(i + 1) % len(H)] - H[i])]; H = H[keep]; print('CORNERS', len(H), H.round(3).tolist(), flush=True)
    yb, yt = -1.95, -1.345
    for a_, b_ in zip(H, np.roll(H, -1, 0)):
        ob_ = grid_ob([[(a_[0] + (b_[0] - a_[0]) * i / 10, yb + (yt - yb) * j / 6, a_[1] + (b_[1] - a_[1]) * i / 10) for i in range(11)] for j in range(7)], BF, False, closed=False); me_ = ob_.data; n_l = len(me_.loops); vi_ = np.zeros(n_l, np.int32); me_.loops.foreach_get('vertex_index', vi_); co_ = np.zeros(len(me_.vertices) * 3); me_.vertices.foreach_get('co', co_); co_ = co_.reshape(-1, 3); e_ = (b_ - a_) / np.linalg.norm(b_ - a_); uu = (co_[:, [0, 2]] - a_) @ e_ + 1.7 * float(a_[0] + 3 * a_[1]); lay_ = me_.uv_layers.new(name='tube'); lay_.data.foreach_set('uv', np.stack([uu[vi_], co_[vi_, 1]], 1).reshape(-1))
    c_ = H.mean(0); ol = c_ + (H - c_) * 1.015; DKF = film_mat((0.2, 0.2, 0.22), 0.14, name='frustum', maps=BMAPS)
    fr_ = [[(q[0], yb - 0.13 * t, q[1]) for q in (c_ + (H - c_) * (1 - 0.46 * t))] for t in (0, 0.5, 1)]; dn_ = [[tuple(p) for p in r] for r in fr_]
    def sub(r, n=8): return [(r[i][0] + (r[(i + 1) % 6][0] - r[i][0]) * j / n, r[i][1], r[i][2] + (r[(i + 1) % 6][2] - r[i][2]) * j / n) for i in range(6) for j in range(n)]
    tube_uv(grid_ob([sub(r) for r in dn_], DKF, False)); grid_ob([sub(dn_[-1]), [(c_[0], yb - 0.13, c_[1])] * 48], FRAMEBLK, False)
    for y1, y2, zmin in ((yt - 0.015, yt + 0.02, -9),): B.prism(FRAMEBLK, [(q[0], max(q[1], zmin)) for q in ol], y1, y2, Matrix.Rotation(-math.pi / 2, 4, 'X') @ Matrix.Diagonal((1, -1, 1, 1)))

def build_keplerb():
    # Kepler in the pose solved against NASA's art, for judging it beside that image
    cj = json.load(open(f'{WORK}/kfit/cam.json')); MATCH.update(eye=Vector(cj['eye']), r=Vector(cj['r']), u=Vector(cj['u']), b=Vector(cj['b']), lens=cj['lens'], sx=cj['sx'], sy=cj['sy'])
    atlas = f'{TEX}/kepler_atlas2'; ATLAS = tiled('atlas', atlas, coat=0.15, spec=0.3)
    RADW = tiled('radiatorw', atlas, spec=0.3); nt_ = RADW.node_tree; b_ = nt_.nodes['Principled BSDF']; nt_.links.new(b_.inputs['Base Color'].links[0].from_socket, b_.inputs['Emission Color']); b_.inputs['Emission Strength'].default_value = 0.55
    PANEL = tiled('panelcells', atlas, spec=0.4, glow=2.8, rough=0.2); FILM = film_mat((0.62, 0.3, 0.11), 0.085); BF = film_mat((0.42, 0.42, 0.44), 0.1, name='busf', maps=BMAPS)
    LEG = {x['id']: x for x in json.load(open(f'{WORK}/kfit/legend.json'))}; assert LEG[25]['mat'] == 'foil_gold' and LEG[25]['part'] == 4
    DW2 = solid('dish2', (0.82, 0.82, 0.8), 0.0, 0.4); _d = DW2.node_tree.nodes['Principled BSDF']; _d.inputs['Emission Color'].default_value = (0.9, 0.9, 0.88, 1); _d.inputs['Emission Strength'].default_value = 0.35
    parts_ = load_parts('dec_kepler_a', 0.94); pnl = max((q for q in parts_ if q['m'] == 'shiny_panel'), key=lambda q: len(q['V'])); keep_ = panel_keepout(pnl); mp = {'tex_01': ATLAS, 'shiny_panel': PANEL, 'ring_AO': CFRP, 'dish_AO.001': PAINT}
    Vd = next(p for p in parts_ if p['m'] == 'dish_AO.001'); kd = Vd['V'][np.unique(Vd['F'][np.array(LEG[24]['fidx'], int)])]; od = kd.mean(0); nd = np.linalg.svd(kd - od)[2][2]; nd = nd if nd @ np.array(cj['b']) > 0 else -nd; qd = (kd - od) @ nd; rrd = np.linalg.norm(kd - od - qd[:, None] * nd, axis=1); rd = float(rrd.max()); ord_ = od + nd * float(qd[rrd > rd * 0.95].mean())
    B.dish(DW2, frame(tuple(ord_ + nd * 0.03), tuple(nd)), rd, 0.022, rings=24, segs=120); print('DISH', ord_.round(3), rd, flush=True)
    fx = np.unique(Vd['F'][sorted(i_ for x in (20, 21, 22, 23) for i_ in LEG[x]['fidx'])]); Vd['V'] = Vd['V'].copy(); Vd['V'][fx] += Vd['N'][fx] * 0.011       # the arms read thin at this scale
    FEEDP = np.array((-0.18, -1.93, -1.37))
    CU2 = solid('cu2', (0.12, 0.12, 0.13), 0.6, 0.35); AG2 = gfoil('ag2', (0.6, 0.6, 0.62), 0.14, crease=0.1); DROP = {4: [26], 5: [75, 74]}
    kepler_box(parts_, LEG, FILM, BF)
    for i_, p in enumerate(parts_):
        if p['n'] == 'tex_01.001': mesh_from(p, [VANE], body)
        elif p['m'] == 'tex_01': mesh_from(p, [ATLAS, VANE, RADW, DW2], body, select=lambda c, n: 3 if np.linalg.norm(c - FEEDP) < 0.28 else 1 if c[1] > 1.15 and c[0] ** 2 + (c[2] + 0.13) ** 2 < 0.62 ** 2 else 2 if c[0] > 0.68 and abs(c[1]) < 0.45 and -0.5 < c[2] < 0.25 else 0)
        elif p['m'] in ('foil_gold', 'foil_silver'):
            out = np.array(sorted(f_ for x in DROP[i_] for f_ in LEG[x]['fidx']), int); kp = np.setdiff1d(np.arange(len(p['F'])), out)
            if p['m'] == 'foil_gold':
                dk = np.array(LEG[25]['fidx'], int); kp = np.setdiff1d(kp, dk); mesh_from(dict(p, F=p['F'][dk]), [FRAMEBLK], body); tube_uv(dense(dict(p, F=p['F'][kp]), FILM, lambda V: 0 * V[:, 0], body, L=0.035, sharp=80, relax=30))      # NASA's own form, relaxed smooth, nothing displaced
            else: mesh_from(dict(p, F=p['F'][kp]), [AG2], body)
        elif p['m'] == 'dish_AO.001': mesh_from(p, [DW2], body)
        else: mesh_from(p, [mp[p['m']]], body)
    B.cyl(CORRECTOR, frame((0.045, 1.05, -0.135), (0, 1, 0)), 0.5, 0.5, 0.02, 64); B.build(body); film_ob = [ob for ob in bpy.data.objects if ob.type == 'MESH' and ob.data.materials and ob.data.materials[0].name == 'film']
    only = os.environ.get('ONLY')
    if only:
        for ob in bpy.data.objects:
            if ob.type == 'MESH' and not any(m and m.name in only.split(',') for m in ob.data.materials): ob.hide_render = True
    KF = float(os.environ.get('FILMKEY', '0.6')); stage(theta=63, lens=80, dist=22.0, sun=(-0.5, 0.42, 0.76), sun_power=4.6, floor=float(os.environ.get('KFLOOR', '0.04')), hall=(1.8, 0.38, 0.62, float(os.environ.get('KHALL', '0.95'))), hl=((-0.1, 0.5, 0.86), 0.992, 0.998, 1.0), strip=(0.991, 0.997, 2.2))
    # the film takes its own dim key: the full sun and the fill light everything else, a weak sun of the same direction lights the film alone
    rest_ = bpy.data.collections.new('notfilm'); only_ = bpy.data.collections.new('film')
    for ob in bpy.data.objects:
        if ob.type == 'MESH': (only_ if ob in film_ob else rest_).objects.link(ob)
    sun_ = bpy.data.objects['sun']; fill_ = bpy.data.objects['fill']; sun_.light_linking.receiver_collection = rest_; fill_.light_linking.receiver_collection = rest_
    l2 = bpy.data.lights.new('filmkey', 'SUN'); l2.energy = KF; l2.color = sun_.data.color; l2.angle = sun_.data.angle; o2 = bpy.data.objects.new('filmkey', l2); bpy.context.collection.objects.link(o2); o2.rotation_euler = sun_.rotation_euler; o2.light_linking.receiver_collection = only_

# ===================================================================== Kepler, geometry from the official NASA model
def dense(p, mat, fn, parent, L=0.045, sharp=52, axial=None, flat=None, keep=None, relax=0):
    # a coarse official mesh made dense enough to carry real folds: long edges split until short, then every vertex pushed along its
    # normal. Its outline stays NASA's; only the insulation's surface moves
    me = bpy.data.meshes.new(p['m']); me.from_pydata(p['V'].tolist(), [], p['F'].tolist()); me.update()
    bm = bmesh.new(); bm.from_mesh(me); bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=0.002)
    for _ in range(9):
        E = [e for e in bm.edges if e.calc_length() > L]
        if not E: break
        bmesh.ops.subdivide_edges(bm, edges=E, cuts=1, use_grid_fill=False); bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 3])
    if relax:      # the split facets are still flat: relax them into one smooth surface, holding the open edges, so no polygon can show
        inner = [v for v in bm.verts if not v.is_boundary]
        for _ in range(relax): bmesh.ops.smooth_vert(bm, verts=inner, factor=0.5, use_axis_x=True, use_axis_y=True, use_axis_z=True)
    if flat:      # a fan of triangles on a low peak shades as a wheel of wedges: press the area onto its best fit plane first
        c_, r_ = np.array(flat[0], float), flat[1]; Q = np.array([tuple(v.co) for v in bm.verts]); F_ = 0.5; k_ = np.linalg.norm(Q - c_, axis=1) < r_ + F_
        o_ = Q[k_].mean(0); n_ = np.linalg.svd(Q[k_] - o_)[2][2]
        for v, q, on in zip(bm.verts, Q, k_):
            if on:
                h_ = float((q - o_) @ n_); t_ = min(1.0, max(0.0, (r_ + F_ - float(np.linalg.norm(q - c_))) / F_)); v.co = Vector(q - n_ * h_ * t_ * t_ * (3 - 2 * t_))
    bm.normal_update(); V = np.array([tuple(v.co) for v in bm.verts]); N_ = np.array([tuple(v.normal) for v in bm.verts]); h = fn(V)
    if axial is not None: h = h * np.clip((0.8 - np.abs(N_ @ np.array(axial, float))) / 0.4, 0, 1)     # folds are built round the tube, so they would converge into a rosette on a face looking along it
    if flat:      # soft folds laid across the pressed area, so it keeps no edge of its own
        rg_ = np.random.default_rng(17); u0 = np.linalg.svd(np.eye(3) - np.outer(n_, n_))[0][:, 0]; v0 = np.cross(n_, u0); q_ = V - c_; a_ = q_ @ u0; b_ = q_ @ v0; win = np.exp(-(np.sum(q_ * q_, axis=1) / 0.5 ** 2))
        for _ in range(16):
            t_ = rg_.uniform(0, 3.1416); x0, y0 = rg_.uniform(-0.4, 0.4, 2); ca, sa = math.cos(t_), math.sin(t_); uu = ca * (a_ - x0) + sa * (b_ - y0); vv = -sa * (a_ - x0) + ca * (b_ - y0)
            h = h + win * rg_.uniform(0.012, 0.03) * rg_.choice((-1, 1)) * np.exp(-(vv / rg_.uniform(0.04, 0.1)) ** 2) * np.exp(-(uu / rg_.uniform(0.3, 0.6)) ** 4)
    if keep is not None: h = h * keep(V)
    for v, q in zip(bm.verts, V + N_ * h[:, None]): v.co = q
    bm.to_mesh(me); bm.free(); me.polygons.foreach_set('use_smooth', [True] * len(me.polygons)); me.set_sharp_from_angle(angle=math.radians(sharp)); me.update(); me.materials.append(mat)
    ob = bpy.data.objects.new(p['m'], me); bpy.context.collection.objects.link(ob); ob.parent = parent; return ob

def panel_keepout(P_, reach=0.16):
    # folds die out behind the solar panels, or they push the foil through the cells
    V, F = P_['V'], P_['F']; T = V[F]; n = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]); a = np.linalg.norm(n, axis=1); k = a > 0.002; T, n = T[k], n[k] / a[k][:, None]
    def fn(Q):
        m = np.ones(len(Q))
        for t, u in zip(T, n):
            lo, hi = t.min(0) - 0.06, t.max(0) + 0.06; ins = ((Q > lo) | (np.abs(u) > 0.5)).all(1) & ((Q < hi) | (np.abs(u) > 0.5)).all(1); d = np.abs((Q - t[0]) @ u)
            m = np.where(ins, np.minimum(m, np.clip((d - 0.1) / (reach - 0.1), 0, 1)), m)
        return m
    return fn

def tube_folds(seed=3):
    # long folds along the tube, gathered into tight bunches near the base, with a few crossing wrinkles there
    rg = np.random.default_rng(seed); F = [(rg.uniform(-3.14, 3.14), rg.uniform(-1.1, 2.3), rg.uniform(0.7, 1.7), rg.uniform(0.05, 0.14), rg.uniform(0.008, 0.024) * rg.choice((-1, 1)), rg.normal(0, 0.1)) for _ in range(110)]
    F += [(rg.uniform(-3.14, 3.14), rg.uniform(-1.3, -0.45), rg.uniform(0.2, 0.5), rg.uniform(0.02, 0.05), rg.uniform(0.01, 0.03) * rg.choice((-1, 1)), rg.normal(0, 0.3)) for _ in range(190)]
    def fn(V):
        ang = np.arctan2(V[:, 2] + 0.13, V[:, 0] - 0.04); y = V[:, 1]; h = np.zeros(len(V))
        for a0, y0, L_, w, amp, sl in F:
            d = (ang - a0 + np.pi) % 6.2832 - np.pi; arc = d * 0.85 - sl * (y - y0); h += amp * np.exp(-(arc / w) ** 2) * np.exp(-((y - y0) / (L_ * (1.5 if y0 > 0.3 else 1.0))) ** 4)
        rim = np.clip((1.75 - y) / 0.5, 0, 1)      # the aperture rim stays clean
        # and the radiator plate, 27 degrees either side of +x and 0.42 m along the tube, keeps a calm patch with the foil just under it
        m = 1 - np.clip((33 - np.abs(np.degrees(ang))) / 6, 0, 1) * np.clip((0.5 - np.abs(y)) / 0.08, 0, 1)
        return h * rim * m - 0.02 * (1 - m)
    return fn

def crumple3d(seed=4, n=700, lo=(-1.4, -2.3, -1.4), hi=(1.4, -1.2, 1.2), amp=1.0):
    # crumpled foil on a box: many short ridges in random directions
    rg = np.random.default_rng(seed); C = rg.uniform(lo, hi, (n, 3)); D_ = rg.normal(size=(n, 3)); D_ /= np.linalg.norm(D_, axis=1)[:, None]; R_ = rg.uniform(0.1, 0.3, n); W = rg.uniform(0.015, 0.045, n); A_ = rg.uniform(0.008, 0.025, n) * rg.choice((-1, 1), n) * amp
    def fn(V):
        h = np.zeros(len(V))
        for c, d, r, w, a in zip(C, D_, R_, W, A_):
            q = V - c; h += a * np.exp(-((q @ d) / w) ** 2) * np.exp(-((q * q).sum(1)) / r ** 2)
        return h
    return fn

def build_kepler():
    atlas = f'{TEX}/kepler_atlas2'
    if not os.path.exists(atlas + '_a.png'):
        im = Image.open(f'{WORK}/models/dec_kepler_a/img1_tex_01.psd.png').convert('RGB'); box_ = (758, 0, 1013, 276); im.paste(im.crop(box_).convert('L').point(lambda q: min(255, int(q * 1.5))).convert('RGB'), box_[:2]); im.paste(im.crop((760, 720, 880, 800)).resize((110, 110)), (895, 880)); im.save(atlas + '_a.png')
        Image.new('L', im.size, 110).save(atlas + '_r.png'); Image.new('RGB', im.size, (128, 128, 255)).save(atlas + '_n.png')
    ATLAS = tiled('atlas', atlas, coat=0.15, spec=0.3)
    RADW = tiled('radiatorw', atlas, spec=0.3); nt_ = RADW.node_tree; b_ = nt_.nodes['Principled BSDF']; nt_.links.new(b_.inputs['Base Color'].links[0].from_socket, b_.inputs['Emission Color']); b_.inputs['Emission Strength'].default_value = 0.55
    PANEL = tiled('panelcells', atlas, coat=0.2, spec=0.2, glow=0.4)
    mp = {'tex_01': ATLAS, 'shiny_panel': PANEL, 'ring_AO': CFRP, 'dish_AO.001': PAINT, 'foil_gold': COPPER, 'foil_silver': BUSFOIL}
    parts_ = load_parts('dec_kepler_a', 0.94); pnl = max((q for q in parts_ if q['m'] == 'shiny_panel'), key=lambda q: len(q['V']))
    for p in parts_:
        if p['m'] == 'tex_01':   # the sunshade's inside is black, as in JPL's cover view and the booklet model: its vanes and wall go matte black
            mesh_from(p, [ATLAS, VANE, RADW], body, select=lambda c, n: 1 if c[1] > 1.15 and c[0] ** 2 + (c[2] + 0.13) ** 2 < 0.62 ** 2 else 2 if c[0] > 0.68 and abs(c[1]) < 0.45 and -0.5 < c[2] < 0.25 else 0)
        elif p['n'] == 'tex_01.001': mesh_from(p, [VANE], body)
        elif p['m'] == 'foil_gold': dense(p, COPPER, tube_folds(), body, axial=(0, 1, 0), flat=((-0.557, 1.842, -0.525), 0.1), keep=panel_keepout(pnl))
        elif p['m'] == 'foil_silver': dense(p, BUSFOIL, crumple3d(amp=0.7), body, L=0.035)
        else: mesh_from(p, [mp[p['m']]], body)
    B.cyl(CORRECTOR, frame((0.045, 1.05, -0.135), (0, 1, 0)), 0.5, 0.5, 0.02, 64)     # corrector, deep inside
    B.build(body); place((0, 1, 0), (0, 0.15, 0), up=(0, 1, 0), front=(1, 0, 0))
    stage(theta=A.theta or 63, lens=80, dist=22.0, sun=(0.72, 0.36, 0.6), shift=(-0.13, 0.0), roll=A.roll if A.roll is not None else -24, sun_power=4.6, floor=0.08)

# ===================================================================== PLATO, built after the ESA drawings and photographs
def build_plato():
    # X towards the Sun panel, Y along the wings, Z the launcher axis. No official model is published
    CELLS = tiled('cells', cell_tile('cells_plato6', 8, 8, 128, 96, base=(0.002, 0.002, 0.004), sub=(0.32, 0.15, 0.12), dots=True, faint=True), coat=0.25, spec=0.2, glow=0.4, rough=0.22); tile = (0.13 * 8, 0.1 * 8)
    # the payload cup: its opening tilted 30 degrees away from the Sun panel, measured from the ESA photograph
    T = math.radians(30); uax = Vector((math.cos(T), 0, math.sin(T))); vax = Vector((0, 1, 0)); nax = Vector((-math.sin(T), 0, math.cos(T))); C = Vector((0.02, 0, 2.72))
    def P(u, v, w=0.0): return C + uax * u + vax * v + nax * w
    # the rim and every camera mouth are measured from ESA's top view, rectified by a homography whose aspect makes the mouths round
    rim = [(-1.79, -1.30), (-1.45, -1.66), (1.12, -1.66), (1.79, -0.70), (1.79, 0.70), (1.12, 1.66), (-1.45, 1.66), (-1.79, 1.30)]
    # service module: eight sided box, aluminium radiator on the anti Sun face, dark panels with taped seams, adapter ring
    S = [(-1.75, -1.3), (-0.6, -1.72), (0.95, -1.72), (1.7, -1.0), (1.7, 1.0), (0.95, 1.72), (-0.6, 1.72), (-1.75, 1.3)]
    B.prism(WALLBLK, S, 0.0, 1.15); B.prism(ALU, [(x * 1.01, y * 1.01) for x, y in S], 1.13, 1.17); B.prism(ALU, [(x * 1.01, y * 1.01) for x, y in S], -0.02, 0.02)
    B.box(RADIATOR, Matrix.Translation((-1.755, 0, 0.58)), 0.02, 2.4, 1.02)
    for i in range(len(S)):
        p, q = Vector((*S[i], 0)), Vector((*S[(i + 1) % len(S)], 0)); mid = (p + q) / 2; e = q - p; c = math.atan2(e.y, e.x) - math.pi / 2
        if i == 7: continue
        B.box(TAPE, Matrix.Translation((mid.x, mid.y, 0.6)) @ Matrix.Rotation(c, 4, 'Z'), 0.012, e.length * 0.94, 0.03); B.box(TAPE, Matrix.Translation((mid.x, mid.y, 0.6)) @ Matrix.Rotation(c, 4, 'Z'), 0.012, 0.03, 1.1)
    B.cyl(ALU, frame((0, 0, -0.32), (0, 0, 1)), 1.0, 0.92, 0.32, 64); B.cyl(DARK, frame((0, 0, -0.33), (0, 0, 1)), 0.86, 0.86, 0.3, 64)
    # walls from the top of the service module up to the tilted rim: gold insulation as in the photographs, a black rim frame
    def wall(mat, off=0.0):
        n = 96; rimr = []; basr = []
        def outline(pts, t): 
            k = len(pts); s = t * k; i = int(s) % k; f = s - int(s); p, q = pts[i], pts[(i + 1) % k]; return p[0] + (q[0] - p[0]) * f, p[1] + (q[1] - p[1]) * f
        for j in range(n):
            t = j / n; u, v = outline(rim, t); rimr.append(P(u, v, off)); x, y = outline([(p[0] * 0.92, p[1] * 0.92) for p in [S[(i + 0) % 8] for i in range(8)]], t)
            basr.append(Vector((max(min(x, 1.55), -1.6), y, 1.16)))
        B.loft(mat, [basr, rimr], smooth=False)
    wall(WALLBLK)
    rr = [P(u, v) for u, v in rim]; ri = [P(u * 0.94, v * 0.94) for u, v in rim]; dn = [P(u, v, -0.42) for u, v in rim]; di = [P(u * 0.94, v * 0.94, -0.42) for u, v in rim]
    B.loft(FRAMEBLK, [dn, rr, ri, di], smooth=False)
    deep = [P(u * 0.94, v * 0.94, -0.5) for u, v in rim]; B.loft(FLOORC, [di, deep][::-1], smooth=False); bm = B.bm(FLOORC); bm.faces.new([bm.verts.new(p) for p in deep[::-1]])
    # the 26 cameras at their measured mouths: rows along Y, row and column positions are the means of the measured centres.
    # Each of the 24 normal cameras tilts 9.2 degrees towards its quadrant; the two fast cameras stand on the common axis
    Tg = math.radians(9.2); ROWS = (0.836, 0.202, -0.512, -1.050); COLS = (1.267, 0.791, 0.312, -0.316, -0.786, -1.268); FAST = ((1.442, 0.302), (1.442, -0.180)); n_cam = 0
    def cam(u, v, axis):
        M = frame(P(u, v, -0.5), axis); L = 0.47; Hd = 0.15
        B.cyl(BARREL, M, 0.18, 0.18, L - Hd, 48, caps=False); B.cyl(GOLD, M @ Matrix.Translation((0, 0, L - Hd - 0.02)), 0.186, 0.186, 0.02, 48, caps=False)
        B.cyl(FRAMEBLK, M @ Matrix.Translation((0, 0, L - Hd)), 0.182, 0.192, Hd, 48, caps=False)
        B.loft(FRAMEBLK, [[M @ Vector((r * math.cos(6.2832 * i / 48), r * math.sin(6.2832 * i / 48), L)) for i in range(48)] for r in (0.192, 0.178)], smooth=False)
        B.cyl(VANE, M @ Matrix.Translation((0, 0, L - 0.4)), 0.178, 0.178, 0.4, 48, caps=False); B.cyl(VANE, M @ Matrix.Translation((0, 0, L - 0.4)), 0.178, 0.178, 0.004, 48)
        B.cyl(LENSBLUE, M @ Matrix.Translation((0, 0, L - 0.395)), 0.1, 0.1, 0.006, 40)
    for iu, u in enumerate(ROWS):
        for iv, v in enumerate(COLS):
            q = (uax * (1 if u > 0 else -1) + vax * (1 if v > 0 else -1)).normalized(); cam(u, v, (nax * math.cos(Tg) + q * math.sin(Tg)).normalized()); n_cam += 1
    for u, v in FAST: cam(u, v, nax); n_cam += 1
    assert n_cam == 26
    FOIL = star_foil(21, (0, 1, 0), (0, 0, 1))
    # the sun side: three body panels and four deployable panels on two wings, cells to the Sun, silver insulation behind
    Hz0, Hz1 = -0.02, 3.72; hw = 1.05; fx, fy = 1.15, 1.84; wing_top = 3.34; wing_bot = 0.22
    def sunface(p0, p1, z0a, z1a, z0b, z1b, name):
        # p0, p1 ground points of the panel's two vertical edges, cells outward (+X side); a quad in its own plane
        p0, p1 = Vector((*p0, 0)), Vector((*p1, 0))
        if (p1 - p0).cross(Vector((0, 0, 1))).x < 0: p0, p1, z0a, z1a, z0b, z1b = p1, p0, z0b, z1b, z0a, z1a   # cells to +X, the Sun
        e = (p1 - p0); w = e.length; x = e.normalized(); y = Vector((0, 0, 1)); z = x.cross(y)
        M = Matrix.Translation(p0) @ Matrix((tuple(x) + (0,), tuple(y) + (0,), tuple(z) + (0,), (0, 0, 0, 1))).transposed()
        pts = [(0, z0a), (w, z0b), (w, z1b), (0, z1a)]
        uv_face(body, M @ Matrix.Translation((0, 0, 0.035)), pts, tile, CELLS, name)
        bm = B.bm(BRONZE); low = [M @ Vector((x_, y_, 0.03)) for x_, y_ in pts]; high = [M @ Vector((x_, y_, -0.1)) for x_, y_ in pts]
        B.loft(BRONZE, [low, high], smooth=False)
        c = [M @ Vector((x_, y_, -0.1)) for x_, y_ in pts]; nrm = (M.to_3x3() @ Vector((0, 0, -1))).normalized()
        sheet(SHIELD, c[0], c[1], c[2], c[3], nrm, FOIL, nu=int(max(40, w * 130)), nv=450)
    sunface((1.78, hw), (1.78, -hw), Hz0, Hz1, Hz0, Hz1, 'c')
    sunface((1.78, -hw), (fx, -fy), Hz0, Hz1, 0.2, 3.36, 'f1'); sunface((fx, fy), (1.78, hw), 0.2, 3.36, Hz0, Hz1, 'f2')
    SW = math.radians(6)
    for s in (-1, 1):
        d = Vector((-math.sin(SW), s * math.cos(SW), 0))
        for k in (0, 1):
            a0 = Vector((fx, s * fy, 0)) + d * (0.03 + k * 1.34); a1 = a0 + d * 1.31
            pa, pb = (a1.x, a1.y), (a0.x, a0.y)
            if s < 0: sunface(pb, pa, wing_bot, wing_top, wing_bot, wing_top, 'w')
            else: sunface(pa, pb, wing_bot, wing_top, wing_bot, wing_top, 'w')
            for zz in (0.9, 2.65): B.box(BRONZE, Matrix.Translation((a0.x, a0.y, zz)), 0.05, 0.05, 0.12)
    # hinge line and the frames that tie the wall to the panels
    for s in (-1, 1): B.strut(CFRP, (fx - 0.1, s * (fy - 0.15), 0.2), (fx - 0.1, s * (fy - 0.15), 3.3), 0.03)
    for z in (0.5, 1.2):
        for s in (-1, 1): B.strut(CFRP, (0.95, s * 1.6, 1.1), (1.7, s * 1.0, z + 0.9), 0.02)
    # two star trackers in their notch on the anti Sun side, thrusters, and the steerable high gain antenna under the base
    for s in (-1, 1): B.cyl(BLACKMLI, frame((-1.76, s * 0.17, 1.28), (-0.9, 0, 0.5)), 0.12, 0.15, 0.22, 32, caps=False); B.cyl(LENSBLUE, frame((-1.76, s * 0.17, 1.28), (-0.9, 0, 0.5)), 0.1, 0.1, 0.01, 32)
    B.box(DARK, Matrix.Translation((-1.72, 0, 1.28)), 0.16, 0.7, 0.26)
    for k in range(4):
        c = math.radians(45 + 90 * k); thruster(B, frame((1.35 * math.cos(c), 1.3 * math.sin(c), 0.0), (0, 0, -1)))
    B.strut(ALU, (-1.2, 1.2, 0.0), (-1.2, 1.2, -0.42), 0.03); M = frame((-1.2, 1.2, -0.42), (-0.5, 0.3, -0.8)); B.dish(PAINT, M, 0.27, 0.07, segs=48)
    B.build(body); place(tuple(nax), (0.0, 0, 1.95), up=(0, 0, 1), front=(1, 0, 0))
    stage(theta=A.theta or 42, lens=70, dist=38.5, sun=(0.48, 0.3, 0.82), shift=(-0.12, 0.0), roll=A.roll if A.roll is not None else 0, sun_power=4.8, floor=0.05, hall=(4.2, 0.45, 0.51, 0.85))

# ===================================================================== Ariel, built after ESA's 2021 and 2024 images
def soft_folds(seed, n=16, lines=44):
    # a taut chrome sheet: a few long soft folds and sparse thin crease lines, over a flat surface
    rg = np.random.default_rng(seed); F = [(rg.uniform(-1.6, 1.6), rg.uniform(-1.3, 1.3), rg.random() * 3.14, rg.uniform(0.5, 1.3), rg.uniform(0.05, 0.14), rg.uniform(0.004, 0.012)) for _ in range(n)]
    F += [(rg.uniform(-1.6, 1.6), rg.uniform(-1.3, 1.3), rg.random() * 3.14, rg.uniform(0.2, 0.7), 0.007, rg.uniform(0.003, 0.008) * rg.choice((-1, 1))) for _ in range(lines)]
    def fn(x, y):
        h = np.zeros(np.shape(x))
        for x0, y0, t, L_, w, a in F:
            c, s_ = math.cos(t), math.sin(t); u = c * (x - x0) + s_ * (y - y0); v = -s_ * (x - x0) + c * (y - y0); h = h + a * np.exp(-(v / w) ** 2) * np.exp(-(u / L_) ** 4)
        return h
    return fn

def polar_rings(outline, z, fn, rings=44):
    pts = np.array(outline, float); R = []
    for f in np.linspace(0.04, 1, rings):
        x, y = pts[:, 0] * f, pts[:, 1] * f; h = z(x, y) + fn(x, y) * np.clip((1 - f) / 0.04, 0, 1); R.append([Vector(q) for q in np.stack([x, y, h], 1).tolist()])
    return R

def fold_plate(top, bot, z0, dih, pts, front_cut, th=0.025, seed=1):
    t = math.tan(math.radians(dih)); fn = soft_folds(seed)
    a = polar_rings(pts, lambda x, y: z0 + t * np.abs(x) + th, fn); b = polar_rings(pts, lambda x, y: z0 + t * np.abs(x), lambda x, y: 0 * x)
    B.loft(top, a, smooth=True); B.loft(bot, b[::-1], smooth=False); B.loft(FRAMEBLK, [b[-1], a[-1]], smooth=False)
    for R, m in ((a[0], top), (b[0], bot)):
        bm = B.bm(m); bm.faces.new([bm.verts.new(p) for p in R])

def densify(pts, n=8):
    out = []
    for (x0, y0), (x1, y1) in zip(pts, pts[1:] + pts[:1]):
        out += [(x0 + (x1 - x0) * i / n, y0 + (y1 - y0) * i / n) for i in range(n)]
    return out

def _amat():
    # Ariel's finishes, from the Airbus structural model photographs and ESA's 2024 key visual
    if 'a_brushed' in bpy.data.materials: return {m.name: m for m in bpy.data.materials if m.name.startswith('a_')}
    M = {}
    m, nt, b, N, L = _base('a_brushed')      # light brushed aluminium: roughness and a faint bump streaked along the panel
    b.inputs['Base Color'].default_value = (0.31, 0.315, 0.33, 1); b.inputs['Metallic'].default_value = 0.85
    b.inputs['Anisotropic'].default_value = 0.6
    tc = N('ShaderNodeTexCoord'); mp = N('ShaderNodeMapping'); mp.inputs['Scale'].default_value = (3.0, 3.0, 260.0); L(tc.outputs['Object'], mp.inputs['Vector'])
    nz = N('ShaderNodeTexNoise'); nz.inputs['Scale'].default_value = 1.0; nz.inputs['Detail'].default_value = 6.0; L(mp.outputs['Vector'], nz.inputs['Vector'])
    mr = N('ShaderNodeMapRange'); mr.inputs['To Min'].default_value = 0.2; mr.inputs['To Max'].default_value = 0.3; L(nz.outputs['Fac'], mr.inputs['Value']); L(mr.outputs['Result'], b.inputs['Roughness'])
    bp = N('ShaderNodeBump'); bp.inputs['Strength'].default_value = 0.04; bp.inputs['Distance'].default_value = 0.002; L(nz.outputs['Fac'], bp.inputs['Height']); L(bp.outputs['Normal'], b.inputs['Normal'])
    pv = N('ShaderNodeTexNoise'); pv.inputs['Scale'].default_value = 0.7; pv.inputs['Detail'].default_value = 0.0; L(tc.outputs['Object'], pv.inputs['Vector'])
    pm = N('ShaderNodeMapRange'); pm.inputs['To Min'].default_value = 0.27; pm.inputs['To Max'].default_value = 0.35; L(pv.outputs['Fac'], pm.inputs['Value'])
    cb = N('ShaderNodeCombineColor'); L(pm.outputs['Result'], cb.inputs[0]); L(pm.outputs['Result'], cb.inputs[1]); L(pm.outputs['Result'], cb.inputs[2]); L(cb.outputs[0], b.inputs['Base Color'])      # panel to panel, a few per cent in value
    M['a_brushed'] = m
    m, nt, b, N, L = _base('a_mirror')      # aluminised shield sheet: near mirror, a slow waviness so reflections bend a little
    b.inputs['Base Color'].default_value = (0.42, 0.425, 0.44, 1); b.inputs['Metallic'].default_value = 1.0; b.inputs['Roughness'].default_value = 0.05
    tc = N('ShaderNodeTexCoord'); nz = N('ShaderNodeTexNoise'); nz.inputs['Scale'].default_value = 0.9; nz.inputs['Detail'].default_value = 1.5; L(tc.outputs['Object'], nz.inputs['Vector'])
    bp = N('ShaderNodeBump'); bp.inputs['Strength'].default_value = 1.0; bp.inputs['Distance'].default_value = 0.012; L(nz.outputs['Fac'], bp.inputs['Height']); L(bp.outputs['Normal'], b.inputs['Normal'])
    M['a_mirror'] = m
    m, nt, b, N, L = _base('a_carbon')      # carbon fibre deck top: a fine woven check under a clear coat
    b.inputs['Metallic'].default_value = 0.0; b.inputs['Roughness'].default_value = 0.5; b.inputs['Coat Weight'].default_value = 0.0; b.inputs['Specular IOR Level'].default_value = 0.035      # seen at a grazing angle from below, full Fresnel turned the plate white
    tc = N('ShaderNodeTexCoord'); ck = N('ShaderNodeTexChecker'); ck.inputs['Scale'].default_value = 140.0; ck.inputs['Color1'].default_value = (0.022, 0.023, 0.026, 1); ck.inputs['Color2'].default_value = (0.05, 0.052, 0.058, 1)
    L(tc.outputs['Object'], ck.inputs['Vector']); b.inputs['Base Color'].default_value = (0.032, 0.033, 0.037, 1)      # the checker's colours did not take; the weave lives in the sheen
    rr = N('ShaderNodeMapRange'); rr.inputs['From Min'].default_value = 0.02; rr.inputs['From Max'].default_value = 0.06; rr.inputs['To Min'].default_value = 0.55; rr.inputs['To Max'].default_value = 0.8; L(ck.outputs['Fac'], rr.inputs['Value']); L(rr.outputs['Result'], b.inputs['Roughness'])      # the weave in the sheen
    M['a_carbon'] = m
    m, nt, b, N, L = _base('a_sheetunder')      # undersides: the same aluminised mirror; they see the cards under them
    b.inputs['Base Color'].default_value = (0.86, 0.865, 0.875, 1); b.inputs['Metallic'].default_value = 1.0; b.inputs['Roughness'].default_value = 0.05
    tc = N('ShaderNodeTexCoord'); nz = N('ShaderNodeTexNoise'); nz.inputs['Scale'].default_value = 0.9; nz.inputs['Detail'].default_value = 1.5; L(tc.outputs['Object'], nz.inputs['Vector'])
    bp = N('ShaderNodeBump'); bp.inputs['Strength'].default_value = 1.0; bp.inputs['Distance'].default_value = 0.012; L(nz.outputs['Fac'], bp.inputs['Height']); L(bp.outputs['Normal'], b.inputs['Normal']); M['a_sheetunder'] = m
    # gold MLI on the drum: a calm tensioned film, its normal from the simulated film sheet used for Kepler, at low gain
    m, nt, b, N, L = _base('a_goldfoil')
    b.inputs['Base Color'].default_value = (1.0, 0.8, 0.06, 1); b.inputs['Metallic'].default_value = 1.0; b.inputs['Roughness'].default_value = 0.14
    H_ = np.load(os.path.join(WORK, '..', 'kepler0', 'approved_gate3_a', 'film_sheets', os.environ.get('ASHEET', 'bus') + '.npy')).astype(np.float32)
    im = bpy.data.images.new('film_drum', H_.shape[1], H_.shape[0], float_buffer=True); im.colorspace_settings.name = 'Non-Color'
    im.pixels.foreach_set(np.dstack([H_, H_, H_, np.ones_like(H_)]).ravel()); im.pack()
    uv = N('ShaderNodeUVMap'); tx = N('ShaderNodeTexImage'); tx.image = im; tx.interpolation = 'Linear'; tx.extension = 'REPEAT'; L(uv.outputs['UV'], tx.inputs['Vector'])
    bp = N('ShaderNodeBump'); bp.inputs['Strength'].default_value = 1.0; bp.inputs['Distance'].default_value = float(os.environ.get('AFILM', '0.35')); L(tx.outputs['Color'], bp.inputs['Height']); L(bp.outputs['Normal'], b.inputs['Normal'])
    M['a_goldfoil'] = m
    M['a_goldseam'] = solid('a_goldseam', (0.55, 0.35, 0.08), 1.0, 0.3)
    M['a_white'] = solid('a_white', (0.82, 0.83, 0.84), 0.0, 0.45)
    M['a_deckgrey'] = solid('a_deckgrey', (0.07, 0.072, 0.078), 0.2, 0.45)
    m, nt, b, N, L = _base('a_glitter')      # the deck's edge: silver with a fine sparkle
    b.inputs['Base Color'].default_value = (0.86, 0.87, 0.89, 1); b.inputs['Metallic'].default_value = 1.0; b.inputs['Roughness'].default_value = 0.2
    tc = N('ShaderNodeTexCoord'); vr = N('ShaderNodeTexVoronoi'); vr.inputs['Scale'].default_value = 900.0; L(tc.outputs['Object'], vr.inputs['Vector'])
    bp = N('ShaderNodeBump'); bp.inputs['Strength'].default_value = 0.6; bp.inputs['Distance'].default_value = 0.0006; L(vr.outputs['Distance'], bp.inputs['Height']); L(bp.outputs['Normal'], b.inputs['Normal']); M['a_glitter'] = m
    M['a_satinblack'] = solid('a_satinblack', (0.028, 0.029, 0.033), 0.25, 0.36)
    M['a_hood'] = solid('a_hood', (0.085, 0.087, 0.095), 0.35, 0.34, coat=0.35); M['a_hood'].node_tree.nodes['Principled BSDF'].inputs['Coat Roughness'].default_value = 0.32      # dark grey, a broad soft sheen
    M['a_silver'] = solid('a_silver', (0.86, 0.87, 0.89), 1.0, 0.16)
    M['a_bipod'] = solid('a_bipod', (0.3, 0.3, 0.31), 0.6, 0.4)
    M['a_silverrough'] = solid('a_silverrough', (0.8, 0.81, 0.83), 1.0, 0.38)
    M['a_greymetal'] = solid('a_greymetal', (0.14, 0.14, 0.15), 1.0, 0.55)
    M['a_satinmetal'] = solid('a_satinmetal', (0.72, 0.72, 0.74), 1.0, 0.28)
    M['a_matteblack'] = solid('a_matteblack', (0.008, 0.008, 0.009), 0.0, 0.9, spec=0.1)
    M['a_primary'] = solid('a_primary', (0.95, 0.955, 0.965), 1.0, 0.08)
    M['a_innergrey'] = solid('a_innergrey', (0.03, 0.031, 0.034), 0.6, 0.35)      # the baffle's inside: near black, a little sheen so depth reads
    M['a_vane'] = solid('a_vane', (0.06, 0.061, 0.066), 0.7, 0.3)      # vanes: thin rings that catch a graded edge of light
    M['a_frame'] = solid('a_frame', (0.035, 0.036, 0.04), 0.3, 0.42)
    M['a_kapton'] = solid('a_kapton', (0.86, 0.56, 0.17), 0.7, 0.24, coat=0.4)
    M['a_glass'] = solid('a_glass', (0.006, 0.008, 0.012), 0.0, 0.03, coat=1.0)
    return M

def ariel_finish(ob, k, prm, mpu):
    M = _amat(); me = ob.data; me.materials.clear()
    def one(m): me.materials.append(m)
    if k == 'drum' and prm.get('gold'):      # foil UVs unrolled around the drum, in metres
        one(M['a_goldfoil']); uvl = me.uv_layers.new(name='UVMap')
        for fi, f in enumerate(me.polygons):      # flat on each face: u along the face, v up; each face its own part of the sheet
            nx_, ny_ = f.normal.x, f.normal.y; t_ = Vector((-ny_, nx_, 0)); o_ = (round(math.degrees(math.atan2(ny_, nx_))) % 360) / 360 * 0.83
            for li in f.loop_indices:
                co = me.vertices[me.loops[li].vertex_index].co; uvl.data[li].uv = (co.dot(t_) / 2.6 + o_, co.z / 1.0 + 0.1)
    elif k == 'drum': one(M['a_brushed'])
    elif k in ('upper_deck', 'lower_deck'):      # top face its finish, every other face a silver edge
        g_ = prm.get('gold') and k == 'upper_deck'
        me.materials.append(M['a_deckgrey'] if g_ else M['a_satinblack'] if k == 'upper_deck' else M['a_carbon']); me.materials.append(M['a_glitter'] if g_ else M['a_greymetal'] if k == 'upper_deck' else M['a_silver'])
        zs = [v.co.z for v in me.vertices]; z1, z0 = max(zs), min(zs)      # faces lying in the top (or, for the lower deck, the bottom) plane take the finish
        for f in me.polygons:
            zc = sum(me.vertices[i].co.z for i in f.vertices) / len(f.vertices); flat = max(me.vertices[i].co.z for i in f.vertices) - min(me.vertices[i].co.z for i in f.vertices) < 1e-5
            f.material_index = 0 if flat and (abs(zc - z1) < 1e-4 or (k == 'lower_deck' and abs(zc - z0) < 1e-4)) else 1
    elif k == 'vgrooves':      # tops chrome; undersides a brighter satin sheet, as the key visual shows them from below
        one(M['a_mirror']); one(M['a_sheetunder'])
        for f in me.polygons: f.material_index = 1 if f.normal.z < -0.3 else 0
    elif k == 'struts': one(M['a_satinmetal'])
    elif k == 'barrel':      # outside dark satin, inside matte black: faces turned towards the axis are inside
        one(M['a_hood']); one(M['a_innergrey']); tau = math.radians(prm['tau']); tr = math.radians(prm.get('trot', 0.0))
        ax = Vector((-math.sin(tr) * math.cos(tau), math.cos(tr) * math.cos(tau), math.sin(tau)))
        C = Vector((-math.sin(tr) * prm['ty'], math.cos(tr) * prm['ty'], prm['h'] + prm['tu'] + prm['tz'])) * mpu
        for f in me.polygons:
            c = f.center; r_ = (c - C) - ax * (c - C).dot(ax); f.material_index = 1 if f.normal.dot(r_) < 0 else 0
    elif k == 'hoodback': one(M['a_hood'])
    elif k == 'bipods': one(M['a_bipod'])
    elif k == 'node': one(M['a_greymetal'])
    elif k == 'mouth': one(M['a_greymetal'])
    elif k == 'vanes': one(M['a_vane'])
    elif k == 'primary': one(M['a_primary'])
    elif k == 'trackers': one(M['a_goldfoil'] if prm.get('gold') else M['a_matteblack'])
    else: one(M['a_frame'])

def ariel_details(geo, prm, mpu):
    # surface detail on the drum, as on the structural model: dark posts at the corners, dark rails top and bottom,
    # gold tape along the panel edges, rivet rows, and the two tracker lenses under metal rims
    M = _amat(); p = {**geo.DEFAULT, **prm}; h = p['h']
    P = geo.drum_plan(p); n = len(P); c0 = P.mean(0); oct_ = p.get('dplan') == 'oct'
    parts = {'a_frame': [], 'a_kapton': [], 'a_satinmetal': [], 'a_glass': [], 'a_greymetal': []}
    if prm.get('gold'):      # foil covers the posts and tape: seams as darker vertical lines, white radiators, silver tracker heads
        parts = {'a_goldseam': [], 'a_white': [], 'a_silverrough': [], 'a_glass': []}
        for i in range(n):
            a_, b_ = P[i], P[(i + 1) % n]; L_ = np.linalg.norm(b_ - a_); e = (b_ - a_) / L_; nn = np.array((-e[1], e[0]))
            if nn @ ((a_ + b_) / 2 - c0) < 0: nn = -nn
            E3, N3, Z3 = np.r_[e, 0], np.r_[nn, 0], np.array((0, 0, 1.0))
            parts['a_goldseam'].append(geo.box(np.r_[a_ + e * 0.03, h / 2] + N3 * 0.003, E3, N3, Z3, 0.02, 0.004, h * 0.97))
            if L_ > 1.0: parts['a_goldseam'].append(geo.box(np.r_[(a_ + b_) / 2, h / 2] + N3 * 0.003, E3, N3, Z3, 0.018, 0.004, h * 0.97))
            if oct_:      # a tall white panel on the left chamfer, a low white rectangle at the left of the front face
                if i == 7: parts['a_white'].append(geo.box(np.r_[(a_ + b_) / 2, h * 0.5] + N3 * 0.006, E3, N3, Z3, L_ * 0.7, 0.008, h * 0.82))
                if i == 0: parts['a_white'].append(geo.box(np.r_[a_ + e * L_ * 0.28, h * 0.2] + N3 * 0.006, E3, N3, Z3, L_ * 0.38, 0.008, h * 0.2))
            else:
                if i == 1: parts['a_white'].append(geo.box(np.r_[a_ + e * 0.22, h * 0.52] + N3 * 0.006, E3, N3, Z3, 0.26, 0.008, h * 0.8))
                if i == 0: parts['a_white'].append(geo.box(np.r_[a_ + e * L_ * 0.3, h * 0.2] + N3 * 0.006, E3, N3, Z3, L_ * 0.34, 0.008, h * 0.2))
        cw, e, nn, Lf = geo.tracker_site(P, p); zc = h * (0.3 if oct_ else 0.72)
        for k_ in (-1, 1):
            q = np.r_[cw + e * k_ * Lf * 0.075, zc]; N3 = np.r_[nn, 0]
            parts['a_silverrough'].append(geo.rod(q, q + N3 * 0.16, 0.055, 32)); parts['a_silverrough'].append(geo.rod(q + N3 * 0.16, q + N3 * 0.2, 0.072, 32))
            parts['a_glass'].append(geo.annulus(q, N3, np.r_[e, 0], np.array((0, 0, 1.0)), 0.05, 0.05, 0.201, 0.0, 1.0, 0.004, 32))
        for name, L_ in parts.items():
            if not L_: continue
            T = np.vstack(L_) * mpu; bm = bmesh.new()
            for t in T: bm.faces.new([bm.verts.new(v) for v in t])
            bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6); bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
            me = bpy.data.meshes.new('d_' + name); bm.to_mesh(me); bm.free(); ob = bpy.data.objects.new('d_' + name, me); bpy.context.collection.objects.link(ob); ob.parent = body; me.materials.append(M[name])
        return
    for i in range(n):
        a_, b_ = P[i], P[(i + 1) % n]; L_ = np.linalg.norm(b_ - a_); e = (b_ - a_) / L_; nn = np.array((-e[1], e[0]))
        if nn @ ((a_ + b_) / 2 - c0) < 0: nn = -nn
        E3, N3, Z3 = np.r_[e, 0], np.r_[nn, 0], np.array((0, 0, 1.0))
        mid = (a_ + b_) / 2
        parts['a_frame'].append(geo.box(np.r_[a_, h / 2] + N3 * 0.012, E3, N3, Z3, 0.07, 0.03, h))       # corner post
        for zz in (0.025, h - 0.025): parts['a_frame'].append(geo.box(np.r_[mid, zz] + N3 * 0.01, E3, N3, Z3, L_, 0.022, 0.05))      # rails
        for zz in (0.06, h - 0.06): parts['a_kapton'].append(geo.box(np.r_[mid, zz] + N3 * 0.006, E3, N3, Z3, L_ - 0.1, 0.008, 0.025))
        for s_ in (-1, 1): parts['a_kapton'].append(geo.box(np.r_[mid + e * s_ * (L_ / 2 - 0.07), h / 2] + N3 * 0.006, E3, N3, Z3, 0.025, 0.008, h - 0.12))
        # rivet rows along the panel's top and bottom
        for t in np.arange(0.12, L_ - 0.1, 0.11):
            for zz in (0.095, h - 0.095): parts['a_satinmetal'].append(geo.rod(np.r_[a_ + e * t, zz], np.r_[a_ + e * t, zz] + N3 * 0.012, 0.006, 6))
    A0, A1 = P[0], P[-1]; e = (A1 - A0) / np.linalg.norm(A1 - A0); nn = np.array((-e[1], e[0]))
    if nn @ (A0 - c0) < 0: nn = -nn
    Lf = np.linalg.norm(A1 - A0); cw = A0 + e * Lf * 0.74; zc = h * 0.72
    for k_ in (-1, 1):
        q = np.r_[cw + e * k_ * Lf * 0.075, zc]; N3 = np.r_[nn, 0]
        parts['a_greymetal'].append(geo.rod(q + N3 * 0.06, q + N3 * 0.085, 0.062, 32))
        parts['a_glass'].append(geo.annulus(q, N3, np.r_[e, 0], np.array((0, 0, 1.0)), 0.05, 0.05, 0.07, 0.0, 1.0, 0.005, 32))
    for name, L_ in parts.items():
        if not L_: continue
        T = np.vstack(L_) * mpu; bm = bmesh.new()
        for t in T: bm.faces.new([bm.verts.new(v) for v in t])
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6); bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        me = bpy.data.meshes.new('d_' + name); bm.to_mesh(me); bm.free(); ob = bpy.data.objects.new('d_' + name, me); bpy.context.collection.objects.link(ob); ob.parent = body; me.materials.append(M[name])

def ariel_card(geo, prm, mpu):
    # a soft card seen only by glossy rays, in the gap between the hood and the shield stack, facing down: the shields' tops
    # reflect it instead of the hood's dark underside; banded so each shield shows a bright streak beside a dark one
    st, dz, sz = (float(v) for v in os.environ['ACARD'].split(','))
    # the shields seen from below show their undersides, which reflect what lies under them: the shield below and the upper deck.
    # so the cards follow each lower surface, a little above it, in the V of that shield (and flat over the deck)
    p = {**geo.DEFAULT, **prm}; z0 = p['h'] + p['tu'] + p['vz']; T_ = []
    for i in range(len(p['vd']) - 1):
        s_ = 1 + p['vAs'] * i; Q = geo.heart(p['vA'] * s_ * sz, p['vBk'] * s_ * sz, p['vBf'] * s_ * sz, p['vtip'] * s_ * sz, p['vbeta']) + (0, p['vty'])
        T_.append(geo.rotz(geo.vplate(Q, z0 + p['vdz'] * i + dz, p['vd'][i], 0.004, 20), p.get('vrot', 0.0)))
    s_ = 1.0; Q = geo.heart(p['vA'] * sz, p['vBk'] * sz, p['vBf'] * sz, p['vtip'] * sz, p['vbeta']) + (0, p['vty'])
    T_.append(geo.rotz(geo.vplate(Q, z0 - p['vz'] + dz, 0.0, 0.004, 20), p.get('vrot', 0.0)))
    me = bpy.data.meshes.new('card'); bm = bmesh.new()
    for t in np.vstack(T_) * mpu: bm.faces.new([bm.verts.new(v) for v in t])
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6); bm.to_mesh(me); bm.free()
    ob = bpy.data.objects.new('card', me); bpy.context.collection.objects.link(ob); ob.parent = body
    ob.visible_camera = False; ob.visible_diffuse = False; ob.visible_shadow = False; ob.visible_transmission = False; ob.visible_volume_scatter = False; ob.visible_glossy = True
    m, nt, b, N, L = _base('a_card'); nt.nodes.remove(b); em = N('ShaderNodeEmission'); L(em.outputs[0], nt.nodes['Material Output'].inputs['Surface'])
    # an irregular world on the cards, stretched along the sheets' long axis into broken linear bands with crisp edges,
    # plus a few thin bright streaks; height is stretched so each card shows its own
    tc = N('ShaderNodeTexCoord'); mp = N('ShaderNodeMapping'); mp.inputs['Rotation'].default_value = (0, 0, -math.radians(prm.get('vrot', 0.0))); mp.inputs['Scale'].default_value = (0.28, 1.5, 14.0); L(tc.outputs['Object'], mp.inputs['Vector'])
    nz = N('ShaderNodeTexNoise'); nz.inputs['Scale'].default_value = 1.0; nz.inputs['Detail'].default_value = 3.0; nz.inputs['Roughness'].default_value = 0.6; L(mp.outputs['Vector'], nz.inputs['Vector'])
    mr = N('ShaderNodeMapRange'); mr.inputs['From Min'].default_value = 0.555; mr.inputs['From Max'].default_value = 0.575; L(nz.outputs['Fac'], mr.inputs['Value'])
    m2 = N('ShaderNodeMapping'); m2.inputs['Rotation'].default_value = (0, 0, -math.radians(prm.get('vrot', 0.0))); m2.inputs['Scale'].default_value = (0.35, 9.0, 20.0); L(tc.outputs['Object'], m2.inputs['Vector'])
    n2 = N('ShaderNodeTexNoise'); n2.inputs['Scale'].default_value = 1.0; n2.inputs['Detail'].default_value = 1.0; L(m2.outputs['Vector'], n2.inputs['Vector'])
    r2 = N('ShaderNodeMapRange'); r2.interpolation_type = 'SMOOTHSTEP'; r2.inputs['From Min'].default_value = 0.66; r2.inputs['From Max'].default_value = 0.69; r2.inputs['To Max'].default_value = 2.5; L(n2.outputs['Fac'], r2.inputs['Value'])
    ad = N('ShaderNodeMath'); ad.operation = 'ADD'; L(mr.outputs[0], ad.inputs[0]); L(r2.outputs[0], ad.inputs[1])
    L(ad.outputs[0], em.inputs['Strength']); em.inputs['Color'].default_value = (st, st * 0.99, st * 0.97, 1); me.materials.append(m)

def build_ariel2():
    # the rebuilt large forms from afit2/geo.py, each part its own grey so the ID map can name it
    import sys as _s; _s.path.insert(0, f'{WORK}/afit2'); import geo
    prm = json.load(open(f'{WORK}/afit2/params.json')); P, prm = geo.parts(prm); mpu = geo.metres_per_unit(prm)      # metres, from the 1104 mm primary
    for i_, (k, T) in enumerate(P.items()):
        bm = bmesh.new(); 
        for t in T: bm.faces.new([bm.verts.new(v * mpu) for v in t])
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5); bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        me = bpy.data.meshes.new(k); bm.to_mesh(me); bm.free(); ob = bpy.data.objects.new(k, me); bpy.context.collection.objects.link(ob); ob.parent = body
        ob.data.materials.append(solid('clay_' + k, (0.5, 0.5, 0.5), 0.0, 0.6))
        if not A.clay: ariel_finish(ob, k, prm, mpu)
    if not A.clay: ariel_details(geo, prm, mpu)
    if not A.clay and os.environ.get('ACARD'): ariel_card(geo, prm, mpu)
    piv = float(prm.get('pivot', 1.3)) * mpu; place((0, 0, 1), (0, 0, piv), up=(0, 0, 1), front=(0, 1, 0))
    if A.mode == 'match':
        cj = json.load(open(f"{WORK}/afit2/{os.environ.get('ACAM', 'cam.json')}")); MATCH.update(eye=Vector(cj['eye']) * mpu - Vector((0, 0, piv)), r=Vector(cj['r']), u=Vector(cj['u']), b=Vector(cj['b']), lens=cj['lens'], sx=cj['sx'], sy=cj['sy'])
    # clay: the key light from just above the camera, so overhangs cast no bands that read as gaps
    stage(theta=A.theta or 74, lens=70, dist=17.0, sun=(0.08, 0.3, 1.0) if A.clay else (-0.4, 0.55, 0.73), shift=(-0.14, 0.0), roll=0, sun_power=3.2 if A.clay else float(os.environ.get('KEY', '4.0')), floor=float(os.environ.get('AFL', '0.05')), hall=tuple(float(v) for v in os.environ.get('AH', '3.0,0.42,0.54,0.9').split(',')), hl=(lambda v: ((v[0], v[1], v[2]), v[3], v[4], v[5]))([float(x) for x in os.environ['AHL'].split(',')]) if os.environ.get('AHL') else None)

def build_ariel():
    # Z towards the telescope, Sun below. Proportions read from ESA's images, against the 1.1 by 0.7 metre primary
    CELLS = tiled('cells', cell_tile('cells_ariel', 8, 8, 128, 96, base=(0.016, 0.022, 0.125)), coat=0.7, spec=0.28); tile = (0.075 * 8, 0.06 * 8)
    # lower deck: a wide flat shield in crumpled foil over the array
    lo = oval(1.62, 1.25, 96, 2.3); B.prism(DECK, lo, 0.0, 0.05); B.loft(DECK, polar_rings(oval(1.62, 1.25, 320, 2.3), lambda x, y: 0.0515 + 0 * x, soft_folds(5)), smooth=True)
    uv_face(body, Matrix.Translation((0, 0, -0.002)) @ Matrix.Rotation(math.pi, 4, 'X'), [(x * 0.97, y * 0.97) for x, y in lo], tile, CELLS)
    # service module: a low eight sided drum, white radiator faces in dark frames; upper deck wider than the drum
    O = ngon(1.0, 8, math.pi / 8); B.prism(DECK, O, 0.05, 0.68)
    for i in range(8):
        p, q = Vector((*O[i], 0)), Vector((*O[(i + 1) % 8], 0)); mid = (p + q) / 2; e = q - p; c = math.atan2(e.y, e.x) - math.pi / 2
        M = Matrix.Translation((mid.x * 1.005, mid.y * 1.005, 0.365)) @ Matrix.Rotation(c, 4, 'Z'); B.box(RADFACE, M, 0.015, e.length * 0.84, 0.5)
        B.box(TAPE, M @ Matrix.Translation((0.012, 0, 0.26)), 0.012, e.length * 0.9, 0.02); B.box(TAPE, M @ Matrix.Translation((0.012, 0, -0.26)), 0.012, e.length * 0.9, 0.02)
    c = math.radians(67.5); n = Vector((math.cos(c), math.sin(c), 0)); t2 = Vector((-n.y, n.x, 0)); P0 = n * 1.0 + Vector((0, 0, 0.5))
    B.box(DARK, Matrix.Translation(P0) @ Matrix.Rotation(c, 4, 'Z'), 0.06, 0.46, 0.26)      # two star trackers on one corner post
    for sg in (-0.11, 0.11):
        B.cyl(ALU, frame(P0 + t2 * sg, n), 0.1, 0.1, 0.05, 32); B.cyl(LENSWARM, frame(P0 + t2 * sg + n * 0.005, n), 0.08, 0.08, 0.05, 32)
    up = ngon(1.2, 8, math.pi / 8); B.prism(DECK, up, 0.68, 0.76); B.loft(DECK, polar_rings(densify(up, 40), lambda x, y: 0.7615 + 0 * x, soft_folds(6)), smooth=True)
    # three V groove shells: the valley along y, rising to rounded lobes at the sides, each opening more than the one below
    shell = oval(1.42, 0.95, 320, 2.0); S = [(0.94, 8.9), (0.97, 13.7), (1.0, 18.7)]    # dihedrals read by eye from ESA's 2021 view, not rectified
    for i_, (z, d) in enumerate(S): fold_plate(SATIN, BLACKMLI, z, d, shell, 0, seed=7 + i_)
    t = lambda d: math.tan(math.radians(d))
    for k in range(10):            # posts between the shells
        c = 2 * math.pi * (k + .5) / 10; x, y = 1.26 * math.cos(c), 0.8 * math.sin(c)
        for (z0, d0), (z1, d1) in zip([(0.76, 0)] + S[:-1], S): B.strut(ALU, (x, y, z0 + t(d0) * abs(x)), (x, y, z1 + t(d1) * abs(x)), 0.01, 8)
    # the telescope: axis raised 24 degrees, ribbed mouth of four flanges, dark barrel, primary deep inside, metering box in front
    TLT = math.radians(24); ax = Vector((0, math.cos(TLT), math.sin(TLT))); C = Vector((0, -0.34, 1.86)); zv = Vector((0, -math.sin(TLT), math.cos(TLT))); xv = Vector((1, 0, 0))
    Rx, Rz = 0.68, 0.6; seg = 96
    def elip(s, d, cut=0.0): return [C + ax * (d + cut * math.sin(2 * math.pi * i / seg)) + xv * (s * Rx * math.cos(2 * math.pi * i / seg)) + zv * (s * Rz * math.sin(2 * math.pi * i / seg)) for i in range(seg)]
    B.loft(CFRPDK, [elip(0.98, -0.5), elip(1.0, -0.2), elip(1.0, 0.5, 0.14)]); B.loft(INNER, [elip(0.95, -0.5), elip(0.95, 0.5, 0.14)][::-1])
    for k, d in enumerate((0.18, 0.28, 0.38, 0.48)):   # the four flanges at the mouth with their bolts
        B.loft(FLANGE, [elip(0.9, d, 0.14), elip(1.09, d, 0.14), elip(1.09, d + 0.022, 0.14), elip(0.9, d + 0.022, 0.14)], smooth=False)
        for j in range(40):
            q = elip(1.05, d + 0.024, 0.14)[int(j * seg / 40)]; B.cyl(ALU, frame(q, ax), 0.009, 0.009, 0.012, 8)
    for d in (-0.08, 0.08):      # vanes inside
        B.loft(FLANGE, [elip(0.95, d), elip(0.86, d)], smooth=False)
    M1 = frame(C + ax * -0.42, ax + zv * 0.12); B.dish(BAREAL, M1, 0.55, 0.06, rings=12, segs=96, ry=0.35); B.cyl(ALU, M1 @ Matrix.Translation((0, 0, -0.14)), 0.58, 0.58, 0.14, 64)
    # rear bench and instruments, the front box with the secondary's support, the rods along the front and the sides
    Mrear = Matrix.Translation(C + ax * -0.62) @ Matrix((tuple(xv) + (0,), tuple(ax) + (0,), tuple(zv) + (0,), (0, 0, 0, 1))).transposed()
    B.box(CFRPDK, Mrear, 1.1, 0.2, 0.9); B.box(BLACKMLI, Mrear @ Matrix.Translation((0, -0.24, -0.1)), 0.9, 0.3, 0.6); B.box(GOLD, Mrear @ Matrix.Translation((0.5, -0.2, 0.25)), 0.3, 0.22, 0.3)
    Fb = C + ax * 0.5 + zv * -Rz * 1.2
    Mf = Matrix.Translation(Fb) @ Matrix((tuple(xv) + (0,), tuple(ax) + (0,), tuple(zv) + (0,), (0, 0, 0, 1))).transposed()
    B.box(FRAMEBLK, Mf, 0.36, 0.22, 0.2); B.box(ALU, Mf @ Matrix.Translation((0, 0.13, 0.02)), 0.3, 0.05, 0.14)
    for s in (-1, 1):
        B.strut(POLISH, Fb + xv * s * 0.16, C + ax * -0.6 + xv * s * 0.72 + zv * -0.25, 0.018, 12)
        B.strut(POLISH, Fb + xv * s * 0.16, Vector((s * 1.1, 0.5, 1.0 + 0.18)), 0.018, 12)
    # bipods: two pairs at the rear in orange tubes with white bands, one pair at the front
    def bipod(head, feet, r):
        for f in feet:
            h = Vector(head); ff = Vector(f); B.strut(ORANGE, ff, h, r, 12)
            for u in (0.2, 0.5, 0.8): B.strut(PAINT, ff.lerp(h, u), ff.lerp(h, u + 0.05), r * 1.2, 12)
    bipod(C + ax * -0.75 + xv * 0.7 + zv * -0.45, ((0.95, -0.45, 0.76), (0.45, -0.95, 0.76)), 0.026)
    bipod(C + ax * -0.75 + xv * -0.7 + zv * -0.45, ((-0.95, -0.45, 0.76), (-0.45, -0.95, 0.76)), 0.026)
    bipod(Fb + zv * -0.1, ((-0.4, 0.9, 0.76), (0.4, 0.9, 0.76)), 0.018)
    B.cyl(ALU, frame((0, 0, -0.002), (0, 0, -1)), 0.62, 0.6, 0.1, 64); B.cyl(DARK, frame((0, 0, -0.012), (0, 0, -1)), 0.57, 0.57, 0.1, 64)
    for k in range(4):
        c = math.radians(45 + 90 * k); thruster(B, frame((0.95 * math.cos(c), 0.75 * math.sin(c), -0.01), (0, 0, -1)))
    M = frame((0.0, -0.8, -0.01), (0, -0.1, -1)); B.cyl(ALU, M, 0.04, 0.04, 0.12, 12); B.dish(ALU, M @ Matrix.Translation((0, 0, 0.2)), 0.16, 0.05, segs=32)
    B.build(body); place((0, 0, 1), (0, 0, 1.3), up=(0, 0, 1), front=(0, 1, 0))
    if A.mode == 'match':      # the pose solved against ESA's 2021 image
        cj = json.load(open(f'{WORK}/afit/cam.json')); MATCH.update(eye=Vector(cj['eye']), r=Vector(cj['r']), u=Vector(cj['u']), b=Vector(cj['b']), lens=cj['lens'], sx=cj['sx'], sy=cj['sy'])
    HALL = (float(os.environ.get('AHS', '3.0')), 0.42, 0.54, float(os.environ.get('AHM', '0.9')))
    stage(theta=A.theta or 74, lens=70, dist=17.0, sun=(-0.4, 0.55, 0.73) if MATCH else (0.42, 0.42, 0.8), shift=(-0.14, 0.0), roll=A.roll if A.roll is not None else 0, sun_power=4.6, floor=float(os.environ.get('AFL', '0.05')), hall=HALL)

def _verts(sp):
    # the craft's vertices in its spin frame, thinned; world matrices are refreshed first, as object matrices read stale until then
    bpy.context.view_layer.update(); P_ = []; I = sp.matrix_world.inverted(); keep = [o for o in bpy.data.objects if o.type == 'MESH' and len(o.data.vertices) and o.parent is not None and o.parent.parent == sp]
    for ob in keep:
        n = len(ob.data.vertices); a_ = np.zeros(n * 3); ob.data.vertices.foreach_get('co', a_); a_ = a_.reshape(-1, 3)[::max(1, n // 6000)]
        M = np.array(I @ ob.matrix_world); P_.append(a_ @ M[:3, :3].T + M[:3, 3])
    return np.vstack(P_)

def fit_frame(cam_, items, angles, height=0.68):
    # solves each craft's place from its projected mesh through the whole motion: largest height on screen, sweep centred on the target.
    # The sizes stay true; a nearer craft only reads larger. items: (spin, body, target u, target v), v measured upward. Prints the sweep
    cam_.data.shift_x = cam_.data.shift_y = 0.0
    R = np.array(cam_.rotation_quaternion.to_matrix()); loc = np.array(cam_.location); k = cam_.data.lens / 36.0; asp = A.w / A.h
    def boxes(V, L):
        out = []
        for t in angles:
            c, s_ = math.cos(t), math.sin(t); Q = V @ np.array([[c, s_, 0], [-s_, c, 0], [0, 0, 1]]) + L; q = (Q - loc) @ R
            out.append((0.5 + q[:, 0] / -q[:, 2] * k, 0.5 + q[:, 1] / -q[:, 2] * k * asp))
        return out
    Ls = []
    for rnd in range(1):
        for sp, b_, tu, tv in items:
            V = _verts(sp); u0, v0, d = tu, tv, 26.0
            for _ in range(18):
                L = loc + R @ np.array(((u0 - 0.5) / k, (v0 - 0.5) / k / asp, -1.0)) * d; X = boxes(V, L)
                d *= max(y.max() - y.min() for _, y in X) / height
                u0 += tu - (min(x.min() for x, _ in X) + max(x.max() for x, _ in X)) / 2; v0 += tv - (min(y.min() for _, y in X) + max(y.max() for _, y in X)) / 2
            sp.location = tuple(L); Ls.append((L, min(x.min() for x, _ in X), max(x.max() for x, _ in X), min(y.min() for _, y in X), max(y.max() for _, y in X), max(y.max() - y.min() for _, y in X), d, X))
    for L, u1, u2, v1, v2, hm, d, X in Ls: print(f'FIT depth {d:.2f} centre {(u1 + u2) / 2 * 100:.1f} percent of width, u {u1:.3f} to {u2:.3f}, v {v1:.3f} to {v2:.3f}, largest height {hm:.3f}', flush=True)
    if len(Ls) == 2: print(f'FIT smallest gap {min(b[0].min() - a[0].max() for a, b in zip(Ls[0][7], Ls[1][7])):.3f}, group centre {(Ls[0][1] + Ls[1][2]) / 2:.3f}', flush=True)

def _model(build, root, scale):
    global body, spin
    holder = bpy.data.objects.new('craft', None); bpy.context.collection.objects.link(holder); holder.parent = root; holder.scale = (scale, scale, scale)
    body = bpy.data.objects.new('craft_body', None); bpy.context.collection.objects.link(body); body.parent = holder
    PAIR['skip'] = True; build(); PAIR['skip'] = False; return holder

def tess_model(root, scale=1.0):
    """TESS under root, in metres times scale, camera axis on z, finished materials. Needs a reflection world such as gaia_model.studio_world."""
    return _model(build_tess, root, scale)

def kepler_model(root, scale=1.0):
    """Kepler under root, in metres times scale, tube axis on z, finished materials. Needs a reflection world such as gaia_model.studio_world."""
    return _model(build_kepler, root, scale)

PHASE0 = {'tessb': -135.6, 'keplerb': 0.0, 'pair': 0.0, 'plato': 300.0, 'ariel': 215.0, 'tess': 0.0, 'kepler': 0.0}
if A.mode != 'import':
    SPINS = [spin]
    if A.name == 'pair':       # both NASA models at their true relative size, each on its own axis, turning together
        PAIR['skip'] = True; build_tess(); b1 = body
        spin = bpy.data.objects.new('spin2', None); bpy.context.collection.objects.link(spin); body = bpy.data.objects.new('body2', None); bpy.context.collection.objects.link(body); body.parent = spin
        build_kepler(); SPINS.append(spin); PAIR['skip'] = False
        stage(theta=A.theta or 58, lens=70, dist=27.0, sun=(0.5, 0.2, 0.84), shift=(0.0, 0.0), roll=A.roll or 0, floor=0.03)
        PB = [(SPINS[0], b1, 0.42, 0.51), (SPINS[1], body, 0.76, 0.5)]
    else:
        {'plato': build_plato, 'ariel': build_ariel2 if os.environ.get('ARIEL2') else build_ariel, 'tess': build_tess, 'kepler': build_kepler, 'tessb': build_tessb, 'keplerb': build_keplerb}[A.name]()

    if A.clay:     # geometry check: one matte grey for everything
        grey = solid('grey', (0.5, 0.5, 0.5), 0.0, 0.6)
        for ob in bpy.data.objects:
            if ob.type == 'MESH':
                for i_ in range(len(ob.data.materials)): ob.data.materials[i_] = grey

    ROCK = {} if os.environ.get('ARIEL2') else {'ariel': 35.0}     # the rebuilt Ariel makes a full turn like every other craft
    if os.environ.get('ARIEL2'): PHASE0['ariel'] = float(os.environ.get('APHASE', '-135.6'))      # frame 113, the poster, shows the approved still's side
    def angle(f):
        if A.name in ROCK: return math.radians(PHASE0[A.name] + ROCK[A.name] * math.sin(2 * math.pi * f / NFR))
        return math.radians(PHASE0[A.name]) + 2 * math.pi * f / NFR
    if A.mode in ('sheet', 'loop', 'views') and abs(A.w / A.h - 2.4) < 0.01:
        fit_frame(sc.camera, PB if A.name == 'pair' else [(spin, body, 0.64, 0.5)], [angle(f) for f in range(0, NFR, 15)], height=0.75 if A.name == 'plato' else 0.68)
    if A.mode == 'dump':       # the model's triangles and materials, for solving the camera outside Blender
        bpy.context.view_layer.update(); T_ = []; M_ = []; names = []
        for ob in bpy.data.objects:
            if ob.type != 'MESH': continue
            me = ob.data; me.calc_loop_triangles(); n = len(me.loop_triangles); vi = np.zeros(n * 3, np.int32); me.loop_triangles.foreach_get('vertices', vi); mi = np.zeros(n, np.int32); me.loop_triangles.foreach_get('material_index', mi); co = np.zeros(len(me.vertices) * 3); me.vertices.foreach_get('co', co); co = co.reshape(-1, 3); W_ = np.array(ob.matrix_world); P_ = co @ W_[:3, :3].T + W_[:3, 3]
            T_.append(P_[vi].reshape(-1, 3, 3).astype(np.float32)); nm = [m.name for m in me.materials]
            for m_ in nm:
                if m_ not in names: names.append(m_)
            M_.append(np.array([names.index(nm[i]) for i in mi], np.int16))
        np.savez_compressed(A.out, T=np.vstack(T_), M=np.concatenate(M_), names=np.array(names)); print('DUMPED', sum(len(t) for t in T_), names, flush=True)
    elif A.mode == 'match':      # the solved pose of NASA's view, transparent, at the reference's own size
        sc.render.filepath = A.out; bpy.ops.render.render(write_still=True)
        for k_, nm_ in enumerate(os.environ.get('ACAM2', '').split(',')):      # further free views in the same process
            if not nm_: continue
            cj = json.load(open(f"{WORK}/afit2/{nm_}")); cam = sc.camera; mpu = cj.get('mpu', 1.0); piv = Vector((0, 0, 1.3 * mpu))
            cam.location = Vector(cj['eye']) * mpu - piv; cam.rotation_quaternion = Matrix((cj['r'], cj['u'], cj['b'])).transposed().to_quaternion(); cam.data.lens = cj['lens']; cam.data.shift_x, cam.data.shift_y = cj['sx'], cj['sy']
            if 'sun' in bpy.data.objects:      # the key light keeps its place relative to each camera: just above it for clay, the site's rig otherwise
                R_ = cam.rotation_quaternion.to_matrix(); v_ = (R_ @ Vector((0.08, 0.3, 1.0) if A.clay else Vector((-0.58, 0.58, 0.574)))).normalized(); bpy.data.objects['sun'].rotation_euler = (-v_).to_track_quat('-Z', 'Y').to_euler()
            fp = os.path.join(os.path.dirname(A.out), 'q.png' if k_ == 0 else f'q{k_ + 1}.png'); sc.render.filepath = fp; bpy.ops.render.render(write_still=True)
            if not A.clay:
                composite(Image.open(fp), plate(A.name, A.w, A.h)).save(fp.replace('.png', '_sky.png'))
                composite(Image.open(fp), Image.new('RGB', (A.w, A.h), (14, 14, 16))).save(fp.replace('.png', '_dark.png'))
    elif A.mode == 'views':      # the poster frame and a three quarter view, in one process
        os.makedirs(A.out, exist_ok=True); bg = plate(A.name, A.w, A.h); tmp = A.out + '/_rgba.png'; sc.render.filepath = tmp
        spin.rotation_euler[2] = angle(113); bpy.ops.render.render(write_still=True); composite(Image.open(tmp), bg).save(A.out + '/poster.png')
        az_, el_, dq, rl = {'plato': (200, 32, 34.0, 0), 'tess': (20, 30, 15.5, -80)}[A.name]
        cam = sc.camera; R0 = VIEW['R']; a_, e_ = math.radians(az_), math.radians(el_); u, f_ = VIEW['up'], VIEW['front']
        d_ = (R0 @ (math.cos(e_) * (math.cos(a_) * f_ + math.sin(a_) * u.cross(f_)) + math.sin(e_) * u)).normalized(); upw = (R0 @ u).normalized()
        spin.location = (0, 0, 0); spin.rotation_euler[2] = 0.0; cam.location = d_ * dq; rt = upw.cross(d_).normalized(); cam.rotation_quaternion = Matrix((rt, d_.cross(rt), d_)).transposed().to_quaternion() @ Quaternion((0, 0, 1), math.radians(rl)); cam.data.shift_x, cam.data.shift_y = -0.1, 0.0
        bpy.ops.render.render(write_still=True); composite(Image.open(tmp), bg).save(A.out + '/threequarter.png'); os.remove(tmp)
    elif A.mode == 'still':
        for q in SPINS: q.rotation_euler[2] = 0.0 if A.az is not None else math.radians(PHASE0[A.name] + A.phase)
        tmp = A.out + '.rgba.png'; sc.render.filepath = tmp
        bpy.ops.render.render(write_still=True)
        composite(Image.open(tmp), plate(A.name, A.w, A.h)).save(A.out); os.remove(tmp)
    elif A.mode == 'sheet':    # eight phases on one sheet, to judge the craft through the whole turn
        S = Image.new('RGB', (4 * A.w, 2 * A.h)); bg = plate(A.name, 1920, 800).resize((A.w, A.h), Image.LANCZOS); tmp = A.out + '.rgba.png'
        for k in range(8):
            for q in SPINS: q.rotation_euler[2] = angle(NFR * k / 8) + math.radians(A.phase)
            sc.render.filepath = tmp
            bpy.ops.render.render(write_still=True)
            fg = Image.open(tmp); al = np.asarray(fg.convert('RGBA'))[..., 3] > 20; ys, xs = np.where(al)
            print(f'CLEAR phase {k + 1} left {xs.min() / A.w:.3f} right {1 - (xs.max() + 1) / A.w:.3f} top {ys.min() / A.h:.3f} bottom {1 - (ys.max() + 1) / A.h:.3f}', flush=True)
            S.paste(composite(fg, bg), ((k % 4) * A.w, (k // 4) * A.h))
        S.save(A.out); os.remove(tmp)
    else:
        first, last = (int(x) for x in A.frames.split(','))
        os.makedirs(A.out + '/rgba', exist_ok=True)
        sc.frame_start, sc.frame_end = first, last; sc.render.fps = 30; sc.frame_step = int(os.environ.get('STEP', '1'))
        for q in SPINS:
            for f_ in (range(0, NFR + 1) if A.name in ROCK else (0, NFR)):
                q.rotation_euler[2] = angle(f_); q.keyframe_insert('rotation_euler', index=2, frame=f_)
            for fc in q.animation_data.action.fcurves:
                for kp in fc.keyframe_points: kp.interpolation = 'LINEAR'
        sc.render.filepath = A.out + '/rgba/f_'; sc.render.use_overwrite = False; sc.render.use_file_extension = True
        bpy.ops.render.render(animation=True)
    print('wrote', A.out)
