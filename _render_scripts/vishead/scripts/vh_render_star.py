"""Stage 5 of the Visualisations header: the segment-2 star, open from the first frame and without the push-in, so its
framing equals stages 3 and 4. Runs figures/heroes/blender_star_cutaway.py unchanged on disk, with three constants
replaced in memory:

    OPEN0, OPEN1 = 100, 150  ->  -60, -10     (the cut is fully open at frame 0)
    PUSH = 0.05              ->  0.0          (fixed lens: the camera of vh_geom)

Usage (same arguments as the segment script):
    python vh_render_star.py frames OUT 0 144      the 4.8 s the film needs (develop, render hold, close)
    python vh_render_star.py still OUT 0 72        two check stills
"""
import os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, 'blender_star_cutaway.py')                      # a job folder carries its own copy
if not os.path.exists(SRC):
    SRC = os.path.normpath(os.path.join(HERE, '..', '..', '..', '..', 'figures', 'heroes', 'blender_star_cutaway.py'))
SRC = os.environ.get('STAR_SCRIPT', SRC)
PATCH = [('OPEN0, OPEN1 = 100, 150', 'OPEN0, OPEN1 = -60, -10'), ('PUSH = 0.05 ', 'PUSH = 0.0  ')]

code = open(SRC).read()
for a, b in PATCH:
    if code.count(a) != 1: sys.exit(f'patch target not found exactly once: {a!r}')
    code = code.replace(a, b)
sys.argv = [SRC] + sys.argv[1:]
g = {'__name__': '__main__', '__file__': SRC}
exec(compile(code, SRC, 'exec'), g)
