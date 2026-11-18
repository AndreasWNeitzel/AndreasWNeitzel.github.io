# Segment 4: Galactic Archaeology

The all-sky map slides in, fades through three maps of measured quantities, fades back to the render and slides out.
No text in the film: the caption "Galactic Archaeology", map names and colour bars are page overlay in Geist Serif,
placed from `tracks.json`.

## Frame and timing

1920 x 1080 at 30 fps, as segments 1 and 3. Mollweide, Galactic, l = 0 at the centre and increasing to the left. The
ellipse is 1560 x 780 px about (1110, 470), so it stays clear of x < 0.16 (title) and y > 0.84 (darkened band), and
pushes in slowly from 1.00 to 1.03 over the segment so the holds are not frozen.

| frames | seconds | what happens |
|---|---|---|
| 0 to 40 | 0.0 to 1.3 | the all-sky render slides in from the right, easing out (cubic), edges feathered while moving |
| 40 to 70 | 1.3 to 2.3 | base held; caption fades in from 40 over 15 frames |
| 70 to 100 | 2.3 to 3.3 | crossfade to [M/H] (smoothstep, in linear light) |
| 100 to 160 | 3.3 to 5.3 | [M/H] held |
| 160 to 190 | 5.3 to 6.3 | crossfade to [α/M] |
| 190 to 250 | 6.3 to 8.3 | [α/M] held |
| 250 to 280 | 8.3 to 9.3 | crossfade to L_z |
| 280 to 340 | 9.3 to 11.3 | L_z held |
| 340 to 370 | 11.3 to 12.3 | crossfade back to the render |
| 370 to 380 | 12.3 to 12.7 | base held; caption has faded out by 380 |
| 380 to 420 | 12.7 to 14.0 | slides out to the left, easing in (cubic) |

420 frames, 14.0 s. Holds of 60 frames (2 s) per map, his ruling of 2026-11-03.

## How a map is drawn (prep.py)

Every star that carries the quantity is one soft dot (Gaussian, sigma 0.8 film px) at its own position. A pixel's
brightness follows how many such stars fall there (log stretch); its colour is the mean of their values through the
colour map. Pixels with no star stay at the film's black (3, 3, 5). Nothing is smoothed across empty sky and no gap is
filled, so each survey's footprint shows as it is: APOGEE as its plates, TESS with its ecliptic gap. Colour range: the
2nd to 98th percentile of the plotted values; values beyond are drawn at the ends (the bar should get small end
triangles to say so).

## Maps, sources, row counts

| slot | quantity | source | stars drawn | colour map |
|---|---|---|---|---|
| base | all-sky render | `_local/heroes/research_allsky.webp`, 2400 x 1200 (the published 1600 px still is a reduction of it); registered to the Mollweide grid here (density correlation 0.97, peak at zero shift) | n/a | as rendered |
| 1 | [M/H] | Andrae, Rix and Chandra 2023 (ApJS 267, 8, doi:10.3847/1538-4365/acd53e), vetted red giants, Gaia archive `external.xgboost_table2`, the sky-unbiased subsample MOD(source_id, 1024) = 0 (`~/data/andrae2023/allsky_giants_mod8.parquet`) | 2,193,813 of 2,193,813 | cividis, 0.12 to 1.0; range -1.11 to +0.34 dex |
| 2 | [α/M] (his final ruling of 2026-11-03: APOGEE, not JANUS) | SDSS DR19 APOGEE, `astraAllStarASPCAP-0.6.0`, ASPCAP `alpha_m_atm`; 1,095,480 rows, flag_bad false and finite [α/M], [M/H], log g, log g < 3.5; one row per sdss_id (highest S/N) | 475,518 | magma, 0.28 to 1.0; range -0.06 to +0.27 dex |
| 3 | L_z, labelled "metal-poor giants" (his ruling of 2026-11-03) | Andrae et al. 2023 giants as reissued in VizieR J/MNRAS/537/1984/a23, column Lz | 10,483,688 | viridis, 0.18 to 1.0; range 24 to 3099 kpc km/s |

The third slot was meant for the JANUS novelty score; it is unpublished and not used. Candidates, all built as layers
in `layers/` and shown in `check/all_layers.jpg`:

1. **L_z (angular momentum about the Galactic axis)**, J/MNRAS/537/1984/a23, 10,483,688 stars. Smooth and readable:
   low toward the bulge, high toward the anticentre. Caveat: that table is metal-poor-selected ([Fe/H] 99th percentile
   -0.42), so the label must say "metal-poor giants". Recommended stand-in.
2. **Distance**, 1 / parallax with parallax / error > 5, Gaia DR3 (Gaia Collaboration, Vallenari et al. 2023,
   doi:10.1051/0004-6361/202243940) for the same a23 stars, 9,940,731. Readable (the plane far, high latitudes near);
   1 / parallax is a crude estimator; Bailer-Jones et al. 2021 distances (local in `~/data/janus_store/gaia/`) would be better.
3. **Line-of-sight velocity**, Gaia DR3 `radial_velocity`: the rotation dipole, a diverging quantity. Not local; needs
   an archive query (not run).
4. **ν_max**, Hon et al. 2021 (ApJ 919, 131), 158,505 TESS oscillating giants. Ties to asteroseismology, but the map
   has little contrast and the ecliptic gap dominates. Not recommended.
5. **[C/Fe]**, a23 table: follows the dust lanes, a sign of extinction systematics. Not recommended.

Alternative for slot 2 (layer `alpha_gsp`): Gaia DR3 GSP-Spec [α/Fe] (Recio-Blanco et al. 2023, A&A 674, A29,
doi:10.1051/0004-6361/202243750), first 13 characters of `flags_gspspec` all 0, available locally only for the Hon et
al. 2021 giants: 146,470 stars, little contrast. A full-sky GSP-Spec giant set needs the archive; query below, not run.

```sql
SELECT ap.source_id, gs.l, gs.b, ap.mh_gspspec, ap.alphafe_gspspec, ap.flags_gspspec
FROM gaiadr3.astrophysical_parameters AS ap
JOIN gaiadr3.gaia_source AS gs USING (source_id)
WHERE ap.alphafe_gspspec IS NOT NULL
  AND ap.logg_gspspec < 3.5
  AND SUBSTRING(ap.flags_gspspec, 1, 13) = '0000000000000'
```
(Expected order of a few million rows; the result size should be checked with a COUNT first.)

## Colour maps

All perceptually uniform, truncated at the dark end so low values stay visible on black (brightness is reserved for
star density): cividis for [M/H], magma for [α/M], viridis for the third. None is signed; a signed third quantity
(velocity) would take a diverging map with a light centre. Stops are in `tracks.json` for the bar's CSS gradient.

## Overlay data: tracks.json

`{fps, frames, size, caption{text, font}, colour_bar_box [x, y, w, h] (suggestion: lower right, clear of the ellipse),
phases[], maps{name: {label, unit, value_range, log10, ticks, stops[16], colormap, n_stars, source}},
frame[{map_box [x, y, w, h], weights{layer: w}, legend{map: opacity}, caption}]}`. A bar fades in as its map passes 50
per cent and is fully shown at 90 per cent. map_box follows the slide and the push-in.

## Files

`sky.py` (projection), `prep.py` (layers from the catalogues, laptop only), `seg4.py` (frames, numpy and Pillow only),
`layers/` (canvas 3120 x 1560 PNGs, layers.json), `stills/`, `storyboard.jpg`, `check/`, `job501/` (staged, not submitted).

## Rulings of 2026-11-03

Third map L_z, labelled as metal-poor giants (`label_note` in tracks.json). [α/M] from the JANUS predictions: layer
`alpha_janus` in prep.py waits for the catalogue path, columns and quality cut from the janus-c4 session; the film then
renders with `--alpha alpha_janus`. Holds 60 frames.

Final ruling, later on 2026-11-03: [α/M] from APOGEE DR19, not JANUS. `build_janus.py` stays local and unused.

Correction: the submitted job 501 JOB.md says "Approved to render (2026-11-03)". That is wrong. Andreas has not approved the segment 4 render; it is speculative, and nothing is installed until he approves. The submitted folder is left unchanged so the desktop does not rerun it. Future job files say "Pending approval: nothing is installed until Andreas approves."

## Version 2 (job 502), 2026-11-03

- Shake fix: v1 rounded the drifted size and the position to whole pixels each frame, so the map stepped by a pixel and
  the star grain was resampled on a new grid whenever the width changed. Now each frame is one float affine map
  (Pillow AFFINE, bicubic) from layers reduced once to 1608 x 804, with the slide in the same transform and the
  feather fixed to the picture. Check: `centroid_check.py`, results in `check/centroid_*.txt`.
- Fourth map, his request: TESS red giants with oscillations, Hon et al. 2021 (ApJ 919, 131), 158,505 stars, colour
  from nu_max (viridis, log scale, ticks written in muHz), brightness from star count; the footprint (continuous viewing
  zones, sectors, the ecliptic gap) shows as it is. After L_z, 60-frame hold, 30-frame fades.
- Timeline: slide in 0-40, base 40-70, fade 70-100, [M/H] 100-160, fade 160-190, [alpha/M] 190-250, fade 250-280,
  L_z 280-340, fade 340-370, nu_max 370-430, fade 430-460, base 460-470, slide out 470-510. 510 frames, 17.0 s.
