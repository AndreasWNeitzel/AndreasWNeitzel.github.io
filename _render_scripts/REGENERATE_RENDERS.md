# Render regeneration scripts

Copies of the scripts that regenerate the site's films, kept here because the working folder `_local/renders` is not tracked.
Paths below are relative to `_local/renders` (this folder mirrors that layout). Frames, textures and data inputs are not
copied; they stay in `_local/renders` and are listed under "Inputs not copied". In `plates/gl/comp.py` set `I` to the
reference-image folder before running.

## Inputs not copied (over 1 MB or binary; they stay in _local/renders)
- `header/seg4/data` (573 MB), `header/seg4/layers` (36 MB), `header/seg4/job502/layers` (23 MB)
- `header/turntables/*` (about 1.8 GB), `carousel/{gaia,plato,ariel,kepler}` and `carousel/tex`
- `kepler0/site/loop2/kepler`, `missions2` textures and models, `hall2/loop/frames`, `softhead/tex/janus`
- `header/seg1/*.ttf` (the site fonts), the segment-3 member list `m13.npz` (in render job 406b)

---

# Regenerating the website renders

Written 2026-11-18 during the laptop disk emergency. Read-only audit: nothing was rendered, encoded or deleted.
All paths are relative to `~/projects/AndreasWNeitzel.github.io`. `R=_local/renders`.

This file lives in `_local/docs/` (untracked) on purpose: almost every script it names is under `_local/`, so it
is only useful next to them. If `_local/renders/*.py|*.sh` are ever committed or copied off the machine, copy this
file with them.

## Commit list (untracked files regeneration depends on; one step, not yet committed)
Tracked folder, untracked files: `figures/heroes/blender_star_cutaway.py`, `figures/heroes/blender_kepler.py`,
`figures/heroes/kepler_film.py`. Tracked but modified: `figures/heroes/blender_missions.py`, `figures/heroes/blender_hpc.py`.
Under the ignored `_local/` (would need force-adding or a copy elsewhere): `_local/renders/header/enc.sh`,
`_local/renders/header/slide_seg.py`, `_local/renders/header/seg1/seg1.py`, `_local/renders/header/seg1/anchors.json`,
`_local/renders/header/seg2/run.sh`, `_local/renders/header/seg3/{seg3.py,seg3b.py,seg3c.py,tracks_c.json,encode_b.sh}`,
`_local/renders/header/seg4/{seg4.py,prep.py,sky.py,tracks.json}`, `_local/renders/header/turntables/render.sh`,
`_local/renders/carousel/{carousel.py,pa_s23.py,render.sh,encode.sh}`, `_local/renders/mcard/{mcard.py,make.sh}`,
`_local/renders/missions2/loops/frozen_pt.py`, `_local/renders/plates/gl/{turn.sh,comp.py}`,
`_local/renders/research/{full.sh,bl.sh,encode.sh}`, `_local/renders/vishead/scripts/*.py`.

## Must be committed or kept (regeneration depends on them)

Untracked scene scripts in `figures/heroes/` (tracked folder, files not committed):
- `blender_star_cutaway.py`: research-film segment "star" (rh-star) and the star in segments 8 and 9. **Commit before deleting `R/header/seg2` frames.**
- `blender_kepler.py`, `kepler_film.py`: Kepler loops feeding `R/kepler0/site/loop2/kepler` (input to segment 1 and the mission cards).
- `blender_hall2.py`, `blender_janus2.py`, `blender_janus3.py`: active work, not tied to a frame set below.
- `blender_missions.py`, `blender_hpc.py`: tracked but with uncommitted modifications.

Local scripts (untracked, under `_local/renders`, must stay on disk): `header/seg1/seg1.py`, `header/slide_seg.py`,
`header/enc.sh`, `header/seg3/seg3c.py` (+ `seg3.py`, `seg3b.py`, `tracks_c.json`), `header/seg4/*`,
`header/turntables/render.sh`, `carousel/carousel.py`, `carousel/pa_s23.py`, `carousel/render.sh`, `carousel/encode.sh`,
`carousel/tex/`, `mcard/mcard.py`, `missions2/loops/frozen_pt.py`, `vishead/scripts/*`, `research/*.sh`.
Copies of the render-exchange job folders (401 to 911) are also on Drive: `the render-exchange folder `renders/jobs/``.

Rendered intermediates that are INPUTS to composites (deleting them turns a CPU composite into a GPU re-render):
`R/header/turntables/{gaia,plato/rgba,tessb/rgba,ariel/rgba}` (about 1.8 GB), `R/carousel/{gaia,plato,ariel,kepler}` (about 0.7 GB),
`R/kepler0/site/loop2/kepler` and `R/kepler0/site/loop/*` (active Kepler work), `R/softhead/tex/janus` (0.43 GB).

Masters kept: `R/header/seg3/r406b/seg3c_{header,card}_mezz.mp4`, `R/softhead/r911/softhead_mezz.mp4`,
`R/pulled/901r3/starfold_*mezz.mp4`, `R/pulled/seqs/{hr701,seis702}_mezz.mp4`, `R/vishead/job601/result/star601_mezz.mp4`;
the 13 approved film masters on the render-exchange folder `renders/results/`.

## Deployed files (all tracked and pushed; origin/main = 43c3aac contains every commit below)

| deployed | commit | built from |
|---|---|---|
| assets/video/rh-missions.{av1,h264}.mp4 | 3b1e199 | §1 segment 1 |
| assets/video/rh-star.* | 3b1e199 | §2 segment 2 |
| assets/video/rh-cluster.* | 3b1e199 | §3 segment 3 |
| assets/video/rh-maps.* | 3b1e199 | §4 segment 4 |
| assets/video/rh-evolution.*, rh-seismo.* | 3b1e199 | jobs 701/702 (masters in R/pulled/seqs) |
| assets/video/rh-janus.*, rh-starfold.* | 3b1e199 | not traced in this audit (see open items) |
| assets/video/missions.* | 2c815a4 | §5 carousel |
| assets/video/mcard-gaia.*, mcard-kepler.* | c523732 | §6 mission cards |
| assets/video/ai*.*, gaia*.*, sky*, hall* | 9e97937, a403021, 006271f, a672fb7, 64e6d26 | plates (not traced) |
| assets/video/vishead*.* | 0c86065 | vishead (not traced) |
| tool-*, softhead*, starfold* | see git log | render-exchange jobs 801 to 911, masters on Drive |

## §1 Research film, segment 1 "missions" (390 frames): `R/header/seg1/frames`
Inputs: turntables `R/header/turntables/*` (300-frame turns), Kepler `R/kepler0/site/loop2/kepler/wide_*.png`,
carousel helpers `R/carousel/carousel.py` (imported), fonts in `R/header/seg1/`.
1. (only if turntables are missing) `bash R/header/turntables/render.sh`: laptop GPU, Blender 4.2 via `uv run --with bpy==4.2.0`, 32 samples, under `R/gpu.lock`.
2. `python3 R/header/seg1/seg1.py`: CPU composite of the turntables into `frames/`.
3. `bash R/header/enc.sh R/header/seg1 seg1 <posterframe>`: AV1 CRF 40 + H.264 CRF 26, then copy to `assets/video/rh-missions.*`.

## §2 Segment 2 "star" (360 frames): `R/header/seg2/r202/frames`
Script `figures/heroes/blender_star_cutaway.py` (UNTRACKED), wrapper `R/header/seg2/run.sh` (GPU lock); exchange jobs 201 to 206
(job folders on Drive). Master: `R/exchange/results/206-seg2-r4-full/206-seg2-r4-full.mezz.h264.mp4`.

## §3 Segment 3 "cluster" (510 frames): `R/header/seg3/full_c`
Script `R/header/seg3/seg3c.py` (imports seg3.py, seg3b.py; tracks `tracks_c.json`; member list m13.npz in job 406b),
numpy/cupy composite, no Blender. Commands as in render job `406b-seg3c/JOB.md`: `python seg3c.py loopcheck`,
`python seg3c.py range out/frames 0 510`, `python seg3c.py diffcheck out/frames 510`, `bash encode.sh`. Master kept: `R/header/seg3/r406b/seg3c_header_mezz.mp4`.
Superseded variants (not deployed): `full` (390), `full_b` (183), `v3w` (248), `v3f` (149), exchange 401 and 402.

## §4 Segment 4 "maps" (510 frames): `R/exchange/results/502-seg4-v2/frames`
Scripts `R/header/seg4/seg4.py`, `seg4_v501.py`, `prep.py`, data `R/header/seg4/data`, `layers`. Rendered as exchange job 502
(folder on Drive). Not verified which script version produced 502. 501 (420 frames) is superseded.

## §5 Missions carousel (930 frames): `R/carousel/frames`
Inputs `R/carousel/{gaia,plato/rgba,ariel/rgba,kepler}`; GPU renders via `bash R/carousel/render.sh` (Blender 4.2, 32 samples, gpu.lock),
composite `R/carousel/carousel.py`, encode `bash R/carousel/encode.sh` → `missions.{av1,h264}.mp4` → `assets/video/missions.*`.

## §6 Mission cards (300 frames each): `R/mcard/{gaia,kepler}/frames`
`python3 R/mcard/mcard.py` composites the turntables over the carousel plate. Encode command not located in this audit.

## §7 Research "circuit" film (not deployed): `R/research`
`figures/heroes/blender_research.py` (tracked, cf72141), `R/research/full.sh`, `R/research/encode.sh` → `research.{av1,h264}.mp4`.
Its output is not referenced by the site: the deployed research film is the eight `rh-*` clips listed in `assets/js/research-film.js`.

## §6a Mission cards, full command (found in round 2)
`bash R/mcard/make.sh gaia [POSTER]` and `bash R/mcard/make.sh kepler [POSTER]`: runs `mcard.py NAME` (CPU composite of
`R/header/turntables/*` and the Kepler loop over the carousel plate), then AV1 CRF 40 + H.264 CRF 26 (GOP 300), poster,
seam check. Outputs `R/mcard/NAME/mcard-NAME.*` → copy to `assets/video/mcard-NAME.*` (deployed c523732). Laptop CPU, minutes.

## §4a Segment 4, job 502 verified (round 2)
`R/header/seg4/job502/seg4.py` is byte-identical to `R/header/seg4/seg4.py`. The job folder is self-contained (seg4.py,
layers/, tracks.json, JOB.md). Command (from job502/JOB.md):
`uv run --python 3.12 --with numpy --with pillow python seg4.py range out/frames 0 510 --third lz --alpha alpha`
CPU numpy composite, no GPU. Encode with `R/header/enc.sh` conventions and copy to `assets/video/rh-maps.*` (deployed 3b1e199).

## §8 Gaia plate (480 frames): `R/plates/gaia`
`bash R/plates/gl/turn.sh`: renders `figures/heroes/blender_gaia.py` (tracked, 006271f) `anim480 32 1920 1080` under the GPU lock
(laptop), then composites with `R/plates/gl/comp.py` and encodes (per the script header). Deployed `assets/video/gaia*.mp4` (006271f).

## §9 Segment 7 is the hall, not JANUS (round 2)
`R/header/seg7/frames` = `slide_seg.py "R/hall2/loop/frames/f_*.png" seg7/frames 40 220 40 --loop 240` (from the render log).
No deployed clip uses it: the film's eight clips (assets/js/research-film.js) include no hall segment.
`R/header/seg6/frames` = `slide_seg.py "seg6/sf1080/f_*.png" seg6/frames 40 199 40`, then `enc.sh seg6 seg6 160`
(from the render log); `sf1080` is the Starfold title loop rendered with `figures/heroes/blender_starfold_manifold.py` (tracked).
But `seg6.av1.mp4` (2.59 MB) and the deployed `rh-starfold.av1.mp4` (3.47 MB) differ, so the deployed clip was re-made
from another source or setting that this audit did not find.

## Duplicates verified (round 2)
`R/header/incoming/ariel_x/rgba` and `R/header/turntables/ariel/rgba`: all 300 PNGs have identical MD5 sums.

## Still open after round 2
- rh-janus (loop 360) and rh-starfold: the frames and the command that produced the deployed files were not found
  (not seg6/seg7 as encoded on disk; no install command was recorded).
- Plates `ai`, `ais`, `ailo`: no script on disk or in the render logs references them; the deployed `ai-hd` differs
  from `R/plates/ai-hd.av1.mp4`.
- Vishead: `vishead/scripts/vh_film.py frames A B --render DIR` makes frames; no encode command found.
