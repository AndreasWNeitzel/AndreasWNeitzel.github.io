#!/usr/bin/env python3
"""Tests of eigenmodes.py with known answers, and a figure of its comparison with GYRE.

Two stars are tabulated on a grid like that of a stellar model and solved with the same code:

    homogeneous sphere   compressible, with exact p-mode frequencies (Pekeris 1938, ApJ 88, 189)
    polytrope n = 3      with p, f and g modes, against a direct integration of the oscillation equations

Usage
    python check_eigenmodes.py INPUT OUTPUT

    The two folders are those of eigenmodes.py, which has to run first. The results of the tests are added to
    OUTPUT/validation.json, and the figure is written to OUTPUT/validation.png.
"""

import argparse
import json
from pathlib import Path

import numpy as np
from matplotlib import rc_context
from matplotlib.figure import Figure
from scipy.integrate import solve_ivp
from scipy.optimize import brentq
from scipy.special import hyp2f1

from eigenmodes import ModeSolver, Structure, build_grid, find_profiles, to_json

GAMMA1 = 5 / 3
RADII = np.append(np.linspace(0, 0.9, 800, endpoint=False), 1 - np.logspace(-1, -7, 360))

# ---------------------------------------------------------------------------------------------------------------------
# Known answers
# ---------------------------------------------------------------------------------------------------------------------


def homogeneous_sphere():
    """Frequencies of p modes and shapes of radial modes, against the exact solution.

    omega^2 = D + [D^2 + l(l + 1)]^(1/2) with D = Gamma_1 n (n + l + 1/2) - 2, in units of GM/R^3. The displacement of
    a radial mode is r times a polynomial in r^2.
    """
    x = RADII
    v_x2, one = 2 / (1 - x**2), np.ones_like(x)
    star = Structure(x, v_x2, -v_x2 * x**2 / GAMMA1, 3 * one, one, GAMMA1 * one)
    orders = np.array([1, 2, 3, 5, 10, 20, 40])
    frequency, shape = {}, []
    for ell in range(4):
        d = GAMMA1 * orders * (orders + ell + 0.5) - 2
        exact = np.sqrt(d + np.sqrt(d**2 + ell * (ell + 1)))
        solver = ModeSolver(star, build_grid(star, [(ell, omega) for omega in exact]))
        found = [solver.eigenfrequency(ell, omega, 1.0) for omega in exact]
        frequency[f"l={ell}"] = np.max(np.abs(found / exact - 1))
        for n, omega in zip(orders, found) if ell == 0 else ():
            xi_r = solver.displacement(0, omega, solver.eigenvector(0, omega))[0]
            polynomial = solver.x * hyp2f1(1 - n, n + 1.5, 2.5, solver.x**2)
            shape.append(np.max(np.abs(xi_r - polynomial / polynomial[-1])) / np.max(np.abs(xi_r)))
    return {
        "orders": ", ".join(str(n) for n in orders),
        "largest_relative_frequency_error": frequency,
        "largest_error_of_radial_displacement": max(shape),
    }


class Polytrope:
    """Polytrope of index n in units G = M = R = 1, integrated from the centre together with the oscillations."""

    def __init__(self, n):
        def lane_emden(z, y):
            return [y[1], -(max(y[0], 0.0) ** n) - 2 * y[1] / z]

        def surface(z, y):
            return y[0]

        surface.terminal = True
        start = 1e-3
        centre = [1 - start**2 / 6 + n * start**4 / 120, -start / 3 + n * start**3 / 30]
        options = {"method": "DOP853", "rtol": 1e-13, "atol": 1e-16, "dense_output": True, "events": surface}
        solution = solve_ivp(lane_emden, (start, 20.0), centre, **options)
        self.n, self.theta = n, solution.sol
        self.edge, self.slope = solution.t_events[0][0], -solution.y_events[0][0][1]

    def at(self, r):
        """Gravity, squared sound speed, N^2/g and 4 pi rho at the radii r > 0."""
        theta, slope = self.theta(r * self.edge)
        gravity = -slope / self.slope
        decline = -self.edge * slope / theta  # -dln theta/dr
        sound2 = GAMMA1 * gravity / ((self.n + 1) * decline)
        return gravity, sound2, decline * (self.n - (self.n + 1) / GAMMA1), self.edge / self.slope * theta**self.n

    def structure(self):
        """The same star as a table of the coefficients of eigenmodes.py."""
        r = RADII[1:]
        gravity, sound2, buoyancy, density = self.at(r)
        central = self.edge / self.slope  # 4 pi rho at the centre
        v = GAMMA1 * gravity * r / sound2
        return Structure(
            RADII,
            np.append((self.n + 1) * self.edge**2 / 3, v / r**2),
            np.append(0.0, r * buoyancy),
            np.append(3.0, density * r / gravity),
            np.append(3 / central, r / gravity),
            np.full(len(RADII), GAMMA1),
        )

    def mismatch(self, omega, ell):
        """Determinant of the solutions from the centre and from the surface where they meet. It is 0 at a mode.

        The unknowns are xi_r, p'/rho, Phi' and dPhi'/dr as functions of r, so nothing is shared with eigenmodes.py.
        """
        w2, split = omega**2, ell * (ell + 1)

        def equations(r, y):
            gravity, sound2, buoyancy, density = self.at(r)
            xi, h, phi, dphi = y.reshape(4, 2)
            dxi = (gravity / sound2 - 2 / r) * xi - h / sound2 + split / (w2 * r**2) * (h + phi)
            dh = (w2 - gravity * buoyancy) * xi + buoyancy * h - dphi
            ddphi = density * (h / sound2 + buoyancy * xi) + split / r**2 * phi - 2 / r * dphi
            return np.concatenate([dxi, dh, dphi, ddphi])

        # Regular solutions at the centre: r xi_h omega^2 = p'/rho + Phi' with xi_r = l xi_h, and Phi' as r^l.
        inner, outer = 2e-4, 1 - 1e-5
        start = np.array([[1.0, 0.0], [w2 * inner / ell, -1.0], [0.0, 1.0], [0.0, ell / inner]])
        # Regular solutions at the surface: p'/rho = g xi_r - c^2 q, where q follows from continuity.
        gravity, sound2, _, _ = self.at(outer)
        q = np.array([4 + w2 / gravity - split * gravity / w2, (ell + 1) / gravity - split / w2]) / GAMMA1
        end = np.array([[1.0, 0.0], [gravity - sound2 * q[0], -sound2 * q[1]], [0.0, 1.0], [0.0, -(ell + 1) / outer]])
        meeting = []
        for radius, values in ((inner, start), (outer, end)):
            options = {"method": "DOP853", "rtol": 1e-11, "atol": 1e-13}
            y = solve_ivp(equations, (radius, 0.5), values.ravel(), **options).y[:, -1].reshape(4, 2)
            meeting.append(y / np.abs(y).max(axis=0))
        return np.linalg.det(np.hstack(meeting))


def polytrope():
    """Modes of the polytrope n = 3, Gamma_1 = 5/3, against the direct integration."""
    star = Polytrope(3)
    table = star.structure()
    rows = []
    for ell, guesses in ((1, (7.18, 4.64, 3.38, 1.59, 0.608, 0.293)), (2, (8.98, 3.91, 2.86, 2.22, 0.848, 0.246))):
        solver = ModeSolver(table, build_grid(table, [(ell, omega) for omega in guesses]))
        for guess in guesses:
            omega = solver.eigenfrequency(ell, guess, 0.1 * guess)
            n_p, n_g, n_pg = solver.count_nodes(ell, omega, solver.eigenvector(ell, omega))
            # The integration has to find a mode within 1e-5 of the result.
            reference = brentq(star.mismatch, omega * (1 - 1e-5), omega * (1 + 1e-5), args=(ell,), xtol=1e-12)
            rows.append({"l": ell, "n_p": n_p, "n_g": n_g, "n_pg": n_pg, "omega2": reference**2})
            rows[-1]["relative_difference"] = omega / reference - 1
    return rows


# ---------------------------------------------------------------------------------------------------------------------
# Figure
# ---------------------------------------------------------------------------------------------------------------------


COLOURS = {0: "#257de0", 1: "#f47230", 2: "#00b894"}
MARKERS = {0: "o", 1: "s", 2: "^"}
INK, GREY = "#191919", "#666666"
STYLE = {
    "font.family": "STIXGeneral",
    "mathtext.fontset": "stix",
    "font.size": 12,
    "axes.titlesize": 12,
    "axes.titlelocation": "left",
    "axes.edgecolor": GREY,
    "axes.linewidth": 0.7,
    "axes.labelcolor": INK,
    "xtick.color": GREY,
    "ytick.color": GREY,
    "xtick.labelcolor": INK,
    "ytick.labelcolor": INK,
    "xtick.direction": "in",
    "ytick.direction": "in",
    "legend.frameon": False,
}


def power(value):
    """Number with two digits and a power of ten."""
    digits, exponent = f"{value:.1e}".split("e")
    return rf"${digits}\times10^{{{int(exponent)}}}$"


def compare(axes, folder):
    """Frequency and inertia of all modes against GYRE."""
    files = [np.load(path) for path in sorted(folder.glob("modes_*.npz"))]
    ell, nu, nu_gyre, inertia, inertia_gyre = (
        np.concatenate([file[name] for file in files]) for name in ("l", "nu", "nu_gyre", "E", "E_gyre")
    )
    difference, ratio = np.abs(nu / nu_gyre - 1), inertia / inertia_gyre
    for degree, colour in COLOURS.items():
        k = ell == degree
        style = {"ls": "", "marker": MARKERS[degree], "ms": 4.5, "mew": 0.4, "mec": "white", "color": colour}
        label = f"$l={degree}$, {k.sum()} modes"
        axes[0].loglog(nu[k], difference[k], label=label, **style)
        axes[1].semilogx(inertia_gyre[k], 1e3 * (ratio[k] - 1), label=label, **style)
    low, middle, high = np.percentile(ratio, [5, 50, 95])
    axes[0].set(
        title=f"Frequency: median difference {power(np.median(difference))}, largest {power(difference.max())}",
        xlabel=r"Frequency $\nu$ [$\mu$Hz]",
        ylabel=r"$|\nu/\nu_{\rm GYRE}-1|$",
        ylim=(1e-11, 1e-3),
    )
    axes[1].set(
        title=f"Inertia: median ratio {middle:.5f}, 90% of the modes from {low:.4f} to {high:.4f}",
        xlabel=r"Normalised inertia $E_{\rm GYRE}$",
        ylabel=r"$10^3\,(E/E_{\rm GYRE}-1)$",
    )
    for ax in axes:
        ax.legend(loc="upper left", handletextpad=0.2)


def show_mode(axes, folder, structure, model, star, degree, frequency, inner):
    """Displacement of the mode nearest to a frequency, as stored and weighted with r rho^(1/2)."""
    file = np.load(folder / f"modes_{model}.npz")
    candidates = np.flatnonzero(file["l"] == degree)
    i = candidates[np.argmin(np.abs(file["nu"][candidates] - frequency))]
    x, xi_r, nu = file["x"][1:], file["xi_r"][i, 1:], file["nu"][i]
    _, _, _, u, c1 = structure.at(x)
    weighted = x * np.sqrt(u / c1) * xi_r  # u/c1 is proportional to the density
    axes[0].plot(x, xi_r, color=COLOURS[degree], lw=1)
    # Logarithmic in both directions, and linear below the typical size inside the star. Every second decade is
    # labelled where there are many.
    lowest = int(np.floor(np.log10(np.median(np.abs(xi_r)))))
    axes[0].set_yscale("symlog", linthresh=10.0**lowest, linscale=0.5)
    decades = [k for k in range(0, lowest, -1) if k % 2 == 0 or lowest > -5]
    axes[0].set_ylim(-1, 3)
    axes[0].set_yticks(
        [-(10.0**k) for k in decades] + [0] + [10.0**k for k in decades],
        [f"$-10^{{{k}}}$" for k in decades] + ["0"] + [f"$10^{{{k}}}$" for k in decades],
    )
    axes[1].plot(x, weighted / np.abs(weighted).max(), color=COLOURS[degree], lw=1)
    value = f"{nu:.1f} $\\mu$Hz" if nu < 1e6 else f"{1e-6 * nu:.4f} Hz"
    axes[0].set_title(f"{star}, model {model}\n$l={degree}$, $n_p={file['n_p'][i]}$, $n_g={file['n_g'][i]}$, {value}")
    axes[1].set_xlabel("$r/R$")
    for ax in axes:
        ax.axhline(0, color=GREY, lw=0.5, zorder=0)
        if inner:
            ax.set_xscale("log")
        ax.set_xlim(inner, 1)


def draw(folder, profiles, path):
    """Figure with the comparison of all modes and four example modes."""
    examples = (
        (250, "Sun-like star", 0, 2300, 0),
        (250, "Sun-like star", 1, 2300, 0),
        (400, "Subgiant", 1, 456, 1e-4),
        (13433, "White dwarf", 1, 2.23e6, 0),
    )
    with rc_context(STYLE):
        figure = Figure(figsize=(15, 11.5), layout="constrained")
        top, bottom = figure.subfigures(2, 1, height_ratios=(1, 1.35), hspace=0.03)
        compare(top.subplots(1, 2), folder)
        axes = bottom.subplots(2, 4, sharex="col")
        for column, (model, star, degree, frequency, inner) in zip(axes.T, examples):
            show_mode(column, folder, Structure.from_file(profiles[model]), model, star, degree, frequency, inner)
        axes[0, 0].set_ylabel(r"$\xi_r(r)/\xi_r(R)$")
        axes[1, 0].set_ylabel(r"$r\rho^{1/2}\xi_r$ over its maximum")
        figure.savefig(path, dpi=130)


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("input", type=Path, help="folder with the MESA folders LOGS_*")
    parser.add_argument("output", type=Path, help="folder with the results of eigenmodes.py")
    options = parser.parse_args()

    record = options.output / "validation.json"
    results = json.loads(record.read_text())
    results["known_answers"] = {"homogeneous_sphere": homogeneous_sphere(), "polytrope_n3": polytrope()}
    record.write_text(to_json(results) + "\n")
    print(to_json(results["known_answers"]))
    draw(options.output, dict(find_profiles(options.input)), options.output / "validation.png")


if __name__ == "__main__":
    main()
