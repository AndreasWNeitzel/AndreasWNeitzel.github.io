"""Sky geometry shared by prep.py: ICRS to Galactic, and the Mollweide projection (l = 0 at the centre, l increasing to
the left, north up) onto an ellipse of width w and height w / 2 whose top left corner is at (x0, y0) in pixels."""
import numpy as np
# ICRS to Galactic rotation (Hipparcos definition, as in astropy)
R = np.array([[-0.0548755604162154, -0.8734370902348850, -0.4838350155487132],
              [+0.4941094278755837, -0.4448296299600112, +0.7469822444972189],
              [-0.8676661490190047, -0.1980763734312015, +0.4559837761750669]])
def icrs_to_gal(ra, dec):
    ra = np.radians(np.asarray(ra, np.float64)); dec = np.radians(np.asarray(dec, np.float64))
    v = np.stack([np.cos(dec) * np.cos(ra), np.cos(dec) * np.sin(ra), np.sin(dec)])
    g = R @ v
    return np.degrees(np.arctan2(g[1], g[0])) % 360.0, np.degrees(np.arcsin(np.clip(g[2], -1, 1)))
def mollweide(l, b, w, x0=0.0, y0=0.0):
    """Pixel coordinates (x, y) of Galactic (l, b) in degrees."""
    lam = np.radians(((np.asarray(l, np.float64) + 180.0) % 360.0) - 180.0)    # -pi..pi, 0 at the centre
    phi = np.radians(np.asarray(b, np.float64))
    th = phi.copy()
    for _ in range(30):                                                       # 2 th + sin 2 th = pi sin phi
        f = 2 * th + np.sin(2 * th) - np.pi * np.sin(phi); d = 2 + 2 * np.cos(2 * th)
        th = th - np.where(d > 1e-9, f / np.maximum(d, 1e-9), 0.0)
    X = (2 * np.sqrt(2) / np.pi) * lam * np.cos(th); Y = np.sqrt(2) * np.sin(th)  # X in [-2 sqrt2, 2 sqrt2], Y in [-sqrt2, sqrt2]
    s = w / (4 * np.sqrt(2))
    return x0 + w / 2 - X * s, y0 + w / 4 - Y * s                             # minus X: l grows to the left
def inside(x, y, w, x0=0.0, y0=0.0):
    a = w / 2; b = w / 4
    return ((x - x0 - a) / a) ** 2 + ((y - y0 - b) / b) ** 2 <= 1.0
