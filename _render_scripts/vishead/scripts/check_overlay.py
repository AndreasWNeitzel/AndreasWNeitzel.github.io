"""Overlay the projected cut and layers on the rendered still, to confirm the shared camera."""
import math, sys, numpy as np
from PIL import Image, ImageDraw
from vh_geom import *
f = 230; u = f / 359; zoom = 1 + 0.05 * (u * u * (3 - 2 * u))
im = Image.open(sys.argv[1]).convert('RGB'); d = ImageDraw.Draw(im)
t = np.linspace(0, math.pi / 2, 200)
for rho, col in ((1.0, (0, 255, 255)), (R_CZ, (0, 255, 0)), (R_CORE, (255, 0, 255))):
    for face in FACES:
        p, _ = project(face_pt(face, rho, t), zoom); d.line([tuple(q) for q in p], fill=col, width=1)
a = np.linspace(0, 2 * math.pi, 400); p, _ = project(disc(1.0026, a), zoom); d.line([tuple(q) for q in p], fill=(255, 255, 0), width=1)
im.save(sys.argv[2])
