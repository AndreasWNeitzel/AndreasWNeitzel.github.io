"""Thin film on the Kepler spacecraft, by cloth simulation. Each blanket is unrolled flat, given slightly more area than the surface it covers,
held by tape at its hoops, seams and edges, and let settle on a collision plane. The result is a height map in unrolled coordinates.
Run with Blender 4.2 as a module: python figures/heroes/kepler_film.py SHEET --out DIR [--spacing metres] [--frames n]"""
import argparse
import math
import os

import bpy
import numpy as np

# Sheet: width, height in metres; excess area fraction; bending stiffness; tape as (x0, y0, x1, y1, tack length, gap) in metres.
SHEETS = {'patch': dict(size=(1.0, 1.0), excess=.022, bend=60, tape=[(0, .5, 1, .5, .10, .16)]),
          'barrel': dict(size=(4.6, 2.7), excess=.022, bend=60, tape=[(0, .17, 4.6, .17, .12, .22), (0, .72, 4.6, .72, .10, .26), (0, 2.45, 4.6, 2.45, .12, .24),
                                                                     (1.68, .75, 1.68, 2.31, .10, .32), (2.92, .75, 2.92, 2.31, .10, .32)]),
          'shoulder': dict(size=(4.6, 1.5), excess=.025, bend=60, tape=[(0, .24, 4.6, .24, .10, .20), (0, .30, 4.6, .30, .08, .40), (0, 1.25, 4.6, 1.25, .10, .24)]),
          'flank': dict(size=(2.4, 4.0), excess=.012, bend=60, tape=[(.7, .25, 1.9, .25, .12, .24), (1.72, .65, .82, 2.68, .12, .26), (1.86, .31, 1.56, 3.08, .12, .32), (.3, 3.02, 1.8, 3.02, .10, .26)]),
          'fold': dict(size=(2.4, 4.0), excess=.012, bend=60, tape=[(1.86, .31, 1.56, 3.08, .10, .22), (1.0, 3.0, 1.8, .6, .10, .24)]),
          'silver': dict(size=(2.6, 1.0), excess=.03, bend=40, tape=[(0, .05, 2.6, .05, .14, .30), (0, .95, 2.6, .95, .14, .30), (1.3, .05, 1.3, .95, .12, .34)]),
          'bus': dict(size=(2.6, 1.0), excess=.022, bend=60, tape=[(0, .18, 2.6, .18, .10, .20), (0, .82, 2.6, .82, .10, .20)])}

GRAVITY = 0.6  # the blanket is pressed to its surface far harder than its own weight would do

def lowfreq(x, y, rng, size):
    """A smooth random field in 0..1: a few long cosine waves."""
    f = np.zeros_like(x)
    for _ in range(14):
        a = rng.uniform(0, 2 * np.pi); k = 2 * np.pi / rng.uniform(size, 4 * size); f += np.cos(k * (x * np.cos(a) + y * np.sin(a)) + rng.uniform(0, 7))
    f = (f - f.min()) / (f.max() - f.min()); return f

def simulate(name, spacing, frames, seed):
    S = SHEETS[name]; W, H = S['size']; rng = np.random.default_rng(seed)
    bpy.ops.wm.read_factory_settings(use_empty=True); sc = bpy.context.scene
    nx, ny = int(W / spacing) + 1, int(H / spacing) + 1; X, Y = np.meshgrid(np.linspace(0, W, nx), np.linspace(0, H, ny))
    Z = .002 + .004 * lowfreq(X, Y, rng, 1.0) + rng.normal(0, .0002, X.shape)
    V = np.stack([X, Y, Z], -1).reshape(-1, 3)
    idx = lambda i, j: j * nx + i
    F = []
    for j in range(ny - 1):      # triangles with random diagonals, so no direction of the mesh is preferred by the folds
        for i in range(nx - 1):
            a, b, c, d = idx(i, j), idx(i + 1, j), idx(i + 1, j + 1), idx(i, j + 1)
            F += [[a, b, c], [a, c, d]] if rng.random() < .5 else [[a, b, d], [b, c, d]]
    m = bpy.data.meshes.new(name); m.from_pydata(V.tolist(), [], F); m.update(); o = bpy.data.objects.new(name, m); bpy.context.collection.objects.link(o)
    pin = np.zeros(X.shape, bool); e = spacing * 1.5
    pin |= (X < e) | (X > W - e) | (Y < e) | (Y > H - e)  # the blanket's edges are held
    for x0, y0, x1, y1, tack, gap in S['tape']:
        L = math.hypot(x1 - x0, y1 - y0); d = np.array(((x1 - x0) / L, (y1 - y0) / L)); s = rng.uniform(0, gap)
        while s < L:
            ln = tack * rng.uniform(.6, 1.4); t = (X - x0) * d[0] + (Y - y0) * d[1]; n = -(X - x0) * d[1] + (Y - y0) * d[0]
            pin |= (t > s) & (t < s + ln) & (np.abs(n) < e); s += ln + gap * rng.uniform(.6, 1.5)
    gp = o.vertex_groups.new(name='pin'); gp.add(np.flatnonzero(pin.ravel()).tolist(), 1.0, 'REPLACE')
    slack = (lowfreq(X, Y, rng, .5).ravel()) ** 2.5  # where the blanket was cut fuller: slack varies, so calm and busy areas appear by themselves
    gs = o.vertex_groups.new(name='slack')
    for i, w in enumerate(1 - slack): gs.add([i], float(w), 'REPLACE')  # weight 0 takes the full shrink value
    p = bpy.data.meshes.new('floor'); a = 3 * max(W, H); p.from_pydata([(-a, -a, 0), (a, -a, 0), (a, a, 0), (-a, a, 0)], [], [[0, 1, 2, 3]]); p.update()
    fl = bpy.data.objects.new('floor', p); bpy.context.collection.objects.link(fl); c = fl.modifiers.new('c', 'COLLISION'); c.settings.thickness_outer = .002; c.settings.cloth_friction = 8; c.settings.damping = 1
    md = o.modifiers.new('film', 'CLOTH'); cs = md.settings; cs.quality = 14; cs.mass = .05; cs.air_damping = 6
    cs.tension_stiffness = 600; cs.compression_stiffness = 600; cs.shear_stiffness = 300; cs.bending_model = 'ANGULAR'; cs.bending_stiffness = S['bend']; cs.tension_damping = 8; cs.compression_damping = 8; cs.bending_damping = 2
    cs.vertex_group_mass = 'pin'; cs.pin_stiffness = 1
    cs.shrink_min = -S['excess'] * 1.75; cs.shrink_max = 0.0; cs.vertex_group_shrink = 'slack'   # rest lengths; the mean of the slack is about 0.3, so mean length excess is half the area excess
    cs.effector_weights.gravity = GRAVITY
    cc = md.collision_settings; cc.use_collision = True; cc.distance_min = .002; cc.use_self_collision = False
    md.point_cache.frame_start = 1; md.point_cache.frame_end = frames
    for f in range(1, frames + 1):
        sc.frame_set(f)
        if f % 5 == 0 or f == frames: print('frame', f, flush=True)
    dg = bpy.context.evaluated_depsgraph_get(); e_ = o.evaluated_get(dg); me = e_.to_mesh(); R = np.zeros(len(me.vertices) * 3); me.vertices.foreach_get('co', R); e_.to_mesh_clear()
    return R.reshape(ny, nx, 3), (W, H), pin

def rasterise(R, size, mm=2.0):
    """Height against the unrolled position, on a regular grid."""
    from scipy.interpolate import griddata
    from scipy.ndimage import gaussian_filter, median_filter
    W, H = size; nx, ny = int(W * 500 * 2 / mm), int(H * 500 * 2 / mm); X, Y = np.meshgrid((np.arange(nx) + .5) * mm / 1000, (np.arange(ny) + .5) * mm / 1000)
    Z = griddata(R[..., :2].reshape(-1, 2), R[..., 2].ravel(), (X, Y), method='cubic', fill_value=0.0)  # smooth across each triangle
    Z = median_filter(Z, size=9)                                 # takes out the noise of the mesh and leaves ridges sharp, where a blur would round them
    return (Z - gaussian_filter(Z, 100, mode='nearest')).astype(np.float32)  # no form longer than about half a metre: those tilt a whole panel into one bold band

if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('sheet'); ap.add_argument('--out', required=True); ap.add_argument('--spacing', type=float, default=.012); ap.add_argument('--frames', type=int, default=30); ap.add_argument('--seed', type=int, default=7); ap.add_argument('--bend', type=float); ap.add_argument('--excess', type=float)
    A = ap.parse_args(); os.makedirs(A.out, exist_ok=True)
    if A.bend: SHEETS[A.sheet]['bend'] = A.bend
    if A.excess: SHEETS[A.sheet]['excess'] = A.excess
    R, size, pin = simulate(A.sheet, A.spacing, A.frames, A.seed + len(A.sheet) * 13); Z = rasterise(R, size)
    np.save(f'{A.out}/{A.sheet}.npy', Z); g = np.hypot(*np.gradient(Z, .002))
    print(A.sheet, 'height', Z.min().round(4), Z.max().round(4), 'slope p50', np.percentile(g, 50).round(3), 'p95', np.percentile(g, 95).round(3), 'max', g.max().round(3), 'in-plane move', np.abs(R[..., :2]).max().round(3), flush=True)
