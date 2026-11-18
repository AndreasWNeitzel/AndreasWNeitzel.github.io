"""Segment 4, Galactic Archaeology: build the map layers from the catalogues (run on the laptop, where the catalogues live).

Each data layer is drawn from the stars that carry the quantity and nothing else: every star is one soft dot at its own
Galactic position (Mollweide, l = 0 at the centre, l increasing to the left); the brightness of a pixel follows how many
stars fall there, its colour the mean of their values. Pixels without stars stay at the film's black. No smoothing
across empty sky, no filled gaps, no invented values. The base layer is the existing all-sky render.

Writes layers/<name>.png (canvas WC x WC/2, 8-bit RGB, ellipse inscribed), layers/layers.json (ranges, ticks, colour
stops, counts, sources) and check/ thumbnails.
Usage: python3 prep.py [--only name,name]"""
import argparse, json, os, sys, time
import numpy as np
import pyarrow.parquet as pq
from PIL import Image
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sky import icrs_to_gal, mollweide, inside

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '../../../..'))
DATA = os.path.expanduser('~/data')
WC = 3120; HC = WC // 2                      # canvas: twice the 1560 px ellipse of the frame
BG = np.array([3, 3, 5], np.float32) / 255   # the film's black

def lut(name, lo=0.0, hi=1.0, n=256):
    import matplotlib                         # only here: the render script reads the stops from layers.json
    return matplotlib.colormaps[name](np.linspace(lo, hi, n))[:, :3].astype(np.float32)

def gauss_blur(a, s):
    """Gaussian of sigma s pixels by FFT, zero padded so nothing wraps across the frame."""
    p = int(4 * s) + 1; A = np.pad(a, p); H, W = A.shape
    ky = np.exp(-0.5 * (np.fft.fftfreq(H) * 2 * np.pi * s) ** 2); kx = np.exp(-0.5 * (np.fft.rfftfreq(W) * 2 * np.pi * s) ** 2)
    return np.fft.irfft2(np.fft.rfft2(A) * ky[:, None] * kx[None, :], s=A.shape)[p:-p, p:-p]

YY, XX = np.mgrid[0:HC, 0:WC] + 0.5
ELL = inside(XX, YY, WC)

def ellipse_alpha():
    a = WC / 2; b = WC / 4; r = np.sqrt(((XX - a) / a) ** 2 + ((YY - b) / b) ** 2)
    return np.clip((1 - r) * a / 1.5, 0, 1)    # a 1.5 px soft rim

def nice_ticks(lo, hi, n=4):
    span = hi - lo; step = 10 ** np.floor(np.log10(span / n))
    for m in (1, 2, 2.5, 5, 10):
        if span / (m * step) <= n: step *= m; break
    t0 = np.ceil(lo / step) * step
    return [round(float(t), 6) + 0.0 for t in np.arange(t0, hi + 1e-9, step)]

def layer(name, l, b, v, cmap, sigma, rng=(2, 98), log=False, clo=0.15, chi=1.0, gain=1.0):
    """Deposit stars, normalise, colour. Returns the RGB layer and its metadata."""
    v = np.asarray(v, np.float64); good = np.isfinite(v) & np.isfinite(l) & np.isfinite(b); l, b, v = l[good], b[good], v[good]
    vv = np.log10(v) if log else v
    lo, hi = np.percentile(vv, rng)
    x, y = mollweide(l, b, WC)
    xi = np.clip(x.astype(np.int64), 0, WC - 1); yi = np.clip(y.astype(np.int64), 0, HC - 1); k = yi * WC + xi
    N = np.bincount(k, minlength=WC * HC).reshape(HC, WC).astype(np.float64)
    S = np.bincount(k, weights=vv, minlength=WC * HC).reshape(HC, WC)
    Nb = gauss_blur(N, sigma); Sb = gauss_blur(S, sigma)
    has = Nb > 1e-3
    mean = np.where(has, Sb / np.maximum(Nb, 1e-12), lo)
    u = np.clip((mean - lo) / (hi - lo), 0, 1)
    L = lut(cmap, clo, chi); C = L[np.round(u * 255).astype(int)]
    nz = Nb[Nb > 1e-3]; n0 = np.percentile(nz, 50) * 0.35; nref = np.percentile(nz, 99.7)
    I = np.clip(np.log1p(Nb / n0) / np.log1p(nref / n0), 0, 1) ** 0.85 * gain
    I = np.where(has, I, 0.0) * ELL
    rgb = BG[None, None, :] * (1 - I[..., None]) + C * I[..., None]
    rgb = BG[None, None, :] + (rgb - BG) * ellipse_alpha()[..., None]
    stops = [[round(float(s), 4) for s in L[int(i)]] for i in np.linspace(0, 255, 16)]
    meta = dict(name=name, n_stars=int(good.sum()), value_range=[float(lo), float(hi)], percentiles=list(rng), log10=log,
                ticks=nice_ticks(lo, hi), colormap=cmap, colormap_span=[clo, chi], stops=[{'t': round(i / 15, 4), 'rgb': s} for i, s in enumerate(stops)],
                splat_sigma_canvas_px=sigma)
    return rgb.astype(np.float32), meta

def save(name, rgb, meta, M):
    os.makedirs(f'{HERE}/layers', exist_ok=True)
    Image.fromarray((np.clip(rgb, 0, 1) * 255 + 0.5).astype(np.uint8)).save(f'{HERE}/layers/{name}.png', compress_level=6)
    Image.fromarray((np.clip(rgb, 0, 1) * 255 + 0.5).astype(np.uint8)).resize((1040, 520), Image.LANCZOS).save(f'{HERE}/check/{name}.jpg', quality=90)
    M[name] = meta; print(name, {k: meta[k] for k in ('n_stars', 'value_range', 'ticks') if k in meta}, flush=True)

# ------------------------------------------------------------------------------------------------------------- the layers
def L_base():
    im = Image.open(f'{ROOT}/_local/heroes/research_allsky.webp').convert('RGB').resize((WC, HC), Image.LANCZOS)
    a = np.asarray(im, np.float32) / 255; al = ellipse_alpha()[..., None]
    return BG + (a - BG) * al, dict(name='base', source='_local/heroes/research_allsky.webp (2400 x 1200), the published all-sky render at full size',
                                    n_stars=None)

def L_mh():
    t = pq.read_table(f'{DATA}/andrae2023/allsky_giants_mod8.parquet', columns=['l', 'b', 'mh_xgboost']).to_pandas()
    rgb, m = layer('mh', t.l.values, t.b.values, t.mh_xgboost.values, 'cividis', sigma=1.6, clo=0.12)
    m.update(label='[M/H]', unit='dex', source='Andrae, Rix and Chandra 2023 (ApJS 267, 8; doi:10.3847/1538-4365/acd53e), vetted red giants, '
             'Gaia archive external.xgboost_table2 (17,558,141 rows), the sky-unbiased subsample MOD(source_id, 1024) = 0', n_catalogue=len(t))
    return rgb, m

def L_alpha_apogee():
    t = pq.read_table(f'{HERE}/data/apogee_dr19_aspcap_slim.parquet').to_pandas()
    n0 = len(t)
    t = t[(~t.flag_bad) & np.isfinite(t.alpha_m_atm) & np.isfinite(t.m_h_atm) & np.isfinite(t.logg) & (t.logg < 3.5)]
    n1 = len(t)
    t = t.sort_values('snr', ascending=False).drop_duplicates('sdss_id')   # one row per star: the higher-S/N telescope
    rgb, m = layer('alpha', t.l.values, t.b.values, t.alpha_m_atm.values, 'magma', sigma=1.6, clo=0.28, gain=1.0)
    m.update(label='[α/M]', unit='dex', source='SDSS DR19 APOGEE, astraAllStarASPCAP-0.6.0 (ASPCAP alpha_m_atm); cuts flag_bad false, '
             'finite [α/M] and [M/H], log g < 3.5; one row per sdss_id (highest S/N)', n_catalogue=n0, n_after_cuts_rows=n1)
    return rgb, m

def L_alpha_gspspec():
    t = pq.read_table(f'{DATA}/arqueogal_catalogue/arqueogal_sgc_v0.1.parquet', columns=['gaia_ra', 'gaia_dec', 'gspspec_alphafe', 'gspspec_flags']).to_pandas()
    q = t.gspspec_flags.astype(str).str[:13].eq('0' * 13) & t.gspspec_alphafe.notna(); t = t[q]
    l, b = icrs_to_gal(t.gaia_ra.values, t.gaia_dec.values)
    rgb, m = layer('alpha_gsp', l, b, t.gspspec_alphafe.values, 'magma', sigma=2.4, clo=0.28)
    m.update(label='[α/Fe]', unit='dex', source='Gaia DR3 GSP-Spec alphafe_gspspec (Recio-Blanco et al. 2023, A&A 674, A29) for the Hon et al. 2021 TESS giants, '
             'first 13 characters of flags_gspspec all 0')
    return rgb, m

def L_lz():
    d = np.load(f'{HERE}/data/andrae_reissue_slim.npz'); g = np.load(f'{HERE}/data/reissue_lb.npz')
    rgb, m = layer('lz', g['l'], g['b'], d['l_z'], 'viridis', sigma=1.2, clo=0.18)
    m.update(label='L_z', label_note='metal-poor giants', unit='kpc km/s', source='Andrae et al. 2023 red giants as reissued in VizieR J/MNRAS/537/1984/a23 (column Lz); '
             'this table holds mostly metal-poor giants ([Fe/H] below about -0.4)')
    return rgb, m

def L_cfe():
    d = np.load(f'{HERE}/data/andrae_reissue_slim.npz'); g = np.load(f'{HERE}/data/reissue_lb.npz')
    rgb, m = layer('cfe', g['l'], g['b'], d['c_fe'], 'viridis', sigma=1.2, clo=0.18)
    m.update(label='[C/Fe]', unit='dex', source='VizieR J/MNRAS/537/1984/a23, column [C/Fe]')
    return rgb, m

def L_numax():
    t = pq.read_table(f'{DATA}/janus_store/memberships/hon_2021_numax/hon2021_table1_vizier.parquet', columns=['numax', '_RA', '_DE']).to_pandas()
    l, b = icrs_to_gal(t._RA.values, t._DE.values)
    rgb, m = layer('numax', l, b, t.numax.values, 'viridis', sigma=2.4, log=True, clo=0.18)
    m.update(label='ν_max', label_note='TESS red giants with oscillations', unit='μHz', scale='log', source='Hon et al. 2021 (ApJ 919, 131), TESS oscillating red giants, VizieR J/ApJ/919/131/table1')
    return rgb, m

def L_dist():
    d = np.load(f'{HERE}/data/andrae_reissue_slim.npz'); g = np.load(f'{HERE}/data/reissue_lb.npz')
    s = d['parallax_mas'] / d['parallax_err_mas'] > 5
    rgb, m = layer('dist', g['l'][s], g['b'][s], 1.0 / d['parallax_mas'][s], 'viridis', sigma=1.2, clo=0.18)
    m.update(label='distance', unit='kpc (1 / parallax, parallax / error > 5)', source='Gaia DR3 parallaxes of the a23 giants')
    return rgb, m

def L_alpha_janus():
    """[alpha/M] from the JANUS catalogue (Andreas's ruling of 2026-11-03). Path, columns and quality cut come from the
    janus-c4 session; until they arrive this layer is not built and the film uses the APOGEE placeholder."""
    path = os.environ.get('JANUS_ALPHA_PATH'); cols = os.environ.get('JANUS_ALPHA_COLS')   # e.g. 'l,b,alpha_m' or 'ra,dec,alpha_m'
    if not path or not cols: raise SystemExit('alpha_janus: set JANUS_ALPHA_PATH and JANUS_ALPHA_COLS (and the quality cut) first')
    raise SystemExit('alpha_janus: quality cut not yet specified')

ALL = dict(alpha_janus=L_alpha_janus, base=L_base, mh=L_mh, alpha=L_alpha_apogee, alpha_gsp=L_alpha_gspspec, lz=L_lz, cfe=L_cfe, numax=L_numax, dist=L_dist)
if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('--only', default=''); A = ap.parse_args()
    os.makedirs(f'{HERE}/check', exist_ok=True)
    jf = f'{HERE}/layers/layers.json'; M = json.load(open(jf)) if os.path.exists(jf) else {}
    for name in (A.only.split(',') if A.only else [k for k in ALL if k != 'alpha_janus']):
        t0 = time.time(); rgb, meta = ALL[name](); save(name, rgb, meta, M); print(f'  {time.time() - t0:.1f} s')
    M['_canvas'] = dict(width=WC, height=HC, projection='Mollweide, Galactic, l = 0 at the centre, l increasing to the left, ellipse inscribed in the canvas')
    json.dump(M, open(jf, 'w'), indent=1, ensure_ascii=False)
