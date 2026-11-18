"""Antialiased vector drawing into float RGBA layers (premultiplied), and compositing. One reusable 1920 x 1080 canvas
at 100 dpi, so one pixel is 0.72 points."""
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.collections import PolyCollection, LineCollection
from matplotlib.patches import Polygon, PathPatch
from matplotlib.path import Path
from vh_geom import W, H

PT = 0.72                                   # points per pixel


def hexc(h, a=1.0):
    h = h.lstrip('#'); return (int(h[0:2], 16) / 255, int(h[2:4], 16) / 255, int(h[4:6], 16) / 255, a)


class Canvas:
    def __init__(self, w=W, h=H):
        self.w, self.h = w, h
        self.fig = plt.figure(figsize=(w / 100, h / 100), dpi=100)
        self.fig.patch.set_alpha(0)
        self.ax = self.fig.add_axes([0, 0, 1, 1]); self.ax.set_axis_off(); self.ax.patch.set_alpha(0)
        self.reset()

    def reset(self):
        self.ax.clear(); self.ax.set_axis_off()
        self.ax.set_xlim(0, self.w); self.ax.set_ylim(self.h, 0); self.ax.patch.set_alpha(0)

    def polys(self, polys, fc, ec='none', lw=0.0, aa=True, z=0):
        """Filled polygons; opacity goes in the colours' alpha."""
        if not len(polys): return
        pc = PolyCollection(polys, facecolors=fc, edgecolors=ec, linewidths=lw * PT, antialiaseds=aa, zorder=z)
        self.ax.add_collection(pc)

    def lines(self, segs, color, lw=1.0, dashes=None, offset=0.0, cap='round', z=0):
        if not len(segs): return
        lc = LineCollection(segs, colors=color, linewidths=lw * PT, capstyle=cap, joinstyle='round', zorder=z)
        if dashes is not None: lc.set_linestyle((offset * PT, [d * PT for d in dashes]))
        self.ax.add_collection(lc)

    def path(self, verts, codes, fc, z=0):
        self.ax.add_patch(PathPatch(Path(verts, codes), facecolor=fc, edgecolor='none', zorder=z))

    def grab(self):
        """The layer as premultiplied float RGBA, then cleared."""
        self.fig.canvas.draw()
        a = np.asarray(self.fig.canvas.buffer_rgba(), dtype=np.float32) / 255.0
        out = a.copy(); out[..., :3] *= out[..., 3:4]
        self.reset(); return out


def over(dst, src, k=1.0):
    """src over dst, both premultiplied; k scales src's opacity."""
    if k <= 0: return dst
    s = src * k if k != 1.0 else src
    return s + dst * (1 - s[..., 3:4])


def solid(color, w=W, h=H):
    c = np.array(hexc(color) if isinstance(color, str) else color, np.float32)
    out = np.empty((h, w, 4), np.float32); out[...] = c; out[..., :3] *= c[3]; return out


def to8(img, ground='#0c0b0a'):
    """Flatten over a ground colour to 8-bit RGB."""
    g = np.array(hexc(ground)[:3], np.float32)
    rgb = img[..., :3] + g * (1 - img[..., 3:4])
    return (np.clip(rgb, 0, 1) * 255 + 0.5).astype(np.uint8)


def ribbon(P, w):
    """A variable-width stroke as one polygon: P (N, 2) pixel points, w (N,) widths, with round-ish caps."""
    P = np.asarray(P, float); n = len(P)
    if n < 2: return None
    d = np.gradient(P, axis=0); d /= np.maximum(np.linalg.norm(d, axis=1, keepdims=True), 1e-9)
    nrm = np.stack([-d[:, 1], d[:, 0]], 1) * (np.asarray(w)[:, None] / 2)
    L, R = P + nrm, P - nrm
    cap = lambda c, r, a0: [c + r * np.array([np.cos(t), np.sin(t)]) for t in a0 + np.linspace(0, np.pi, 7)[1:-1]]
    a_end = np.arctan2(nrm[-1, 1], nrm[-1, 0]); a_beg = np.arctan2(-nrm[0, 1], -nrm[0, 0])
    ce = cap(P[-1], w[-1] / 2, a_end + np.pi) if w[-1] > 0.3 else []
    cb = cap(P[0], w[0] / 2, a_beg + np.pi) if w[0] > 0.3 else []
    return np.concatenate([L, np.array(ce[::-1]).reshape(-1, 2), R[::-1], np.array(cb[::-1]).reshape(-1, 2)])


def smooth(u): u = np.clip(u, 0, 1); return u * u * (3 - 2 * u)


def smoother(u): u = np.clip(u, 0, 1); return u * u * u * (u * (u * 6 - 15) + 10)


def blur(a, sigma):
    from scipy.ndimage import gaussian_filter
    return gaussian_filter(a, sigma)
