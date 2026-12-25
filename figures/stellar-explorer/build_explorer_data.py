"""Data files of Stellar Explorer, from the raw output of the MESA run (GYRE frequencies beside it).

    python3 figures/stellar-explorer/build_explorer_data.py RUN_FOLDER [--out stellar-explorer/data] [--modes FOLDER]

RUN_FOLDER holds the five LOGS_* segments of the run (not in this repository, 390 MB). Written:
  explorer.bin       the 94 models with a stored interior and the history of all 13,024 steps
  modes/<n>.bin      the oscillation modes of one model with their displacement, read when they are asked for
Every number is a value of the run: interiors keep a subset of the model's own zones, chosen so that no curve
loses a visible feature, and nothing is interpolated or filled in. Values are stored as 16-bit integers between
the smallest and the largest value of a column in a model; 65535 marks "no value" (N where the layer is convective).
"""

import argparse
import json
import struct
from pathlib import Path

import numpy as np

SEGMENTS = [
    "LOGS_to_end_core_h_burn",
    "LOGS_to_start_he_core_flash",
    "LOGS_to_end_core_he_burn",
    "LOGS_to_end_agb",
    "LOGS_to_wd",
]
R_SUN, M_SUN, L_SUN, TEFF_SUN = 6.957e10, 1.98841e33, 3.828e33, 5772.0
LOGG_SUN, NU_MAX_SUN, DNU_SUN = 4.438, 3090.0, 135.1
NONE = 65535
CHAPTERS = ["pms", "ms", "sgb", "rgb", "flash", "clump", "agb", "pagb", "wd"]


def table(path):
    """One MESA table: header values and columns."""
    lines = path.read_text().split("\n")
    head = dict(zip(lines[1].split(), lines[2].split()))
    names = lines[5].split()
    rows = np.array([line.split() for line in lines[6:] if line.strip()], dtype=float)
    return head, dict(zip(names, rows.T))


def history(run):
    """The surface and centre of the star at every step of the run, all segments joined."""
    parts = []
    for name in SEGMENTS:
        _, d = table(run / name / "history.data")
        radius = d["photosphere_r"] if "photosphere_r" in d else 10 ** d["log_R"]
        # mass of the convective envelope: MESA lists up to two zones per step, the envelope is the one that ends near the surface
        env = np.zeros(len(radius))
        for k in ("1", "2"):
            top, bottom = d[f"conv_mx{k}_top"], d[f"conv_mx{k}_bot"]
            env = np.where((top > 0.95) & (top - bottom > env), top - bottom, env)
        parts.append(np.column_stack([
            d["model_number"], d["star_age"], d["log_Teff"], d["log_L"], np.log10(radius), d["star_mass"],
            d["center_h1"], d["center_he4"], d["log_center_T"], d["log_center_Rho"], d["he_core_mass"], env * d["star_mass"],
        ]))  # fmt: skip
    cols = ["model", "age", "logTeff", "logL", "logR", "mass", "Xc", "Yc", "logTc", "logRhoc", "mHe", "mEnv"]
    return dict(zip(cols, np.vstack(parts).T))


def chapters(h):
    """First step of each phase. Zero-age main sequence: smallest radius before hydrogen is used up. End of the main
    sequence: central hydrogen below 1e-4. Base of the giant branch: the convective envelope holds two fifths of the mass
    outside the helium core (Hurley, Pols and Tout 2000, MNRAS 315, 543). Tip: end of the second segment. Quiet helium
    burning: the centre itself burns helium. White dwarf: after the highest effective temperature."""
    n = len(h["age"])
    tams = int(np.argmax(h["Xc"] < 1e-4))
    zams = int(np.argmin(h["logR"][:tams]))
    base = tams + int(np.argmax(h["mEnv"][tams:] > 0.4 * (h["mass"][tams:] - h["mHe"][tams:])))
    flash = int(np.argmax(h["model"] >= 10629))
    clump = flash + int(np.argmax(h["Yc"][flash:] < h["Yc"][flash] - 0.005))
    agb = int(np.argmax(h["model"] >= 12554))
    pagb = int(np.argmax(h["model"] >= 13009))
    wd = pagb + int(np.argmax(h["logTeff"][pagb:]))
    return [0, zams, tams, base, flash, clump, agb, pagb, wd, n]


def interior(run, segment, number):
    """One stored profile, centre to surface, in one set of names for both column layouts of the run."""
    head, d = table(run / segment / f"profile{number}.data")
    order = np.argsort(d["mass"], kind="stable")
    d = {k: v[order] for k, v in d.items()}
    pick = lambda *names: next(d[n] for n in names if n in d)  # noqa: E731
    r, m = d["radius"], d["mass"]
    T = 10 ** d["logT"] if "logT" in d else d["temperature"]
    P = 10 ** d["logP"] if "logP" in d else d["pressure"]
    total = pick("eps_nuc_plus_nuc_neu", "eps_nuc")
    hydrogen = np.maximum(d["pp"], 0) + np.maximum(d["cno"], 0)
    helium = np.maximum(d["tri_alpha"], 0) if "tri_alpha" in d else np.maximum(total - hydrogen, 0)
    helium = np.where(T > 6e7, helium, 0)  # below this temperature the remainder is rounding, helium does not burn
    n2 = d["brunt_N2"]
    out = {
        "r": r, "m": m / m[-1], "logT": np.log10(T), "logRho": d["logRho"], "logP": np.log10(P),
        "X": pick("x", "x_mass_fraction_H"), "Y": pick("y", "y_mass_fraction_He"),
        "logEpsH": np.log10(np.maximum(hydrogen, 1e-30)), "logEpsHe": np.log10(np.maximum(helium, 1e-30)),
        "logKappa": np.log10(d["opacity"]),
        "logN": np.where(n2 > 0, np.log10(np.sqrt(np.maximum(n2, 1e-60)) / (2 * np.pi) * 1e6), np.nan),
        "logC": np.log10(d["csound"]) - 5, "logH": np.log10(np.maximum(d["pressure_scale_height"] / r[-1], 1e-9)),
        "conv": (pick("mixing_type", "mix_type") == 1),
        "logV": np.maximum(pick("log_conv_vel"), 0),
        # heat released where the gas contracts or cools (positive part)
        "logEpsG": np.where(d["eps_grav"] > 0, np.log10(np.maximum(d["eps_grav"], 1e-30)), np.nan),
    }  # fmt: skip
    mass = np.gradient(m) * M_SUN
    out["LH"], out["LHe"] = float((hydrogen * mass).sum() / L_SUN), float((helium * mass).sum() / L_SUN)
    return {k: float(v) for k, v in head.items() if k in ("model_number", "star_age", "star_mass")}, out


def keep(p, steps=150):
    """The zones to store: enough that neither radius, log radius nor any plotted quantity moves by more than 1/steps.
    The outermost hundredth of the radius spans four pixels, so its steep curves count a fifth."""
    x = p["r"] / p["r"][-1]
    lx = np.log10(np.maximum(x, 1e-7))
    travel = [np.abs(np.diff(x)), np.abs(np.diff(lx)) / -lx[max(1, np.searchsorted(x, 1e-6))]]
    for name in ("logT", "logRho", "logP", "X", "Y", "logKappa", "logC"):
        v = p[name]
        travel.append(np.abs(np.diff(v)) / max(np.ptp(v), 1e-3))
    for name in ("logEpsH", "logEpsHe"):
        v = np.maximum(p[name], p[name].max() - 9)
        travel.append(np.abs(np.diff(v)) / max(np.ptp(v), 1e-3) if p[name].max() > -3 else np.zeros(len(x) - 1))
    if p["LH"] + p["LHe"] < 0.2 * p["L"]:  # a star that lives on contraction: its curve is the one that is drawn
        v = np.nan_to_num(p["logEpsG"], nan=-99)
        v = np.maximum(v, v.max() - 6)
        travel.append(np.abs(np.diff(v)) / max(np.ptp(v), 1e-3))
    travel.append(np.abs(np.diff(p["conv"].astype(float))))
    s = np.concatenate([[0], np.cumsum(np.max(travel, axis=0) * np.where(x[:-1] > 0.99, 0.2, 1))]) * steps
    chosen, last = [0], 0.0
    for i in range(1, len(x) - 1):
        if s[i + 1] - last > 1:
            chosen.append(i)
            last = s[i]
    return np.array(sorted(set(chosen) | {len(x) - 1}))


def anatomy(p):
    """Where the parts of the star sit, as fractions of its radius: cores, burning layers, convective zones."""
    x = p["r"] / p["r"][-1]
    out = {}
    first = lambda mask: float(x[np.argmax(mask)]) if mask.any() else 0.0  # noqa: E731
    out["he"] = first(p["X"] > 0.01) if p["X"][0] < 0.01 else 0.0
    out["co"] = first(p["Y"] > 0.05) if p["Y"][0] < 0.05 and p["X"][0] < 0.01 else 0.0
    for key, name, power in (("bh", "logEpsH", p["LH"]), ("bhe", "logEpsHe", p["LHe"])):
        out[key] = None
        if power > 5e-3:
            v = p[name]
            top = int(np.argmax(v))
            low = high = top
            while low > 0 and v[low - 1] > v[top] - 1:
                low -= 1
            while high < len(v) - 1 and v[high + 1] > v[top] - 1:
                high += 1
            out[key] = [float(x[low]) if low else 0.0, float(x[top]), float(x[high])]
    zones, start = [], None
    for i, c in enumerate(np.append(p["conv"], False)):
        if c and start is None:
            start = i
        elif not c and start is not None:
            a, b = (0.0 if start == 0 else float(x[start])), float(x[min(i, len(x) - 1)])
            if b - a > 0.02 * b or (i - start) > 12:
                zones.append([a, b])
            start = None
    out["conv"] = zones
    return out


def seismic(run, segment, number, logg, logteff, logrho):
    """The frequency of maximum power from the scaling relation, and the large separation: the median spacing of GYRE's
    radial modes where there are at least three, the scaling relation where there are not."""
    nu_max = NU_MAX_SUN * 10 ** (logg - LOGG_SUN) / np.sqrt(10**logteff / TEFF_SUN)
    dnu, source = DNU_SUN * np.sqrt(10**logrho), "scaling"
    path = run / segment / f"profile{number}.data.GYRE.freq"
    if path.exists():
        rows = [line.split() for line in path.read_text().split("\n")]
        nu = np.sort([float(r[1]) for r in rows if len(r) == 7 and r[0].startswith("0.") and float(r[3]) == 0])
        if len(nu) >= 3 and abs(np.median(np.diff(nu)) / dnu - 1) < 0.35:
            dnu, source = float(np.median(np.diff(nu))), "modes"
    return nu_max, dnu, source


class Pack:
    """A header in JSON followed by the arrays it describes."""

    def __init__(self):
        self.head, self.body = {}, bytearray()

    def add(self, name, array, **meta):
        while len(self.body) % 8:
            self.body += b"\0"
        self.head[name] = {"type": array.dtype.name, "at": len(self.body), "n": int(array.size), **meta}
        self.body += array.tobytes()

    def quantised(self, name, blocks):
        """uint16 between the smallest and largest value of each block."""
        lo, hi, out = [], [], []
        for v in blocks:
            good = v[np.isfinite(v)]
            a, b = (float(good.min()), float(good.max())) if len(good) else (0.0, 0.0)
            q = np.full(len(v), NONE, dtype=np.uint16)
            ok = np.isfinite(v)
            q[ok] = np.round((v[ok] - a) / ((b - a) or 1) * 65534).astype(np.uint16)
            lo.append(a), hi.append(b), out.append(q)
        self.add(name, np.concatenate(out), lo=[float(f"{v:.8g}") for v in lo], hi=[float(f"{v:.8g}") for v in hi])

    def write(self, path, **meta):
        head = json.dumps({**meta, "arrays": self.head}, separators=(",", ":")).encode()
        head += b" " * (-(len(head) + 8) % 8)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"STAR" + struct.pack("<I", len(head)) + head + bytes(self.body))
        return path.stat().st_size


def write_modes(folder, out):
    """One file per model with its oscillation modes and their radial and horizontal displacement, as eigenmodes.py solved
    them at GYRE's frequencies: 16-bit floats, scaled to 30000 at the largest value of a mode, so that the small motion of
    the core keeps its digits beside the large one of the surface. Of a grid with more than 2,500 points every second one
    is kept, still at least twelve to a wavelength. Only modes below the acoustic cut-off are written: the frequency scan of
    the run went beyond it in some models, but the atmosphere no longer reflects such waves, so they are not modes of the star."""
    out.mkdir(parents=True, exist_ok=True)
    cutoff = {m["model"]: m["acoustic_cutoff"] for m in json.loads((folder / "validation.json").read_text())["models"]}
    written, total, count = [], 0, 0
    for path in sorted(folder.glob("modes_*.npz"), key=lambda q: int(q.stem.split("_")[1])):
        d = np.load(path)
        model = int(path.stem.split("_")[1])
        order = np.argsort(d["nu"], kind="stable")
        order = order[d["nu"][order] <= cutoff[model]]
        if not len(order):
            continue
        count += len(order)
        n = d["x"].size
        points = np.unique(np.append(np.arange(0, n, 2 if n > 2500 else 1), n - 1))
        pack = Pack()
        pack.add("x", d["x"][points].astype(np.float32))
        for name, key, kind in (
            ("l", "l", np.uint8),
            ("np", "n_p", np.int16),
            ("ng", "n_g", np.int16),
            ("nu", "nu_gyre", np.float32),
            ("E", "E", np.float32),
        ):
            pack.add(name, d[key][order].astype(kind))
        for name, key in (("xr", "xi_r"), ("xh", "xi_h")):
            v = d[key][order].astype(float)
            scale = np.maximum(np.abs(v).max(axis=1), 1e-30) / 30000
            pack.add(name, (v / scale[:, None])[:, points].astype(np.float16).ravel())
            pack.add("s" + name[1], scale.astype(np.float32))
        total += pack.write(out / f"{model}.bin", model=model)
        written.append(model)
    print(f"{count} modes of {len(written)} models, {total / 1e6:.2f} MB")
    return written


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("run", type=Path)
    ap.add_argument("--out", type=Path, default=Path("stellar-explorer/data"))
    ap.add_argument("--modes", type=Path)
    a = ap.parse_args()
    h = history(a.run)
    bounds = chapters(h)
    pack, models, kept = Pack(), [], []
    for segment in SEGMENTS:
        for line in (a.run / segment / "profiles.index").read_text().split("\n")[1:]:
            if not line.strip():
                continue
            model, _, number = (int(v) for v in line.split())
            head, p = interior(a.run, segment, number)
            row = int(np.argmin(np.abs(h["model"] - model)))
            logg = LOGG_SUN + np.log10(h["mass"][row]) - 2 * h["logR"][row]
            numax, dnu, source = seismic(
                a.run, segment, number, logg, h["logTeff"][row], np.log10(h["mass"][row]) - 3 * h["logR"][row]
            )
            chapter = int(np.searchsorted(bounds, row, side="right") - 1)
            parts = anatomy(p)
            models.append({"model": model, "row": row, "chapter": min(chapter, 8), "logg": round(logg, 4), "numax": float(f"{numax:.5g}"), "dnu": float(f"{dnu:.5g}"), "dnuFrom": source,
                           "R": float(p["r"][-1]), "LH": float(f"{p['LH']:.4g}"), "LHe": float(f"{p['LHe']:.4g}"),
                           **{k: ([float(f"{q:.4g}") for q in v] if isinstance(v, list) and v and not isinstance(v[0], list) else [[float(f"{q:.4g}") for q in z] for z in v] if isinstance(v, list) else (float(f"{v:.4g}") if v is not None else None)) for k, v in parts.items()}})  # fmt: skip
            p["L"] = 10 ** h["logL"][row]
            idx = keep(p)
            kept.append({k: v[idx] for k, v in p.items() if isinstance(v, np.ndarray)})
    sizes = [len(k["r"]) for k in kept]
    pack.add("x", np.concatenate([k["r"] / k["r"][-1] for k in kept]).astype(np.float32))
    pack.add("conv", np.concatenate([k["conv"] for k in kept]).astype(np.uint8))
    for name in (
        "m",
        "logT",
        "logRho",
        "logP",
        "X",
        "Y",
        "logEpsH",
        "logEpsHe",
        "logEpsG",
        "logKappa",
        "logN",
        "logC",
        "logH",
        "logV",
    ):
        floor = lambda v: np.maximum(v, np.nanmax(v) - 12) if np.isfinite(v).any() else v  # noqa: E731
        pack.quantised(name, [floor(k[name]) if name.startswith("logEps") else k[name] for k in kept])
    pack.add("age", h["age"].astype(np.float64))
    for name in ("logTeff", "logL", "logR", "mass", "Xc", "Yc", "logTc", "logRhoc", "mHe", "mEnv"):
        pack.add("h_" + name, h[name].astype(np.float32))
    with_modes = write_modes(a.modes, a.out / "modes") if a.modes else []
    size = pack.write(
        a.out / "explorer.bin", withModes=with_modes, models=models, zones=sizes, bounds=bounds, chapters=CHAPTERS
    )
    print(
        f"{len(models)} models, {sum(sizes)} zones ({min(sizes)} to {max(sizes)} each), {len(h['age'])} steps, {size / 1e6:.2f} MB"
    )
    for k, name in enumerate(CHAPTERS):
        i, j = bounds[k], bounds[k + 1] - 1
        print(
            f"  {name:6s} steps {i:5d} to {j:5d}  {h['age'][i] / 1e9:.6f} to {h['age'][j] / 1e9:.6f} Gyr  models {[m['model'] for m in models if m['chapter'] == k][:6]} ({sum(m['chapter'] == k for m in models)})"
        )


if __name__ == "__main__":
    main()
