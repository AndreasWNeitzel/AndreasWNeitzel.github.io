# Job 502-seg4-v2: research header segment 4, "Galactic Archaeology", shake fix and TESS map

Pending approval: nothing is installed until Andreas approves.

Supersedes 501. Two changes: each frame is now one float affine map from a fixed reduced canvas (scale, push-in and
slide together), so the map no longer steps a pixel at a time; and a fourth map, the TESS red giants of Hon et al.
2021 (158,505 stars, colour from nu_max), sits after L_z. 510 frames, 17.0 s.

2D compositing in numpy and Pillow; no GPU, no Blender. About 0.5 to 2 s a frame per CPU process.

From a local copy of this folder:

    uv run --python 3.12 --with numpy --with pillow python seg4.py range out/frames 0 510 --third lz --alpha alpha > out/frames.log 2>&1

The range command skips frames already written, so it can be split across processes (for example 0 128, 128 255,
255 383, 383 510) or resumed.

Inputs: seg4.py, layers/ (base, mh, alpha, lz, numax PNGs and layers.json), tracks.json (overlay data; not needed to
render), PLAN.md.

Return to results\502-seg4-v2\:
- frames.zip with f_0000.png to f_0509.png (1920 x 1080 RGB)
- frames.log
- RESULT.md: machine, time per frame, any warnings
- SHA256SUMS
