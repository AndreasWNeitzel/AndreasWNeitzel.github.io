"""The Earth seen from space, as one SVG path, for the scale drawing beside the white dwarf in Stellar Explorer.

Land outlines from Natural Earth 1:110m (public domain) as kept in assets/data/map/countries-110m.json, in an
orthographic projection centred on 12 W, 30 N, radius 200. What lies behind the horizon is moved onto it, so that a
continent cut by the horizon stays closed.

    python3 figures/stellar-explorer/earth_outline.py > stellar-explorer/land.js
"""

import json
import math
from pathlib import Path

LON, LAT, R = math.radians(-12), math.radians(30), 200
world = json.loads((Path(__file__).resolve().parents[2] / "assets/data/map/countries-110m.json").read_text())
scale, shift = world["transform"]["scale"], world["transform"]["translate"]


def arc(k):
    x = y = 0
    points = []
    for dx, dy in world["arcs"][~k if k < 0 else k]:
        x, y = x + dx, y + dy
        points.append((x * scale[0] + shift[0], y * scale[1] + shift[1]))
    return points[::-1] if k < 0 else points


def ring(arcs):
    points = []
    for k in arcs:
        points += arc(k)[1 if points else 0 :]
    return points


def project(lon, lat):
    a, b = math.radians(lon) - LON, math.radians(lat)
    x = math.cos(b) * math.sin(a)
    y = math.cos(LAT) * math.sin(b) - math.sin(LAT) * math.cos(b) * math.cos(a)
    seen = math.sin(LAT) * math.sin(b) + math.cos(LAT) * math.cos(b) * math.cos(a) >= 0
    if not seen:
        d = math.hypot(x, y) or 1
        x, y = x / d, y / d
    return x * R, -y * R, seen


def dense(points):
    out = []
    for (x0, y0), (x1, y1) in zip(points, points[1:]):
        x1 -= 360 * round((x1 - x0) / 360)  # across the date line by the short way
        n = max(1, math.ceil(max(abs(x1 - x0), abs(y1 - y0)) / 3))
        out += [(x0 + (x1 - x0) * k / n, y0 + (y1 - y0) * k / n) for k in range(n)]
    return out + [points[-1]]


def thin(points, tolerance):
    """Douglas and Peucker: only the points that shape the outline."""
    if len(points) < 3:
        return points
    (x0, y0), (x1, y1) = points[0], points[-1]
    d = math.hypot(x1 - x0, y1 - y0)
    far, at = 0.0, 0
    for k, (x, y) in enumerate(points[1:-1], 1):
        q = abs((x - x0) * (y1 - y0) - (y - y0) * (x1 - x0)) / d if d else math.hypot(x - x0, y - y0)
        if q > far:
            far, at = q, k
    if far <= tolerance:
        return [points[0], points[-1]]
    return thin(points[: at + 1], tolerance)[:-1] + thin(points[at:], tolerance)


land = world["objects"]["land"]
shapes = []
for g in land.get("geometries", [land]):
    shapes += g["arcs"] if g["type"] == "MultiPolygon" else [g["arcs"]]
path = ""
for polygon in shapes:
    for arcs in polygon:
        flat = [project(*p) for p in dense(ring(arcs))]
        if not any(p[2] for p in flat):
            continue
        line = [(x, y) for x, y, _ in flat]
        middle = len(line) // 2
        line = thin(line[: middle + 1], 0.7)[:-1] + thin(line[middle:], 0.7)
        area = sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(line, line[1:] + line[:1])) / 2
        if abs(area) < 14:
            continue
        x0, y0 = round(line[0][0]), round(line[0][1])
        path += f"M{x0} {y0}"
        for x, y in line[1:-1]:
            x, y = round(x), round(y)
            if (x, y) != (x0, y0):
                path += f"l{x - x0} {y - y0}".replace(" -", "-")
                x0, y0 = x, y
        path += "z"
print(
    "// Land on the Earth seen from above 12 W, 30 N, radius 200: Natural Earth 1:110m (public domain), made by figures/stellar-explorer/earth_outline.py"
)
print(f'window.SELAND = "{path}";')
