"""Kepler spacecraft, built from clean surfaces with the dimensions of the NASA mesh.

Model units are those of the NASA mesh: x towards the anti-sun side, y up the telescope axis, z across, height 5.0.
Scene units are metres (scale 0.94, so 4.7 m high). Run with Blender 4.2 as a module:
  CYCLES_DEVICE=GPU python figures/heroes/blender_kepler.py --cams _local/renders/kepler0/cameras.json --view all --out _local/renders/kepler0/g1
--ids also writes a flat colour pass, one colour per part, used to measure the render against references.
"""
import argparse
import json
import math
import os
import sys

import bpy
import bmesh  # available only after bpy
import mathutils
import numpy as np

SCALE = 0.94
TUBE_X, MID_Z = 0.045, -0.13  # tube axis and mirror plane of the shroud
BUS_X = 0.05
FLANK_Z = 0.85
FOIL = 0.022  # blanket thickness on the flanks, so the stairs stand as a real edge
Y_FOOT, Y_SHOULDER = -1.33, 1.62
DECK = -1.42
SUN_X, CORNER_X = -1.05, -0.50
FOLD_A, FOLD_B = (0.70, Y_FOOT), (-0.32, Y_SHOULDER)  # the fold line on the flank
RIM_R, RIM_IN = 0.655, 0.60
PEAK_X, PEAK_Y, LOW_X, LOW_Y = -0.61, 2.50, 0.70, 1.44
SLOPE = (LOW_Y - PEAK_Y) / (LOW_X - PEAK_X)
BARREL = 0.07
LIP_FOOT = (0.62, -1.25, 0.80)
LIP_THETA = math.acos((0.38 - TUBE_X) / RIM_R)
CREASE_THETA = math.radians(122)

STAIRS = [(0.469, -1.22), (0.469, -1.082), (0.551, -1.082), (0.551, -0.918), (0.486, -0.918), (0.486, -0.751), (0.397, -0.751), (0.397, -0.524),
          (0.327, -0.524), (0.327, -0.298), (0.244, -0.298), (0.244, -0.103), (0.194, -0.103), (0.194, -0.043), (0.108, -0.043), (0.108, 0.276),
          (0.042, 0.276), (0.042, 0.415), (-0.029, 0.415), (-0.029, 0.65), (-0.099, 0.65), (-0.099, 0.868), (-0.182, 0.868), (-0.182, 1.096),
          (-0.238, 1.096), (-0.238, 1.25), (-0.40, 1.25)]  # the stepped edge of a side panel read from the mesh; the blanket hides the top steps in the flight photographs
COL_P, ROW_P = 0.072, 0.042  # cell pitch across and up the side panels, model units: rows measured on PIA11733 (14 px at 33 px per 0.1); across,
# one column per step as in the photograph (its 17 to 19 px period suggests 0.08 to 0.09, so this is the step width, not a measurement)
GRID_X0, GRID_Y0 = 0.041, 0.036  # grid origin that puts the steps nearest cell lines: every step edge within 1.6 cm of one
PANEL_TOP = 1.25
SIDE_BARS = [(-0.21, 0.27), (0.75, -0.09)]  # height and reach of the bars on a side panel (PIA11733)
CENTRE_BARS = [-0.98, -0.46, 0.535]
BOXES = [[[0.862, -0.579], [1.010, -0.324], [1.331, -0.509], [1.183, -0.764]],
         [[0.707, -0.847], [0.855, -0.592], [1.176, -0.777], [1.028, -1.033]],
         [[-1.320, -0.415], [-1.173, -0.671], [-0.852, -0.486], [-1.0, -0.23]]]
HORNS = [((0.197, -1.597, 0.899), (0.45, -1.570, 1.022)), ((0.294, -1.822, 0.897), (0.426, -2.217, 0.999))]
WHEELS = [((-0.75, -1.917, 0.74), (0.481, 0.573, -0.664)), ((-0.75, -1.569, 0.74), (0.48, -0.574, -0.663)),
          ((-0.753, -1.917, -0.989), (0.489, 0.58, 0.651)), ((-0.756, -1.564, -0.989), (0.484, -0.575, 0.659))]
DISH_C = np.array([-0.19, -2.06]); DISH_R = 0.43; DISH_Z, DISH_APEX = -1.26, -1.13; FEED_Z = -1.485

GROUPS = {'tube': (1, 0, 0), 'shroud': (0, 1, 0), 'cells': (0, 0, 1), 'top': (1, 1, 0), 'radiator': (1, 0, 1), 'dish': (0, 1, 1), 'rim': (1, .5, 0), 'other': (.5, .5, .5),
          'bus0': (.5, 0, 0), 'bus1': (0, .5, 0), 'bus2': (0, 0, .5), 'bus3': (.5, .5, 0), 'bus4': (.5, 0, .5), 'bus5': (0, .5, .5), 'under': (.25, .25, .25), 'centre': (.75, .25, .75), 'fold': (.25, .75, .75), 'sheet': (.75, .75, .25), 'dback': (.25, .25, .75), 'on1': (.25, .75, .25), 'on3': (.75, .25, .25), 'on4': (.75, .5, .25), 'on5': (.25, .5, .75)}

def cut_y(x): return PEAK_Y + SLOPE * (x - PEAK_X)
def tube_r(y): return 0.815 - 0.0735 * (y + 1.35) + BARREL * float(np.clip((-0.70 - y) / 0.05, 0, 1))  # the lower barrel stands proud of the upper one
def rim(t, r=RIM_R):
    x = TUBE_X + r * np.cos(t)
    return np.stack([x, cut_y(x), MID_Z + r * np.sin(t)], -1)
def mirror(p):
    p = np.array(p, float); p[..., 2] = 2 * MID_Z - p[..., 2]; return p

class Part:
    """Vertices and faces in model units; becomes one Blender object in one group."""
    def __init__(self): self.v, self.f, self.n = [], [], 0
    def add(self, pts, faces):
        pts = np.asarray(pts, float).reshape(-1, 3); self.v.append(pts); self.f += [[i + self.n for i in q] for q in faces]; self.n += len(pts)
    def grid(self, P, wrap_u=False, wrap_v=False):
        P = np.asarray(P, float); nu, nv = P.shape[:2]; ids = lambda i, j: (i % nu) * nv + (j % nv)
        self.add(P, [[ids(i, j), ids(i + 1, j), ids(i + 1, j + 1), ids(i, j + 1)] for i in range(nu - (0 if wrap_u else 1)) for j in range(nv - (0 if wrap_v else 1))])
    def poly(self, pts): self.add(pts, [list(range(len(pts)))])
    def prism(self, a, b):
        a, b = np.asarray(a, float), np.asarray(b, float); n = len(a)
        self.add(np.r_[a, b], [list(range(n))[::-1], list(range(n, 2 * n))] + [[i, (i + 1) % n, n + (i + 1) % n, n + i] for i in range(n)])
    def fan(self, c, arc):
        self.add(np.r_[[c], arc], [[0, i, i + 1] for i in range(1, len(arc))])

def disc_ring(c, n, r, m=96):
    """Circle of radius r about c in the plane with normal n."""
    c, n = np.asarray(c, float), np.asarray(n, float) / np.linalg.norm(n)
    u = np.cross(n, (0, 1, 0) if abs(n[1]) < .9 else (1, 0, 0)); u /= np.linalg.norm(u); w = np.cross(n, u)
    t = np.linspace(0, 2 * np.pi, m, endpoint=False)
    return c + r * (np.outer(np.cos(t), u) + np.outer(np.sin(t), w))

def hex_pt(k, r, y):
    a = math.radians(60 * k); return np.array([BUS_X + r * math.cos(a), y, MID_Z + r * math.sin(a)])

def tube_part():
    p = Part(); th = np.linspace(0, 2 * np.pi, 360, endpoint=False)
    def ring(r, y): return np.stack([TUBE_X + r * np.cos(th), y + 0 * th, MID_Z + r * np.sin(th)], -1)
    ys = np.r_[np.linspace(DECK, -0.76, 12), np.linspace(-0.75, -0.69, 8), np.linspace(-0.68, 1.14, 24)]
    p.grid([ring(tube_r(y), y) for y in ys] + [ring(tube_r(1.14), 1.16), ring(RIM_R + .01, 1.16), ring(RIM_R + .01, 1.21), ring(RIM_R, 1.22)], wrap_v=True)
    sleeve = [ring(RIM_R, 1.22)]
    for f in np.linspace(0, 1, 40)[1:]:
        c = ring(RIM_R, 0); c[:, 1] = 1.22 + f * (cut_y(c[:, 0]) - 1.22); sleeve.append(c)
    p.grid(sleeve, wrap_v=True)
    return p

def smooth(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t)

def shoulder():
    """Above the radiator the blanket keeps the radiator's radius over the anti-sun arc, then rolls in to the sleeve."""
    p = Part(); c = math.radians(-5); t = c + np.radians(np.linspace(-74, 74, 300)); rows = []
    W = 1 - smooth(math.radians(38), math.radians(72), np.abs(t - c))
    for y in np.r_[np.linspace(0.42, 1.05, 24), np.linspace(1.06, 1.20, 24)]:
        base = tube_r(min(y, 1.14)); A = smooth(0.42, 0.70, y) * (1 - smooth(1.08, 1.20, y))
        r = base + W * A * (radiator_r(y) - .02 - base)
        rows.append(np.stack([TUBE_X + r * np.cos(t), y + 0 * t, MID_Z + r * np.sin(t)], -1))
    p.grid(rows); return p

def aperture_part():
    p = Part(); th = np.linspace(0, 2 * np.pi, 360, endpoint=False)
    def wall(f):
        c = np.stack([TUBE_X + RIM_IN * np.cos(th), 0 * th, MID_Z + RIM_IN * np.sin(th)], -1); c[:, 1] = 1.23 + f * (cut_y(c[:, 0]) - 1.23); return c
    p.grid([wall(f) for f in np.linspace(0, 1, 30)], wrap_v=True)
    p.poly(wall(0))
    for y in (1.48, 1.555, 1.635, 1.705, 1.785, 1.865, 1.955, 2.045, 2.135, 2.225, 2.335):  # baffles on the inner wall, below the cut only
        xl = PEAK_X + (y - PEAK_Y) / SLOPE; m = (xl - .03 - TUBE_X) / RIM_IN
        a = math.acos(max(-1, min(1, m))) if abs(m) < 1 else 0
        t = np.linspace(a, 2 * np.pi - a, 160)
        p.grid([np.stack([TUBE_X + r * np.cos(t), y + 0 * t, MID_Z + r * np.sin(t)], -1) for r in (RIM_IN, RIM_IN - .035)])
    return p

def rim_part():
    p = Part(); t = np.linspace(0, 2 * np.pi, 360, endpoint=False)
    outer, inner = rim(t, RIM_R + .012), rim(t, RIM_IN)
    drop = outer - np.array([0, .045, 0]); p.grid([drop, outer, inner], wrap_v=True)
    return p

def sun_side():
    """Two centre panels and two flat flanks: the cells, then the blanket standing on them, then the fold and lip."""
    cells, foil, centre, fold, bars = Part(), Part(), Part(), Part(), Part()
    zc = FLANK_Z + FOIL
    for s in (0, 1):
        m = (lambda q: q) if s == 0 else mirror
        ap0, ap1 = (SUN_X, Y_FOOT, MID_Z), (SUN_X, Y_SHOULDER, MID_Z)
        co0, co1 = (CORNER_X, Y_FOOT, zc), (CORNER_X, Y_SHOULDER, zc)
        q = m(np.array([ap0, co0, co1, ap1])); centre.poly(q if s == 0 else q[::-1])
        panel = [(CORNER_X, -1.22)] + STAIRS + [(CORNER_X, PANEL_TOP)]
        cells.poly(m(np.array([(x, y, FLANK_Z) for x, y in panel])))
        U = [(CORNER_X, Y_SHOULDER), FOLD_B, FOLD_A, (CORNER_X, Y_FOOT), (CORNER_X, -1.22)] + STAIRS + [(CORNER_X, PANEL_TOP)]
        foil.prism(m(np.array([(x, y, FLANK_Z) for x, y in U])), m(np.array([(x, y, zc) for x, y in U])))
        A = np.array([FOLD_A[0], FOLD_A[1], zc]); B = np.array([FOLD_B[0], FOLD_B[1], zc]); C = rim(np.array(LIP_THETA))
        F = np.array(LIP_FOOT)  # the lip ends inboard of the flank corner, so the fold is two facets
        fold.poly(m(np.array([A, F, B]))); fold.poly(m(np.array([F, C, B])))
        L = F + np.outer(np.linspace(0, 1, 24), C - F); yy = L[:, 1]
        d = L[:, [0, 2]] - (TUBE_X, MID_Z); r = np.hypot(*d.T); gap = r - np.array([tube_r(y) for y in np.minimum(yy, 1.2)])
        keep = np.minimum(0.16, gap - .01); inner = L.copy()
        inner[:, 0] -= d[:, 0] / r * keep; inner[:, 2] -= d[:, 1] / r * keep
        fold.grid(m(np.stack([L, inner], 1)))
        skirt = np.array([(SUN_X, 0, MID_Z), (CORNER_X, 0, zc), (FOLD_A[0], 0, zc)])
        for a, b in ((0, 1), (1, 2)):
            foil.poly(m(np.array([skirt[a] + (0, DECK, 0), skirt[b] + (0, DECK, 0), skirt[b] + (0, Y_FOOT, 0), skirt[a] + (0, Y_FOOT, 0)])))
        for y, x1 in SIDE_BARS:  # bars between the cell strings, only as far as the cells reach
            w = .012; t = .006
            bars.prism(m(np.array([(CORNER_X, y - w, FLANK_Z), (x1, y - w, FLANK_Z), (x1, y + w, FLANK_Z), (CORNER_X, y + w, FLANK_Z)])),
                       m(np.array([(CORNER_X, y - w, FLANK_Z + t), (x1, y - w, FLANK_Z + t), (x1, y + w, FLANK_Z + t), (CORNER_X, y + w, FLANK_Z + t)])))
    for y in CENTRE_BARS:  # the same bars across the centre panels
        w = .012
        for s in (0, 1):
            m = (lambda q: q) if s == 0 else mirror
            a, b = np.array((SUN_X, y - w, MID_Z)), np.array((CORNER_X, y - w, zc)); e = np.array((0, 2 * w, 0))
            nn = np.array([-(zc - MID_Z), 0, (CORNER_X - SUN_X)]); nn = nn / np.linalg.norm(nn) * .006
            bars.prism(m(np.array([a, b, b + e, a + e])), m(np.array([a + nn, b + nn, b + e + nn, a + e + nn])))
    return cells, foil, centre, fold, bars

def gable():
    p = Part(); zc = FLANK_Z + FOIL
    th = np.linspace(LIP_THETA, CREASE_THETA, 80); th2 = np.linspace(CREASE_THETA, np.pi, 120)
    B = np.array([FOLD_B[0], Y_SHOULDER, zc]); Co = np.array([CORNER_X, Y_SHOULDER, zc]); Ap = np.array([SUN_X, Y_SHOULDER, MID_Z])
    for m in ((lambda q: q), mirror):
        p.fan(m(B), m(rim(th)))
        p.poly(m(np.array([B, rim(np.array(CREASE_THETA)), Co])))
        f = np.linspace(0, 1, 120)[:, None]
        lo = Co + f * (Ap - Co); p.grid(m(np.stack([lo + g * (rim(th2) - lo) for g in np.linspace(0, 1, 12)], 1)))
    return p

def panel_outline_y(t, ymax=0.97, shoulder=0.41, a=math.radians(48.7), b=math.radians(26)):
    t = np.abs(t); return np.where(t <= b, ymax, shoulder + (ymax - shoulder) * (a - t) / (a - b))

def radiator_r(y): return 0.854 - 0.0541 * (y + 0.665)

def radiator():
    p = Part(); a = math.radians(48.7); t = np.linspace(-a, a, 260)
    Y0 = -0.69
    def surf(off, f):
        y = Y0 + f * (panel_outline_y(t) - Y0); r = radiator_r(y) + off
        return np.stack([TUBE_X + r * np.cos(t), y, MID_Z + r * np.sin(t)], -1)
    p.grid([surf(0, f) for f in np.linspace(0, 1, 40)])
    edge = np.r_[surf(0, 0), surf(0, 1)[::-1]]; ed2 = edge.copy()
    r = np.hypot(edge[:, 0] - TUBE_X, edge[:, 2] - MID_Z); tr = np.array([tube_r(y) for y in edge[:, 1]]) + .004
    ed2[:, 0] = TUBE_X + (edge[:, 0] - TUBE_X) * tr / r; ed2[:, 2] = MID_Z + (edge[:, 2] - MID_Z) * tr / r
    p.grid(np.stack([np.r_[edge, edge[:1]], np.r_[ed2, ed2[:1]]], 1))
    s = math.radians(26); ts = np.linspace(-s, s, 120)
    def sheet(off, y0, y1, tt):
        ys = np.linspace(y0, y1, 24)
        return np.stack([np.stack([TUBE_X + (radiator_r(y) + off) * np.cos(tt), y + 0 * tt, MID_Z + (radiator_r(y) + off) * np.sin(tt)], -1) for y in ys], 0)
    q = Part(); q.grid(sheet(.006, -.46, .435, ts))
    for y in (-.40, -.25, -.10, .13, .27, .39):  # grey strips, two columns
        for lo, hi in ((-s + .01, -s + .13), (s - .13, s - .01)):
            q.grid(sheet(.009, y - .017, y + .017, np.linspace(lo, hi, 16)))
    return p, q

def hex_band(p, k, r0, y0, r1, y1):
    p.poly(np.array([hex_pt(k, r0, y0), hex_pt(k + 1, r0, y0), hex_pt(k + 1, r1, y1), hex_pt(k, r1, y1)]))

def bus_parts():
    parts = {}
    for k in range(6):
        p = Part(); y0, y1, inset, depth = -2.03, -1.46, .05, .035
        a, b = hex_pt(k, 1.205, 0), hex_pt(k + 1, 1.205, 0); n = (a + b) / 2 - (BUS_X, 0, MID_Z); n /= np.linalg.norm(n); e = (b - a) / np.linalg.norm(b - a)
        rect = lambda d, off: np.array([a + e * d + (0, y0 + d, 0) - n * off, b - e * d + (0, y0 + d, 0) - n * off, b - e * d + (0, y1 - d, 0) - n * off, a + e * d + (0, y1 - d, 0) - n * off])
        p.grid([rect(0, 0), rect(inset, 0), rect(inset + .001, depth)], wrap_v=True); p.poly(rect(inset + .001, depth))  # a framed, recessed face
        hex_band(p, k, 1.205, -2.03, 1.06, -2.17)
        parts[f'bus{k}'] = p
    deck = Part(); ring = lambda r, y: np.array([hex_pt(k, r, y) for k in range(6)])
    deck.prism(ring(1.22, -1.46), ring(1.22, DECK)); parts['deck'] = deck
    u = Part(); t = np.linspace(0, 2 * np.pi, 360, endpoint=False)
    w = t - np.round(t / (np.pi / 3)) * np.pi / 3
    h = 1.06 * math.cos(math.pi / 6) / np.cos(np.abs(np.abs(w) - math.pi / 6))  # radius of the hexagon at angle t
    rows = []
    for f in np.linspace(0, 1, 16):
        r = (1 - f) * h + f * .52; y = -2.17 + f * (-2.21 + 2.17)
        rows.append(np.stack([BUS_X + r * np.cos(t), y + 0 * t, MID_Z + r * np.sin(t)], -1))
    for r, y in ((.52, -2.22), (.46, -2.22), (.46, -2.19)):
        rows.append(np.stack([BUS_X + r * np.cos(t), y + 0 * t, MID_Z + r * np.sin(t)], -1))
    u.grid(rows, wrap_v=True); u.poly(rows[-1]); parts['under'] = u
    return parts

def extras():
    other, on1, on4, on5, on3 = Part(), Part(), Part(), Part(), Part()
    for b, g in zip(BOXES, (on5, on5, on3)):
        a = np.array([(x, -1.973, z) for x, z in b]); c = np.array([(x, -1.686, z) for x, z in b]); g.prism(a, c)
    for lo, hi in HORNS:
        lo, hi = np.array(lo), np.array(hi); n = hi - lo
        on1.grid([disc_ring(lo + f * n, n, .066 + .041 * f ** 2.2) for f in np.linspace(0, 1, 18)] + [disc_ring(hi - .03 * n, n, .09)], wrap_v=True)
        on1.poly(disc_ring(lo, n, .066))
    for c, n in WHEELS:
        c, n = np.array(c), np.array(n); n = n / np.linalg.norm(n); g = on1 if c[2] > 0 else on4
        g.grid([disc_ring(c - .065 * n, n, .13), disc_ring(c - .065 * n, n, .138), disc_ring(c + .065 * n, n, .138), disc_ring(c + .065 * n, n, .13)], wrap_v=True)
        g.poly(disc_ring(c + .065 * n, n, .13)); g.poly(disc_ring(c - .065 * n, n, .13))
    for x, z, sx in ((1.03, -.72, 1), (1.09, .40, 1), (-.93, -.72, -1), (-.93, .46, -1)):  # thruster pods under the corners
        a = np.array([(x - .1, -2.14, z - .08), (x + .1, -2.14, z - .08), (x + .1, -2.14, z + .08), (x - .1, -2.14, z + .08)])
        other.prism(a, a + (0, .1, 0))
        p0, p1 = np.array((x, -2.09, z)), np.array((x - sx * .22, -2.0, z * .9)); other.grid([disc_ring(p0 + f * (p1 - p0), p1 - p0, .03, 24) for f in (0, 1)], wrap_v=True)  # bracket up into the bus
        other.grid([disc_ring((x + sx * .06, y, z), (0, 1, 0), r) for y, r in ((-2.13, .02), (-2.20, .022), (-2.25, .04))], wrap_v=True)  # the nozzle points down (PIA11733)
    dish = Part(); c = np.array([DISH_C[0], DISH_C[1], 0.0]); t = np.linspace(0, 2 * np.pi, 200, endpoint=False)
    rows = []
    for f in np.linspace(0, 1, 40)[1:]:
        r = DISH_R * f; z = DISH_APEX + (DISH_Z - DISH_APEX) * f ** 2
        rows.append(np.stack([c[0] + r * np.cos(t), c[1] + r * np.sin(t), z + 0 * t], -1))
    rows.append(rows[-1] + (0, 0, .02)); dish.grid(rows, wrap_v=True); dish.fan((c[0], c[1], DISH_APEX), np.r_[rows[0], rows[0][:1]])
    back = Part(); ax = (0, 0, 1)
    back.grid([disc_ring((c[0], c[1], z), ax, r, 120) for z, r in ((-1.2, .425), (-1.05, .40), (-.84, .36))], wrap_v=True)
    for a in (math.radians(90), math.radians(210), math.radians(330)):  # three legs from the dish edge to the feed
        p0 = np.array([c[0] + .36 * math.cos(a), c[1] + .36 * math.sin(a), -1.22]); p1 = np.array([c[0], c[1], FEED_Z])
        n = p1 - p0; dish.grid([disc_ring(p0 + f * n, n, .012, 16) for f in (0, 1)], wrap_v=True)
    dish.grid([disc_ring((c[0], c[1], z), ax, r, 32) for z, r in ((-1.13, .02), (-1.37, .02), (-1.41, .035), (-1.48, .04))], wrap_v=True)
    return other, dish, back, on1, on3, on4, on5

def build():
    """Every part, named by its group in the measurement pass."""
    objs = []
    cells, foil, centre, fold, bars = sun_side(); panel, sheet_ = radiator()
    objs += [('tube', 'tube', tube_part()), ('shoulder', 'tube', shoulder()), ('aperture', 'other', aperture_part()), ('rim', 'rim', rim_part()), ('cells', 'cells', cells), ('foil', 'shroud', foil), ('centre', 'centre', centre), ('fold', 'fold', fold), ('bars', 'cells', bars),
             ('gable', 'top', gable()), ('radiator', 'radiator', panel), ('sheet', 'sheet', sheet_)]
    for k, p in bus_parts().items(): objs.append((k, k if k.startswith('bus') else ('under' if k == 'under' else 'other'), p))
    other, dish, back, on1, on3, on4, on5 = extras()
    objs += [('pods', 'other', other), ('dish', 'dish', dish), ('dishback', 'dback', back), ('on1', 'on1', on1), ('on3', 'on3', on3), ('on4', 'on4', on4), ('on5', 'on5', on5)]
    return objs

def to_scene(v): return SCALE * np.stack([v[..., 0], -v[..., 2], v[..., 1]], -1)

def make_mesh(name, part, mat):
    v = to_scene(np.vstack(part.v)); m = bpy.data.meshes.new(name); m.from_pydata(v.tolist(), [], part.f); m.update(); m.validate()
    b = bmesh.new(); b.from_mesh(m); bmesh.ops.remove_doubles(b, verts=b.verts, dist=1e-5); bmesh.ops.recalc_face_normals(b, faces=b.faces); b.to_mesh(m); b.free()
    m.shade_smooth(); m.set_sharp_from_angle(angle=math.radians(25))
    o = bpy.data.objects.new(name, m); bpy.context.collection.objects.link(o); m.materials.append(mat); return o

def device(sc, spp, adaptive):
    sc.render.engine = 'CYCLES'; sc.cycles.samples = spp; sc.cycles.device = 'CPU'
    sc.cycles.use_adaptive_sampling = adaptive; sc.cycles.adaptive_threshold = .02
    if os.environ.get('CYCLES_DEVICE') == 'GPU':
        pr = bpy.context.preferences.addons['cycles'].preferences
        pr.compute_device_type = 'CUDA'; pr.get_devices()
        for d in pr.devices: d.use = d.type == 'CUDA'
        sc.cycles.device = 'GPU'; sc.cycles.denoising_use_gpu = True
    print('devices', [d.name for d in bpy.context.preferences.addons['cycles'].preferences.devices if d.use], flush=True)


def set_camera(sc, c, width):
    d = bpy.data.cameras.new('cam'); o = bpy.data.objects.new('cam', d); bpy.context.collection.objects.link(o); sc.camera = o
    W, H = c['size']; sc.render.resolution_x = width; sc.render.resolution_y = round(width * H / W)
    o.matrix_world = mathutils.Matrix(np.array(c['matrix'], float).tolist())
    d.sensor_fit = 'HORIZONTAL'; d.sensor_width = 36; d.lens = c['f_px'] / W * 36
    d.shift_x = -(c['cx'] - W / 2) / W; d.shift_y = (c['cy'] - H / 2) / W
    d.clip_start = .05; d.clip_end = 1000

def clay(sc, cam):
    world = bpy.data.worlds.new('w'); world.use_nodes = True; sc.world = world
    world.node_tree.nodes['Background'].inputs[0].default_value = (.12, .12, .13, 1); world.node_tree.nodes['Background'].inputs[1].default_value = 1
    m = bpy.data.materials.new('clay'); m.use_nodes = True; b = m.node_tree.nodes['Principled BSDF']
    b.inputs['Base Color'].default_value = (.5, .5, .5, 1); b.inputs['Roughness'].default_value = .55
    l = bpy.data.lights.new('lamp', 'AREA'); l.size = 7; l.energy = 1400
    o = bpy.data.objects.new('lamp', l); bpy.context.collection.objects.link(o)
    f = -np.array(cam.matrix_world.to_3x3().col[2]); r = np.array(cam.matrix_world.to_3x3().col[0]); u = np.array(cam.matrix_world.to_3x3().col[1])
    pos = -f * 9 + r * 5.5 + u * 5 + np.array((0, 0, 1.0))
    o.location = pos.tolist(); o.rotation_euler = mathutils.Vector((-pos + np.array((0, 0, 0.5))).tolist()).to_track_quat('-Z', 'Y').to_euler()
    return m

def smoothstep(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t)

def room(cam, w=2048, h=1024):
    """The environment the film reflects, laid out around the camera like the room of PIA11733: a warm lit wall on the right, a
    cold dim hall on the left, a pale ceiling, a dark floor, and dark gaps between them so the film shows sweeps and deep darks."""
    M = np.array(cam.matrix_world.to_3x3()); right, back = M[:, 0], M[:, 2]
    lon = (np.arange(w) + .5) / w * 2 * np.pi - np.pi; lat = np.pi / 2 - (np.arange(h) + .5) / h * np.pi
    lon, lat = np.meshgrid(lon, lat)
    d = np.stack([np.cos(lat) * np.sin(lon), -np.cos(lat) * np.cos(lon), np.sin(lat)], -1)  # the mapping of a Blender world image, with lon 0 along -Y
    az = np.degrees(np.arctan2(d @ right, d @ back)); el = np.degrees(np.arcsin(np.clip(d @ np.array((0, 0, 1.)), -1, 1)))
    def panel(a0, a1, e0, e1, soft=6): return smoothstep(a0 - soft, a0 + soft, az) * (1 - smoothstep(a1 - soft, a1 + soft, az)) * smoothstep(e0 - soft, e0 + soft, el) * (1 - smoothstep(e1 - soft, e1 + soft, el))
    img = np.zeros((h, w, 3)) + np.array(ROOM['ambient'])
    keep = os.environ.get('ROOM_KEEP')  # for tracing a reflection to its source
    for i, (a0, a1, e0, e1, soft, gain, col) in enumerate(ROOM['panels']):
        if keep is not None and str(i) not in keep.split(','): continue
        img += panel(a0, a1, e0, e1, soft)[..., None] * gain * np.array(col)
    for a0, a1, e, gain in ROOM['bars']:  # thin bright bars, like the scaffold on the lit wall
        img += panel(a0, a1, e - 1.2, e + 1.2, 1.0)[..., None] * gain * np.array((1, .62, .32))
    return img

# Where each part looks, read from a probe render (reflection direction as colour): flank az 97 to 102, el -15 to 26; silver bus face
# az 96, el -34 to 8; fold facet az 4 to 113, el 15 to 50; barrel az -96 to 25, el -12 to 31.
ROOM = {'ambient': (.10, .065, .04),
        'panels': [(14, 70, -34, 34, 24, 1.2, (1, .68, .38)),        # the lit wall as one soft glow, general light on the barrel
                   (80, 120, -10, 32, 7, 2.6, (1, .7, .42)),         # the flank's card covers where the flank looks: one broad sweep, only the steepest creases turn away to dark
                   (86, 112, -44, -14, 4, 1.5, (.92, .95, 1)),       # the silver face's card, cool and bright
                   (-54, -36, 0, 66, 9, 1.25, (1, .86, .66)),        # sources behind the camera
                   (8, 26, 26, 66, 9, 1.75, (1, .86, .66)),
                   (-130, -55, -12, 38, 16, .12, (.5, .42, .75)),    # the cold hall, left
                   (-180, 180, 62, 90, 12, .28, (1, .84, .7)),       # ceiling
                   (-180, 180, -90, -30, 14, .10, (1, .75, .5)),     # floor
                   (-11, -4, -14, 36, 2, 7, (1, .82, .6)),           # a tall narrow lamp: one vertical highlight down the barrel
                   (112, 122, 4, 16, 2.5, 12, (1, .72, .42))],       # a small hot lamp, so a few facets clip; one at az 66 to 80 lit the fold facet as one long streak (found with ROOM_KEEP)
        'bars': [(45, 118, 15, .5)]}

def world_room(sc, cam):
    img = room(cam); h, w = img.shape[:2]
    im = bpy.data.images.new('room', w, h, float_buffer=True); im.colorspace_settings.name = 'Linear Rec.709'
    im.pixels.foreach_set(np.dstack([img, np.ones((h, w))])[::-1].astype(np.float32).ravel()); im.pack()
    wd = bpy.data.worlds.new('room'); wd.use_nodes = True; sc.world = wd; n = wd.node_tree.nodes
    t = n.new('ShaderNodeTexEnvironment'); t.image = im; t.interpolation = 'Linear'
    wd.node_tree.links.new(t.outputs[0], n['Background'].inputs[0])

def face_ang(k):
    """Direction along bus face k, in the scene."""
    a = math.radians(60 * k + 30); return math.atan2(-math.cos(a), -math.sin(a))

def foil(name, sheets=(), gain=.75, base=None, rough=None, fine=0.0):
    """Metal film. Sheets only ever reach the normal, so the outline cannot change. A sheet is a name, or a name and a direction."""
    m = bpy.data.materials.new(name); m.use_nodes = True; n = m.node_tree.nodes; L = m.node_tree.links; b = n['Principled BSDF']
    b.inputs['Base Color'].default_value = (*(base or COPPER), 1); b.inputs['Metallic'].default_value = 1; b.inputs['Roughness'].default_value = FILM_ROUGH if rough is None else rough
    out = None
    for sheet in sheets:
        h = film_height(m, *sheet) if isinstance(sheet, tuple) else film_height(m, sheet)
        if out is None: out = h
        else:
            a = n.new('ShaderNodeMath'); a.operation = 'ADD'; L.new(out, a.inputs[0]); L.new(h, a.inputs[1]); out = a.outputs[0]
    if fine:
        c = crinkle(m, fine / gain)
        if out is None: out = c
        else:
            a = n.new('ShaderNodeMath'); a.operation = 'ADD'; L.new(out, a.inputs[0]); L.new(c, a.inputs[1]); out = a.outputs[0]
    if out is not None:
        g = n.new('ShaderNodeMath'); g.operation = 'MULTIPLY'; g.inputs[1].default_value = gain; L.new(out, g.inputs[0])
        bp = n.new('ShaderNodeBump'); bp.inputs['Strength'].default_value = 1; bp.inputs['Distance'].default_value = 1; L.new(g.outputs[0], bp.inputs['Height']); L.new(bp.outputs[0], b.inputs['Normal'])
    return m

def plain(col=.09):
    m = bpy.data.materials.new('plain'); m.use_nodes = True; b = m.node_tree.nodes['Principled BSDF']; b.inputs['Base Color'].default_value = (col, col, col, 1); b.inputs['Roughness'].default_value = .6; return m

FINE = .0008; SILVER = (.93, .94, .96); CELL_PITCH = .047; COPPER = (.92, .42, .05); FILM_ROUGH = .09; EXPOSURE = -1.85
# Height maps from the film simulation, in unrolled coordinates: width and height of the sheet in metres, and where its corner lies.
SHEET_MAPS = {'barrel': (4.6, 2.7, -1.40), 'shoulder': (4.6, 1.5, 0.85), 'flank': (2.4, 4.0, -1.5), 'fold': (2.4, 4.0, -1.5), 'bus': (2.6, 1.0, -2.1), 'silver': (2.6, 1.0, -2.1)}
FILM_DIR = '_local/renders/kepler0/film/sheets'

def to_image(name, H):
    im = bpy.data.images.new(name, H.shape[1], H.shape[0], float_buffer=True); im.colorspace_settings.name = 'Non-Color'
    im.pixels.foreach_set(np.dstack([H, H, H, np.ones_like(H)]).astype(np.float32).ravel()); im.pack(); return im

def film_height(m, sheet, ang=None):
    """Height in metres at a surface point, read from a simulated sheet through its unrolled coordinates; nothing outside the sheet."""
    H = np.load(f'{FILM_DIR}/{sheet}.npy'); W, H_, z0 = SHEET_MAPS[sheet]
    n = m.node_tree.nodes; L = m.node_tree.links; co = n.new('ShaderNodeTexCoord'); sp = n.new('ShaderNodeSeparateXYZ'); L.new(co.outputs['Object'], sp.inputs[0])
    def op(kind_, a, b=None):
        q = n.new('ShaderNodeMath'); q.operation = kind_
        for i, v in enumerate((a, b)):
            if v is None: continue
            if isinstance(v, (int, float)): q.inputs[i].default_value = v
            else: L.new(v, q.inputs[i])
        return q.outputs[0]
    x, y, z = sp.outputs[0], sp.outputs[1], sp.outputs[2]
    if sheet in ('barrel', 'shoulder'):
        u = op('ADD', op('DIVIDE', op('ARCTAN2', op('SUBTRACT', y, -MID_Z * SCALE), op('SUBTRACT', x, TUBE_X * SCALE)), 2 * math.pi), .5)  # the seam of the sheet lies on the sun side, under the shroud
    elif sheet in ('flank', 'fold'):
        u = op('DIVIDE', op('ADD', x, 1.2), W)
    else:  # along a bus face, at angle ang in the scene
        c, t = math.cos(ang), math.sin(ang)
        u = op('DIVIDE', op('ADD', op('ADD', op('MULTIPLY', x, c), op('MULTIPLY', y, t)), 1.3), W)
    v = op('DIVIDE', op('SUBTRACT', z, z0), H_)
    cb = n.new('ShaderNodeCombineXYZ'); L.new(u, cb.inputs[0]); L.new(v, cb.inputs[1])
    if sheet == 'flank':  # the tape along the fold holds the film flat: next to it the simulated slope tipped reflections into the craft, a hard black band
        yy, xx = (np.arange(H.shape[0]) + .5) * H_ / H.shape[0], (np.arange(H.shape[1]) + .5) * W / H.shape[1]; X, Y = np.meshgrid(xx, yy)
        a, b = np.array((FOLD_A[0] * SCALE + 1.2, FOLD_A[1] * SCALE - z0)), np.array((FOLD_B[0] * SCALE + 1.2, FOLD_B[1] * SCALE - z0)); d = b - a
        t = np.clip(((X - a[0]) * d[0] + (Y - a[1]) * d[1]) / (d @ d), 0, 1); dist = np.hypot(X - a[0] - t * d[0], Y - a[1] - t * d[1])
        H = (H * smoothstep(.02, .14, dist)).astype(np.float32)
    tx = n.new('ShaderNodeTexImage'); tx.image = to_image(f'film {sheet}', H); tx.interpolation = 'Linear'; tx.extension = 'CLIP'; L.new(cb.outputs[0], tx.inputs[0])
    return tx.outputs[0]

def crinkle(m, amp):
    """Fine crinkle of thin film, a few millimetres to a centimetre: ridges along the edges of two scales of Voronoi cells, height in metres."""
    n = m.node_tree.nodes; L = m.node_tree.links; co = n.new('ShaderNodeTexCoord'); out = None
    for scale, a in ((55, amp), (140, amp * .35)):
        v = n.new('ShaderNodeTexVoronoi'); v.feature = 'DISTANCE_TO_EDGE'; v.inputs['Scale'].default_value = scale; L.new(co.outputs['Object'], v.inputs['Vector'])
        g = n.new('ShaderNodeMath'); g.operation = 'MULTIPLY'; g.inputs[1].default_value = a; L.new(v.outputs['Distance'], g.inputs[0])
        if out is None: out = g.outputs[0]
        else:
            q = n.new('ShaderNodeMath'); q.operation = 'ADD'; L.new(out, q.inputs[0]); L.new(g.outputs[0], q.inputs[1]); out = q.outputs[0]
    return out

def film_materials(folds):
    """Which objects carry the copper film, in the view of PIA11733: all of the shroud and barrel and the anti-sun bus faces."""
    use = (lambda *k: k) if folds else (lambda *k: ())
    tube, flank = foil('film tube', use('barrel', 'shoulder')), foil('film flank', use('flank'), .40, fine=FINE if folds else 0)  # the flank hangs in tension: calmer than the barrel in the photograph
    fold = foil('film fold', use('fold'), .60, fine=FINE if folds else 0)  # seen at a grazing angle: more would turn reflections below the surface
    return {'tube': tube, 'shoulder': tube, 'radiator': tube, 'foil': flank, 'fold': fold, 'gable': flank, 'bus0': foil('film bus0', use(('bus', face_ang(0)))), 'bus5': foil('film bus5', use(('bus', face_ang(5))))}

def diffuse(name, col, rough=.5):
    m = bpy.data.materials.new(name); m.use_nodes = True; b = m.node_tree.nodes['Principled BSDF']; b.inputs['Base Color'].default_value = (*col, 1); b.inputs['Roughness'].default_value = rough; return m

def cell_tile(h=168):
    """One solar cell, COL_P by ROW_P: near black with a cool tint, framed by a light grey gap 5.5 % of the row pitch wide."""
    w = round(h * COL_P / ROW_P); t = np.tile(np.array((.0035, .0035, .007)), (h, w, 1)); g = max(1, round(.0275 * h))
    t[:g] = t[-g:] = (.42, .42, .43); t[:, :g] = t[:, -g:] = (.42, .42, .43)
    return t

def cells(name, axes):
    """Cells on a flat panel: axes are the two scene coordinates that run along it, across then up. A texture, so the panel stays one flat face.
    The grid origin puts the stepped edge as near cell boundaries as one grid allows."""
    m = bpy.data.materials.new(name); m.use_nodes = True; n = m.node_tree.nodes; L = m.node_tree.links; b = n['Principled BSDF']
    T = cell_tile(); im = bpy.data.images.new('cell ' + name, T.shape[1], T.shape[0], float_buffer=True); im.colorspace_settings.name = 'Linear Rec.709'
    im.pixels.foreach_set(np.dstack([T, np.ones(T.shape[:2])]).astype(np.float32).ravel()); im.pack()
    co = n.new('ShaderNodeTexCoord'); sp = n.new('ShaderNodeSeparateXYZ'); L.new(co.outputs['Object'], sp.inputs[0]); cb = n.new('ShaderNodeCombineXYZ'); L.new(sp.outputs[axes[0]], cb.inputs[0]); L.new(sp.outputs[axes[1]], cb.inputs[1])
    mp = n.new('ShaderNodeMapping'); mp.inputs['Location'].default_value = (-GRID_X0 * SCALE if axes[0] == 0 else 0, -GRID_Y0 * SCALE, 0); L.new(cb.outputs[0], mp.inputs[0])
    mp.vector_type = 'POINT'
    sc = n.new('ShaderNodeVectorMath'); sc.operation = 'MULTIPLY'; sc.inputs[1].default_value = (1 / (COL_P * SCALE), 1 / (ROW_P * SCALE), 1); L.new(mp.outputs[0], sc.inputs[0])
    tx = n.new('ShaderNodeTexImage'); tx.image = im; tx.interpolation = 'Closest'; L.new(sc.outputs[0], tx.inputs[0]); L.new(tx.outputs[0], b.inputs['Base Color'])
    b.inputs['Roughness'].default_value = .07; b.inputs['Specular IOR Level'].default_value = .06  # cover glass: glossy, but it gives back only a faint reflection of the room
    return m

def all_materials(folds):
    """Every object, from what the flight photographs show."""
    M = film_materials(folds); use = (lambda *k: k) if folds else (lambda *k: ())
    silver = lambda k: foil(f'silver {k}', use(('silver', face_ang(k))), .9, SILVER, .07); plainsilver = foil('silver plain', (), .9, SILVER, .22); satin = foil('satin', (), .9, (.72, .72, .73), .38); white = diffuse('white', (.86, .85, .82), .55); black = diffuse('black', (.012, .012, .014), .35)
    M.update({f'bus{k}': silver(k) for k in (1, 2, 3, 4)})
    M.update({'cells': cells('cells side', (0, 2)), 'centre': cells('cells centre', (1, 2)), 'bars': diffuse('seam', (.30, .30, .31), .5),  # where panels join: no bright bar, a seam the grey of the cell gaps
               'sheet': white, 'dish': white, 'dishback': white, 'on3': white, 'on5': white,
              'on1': satin, 'on4': plainsilver, 'deck': plainsilver, 'under': plainsilver, 'rim': black, 'aperture': black, 'pods': diffuse('pods', (.12, .1, .08), .4)})
    return M

def flat(col):
    m = bpy.data.materials.new('id'); m.use_nodes = True; n = m.node_tree.nodes; n.clear()
    e = n.new('ShaderNodeEmission'); e.inputs[0].default_value = (*col, 1); o = n.new('ShaderNodeOutputMaterial'); m.node_tree.links.new(e.outputs[0], o.inputs[0]); return m

def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--view', default='all'); ap.add_argument('--out', required=True)
    ap.add_argument('--samples', type=int, default=48); ap.add_argument('--width', type=int, default=900); ap.add_argument('--ids', action='store_true'); ap.add_argument('--cams', required=True); ap.add_argument('--stage', default='clay', choices=['clay', 'film', 'full']); ap.add_argument('--folds', action='store_true')
    ap.add_argument('--turn', type=int, default=0, help='frames for one full turn about the tube axis; renders the sequence f_NNNN.png in one process')
    ap.add_argument('--step', type=int, default=1); ap.add_argument('--border', default='', help='x0,x1,y0,y1 fractions of the frame to render')
    A = ap.parse_args(sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else sys.argv[1:])
    os.makedirs(A.out, exist_ok=True); CAMS = json.load(open(A.cams))
    views = list(CAMS) if A.view == 'all' else A.view.split(',')
    for v in views:
        for mode in (['clay', 'ids'] if A.ids else ['clay']):
            bpy.ops.wm.read_factory_settings(use_empty=True)
            sc = bpy.context.scene; set_camera(sc, CAMS[v], A.width); device(sc, A.samples if mode == 'clay' else 1, mode == 'clay')
            sc.render.film_transparent = True; sc.render.image_settings.file_format = 'PNG'; sc.render.image_settings.color_mode = 'RGBA'
            film = {}
            if mode == 'clay':
                sc.cycles.use_denoising = True; sc.cycles.denoiser = 'OPENIMAGEDENOISE'
                if A.stage == 'clay':
                    mat = clay(sc, sc.camera)
                else:
                    world_room(sc, sc.camera); mat = plain(); film = (film_materials if A.stage == 'film' else all_materials)(A.folds); sc.view_settings.view_transform = 'Standard'; sc.view_settings.exposure = EXPOSURE; sc.cycles.max_bounces = 6
            else:
                sc.cycles.use_denoising = False; sc.cycles.filter_width = .01; sc.view_settings.view_transform = 'Raw'; sc.cycles.max_bounces = 0
            for name, group, part in build():
                o = make_mesh(name, part, film.get(name, mat) if mode == 'clay' else flat(GROUPS[group]))
                if mode == 'clay' and A.stage == 'full' and name == 'sheet':  # the grey strips stand a little prouder than the white sheet
                    o.data.materials.append(diffuse('strip', (.32, .32, .33), .5)); me = o.data; co = np.array([q.co for q in me.vertices]) / SCALE
                    for fc in me.polygons:
                        p = co[list(fc.vertices)]; r = np.hypot(p[:, 0] - TUBE_X, p[:, 1] + MID_Z).mean(); fc.material_index = int(r > radiator_r(p[:, 2].mean()) + .0075)
            if A.border:
                b_ = [float(q) for q in A.border.split(',')]; sc.render.use_border = True; sc.render.use_crop_to_border = False
                sc.render.border_min_x, sc.render.border_max_x, sc.render.border_min_y, sc.render.border_max_y = b_
            if A.turn:  # the craft turns once about its tube axis inside the fixed room, so its reflections move as they would
                piv = bpy.data.objects.new('turn', None); bpy.context.collection.objects.link(piv); piv.location = (TUBE_X * SCALE, -MID_Z * SCALE, 0)
                bpy.context.view_layer.update()  # the pivot's world matrix must be current before the meshes take it as parent
                for o_ in [o_ for o_ in sc.objects if o_.type == 'MESH']:
                    o_.parent = piv; o_.matrix_parent_inverse = piv.matrix_world.inverted()
                for fr, ang in ((0, 0.0), (A.turn, 2 * math.pi)):
                    piv.rotation_euler[2] = ang; piv.keyframe_insert('rotation_euler', index=2, frame=fr)
                for fc in piv.animation_data.action.fcurves:
                    for kp in fc.keyframe_points: kp.interpolation = 'LINEAR'
                sc.frame_start, sc.frame_end, sc.frame_step = 0, A.turn - 1, A.step; sc.render.fps = 30
                sc.render.filepath = os.path.abspath(f'{A.out}/{v}_'); sc.render.use_overwrite = False
                bpy.ops.render.render(animation=True); print('wrote', A.out, flush=True); continue
            sc.render.filepath = os.path.abspath(f'{A.out}/{v}{"" if mode == "clay" else "_ids"}.png')
            bpy.ops.render.render(write_still=True); print('wrote', sc.render.filepath, flush=True)

if __name__ == '__main__':
    main()
