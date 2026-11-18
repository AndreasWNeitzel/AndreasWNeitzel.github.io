"""Research header, segment 2: a solar-like oscillator, ringing in many modes at once, is cut open to show its zones.

The proportions are those of the 1 solar mass model nearest the solar age on the Stellar Explorer track (model 4,
2.76 Gyr): the energy generation falls to half its central value at 0.105 R and to one percent at 0.28 R, the outer
convection zone starts at 0.73 R, and the glow of the cut faces follows the model's own temperature profile. The
mode frequencies are the model's GYRE l = 0, 1, 2 p modes within four large separations of nu_max, mapped onto
screen time with their spacing kept in proportion; amplitudes, lifetimes, the chromosphere's thickness and the
convective cells are drawn larger or faster than life so that they read at this size.

The video carries no text: label anchors are written per frame as normalised screen coordinates (x right, y down).

Usage (inside Blender's Python module):
  blender_star_cutaway.py still OUT F [F ...] [--closeup F ...] [--samples n] [--pct p]
  blender_star_cutaway.py frames OUT START END [--samples n]
  blender_star_cutaway.py anchors OUT
"""
import argparse, json, math, os, sys
import numpy as np
import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector

ap = argparse.ArgumentParser()
ap.add_argument('mode'); ap.add_argument('out'); ap.add_argument('frames', nargs='*', type=int)
ap.add_argument('--closeup', nargs='*', type=int, default=[]); ap.add_argument('--samples', type=int, default=96)
ap.add_argument('--cut', default='octant', choices=['wedge', 'octant']); ap.add_argument('--pct', type=int, default=100); ap.add_argument('--w', type=int, default=1920); ap.add_argument('--h', type=int, default=1080)
args = ap.parse_args([a for a in sys.argv[1:] if not a.endswith('.py')] if sys.argv[0].endswith('.py') else sys.argv[1:])

# ---------------------------------------------------------------------------------------------------- model and timing
FPS, N = 30, 360
OPEN0, OPEN1 = 100, 150                     # the wedge opens over these frames, eased
WEDGE = math.radians(90.0)
R_CZ, R_EPS50 = 0.7315, 0.1046              # base of the convection zone, half-power radius of the burning
R_CHR = 1.012                               # top of the drawn chromosphere (real thickness about 0.003 R)
LOGT = [(0, 7.165), (.05, 7.152), (.1, 7.11), (.15, 7.051), (.2, 6.985), (.25, 6.917), (.3, 6.851), (.4, 6.732), (.5, 6.623),
        (.6, 6.518), (.7, 6.397), (.75, 6.298), (.8, 6.173), (.85, 6.021), (.9, 5.814), (.95, 5.466), (.98, 4.812), (1, 3.757)]
NUMAX, DNU = 3427.7, 146.87                 # microhertz, model 4
F_C, DNU_S = 0.34, 0.044                    # nu_max and the large separation on screen, hertz (time stretched 2.5x)
TAU_S = 6.0                                 # screen lifetime of a mode, seconds
OMEGA = math.radians(0.7)                   # surface rotation on screen, radians per second (about 8 degrees over the segment)
PUSH = 0.05                                 # camera push-in over the segment, as a zoom
CAM_AZ, CAM_EL = 0.0, math.radians(30.0)      # on the cut's bisector, raised
CAM_D, R_FRAC = 14.0, 0.28                  # camera distance; star radius as a fraction of the frame height

def ease(u): u = min(max(u, 0.0), 1.0); return u * u * (3 - 2 * u)
def opening(f): return ease((f - OPEN0) / (OPEN1 - OPEN0))

def gyre_modes():
    try:
        import h5py
        g = h5py.File('/home/aneitzel/projects/stellar-explorer-data/stellar_data_real.h5', 'r')['gyre']['4']
        return list(zip(g['l'][:].tolist(), g['freq_uHz'][:].tolist()))
    except Exception:
        return json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'star_cutaway_modes.json')))

def real_harmonics(U):
    """Real spherical harmonics up to degree 2 on unit vectors U, each scaled to unit rms: (l, key) -> values."""
    x, y, z = U.T; o = {(0, 'c'): np.ones(len(x))}
    o[(1, 'z')] = z; o[(1, 'x')] = x; o[(1, 'y')] = y
    o[(2, '0')] = (3 * z ** 2 - 1) / 2; o[(2, 'xz')] = x * z; o[(2, 'yz')] = y * z; o[(2, 'xy')] = x * x - y * y; o[(2, 'p')] = 2 * x * y
    return o
SHAPES = list(real_harmonics(np.eye(3)).keys())

rng = np.random.default_rng(2)
q_, _ = np.linalg.qr(rng.normal(size=(3, 3))); MODE_ROT = q_        # mode axes at a random tilt
def shapes(U):
    t = real_harmonics(U @ MODE_ROT)
    return np.stack([t[k] / _rms_unit[k] for k in SHAPES], 1)
_su = np.random.default_rng(1).normal(size=(200000, 3)); _su /= np.linalg.norm(_su, axis=1, keepdims=True)
_rms_unit = {k: math.sqrt(np.mean(v ** 2)) for k, v in real_harmonics(_su).items()}

# stochastically excited, damped modes: each shape and radial order is a complex Ornstein-Uhlenbeck amplitude
VIS = {0: 1.0, 1: 1.22, 2: 0.73}
modes = [(l, f) for l, f in gyre_modes() if abs(f - NUMAX) < 4 * DNU and l in VIS]
DT = 1.0 / FPS; PAD = 600
coef = np.zeros((N, len(SHAPES)))
tt = np.arange(N) * DT
for l, f in modes:
    fs = F_C + (f - NUMAX) / DNU * DNU_S; env = math.exp(-0.5 * ((f - NUMAX) / (2.5 * DNU)) ** 2) * VIS[l]
    for j, k in enumerate(SHAPES):
        if k[0] != l: continue
        a = np.zeros(N + PAD, complex); z = 0j; damp = math.exp(-DT / TAU_S); kick = math.sqrt(1 - damp ** 2)
        for i in range(N + PAD):
            z = damp * z + kick * (rng.normal() + 1j * rng.normal()) / math.sqrt(2); a[i] = z
        a = a[PAD:]
        coef[:, j] += env * np.real(a * np.exp(2j * math.pi * fs * tt))
coef /= np.sqrt(np.mean(np.sum(coef ** 2, 1)))           # unit rms over the surface and the sequence
AMP, TGAIN = 0.0075, 70.0                               # displacement rms in radii; brightness per unit displacement

# ---------------------------------------------------------------------------------------------------- scene
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.render.engine = 'CYCLES'; sc.cycles.device = 'CPU'
if os.environ.get('CYCLES_DEVICE') == 'GPU':
    pr = bpy.context.preferences.addons['cycles'].preferences; pr.compute_device_type = 'CUDA'; pr.get_devices()
    for dv in pr.devices: dv.use = dv.type == 'CUDA'
    sc.cycles.device = 'GPU'; sc.cycles.denoising_use_gpu = True
sc.cycles.samples = args.samples; sc.cycles.use_adaptive_sampling = True; sc.cycles.adaptive_threshold = 0.01
sc.cycles.use_denoising = True; sc.cycles.denoiser = 'OPENIMAGEDENOISE'
sc.cycles.max_bounces = 0; sc.cycles.transparent_max_bounces = 16
sc.render.film_transparent = True; sc.render.use_persistent_data = True
sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = args.w, args.h, args.pct
sc.view_settings.view_transform = 'Standard'; sc.view_settings.look = 'None'
sc.render.image_settings.file_format = 'PNG'; sc.render.image_settings.color_mode = 'RGBA'; sc.render.image_settings.compression = 30
sc.render.fps = FPS
sc.use_nodes = True; _ct = sc.node_tree
for _n in list(_ct.nodes): _ct.nodes.remove(_n)
_rl = _ct.nodes.new('CompositorNodeRLayers'); _gl = _ct.nodes.new('CompositorNodeGlare'); _co = _ct.nodes.new('CompositorNodeComposite')
_gl.glare_type = 'FOG_GLOW'; _gl.quality = 'HIGH'; _gl.threshold = 0.9; _gl.size = 8; _gl.mix = -0.25   # bloom from the hottest parts only
_ct.links.new(_rl.outputs['Image'], _gl.inputs['Image']); _ct.links.new(_gl.outputs['Image'], _co.inputs['Image']); _ct.links.new(_rl.outputs['Alpha'], _co.inputs['Alpha'])
world = bpy.data.worlds.new('w'); world.color = (0, 0, 0); sc.world = world

TIME = []
class G:
    """A small shader-graph builder: numbers or sockets in, sockets out."""
    def __init__(self, name):
        self.m = bpy.data.materials.new(name); self.m.use_nodes = True; self.nt = self.m.node_tree
        self.nt.nodes.remove(self.nt.nodes['Principled BSDF']); self.out = self.nt.nodes['Material Output']
        self.m.cycles.emission_sampling = 'NONE'
        v = self.n('ShaderNodeValue'); v.outputs[0].default_value = 0.0; TIME.append(v); self.t = v.outputs[0]
    def n(self, kind, **kw):
        node = self.nt.nodes.new(kind)
        for k, v in kw.items(): setattr(node, k, v)
        return node
    def put(self, sock, v):
        if v is None: return
        if isinstance(v, (int, float)): sock.default_value = v
        elif isinstance(v, tuple): sock.default_value = v
        else: self.nt.links.new(v, sock)
    def m_(self, op, a, b=None, c=None, clamp=False):
        node = self.n('ShaderNodeMath', operation=op, use_clamp=clamp)
        for i, v in enumerate((a, b, c)): self.put(node.inputs[i], v)
        return node.outputs[0]
    def v(self, op, a, b=None, scale=None):
        node = self.n('ShaderNodeVectorMath', operation=op); self.put(node.inputs[0], a); self.put(node.inputs[1], b)
        if scale is not None: self.put(node.inputs[3], scale)
        return node.outputs[1] if op in ('LENGTH', 'DOT_PRODUCT', 'DISTANCE') else node.outputs[0]
    def attr(self, name, out='Vector'):
        return self.n('ShaderNodeAttribute', attribute_name=name).outputs[out]
    def xyz(self, vec):
        s = self.n('ShaderNodeSeparateXYZ'); self.put(s.inputs[0], vec); return s.outputs
    def comb(self, x, y, z):
        c = self.n('ShaderNodeCombineXYZ'); [self.put(c.inputs[i], v) for i, v in enumerate((x, y, z))]; return c.outputs[0]
    def noise(self, vec, w, scale, detail=2.0, rough=0.5, out='Fac'):
        n = self.n('ShaderNodeTexNoise', noise_dimensions='4D'); self.put(n.inputs['Vector'], vec); self.put(n.inputs['W'], w)
        n.inputs['Scale'].default_value = scale; n.inputs['Detail'].default_value = detail; n.inputs['Roughness'].default_value = rough
        return n.outputs[out]
    def voronoi(self, vec, w, scale, feature='F1', out='Distance'):
        n = self.n('ShaderNodeTexVoronoi', voronoi_dimensions='4D', feature=feature); self.put(n.inputs['Vector'], vec); self.put(n.inputs['W'], w)
        n.inputs['Scale'].default_value = scale; n.inputs['Randomness'].default_value = 1.0
        return n.outputs[out]
    def smooth(self, e0, e1, x):
        n = self.n('ShaderNodeMapRange', interpolation_type='SMOOTHSTEP'); self.put(n.inputs[0], x); n.inputs[1].default_value = e0; n.inputs[2].default_value = e1
        return n.outputs[0]
    def ramp(self, x, stops):
        n = self.n('ShaderNodeValToRGB'); n.color_ramp.interpolation = 'B_SPLINE'; el = n.color_ramp.elements
        while len(el) < len(stops): el.new(0.5)
        for e, (p, c) in zip(el, stops): e.position = p; e.color = (*c, 1) if len(c) == 3 else c
        self.put(n.inputs[0], x); return n.outputs[0]
    def mixc(self, f, a, b):
        n = self.n('ShaderNodeMix', data_type='RGBA'); self.put(n.inputs[0], f); self.put(n.inputs[6], a); self.put(n.inputs[7], b); return n.outputs[2]
    def emission(self, col, strength):
        e = self.n('ShaderNodeEmission'); self.put(e.inputs['Color'], col); self.put(e.inputs['Strength'], strength); return e.outputs[0]
    def finish(self, shader, alpha=None):
        if alpha is not None:
            tr = self.n('ShaderNodeBsdfTransparent'); mx = self.n('ShaderNodeMixShader'); self.put(mx.inputs[0], alpha)
            self.nt.links.new(tr.outputs[0], mx.inputs[1]); self.nt.links.new(shader, mx.inputs[2]); shader = mx.outputs[0]
        self.nt.links.new(shader, self.out.inputs['Surface']); return self.m

# the glow palette, indexed by s = (log T - log T_surface) / (log T_centre - log T_surface)
def lin(c): return tuple(v ** 2.2 for v in c)     # colours below are written as display (sRGB) intent
PAL = [(p_, lin(c)) for p_, c in [(0.0, (0.45, 0.06, 0.03)), (0.3, (0.62, 0.12, 0.04)), (0.5, (0.80, 0.22, 0.05)), (0.62, (0.92, 0.33, 0.07)),
       (0.74, (1.0, 0.48, 0.12)), (0.84, (1.0, 0.66, 0.25)), (0.93, (1.0, 0.85, 0.55)), (1.0, (1.0, 0.97, 0.88))]]
RED = (*lin((1.0, 0.40, 0.14)), 1.0)        # the chromosphere, kept in the star's warm palette
ROLL = 1.25                                        # emission ceiling of the cut faces; the bloom carries the rest
S_OF_R = [(r, (t - 3.757) / (7.165 - 3.757)) for r, t in LOGT]

def cut_material():
    g = G('cut'); T = g.t
    p0 = g.attr('p0'); fs = g.attr('fs', 'Fac'); fid = g.attr('fid', 'Fac')
    r = g.v('LENGTH', p0); px, py, pz = g.xyz(p0)
    th = g.attr('ang', 'Fac')                      # angle across the face: the lateral coordinate of every pattern
    d = g.m_('MAXIMUM', g.m_('SUBTRACT', 1.0, r), 0.0)
    s = g.xyz(g.ramp(r, [(rr, (ss, ss, ss)) for rr, ss in S_OF_R]))[0]    # temperature index from the model's profile
    # burning: eps(r) = exp(-ln 2 (r / r_half)^2), flickering
    e = g.m_('EXPONENT', g.m_('MULTIPLY', g.m_('POWER', g.m_('DIVIDE', r, R_EPS50), 2.0), -0.6931))
    flick = g.noise(g.v('SCALE', p0, scale=1.0), g.m_('MULTIPLY', T, 0.9), 14.0, 3.0, 0.6)
    core = g.m_('MULTIPLY', e, g.m_('MULTIPLY_ADD', flick, 0.6, 0.7))
    # radiative zone: slow outgoing ripples bent by a large-scale pattern, faint radial fibres, a fine speckle
    bend = g.noise(p0, g.m_('MULTIPLY', T, 0.05), 1.2, 1.0)
    ph = g.m_('ADD', g.m_('MULTIPLY', g.m_('SUBTRACT', g.m_('MULTIPLY', r, 7.0), g.m_('MULTIPLY', T, 0.30)), 6.2832), g.m_('MULTIPLY', bend, 2.5))
    ripple = g.m_('MULTIPLY', g.m_('POWER', g.m_('MULTIPLY_ADD', g.m_('SINE', ph), 0.5, 0.5), 3.0), 0.10)    # thin bright shells moving out
    fib = g.noise(g.comb(g.m_('MULTIPLY', th, 9.0), g.m_('MULTIPLY', r, 0.35), g.m_('MULTIPLY', fid, 7.0)), g.m_('MULTIPLY', T, 0.04), 6.0, 3.0, 0.55)
    speck = g.noise(p0, g.m_('MULTIPLY', T, 1.3), 70.0, 1.0)
    rad_b = g.m_('ADD', g.m_('ADD', 1.0, ripple), g.m_('ADD', g.m_('MULTIPLY_ADD', fib, 0.22, -0.11), g.m_('MULTIPLY_ADD', speck, 0.10, -0.05)))
    # convective envelope: two layers of cells, each with a fixed count around the face (so the cells do not shear) and a
    # radial size growing with depth like the mixing length; deep cells are tall plumes, the top layer is fine and fast
    lc = g.m_('MULTIPLY_ADD', d, 0.30, 0.020)
    vv = g.m_('DIVIDE', g.m_('LOGARITHM', lc, 2.71828), 0.30)
    rate = g.m_('MULTIPLY_ADD', g.m_('MINIMUM', g.m_('DIVIDE', d, 0.27), 1.0), -0.45, 0.55)
    W = g.m_('MULTIPLY', T, rate)
    def cells(K, zoff, vs):
        q = g.comb(g.m_('MULTIPLY', th, K), g.m_('MULTIPLY', vv, vs), g.m_('ADD', g.m_('MULTIPLY', fid, 13.7), zoff))
        warp = g.noise(q, g.m_('MULTIPLY', W, 0.6), 0.5, 2.0, 0.5, 'Color')
        q2 = g.v('ADD', q, g.v('SCALE', g.v('SUBTRACT', warp, (0.5, 0.5, 0.5)), scale=1.0))
        f1 = g.voronoi(q2, W, 1.0, 'F1', 'Distance'); rnd = g.xyz(g.voronoi(q2, W, 1.0, 'F1', 'Color'))[0]
        edge = g.voronoi(q2, W, 1.0, 'DISTANCE_TO_EDGE', 'Distance')
        centre = g.m_('POWER', g.m_('SUBTRACT', 1.0, g.m_('MINIMUM', g.m_('DIVIDE', f1, 0.75), 1.0)), 1.4)
        lane = g.m_('MULTIPLY_ADD', g.smooth(0.0, 0.32, edge), 0.55, 0.45)
        turb = g.noise(q2, g.m_('MULTIPLY', W, 1.6), 1.7, 5.0, 0.62)
        flow = g.smooth(0.42, 0.78, turb)
        pl = g.m_('MULTIPLY', g.m_('MULTIPLY', centre, lane), g.m_('MULTIPLY_ADD', rnd, 0.8, 0.4))
        return g.m_('MULTIPLY', g.m_('ADD', g.m_('MULTIPLY', pl, 0.55), g.m_('MULTIPLY', flow, 0.75)), lane), lane
    pa, la = cells(13.0, 0.0, 0.62); pb, lb = cells(34.0, 5.3, 1.0)
    top = g.smooth(0.035, 0.075, d)
    plume = g.m_('ADD', g.m_('MULTIPLY', pa, top), g.m_('MULTIPLY', pb, g.m_('SUBTRACT', 1.0, top)))
    lane = g.m_('ADD', g.m_('MULTIPLY', la, top), g.m_('MULTIPLY', lb, g.m_('SUBTRACT', 1.0, top)))
    conv_b = g.m_('ADD', g.m_('MULTIPLY_ADD', plume, 1.25, g.m_('MULTIPLY', lane, 0.3)), 0.32)
    # the boundary with overshoot: a noisy, soft base of the convection zone
    bn = g.noise(p0, g.m_('MULTIPLY', T, 0.15), 9.0, 2.0)
    rb = g.m_('ADD', r, g.m_('MULTIPLY_ADD', bn, 0.03, -0.015))
    wc = g.smooth(R_CZ - 0.01, R_CZ + 0.012, rb)
    # mix: temperature index shifted by the flow (upflows hotter), brightness by the zone texture
    s_conv = g.m_('ADD', s, g.m_('MULTIPLY', g.m_('SUBTRACT', plume, 0.35), 0.22))
    s_rad = g.m_('ADD', s, g.m_('MULTIPLY', core, 0.12))
    s_eff = g.m_('ADD', g.m_('MULTIPLY', s_rad, g.m_('SUBTRACT', 1.0, wc)), g.m_('MULTIPLY', s_conv, wc), clamp=True)
    b_rad = g.m_('MULTIPLY', rad_b, g.m_('MULTIPLY_ADD', core, 1.4, 1.0))
    b_eff = g.m_('ADD', g.m_('MULTIPLY', b_rad, g.m_('SUBTRACT', 1.0, wc)), g.m_('MULTIPLY', conv_b, wc))
    col = g.ramp(s_eff, PAL)
    crease = g.m_('SUBTRACT', 1.0, g.m_('MULTIPLY', g.attr('crz', 'Fac'), g.m_('MULTIPLY', g.m_('SUBTRACT', 1.0, g.smooth(0.0, 0.035, g.v('LENGTH', g.comb(px, py, 0.0)))), 0.12)))
    raw = g.m_('MULTIPLY', g.m_('MULTIPLY_ADD', g.m_('POWER', s_eff, 3.0), 1.25, 0.5), b_eff)
    raw = g.m_('MULTIPLY', ROLL, g.m_('SUBTRACT', 1.0, g.m_('EXPONENT', g.m_('DIVIDE', raw, -ROLL))))     # soft roll-off toward ROLL
    strength = g.m_('MULTIPLY', raw, g.m_('MULTIPLY', fs, crease))
    # above the photosphere the cut passes through the chromosphere: a thin red band
    chr_ = g.smooth(1.0035, 1.0055, r)
    sp = g.noise(g.comb(g.m_('MULTIPLY', th, 160.0), fid, 0.0), g.m_('MULTIPLY', T, 0.5), 1.0, 2.0)
    col = g.mixc(chr_, col, RED)
    strength = g.m_('ADD', g.m_('MULTIPLY', strength, g.m_('SUBTRACT', 1.0, chr_)), g.m_('MULTIPLY', chr_, g.m_('MULTIPLY_ADD', sp, 0.45, 0.45)))
    alpha = g.m_('SUBTRACT', 1.0, g.m_('MULTIPLY', chr_, g.m_('MULTIPLY_ADD', sp, -0.4, 0.55)))
    return g.finish(g.emission(col, strength), alpha)

def photo_material():
    """Granulation (4D cells drifting with time) over supergranulation, the mode's temperature term from 'col',
    limb darkening I(mu) = mu^1.4 (stronger than the Sun's, so it survives the display curve) with a redder limb."""
    g = G('photo'); T = g.t; u = g.attr('u3'); c = g.attr('col', 'Color')
    CELLS = 40.0
    wob = g.noise(u, g.m_('MULTIPLY', T, 0.25), CELLS * 0.45, 3.0, 0.5, 'Color')
    q = g.v('ADD', u, g.v('SCALE', g.v('SUBTRACT', wob, (0.5, 0.5, 0.5)), scale=3.2 / CELLS))       # strong warp: irregular cell shapes
    W = g.m_('MULTIPLY', T, 0.30)
    edge = g.voronoi(q, W, CELLS, 'DISTANCE_TO_EDGE'); f1 = g.voronoi(q, W, CELLS, 'F1')
    rnd = g.xyz(g.voronoi(q, W, CELLS, 'F1', 'Color'))[0]                                          # each granule its own brightness
    lw_ = g.noise(u, g.m_('MULTIPLY', T, 0.3), CELLS * 0.7, 2.0)                                     # lanes vary in width
    lane = g.smooth(0.0, 0.45, g.m_('MULTIPLY', edge, g.m_('MULTIPLY_ADD', lw_, 1.4, 0.3)))
    small = g.voronoi(q, g.m_('ADD', W, 3.1), CELLS * 1.9, 'DISTANCE_TO_EDGE')                       # a second, finer net, weaker
    gran = g.m_('MULTIPLY', g.m_('MULTIPLY_ADD', lane, 0.30, 0.70), g.m_('MULTIPLY_ADD', g.smooth(0.0, 0.4, small), 0.10, 0.90))
    gran = g.m_('MULTIPLY', gran, g.m_('MULTIPLY_ADD', rnd, 0.16, 0.92))
    gran = g.m_('MULTIPLY', gran, g.m_('MULTIPLY_ADD', g.m_('MINIMUM', f1, 1.0), -0.10, 1.04))
    sup = g.noise(u, g.m_('MULTIPLY', T, 0.04), CELLS * 0.13, 2.0)
    gran = g.m_('MULTIPLY', gran, g.m_('MULTIPLY_ADD', sup, 0.35, 0.8))
    lw = g.n('ShaderNodeLayerWeight'); lw.inputs['Blend'].default_value = 0.5; f_ = lw.outputs['Facing']
    limb = g.m_('POWER', g.m_('MAXIMUM', g.m_('SUBTRACT', 1.0, f_), 0.0), 1.4)
    col = g.n('ShaderNodeMix', data_type='RGBA', blend_type='MULTIPLY'); g.put(col.inputs[0], g.m_('POWER', f_, 1.6))
    g.put(col.inputs[6], c); col.inputs[7].default_value = (*lin((1.0, 0.55, 0.25)), 1.0)
    return g.finish(g.emission(col.outputs[2], g.m_('MULTIPLY', gran, g.m_('MULTIPLY', limb, 1.15))))

def chromo_material():
    """A thin translucent shell: faint over the disc, a red rim at the limb where the line of sight runs along it."""
    g = G('chromo'); T = g.t; u = g.attr('u3')
    lw = g.n('ShaderNodeLayerWeight'); lw.inputs['Blend'].default_value = 0.5; f_ = lw.outputs['Facing']
    sp = g.noise(u, g.m_('MULTIPLY', T, 0.5), 140.0, 2.0, 0.6)
    a = g.m_('MULTIPLY', g.m_('ADD', g.m_('POWER', f_, 20.0), 0.0), g.m_('MULTIPLY_ADD', sp, 0.9, 0.55), clamp=True)
    return g.finish(g.emission(RED, 2.0), a)

# Streamers by screen angle (degrees, counter-clockwise from the right), base width (radians), length (R) and strength:
# a few broad, soft ones, mostly near the equator, all gone by about 1.6 R so the star stays the subject.
STREAMERS = [(9, 0.32, 0.36, 0.85), (191, 0.34, 0.34, 0.78), (-28, 0.20, 0.22, 0.42), (158, 0.20, 0.20, 0.36), (100, 0.16, 0.12, 0.18)]
CORONA_IN, CORONA_OUT = (1.0, 0.80, 0.48), (1.0, 0.93, 0.80)     # pale gold at the limb, warm ivory outward (display intent)
def corona_material(rlimb):
    """A glow around this star in its own palette, on a screen-facing plane behind it: a soft halo falling off from the
    limb, a few broad helmet-shaped streamers (wide at the limb, tapering outward) gently modulated by slow noise,
    pale gold near the limb turning warm ivory outward, and transparent by about 1.6 R. No fine hair, no grey."""
    g = G('corona'); T = g.t
    tc = g.n('ShaderNodeTexCoord').outputs['Object']; x, y, _ = g.xyz(tc)
    x = g.m_('DIVIDE', x, rlimb); y = g.m_('DIVIDE', y, rlimb)
    rho = g.v('LENGTH', g.comb(x, y, 0.0)); dirn = g.v('NORMALIZE', g.comb(x, y, 0.0))
    al = g.m_('ARCTAN2', y, x); rr = g.m_('MAXIMUM', g.m_('SUBTRACT', rho, 1.0), 0.0)
    taper = g.m_('ADD', 0.45, g.m_('DIVIDE', 0.55, g.m_('MULTIPLY', rho, rho)))
    stream = 0.0
    for ang, w0, L, A in STREAMERS:
        dc = g.m_('COSINE', g.m_('SUBTRACT', al, math.radians(ang)))
        w = g.m_('MULTIPLY', taper, w0)
        prof = g.m_('EXPONENT', g.m_('DIVIDE', g.m_('SUBTRACT', dc, 1.0), g.m_('MULTIPLY', w, w)))
        term = g.m_('MULTIPLY', g.m_('MULTIPLY', prof, g.m_('EXPONENT', g.m_('DIVIDE', rr, -L))), A)
        stream = term if isinstance(stream, float) else g.m_('ADD', stream, term)
    soft = g.noise(g.v('SCALE', dirn, scale=1.0), g.m_('ADD', g.m_('MULTIPLY', rho, 0.4), g.m_('MULTIPLY', T, 0.02)), 3.2, 2.0, 0.45)
    stream = g.m_('MULTIPLY', stream, g.m_('MULTIPLY_ADD', soft, 0.7, 0.65))         # broad, gentle variation only
    halo = g.m_('ADD', g.m_('MULTIPLY', g.m_('EXPONENT', g.m_('DIVIDE', rr, -0.07)), 0.55), g.m_('MULTIPLY', g.m_('EXPONENT', g.m_('DIVIDE', rr, -0.25)), 0.30))
    tot = g.m_('MULTIPLY', g.m_('ADD', halo, stream), g.m_('SUBTRACT', 1.0, g.smooth(1.40, 1.80, rho)))
    col = g.mixc(g.smooth(1.0, 1.45, rho), (*lin(CORONA_IN), 1.0), (*lin(CORONA_OUT), 1.0))
    a = g.m_('MULTIPLY', tot, g.smooth(0.985, 1.0, rho), clamp=True)
    return g.finish(g.emission(col, 1.0), a)

# ---------------------------------------------------------------------------------------------------- meshes
def obj(name, V, F, mat):
    me = bpy.data.meshes.new(name); me.from_pydata(V.tolist(), [], F.tolist()); me.update()
    me.polygons.foreach_set('use_smooth', np.ones(len(F), bool))
    o = bpy.data.objects.new(name, me); sc.collection.objects.link(o); me.materials.append(mat); return o
def grid_faces(nr, nc):
    i, j = np.meshgrid(np.arange(nr - 1), np.arange(nc - 1), indexing='ij'); a = i * nc + j
    return np.stack([a, a + 1, a + nc + 1, a + nc], -1).reshape(-1, 4)
def set_attr(o, name, kind, data, field):
    me = o.data
    if name not in me.attributes: me.attributes.new(name, kind, 'POINT')
    me.attributes[name].data.foreach_set(field, np.ascontiguousarray(data, np.float32).ravel())
def move(o, V): o.data.vertices.foreach_set('co', np.ascontiguousarray(V, np.float32).ravel()); o.data.update()

# The cut: 'wedge' removes a 90 degree wedge pole to pole, its bisector toward the camera (two half-disc faces); 'octant'
# removes the upper front quarter of that wedge (two quarter-disc faces standing on a quarter-disc floor).
CUT_MODE = args.cut
NR = 190                                             # face rows from the centre outward
RHO = np.concatenate([np.linspace(0, 1, NR - 12), np.linspace(1, R_CHR, 13)[1:]])

def sphere_patches(w):
    """Unit directions of the remaining surface as grids (theta range, phi range, rows, columns)."""
    if CUT_MODE == 'wedge':
        return [((0, math.pi), (w / 2, 2 * math.pi - w / 2), 220, 440)]
    return [((0, math.pi / 2), (w / 2, 2 * math.pi - w / 2), 110, 440), ((math.pi / 2, math.pi), (0, 2 * math.pi), 110, 440)]
def face_defs(w):
    """Cut faces as (a, b, alpha range, columns, face id, crease): points rho (cos alpha a + sin alpha b)."""
    z = np.array([0.0, 0.0, 1.0]); e = lambda ph: np.array([math.cos(ph), math.sin(ph), 0.0])
    top = math.pi if CUT_MODE == 'wedge' else math.pi / 2
    out = [(z, e(-w / 2), (0, top), 220 if top > 2 else 120, 0.0, 1.0), (z, e(w / 2), (0, top), 220 if top > 2 else 120, 1.0, 1.0)]
    if CUT_MODE == 'octant':
        out.append((np.array([1.0, 0, 0]), np.array([0, 1.0, 0]), (-w / 2, w / 2), 120, 2.0, 0.0))
    return out
def grid_dirs(th, ph, nt, npp):
    T_, P_ = np.meshgrid(np.linspace(*th, nt), np.linspace(*ph, npp), indexing='ij')
    return np.stack([np.sin(T_) * np.cos(P_), np.sin(T_) * np.sin(P_), np.cos(T_)], -1).reshape(-1, 3)
def sphere_dirs(w):
    return np.concatenate([grid_dirs(th, ph, nt, npp) for th, ph, nt, npp in sphere_patches(w)])
def face_points(w):
    """All cut faces: undisplaced points, unit directions, radii, angle within the face, face id, crease flag."""
    out = []
    for a, b, (a0, a1), nc, fid, cr in face_defs(w):
        R_, A_ = np.meshgrid(RHO, np.linspace(a0, a1, nc), indexing='ij'); R_, A_ = R_.ravel(), A_.ravel()
        D = np.cos(A_)[:, None] * a + np.sin(A_)[:, None] * b
        out.append((D * R_[:, None], D, R_, A_, np.full(len(R_), fid), np.full(len(R_), cr)))
    return [np.concatenate(z_) for z_ in zip(*out)]
def patch_faces(sizes):
    F, o = [], 0
    for nr, nc in sizes: F.append(grid_faces(nr, nc) + o); o += nr * nc
    return np.concatenate(F)
def spin(D, f):
    """Directions in the star's rotating frame: the surface pattern and the modes turn by OMEGA t about the axis."""
    a = -OMEGA * f / FPS; c, s_ = math.cos(a), math.sin(a)
    return D @ np.array([[c, s_, 0], [-s_, c, 0], [0, 0, 1.0]])
def delta(D, f):
    return AMP * (shapes(spin(D, f)) @ coef[f % N])

F_S = patch_faces([(nt, npp) for _, _, nt, npp in sphere_patches(0.0)])
F_F = patch_faces([(NR, nc) for *_, nc, _, _ in [(d[0], d[1], d[2], d[3], d[4], d[5]) for d in face_defs(0.0)]])
U0 = sphere_dirs(0.0)
SURF = obj('photosphere', U0, F_S, photo_material())
CHRO = obj('chromosphere', U0 * R_CHR, F_S, chromo_material())
P0, D0, RR0, ANG0, FID0, CR0 = face_points(0.0)
CUT = obj('cut', P0, F_F, cut_material())
set_attr(CUT, 'fid', 'FLOAT', FID0, 'value'); set_attr(CUT, 'crz', 'FLOAT', CR0, 'value')

# camera
cam_dir = np.array([math.cos(CAM_EL) * math.cos(CAM_AZ), math.cos(CAM_EL) * math.sin(CAM_AZ), math.sin(CAM_EL)])
cd = bpy.data.cameras.new('cam'); cam = bpy.data.objects.new('cam', cd); sc.collection.objects.link(cam); sc.camera = cam
cam.location = Vector(cam_dir * CAM_D); cam.rotation_mode = 'QUATERNION'
cam.rotation_quaternion = (Vector((0, 0, 0)) - cam.location).to_track_quat('-Z', 'Y')
cd.sensor_fit = 'VERTICAL'; cd.sensor_height = 24.0; cd.clip_start = 1.0; cd.clip_end = 100.0
ang = math.asin(1.0 / CAM_D); FL_MAIN = (cd.sensor_height / 2) / (math.tan(ang) / (2 * R_FRAC)); cd.lens = FL_MAIN

# corona plane through the centre, facing the camera; its object units are star radii on the silhouette scale
RLIMB = 1.0 / math.sqrt(1 - 1 / CAM_D ** 2)      # the silhouette's radius on a plane through the centre
COR_BACK = 1.3                                     # the plane stands this far behind the centre, scaled to match
COR_K = (CAM_D + COR_BACK) / CAM_D
bpy.ops.mesh.primitive_plane_add(size=7.0 * COR_K, location=tuple(-cam_dir * COR_BACK)); cor = bpy.context.active_object; cor.name = 'corona'
cor.rotation_mode = 'QUATERNION'; cor.rotation_quaternion = cam.rotation_quaternion
cor.data.materials.append(corona_material(RLIMB * COR_K))
cor.visible_shadow = False

# the core's glow: a round, soft sprite on the camera axis, in front of everything, fading in as the cut opens
SPR_D = 3.0; SPR_K = SPR_D / CAM_D                 # the sprite's distance from the camera; star radii scale by SPR_K there
bpy.ops.mesh.primitive_plane_add(size=1.2 * SPR_K, location=tuple(cam_dir * (CAM_D - SPR_D))); SPRITE = bpy.context.active_object
SPRITE.name = 'core_glow'; SPRITE.rotation_mode = 'QUATERNION'; SPRITE.rotation_quaternion = cam.rotation_quaternion
_sg = G('core_glow'); SPRITE_OPEN = _sg.n('ShaderNodeValue'); SPRITE_OPEN.outputs[0].default_value = 0.0
_x, _y, _ = _sg.xyz(_sg.n('ShaderNodeTexCoord').outputs['Object']); _r = _sg.m_('DIVIDE', _sg.v('LENGTH', _sg.comb(_x, _y, 0.0)), SPR_K)
_fl = _sg.noise(_sg.comb(_x, _y, 0.0), _sg.m_('MULTIPLY', _sg.t, 0.5), 40.0, 2.0)      # a slow shimmer of the burning
_hot = _sg.m_('EXPONENT', _sg.m_('MULTIPLY', _sg.m_('POWER', _sg.m_('DIVIDE', _r, 0.075), 2.0), -1.0))
_halo = _sg.m_('MULTIPLY', _sg.m_('EXPONENT', _sg.m_('DIVIDE', _r, -0.11)), 0.45)
_a = _sg.m_('MULTIPLY', _sg.m_('MULTIPLY', _sg.m_('ADD', _hot, _halo), _sg.m_('MULTIPLY_ADD', _fl, 0.25, 0.88)), SPRITE_OPEN.outputs[0], clamp=True)
SPRITE.data.materials.append(_sg.finish(_sg.emission((*lin((1.0, 0.96, 0.86)), 1.0), 1.6), _a))

def face_shade(w):
    """Per face: 0.6 + 0.4 |n . view|, the normal taken toward the opening."""
    out = []
    for a, b, (a0, a1), _, fid, _ in face_defs(w):
        n = np.cross(a, b)
        out.append(0.6 + 0.4 * abs(float(n @ cam_dir)))
    return np.array(out)

def set_camera(f):
    cd.lens = FL_MAIN * (1 + PUSH * ease(f / (N - 1)))

def set_frame(f):
    w = WEDGE * opening(f); t = f / FPS
    for v in TIME: v.outputs[0].default_value = t
    U = sphere_dirs(w); dl = delta(U, f)
    Us = spin(U, f); move(SURF, U * (1 + dl)[:, None]); set_attr(SURF, 'u3', 'FLOAT_VECTOR', Us, 'vector')
    dl_t = dl - 0.6 * AMP * coef[f % N, 0] * shapes(U[:1])[0, 0]          # the radial mode moves the surface but is muted in brightness, so the disc does not pump as a whole
    k = np.tanh(dl_t * TGAIN)[:, None]; pos = np.clip(k, 0, 1); neg = np.clip(-k, 0, 1)
    base, hot, cool = np.array(lin((1.0, 0.68, 0.30))), np.array(lin((1.0, 0.82, 0.52))) * 1.35, np.array(lin((0.92, 0.44, 0.14))) * 0.6
    C = base * (1 - pos - neg) + hot * pos + cool * neg
    if 'col' not in SURF.data.color_attributes: SURF.data.color_attributes.new('col', 'FLOAT_COLOR', 'POINT')
    SURF.data.color_attributes['col'].data.foreach_set('color', np.concatenate([C, np.ones((len(C), 1))], 1).astype(np.float32).ravel())
    move(CHRO, U * (R_CHR + dl)[:, None]); set_attr(CHRO, 'u3', 'FLOAT_VECTOR', Us, 'vector')
    P, D, RR, ANG, FID, _ = face_points(w); wt = np.minimum(RR, 1.0) ** 6
    move(CUT, P + D * (delta(D, f) * wt)[:, None]); set_attr(CUT, 'p0', 'FLOAT_VECTOR', P, 'vector')
    set_attr(CUT, 'ang', 'FLOAT', ANG, 'value'); set_attr(CUT, 'fs', 'FLOAT', face_shade(w)[FID.astype(int)], 'value')
    CUT.hide_render = w < 1e-4
    set_camera(f); SPRITE_OPEN.outputs[0].default_value = opening(f)
    sc.frame_set(f)
    return w, dl, U

# ---------------------------------------------------------------------------------------------------- anchors
def proj(p):
    v = world_to_camera_view(sc, cam, Vector(tuple(p))); return [round(v.x, 5), round(1 - v.y, 5)]
def face_point(face, rho, frac, w, f):
    """A point on cut face `face` at radius rho, a fraction `frac` of the way across the face's angular range."""
    a, b, (a0, a1), *_ = face_defs(w)[face]; al = a0 + frac * (a1 - a0)
    D = (math.cos(al) * a + math.sin(al) * b)[None]
    return D[0] * rho * (1 + delta(D, f)[0] * min(rho, 1) ** 6)
def limb_point(alpha_deg, scale, f):
    cq = cam.matrix_world.to_3x3(); right = np.array(cq.col[0]); up = np.array(cq.col[1]); a = math.radians(alpha_deg)
    D = math.cos(a) * right + math.sin(a) * up; D = D / np.linalg.norm(D)
    return D * (scale + delta(D[None], f)[0])
INTERIOR = {  # (face, radius, fraction across the face): the core at the centre, the zones on the left face
    'wedge': {'core': (1, 0.0, 0.5), 'radiative': (0, 0.50, 0.70), 'convective': (0, 0.865, 0.30)},
    'octant': {'core': (2, 0.0, 0.5), 'radiative': (0, 0.52, 0.62), 'convective': (0, 0.865, 0.40)}}[CUT_MODE]
def surf_point(th_deg, ph_deg, f):
    t, p_ = math.radians(th_deg), math.radians(ph_deg); D = np.array([math.sin(t) * math.cos(p_), math.sin(t) * math.sin(p_), math.cos(t)])
    return D * (1 + delta(D[None], f)[0])
ANCH = {k: (lambda spec: (lambda w, f: face_point(spec[0], spec[1], spec[2], w, f)))(v) for k, v in INTERIOR.items()}
ANCH.update({
    'photosphere': lambda w, f: surf_point(118, 70, f),
    'chromosphere': lambda w, f: limb_point(30, R_CHR - 0.004, f),
    'corona': lambda w, f: limb_point(9, 1.32, f) * RLIMB,  # on the plane through the centre: the same screen point
})
def anchors(f, w):
    return {k: proj(fn(w if k in ('core', 'radiative', 'convective') else WEDGE, f)) for k, fn in ANCH.items()}

CLOSE = {'wedge': (0, 0.80, 0.35), 'octant': (2, 0.80, 0.25)}
def render(path):
    sc.render.filepath = path; bpy.ops.render.render(write_still=True)

os.makedirs(args.out, exist_ok=True)
if args.mode == 'anchors':
    rows = []
    for f in range(N):
        set_camera(f); w = WEDGE * opening(f); rows.append({'f': f, 'open': round(opening(f), 4), 'anchors': anchors(f, w)})
    json.dump({'fps': FPS, 'size': [args.w, args.h], 'frames': N, 'note': 'x right, y down, fractions of the frame; interior anchors valid once open = 1',
               'rows': rows}, open(os.path.join(args.out, 'anchors.json'), 'w'))
elif args.mode == 'still':
    for f in args.frames:
        w, _, _ = set_frame(f); render(os.path.join(args.out, f'f_{f:04d}.png'))
        json.dump(anchors(f, w), open(os.path.join(args.out, f'f_{f:04d}.json'), 'w'))
    for f in args.closeup:
        tgt = face_point(*CLOSE[CUT_MODE], WEDGE, f); w, _, _ = set_frame(f)
        cam.rotation_quaternion = (Vector(tuple(tgt)) - cam.location).to_track_quat('-Z', 'Y'); cd.lens = FL_MAIN * 4.5; SPRITE.hide_render = True
        render(os.path.join(args.out, f'closeup_{f:04d}.png'))
        cam.rotation_quaternion = (Vector((0, 0, 0)) - cam.location).to_track_quat('-Z', 'Y'); cd.lens = FL_MAIN; SPRITE.hide_render = False
elif args.mode == 'frames':
    a, b = args.frames
    for f in range(a, b):
        set_frame(f); render(os.path.join(args.out, f'f_{f:04d}.png'))
