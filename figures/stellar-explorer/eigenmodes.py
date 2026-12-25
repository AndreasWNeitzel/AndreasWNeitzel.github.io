#!/usr/bin/env python3
"""Adiabatic eigenfunctions of MESA models at the frequencies found by GYRE.

A GYRE summary file lists the frequency, inertia and node count of each mode, but not the displacement. This script
solves the linear adiabatic oscillation equations again, starting from each listed frequency, and writes the radial
and horizontal displacement of every mode on a grid that resolves it.

Equations
    The system is the full fourth-order one, with the perturbation of the gravitational potential. The variables are
    those of Dziembowski (Unno et al. 1989, Nonradial Oscillations of Stars, sect. 18),

        y1 = xi_r / r,   y2 = (p'/rho + Phi') / (g r),   y3 = Phi' / (g r),   y4 = (dPhi'/dr) / g,

    multiplied by x^(2 - l), with x = r/R, so that they stay finite at the centre. With t = ln x they obey
    dy/dt = A(x, omega) y. The structure enters through V_g = V/Gamma_1, A*, U and c1, and omega is in units of
    (GM/R^3)^(1/2). Radial modes only need y1 and y2 - y3 = p'/(rho g r).

Method
    Each grid interval is crossed with the fourth-order Magnus propagator (Blanes et al. 2009, Phys. Rep. 470, 151;
    Townsend & Teitler 2013, MNRAS 435, 3406). It is exact for constant coefficients, which suits modes with many
    nodes. Propagators and boundary conditions together form a banded matrix D(omega). An eigenfrequency is a zero of
    det D, and the eigenfunction is the null vector of D at that frequency.

Boundary conditions
    Centre: the regular solution. Surface: a decaying wave in an isothermal atmosphere attached to the outermost point
    of the model (Christensen-Dalsgaard 2008, Ap&SS 316, 113; outer_bound = 'JCD' in GYRE), and a potential
    perturbation that vanishes at infinity.

Usage
    python eigenmodes.py INPUT OUTPUT

    INPUT holds the MESA folders LOGS_*, each with profiles.index, profileN.data.GYRE and profileN.data.GYRE.freq.
    OUTPUT receives validation.json and one file modes_<model number>.npz per model, with the arrays

        x                      r/R, from the centre to the outermost point of the model
        l, n_p, n_g, n_pg      degree, numbers of p and g nodes, radial order
        nu, E                  frequency in microhertz, inertia int xi^2 dm / (M xi(R)^2)
        *_gyre                 the values of GYRE for the same quantities
        xi_r, xi_h             displacement (modes, x) in units of the surface value of xi_r

    With the spherical harmonic Y the displacement vector is xi_r Y e_r + xi_h (dY/dtheta e_theta + dY/dphi e_phi /
    sin(theta)).
"""

import argparse
import json
import multiprocessing
import os
import time
from pathlib import Path

import numpy as np
from scipy.integrate import trapezoid
from scipy.interpolate import CubicHermiteSpline
from scipy.linalg import lapack
from scipy.optimize import brentq

G = 6.67430e-8  # CODATA 2018, the value used by MESA and GYRE [cgs]

POINTS = 24  # grid points per local wavelength
MAX_STEP = 0.05  # largest step in ln x
MAX_ORDER = 400  # non-radial modes with more g nodes than this are skipped
MAX_CUTOFF = 10.0  # highest frequency, in units of the acoustic cut-off
BOUNDARIES = ("isothermal", "vacuum", "dziembowski", "unno")


# ---------------------------------------------------------------------------------------------------------------------
# Stellar structure
# ---------------------------------------------------------------------------------------------------------------------


def monotone_cubic(x, table):
    """Monotone cubic interpolant of the columns of a table (Steffen 1990, A&A 239, 443).

    The slope is zero at the centre, where every coefficient is even in x, and that of the last interval at the surface.
    """
    h = np.diff(x)[:, None]
    secant = np.diff(table, axis=0) / h
    below, above = secant[:-1], secant[1:]
    parabola = (below * h[1:] + above * h[:-1]) / (h[:-1] + h[1:])
    slope = np.zeros_like(table)
    slope[1:-1] = np.minimum(np.minimum(np.abs(below), np.abs(above)), 0.5 * np.abs(parabola))
    slope[1:-1] *= np.sign(below) + np.sign(above)
    slope[-1] = secant[-1]
    return CubicHermiteSpline(x, table, slope)


class Structure:
    """Dimensionless structure of a star from the centre to its outermost point.

    The coefficients are V = -dln p/dln r, the Schwarzschild discriminant A* = r N^2/g, U = dln m/dln r,
    c1 = (r/R)^3 M/m and Gamma_1. V is stored as V/x^2, which is finite at the centre.
    """

    def __init__(self, x, v_x2, a_star, u, c1, gamma1, unit=1.0):
        self.x = x
        self.unit = unit  # frequency that corresponds to omega = 1
        self.interpolant = monotone_cubic(x, np.column_stack([v_x2, a_star, u, c1, gamma1]))
        # Acoustic cut-off c/(2H) of an isothermal atmosphere on top of the model.
        v, v_g, _, _, c1_surface = self.at(x[-1])
        self.cutoff = unit * np.sqrt(v**2 / (4 * v_g * c1_surface))
        # Asymptotic large separation 1/(2 int dr/c), with c^2 = g r/V_g.
        _, v_g, _, _, c1 = self.at(x[1:])
        self.large_separation = unit * np.pi / trapezoid(np.sqrt(v_g * c1), np.log(x[1:]))

    def at(self, x):
        """V, V_g, A*, U and c1 at the radii x."""
        v_x2, a_star, u, c1, gamma1 = self.interpolant(x).T
        v = v_x2 * x**2
        return v, v / gamma1, a_star, u, c1

    @classmethod
    def from_file(cls, path):
        """Read a profile written by MESA in GYRE format, version 101. Frequencies are in microhertz."""
        with open(path) as stream:
            points, mass, radius, _, version = stream.readline().split()
        if version != "101":
            raise ValueError(f"{path}: format version {version}, expected 101")
        columns = np.loadtxt(path, skiprows=1)
        r, m, p, rho, n2, gamma1 = columns[:, [1, 2, 4, 6, 8, 9]].T
        if len(r) != int(points) or r[0] <= 0 or np.any(np.diff(r) <= 0):
            raise ValueError(f"{path}: incomplete table or radii out of order")
        mass, radius = float(mass), float(radius)
        x = r / radius
        v_x2 = G * m * rho / (p * r) / x**2
        a_star = r**3 * n2 / (G * m)
        u = 4 * np.pi * rho * r**3 / m
        c1 = x**3 * mass / m

        def with_centre(f, centre=None):
            # The table starts at r > 0. Even functions follow the parabola through the two innermost points.
            if centre is None:
                centre = (x[1] ** 2 * f[0] - x[0] ** 2 * f[1]) / (x[1] ** 2 - x[0] ** 2)
            return np.append(centre, f)

        return cls(
            np.append(0.0, x),
            with_centre(v_x2),
            with_centre(a_star, 0.0),
            with_centre(u, 3.0),
            with_centre(c1),
            with_centre(gamma1),
            1e6 * np.sqrt(G * mass / radius**3) / (2 * np.pi),
        )


# ---------------------------------------------------------------------------------------------------------------------
# Oscillation equations
# ---------------------------------------------------------------------------------------------------------------------


def jacobian(ell, w2, v, v_g, a_star, u, c1):
    """Matrix A of dy/dln x = A y, one per radius, for degree l and squared frequency w2."""
    if ell == 0:
        a = np.empty((len(v), 2, 2))
        a[:, 0, 0] = v_g - 1
        a[:, 0, 1] = -v_g
        a[:, 1, 0] = c1 * w2 - a_star + u
        a[:, 1, 1] = a_star + 3 - u
        return a
    a = np.zeros((len(v), 4, 4))
    a[:, 0, 0] = v_g - 1 - ell
    a[:, 0, 1] = ell * (ell + 1) / (c1 * w2) - v_g
    a[:, 0, 2] = v_g
    a[:, 1, 0] = c1 * w2 - a_star
    a[:, 1, 1] = a_star - u + 3 - ell
    a[:, 1, 2] = -a_star
    a[:, 2, 2] = 3 - u - ell
    a[:, 2, 3] = 1
    a[:, 3, 0] = u * a_star
    a[:, 3, 1] = u * v_g
    a[:, 3, 2] = ell * (ell + 1) - u * v_g
    a[:, 3, 3] = 2 - u - ell
    return a


def dispersion(ell, w2, v, v_g, a_star, u, c1):
    """Discriminant of the local dispersion relation of (y1, y2).

    Where it is negative the mode is a wave with wavenumber (-discriminant)^(1/2)/2 in ln x. Where it is positive the
    mode is evanescent.
    """
    if ell == 0:
        return (a_star - v_g - u + 4) ** 2 - 4 * v_g * (c1 * w2 - a_star + u)
    return (a_star - v_g - u + 4) ** 2 + 4 * (ell * (ell + 1) / (c1 * w2) - v_g) * (c1 * w2 - a_star)


def build_grid(structure, modes, points=POINTS):
    """Radii of the model, refined until every mode has the wanted number of points per wavelength.

    One grid serves all modes (l, omega) of a model. The same density is kept per 2 pi e-foldings in evanescent zones.
    A few radii are added inside the innermost point of the model, down to a tenth of its radius, where the leading
    terms of the regular solution hold.
    """
    x = np.append(structure.x[1] / 10, structure.x[1:])
    t = np.log(x)
    coefficients = structure.at(x)
    wavenumber = np.zeros_like(x)
    for ell, omega in modes:
        wavenumber = np.maximum(wavenumber, 0.5 * np.sqrt(np.abs(dispersion(ell, omega**2, *coefficients))))
    step = np.diff(t)
    density = np.maximum(wavenumber[:-1], wavenumber[1:]) * points / (2 * np.pi)
    parts = np.ceil(step * np.maximum(density, 1 / MAX_STEP)).astype(int)
    start = np.repeat(np.arange(len(step)), parts)
    fraction = np.arange(len(start)) - np.repeat(np.cumsum(parts) - parts, parts)
    refined = np.exp(t[start] + step[start] * fraction / parts[start])
    refined[fraction == 0] = x[:-1]  # keep the radii of the model to the last digit
    return np.append(refined, x[-1])


def exponential(b):
    """Exponentials of a stack of small matrices.

    In a g-mode cavity y2 is much smaller than y1, so the first row and column are balanced against the others. A Taylor
    series of order 11 with scaling and squaring follows.
    """
    row, column = np.abs(b[:, 0, 1:]).max(axis=1), np.abs(b[:, 1:, 0]).max(axis=1)
    balance = np.sqrt((column + 1e-300) / (row + 1e-300))[:, None]
    b = b.copy()
    b[:, 0, 1:] *= balance
    b[:, 1:, 0] /= balance
    norm = np.abs(b).sum(axis=2).max()
    squarings = max(0, int(np.ceil(np.log2(norm / 0.25))))
    b /= 2.0**squarings
    c = 1 / np.cumprod(np.append(1.0, np.arange(1.0, 12.0)))
    one, b2 = np.eye(b.shape[-1]), b @ b
    b3, b4 = b2 @ b, b2 @ b2
    e = c[8] * one + c[9] * b + c[10] * b2 + c[11] * b3
    e = c[4] * one + c[5] * b + c[6] * b2 + c[7] * b3 + b4 @ e
    e = c[0] * one + c[1] * b + c[2] * b2 + c[3] * b3 + b4 @ e
    for _ in range(squarings):
        e = e @ e
    e[:, 0, 1:] /= balance
    e[:, 1:, 0] *= balance
    return e


class ModeSolver:
    """Boundary value problem of one star on one grid."""

    def __init__(self, structure, x, boundary="isothermal"):
        if boundary not in BOUNDARIES:
            raise ValueError(f"unknown outer boundary condition {boundary}")
        self.x, self.boundary = x, boundary
        t = np.log(x)
        self.step = np.diff(t)
        self.coefficients = structure.at(x)
        # Structure at the two Gauss-Legendre points of each interval.
        offset = np.sqrt(3) / 6
        self.gauss = [structure.at(np.exp(t[:-1] + (0.5 + s) * self.step)) for s in (-offset, offset)]

    def propagators(self, ell, w2):
        """Matrices that carry y across each interval: fourth-order Magnus expansion."""
        a1, a2 = (jacobian(ell, w2, *coefficients) for coefficients in self.gauss)
        h = self.step[:, None, None]
        return exponential(h / 2 * (a1 + a2) + np.sqrt(3) / 12 * h**2 * (a2 @ a1 - a1 @ a2))

    def centre_rows(self, ell, w2):
        """Regular solution: displacement as r^(l - 1) and Phi' as r^l, or xi_r as r for a radial mode."""
        _, v_g, _, _, c1 = (c[0] for c in self.coefficients)
        if ell == 0:
            return np.array([[3.0, v_g]])
        return np.array([[c1 * w2, -ell, 0.0, 0.0], [0.0, 0.0, ell, -1.0]])

    def surface_rows(self, ell, w2):
        """Mechanical condition at the outermost point, and Phi' as r^(-l - 1) outside the star."""
        v, v_g, a_star, u, c1 = (c[-1] for c in self.coefficients)
        horizontal = ell * (ell + 1) / (c1 * w2)
        if self.boundary == "vacuum":  # no Lagrangian perturbation of the pressure
            mechanical = [1.0, -1.0, 1.0]
        elif self.boundary == "dziembowski":  # Dziembowski 1971, Acta Astron. 21, 289
            mechanical = [1 + (horizontal - 4 - c1 * w2) / v, -1.0, 1 + (horizontal - ell - 1) / v]
        else:
            # In an atmosphere with constant coefficients y1 and y2 vary as x^chi. The root chi with an energy density
            # that falls outwards is kept. Above the cut-off the roots are complex, and the real part is used, as in
            # GYRE. The atmosphere is isothermal, or keeps the local A* and U (Unno et al. 1989).
            u_atmosphere = u
            if self.boundary == "isothermal":
                a_star, u_atmosphere = v - v_g, 0.0
            a11, a12, a13 = v_g - 3, horizontal - v_g, v_g
            a21, a22, a23 = c1 * w2 - a_star, a_star + 1 - u_atmosphere, -a_star
            chi = 0.5 * (a11 + a22 - np.sqrt(max((a11 - a22) ** 2 + 4 * a12 * a21, 0.0)))
            ratio = (chi - a11) / a12
            # A second part of y1 and y2 is driven by Phi' and varies as y3 does, x^(-l).
            determinant = (a11 + ell) * (a22 + ell) - a12 * a21
            driven1 = (a12 * a23 - a13 * (a22 + ell)) / determinant
            driven2 = (a21 * a13 - a23 * (a11 + ell)) / determinant
            mechanical = [ratio, -1.0, driven2 - ratio * driven1]
        if ell == 0:
            return np.array([mechanical[:2]])
        return np.array([[*mechanical, 0.0], [u, 0.0, ell + 1.0, 1.0]])

    def factorise(self, ell, omega):
        """LU factors of D(omega), with the sign and the logarithm of its determinant.

        Rows: conditions at the centre, propagator equations S_k y_k - y_(k+1) = 0, conditions at the surface.
        """
        w2 = omega**2
        s = self.propagators(ell, w2)
        centre, surface = self.centre_rows(ell, w2), self.surface_rows(ell, w2)
        half, size, last = len(centre), s.shape[-1], s.shape[0] * s.shape[-1]
        width = 3 * half - 1  # bandwidth on either side of the diagonal
        band = np.zeros((3 * width + 1, last + size), order="F")  # LAPACK storage: row 2 width + i - j, column j
        for column in range(size):
            for row in range(half):
                band[2 * width + row - column, column] = centre[row, column]
                band[2 * width + half + row - column, last + column] = surface[row, column]
            for row in range(size):
                band[2 * width + half + row - column, column:last:size] = s[:, row, column]
        band[2 * width - half, size:] = -1.0
        lu, pivots, _ = lapack.dgbtrf(band, width, width, overwrite_ab=True)
        diagonal = lu[2 * width]
        swaps = np.count_nonzero(pivots != np.arange(len(pivots)))
        sign = np.prod(np.sign(diagonal)) * (-1) ** swaps
        with np.errstate(divide="ignore"):
            logarithm = np.log(np.abs(diagonal)).sum()
        return lu, pivots, width, sign, logarithm

    def eigenfrequency(self, ell, guess, spacing):
        """Zero of the determinant nearest to a guess, or nan if there is none within one and a half mode spacings."""
        sign = self.factorise(ell, guess)[3]
        if sign == 0:
            return guess
        reach, step = 0.0, 1e-7 * guess
        while reach < 1.5 * spacing:
            inner, reach = reach, reach + step
            found = [
                self.refine(ell, guess + side * inner, guess + side * reach)
                for side in (-1, 1)
                if self.factorise(ell, guess + side * reach)[3] != sign
            ]
            if found:
                return min(found, key=lambda omega: abs(omega - guess))
            step = min(3 * step, 0.05 * spacing)
        return np.nan

    def refine(self, ell, a, b):
        """Zero of the determinant between a and b."""
        scale = self.factorise(ell, a)[4]

        def determinant(omega):
            _, _, _, sign, logarithm = self.factorise(ell, omega)
            return sign * np.exp(logarithm - scale) if sign else 0.0

        return brentq(determinant, min(a, b), max(a, b), xtol=1e-13 * a, rtol=1e-14)

    def eigenvector(self, ell, omega):
        """Null vector of D by inverse iteration: one row (y1, ...) per grid point, nan if it does not settle."""
        lu, pivots, width, _, _ = self.factorise(ell, omega)
        diagonal = lu[2 * width]
        # A pivot below the rounding error is zero. What replaces it only sets the scale of the null vector.
        diagonal[np.abs(diagonal) < np.finfo(float).eps * np.abs(diagonal).max()] = 1e-30
        y = np.ones(lu.shape[1])
        for _ in range(4):
            previous = y
            y, _ = lapack.dgbtrs(lu, width, width, previous, pivots)
            y /= y[np.argmax(np.abs(y))]
        if not np.abs(y - previous).max() < 1e-9:
            y[:] = np.nan
        return y.reshape(len(self.x), -1)

    def displacement(self, ell, omega, y):
        """xi_r and xi_h in units of the surface value of xi_r, and the normalised inertia.

        The inertia is int xi^2 dm / (M xi(R)^2) with xi^2 = xi_r^2 + l(l + 1) xi_h^2, the E_norm of GYRE.
        """
        _, _, _, u, c1 = self.coefficients
        xi_r = self.x ** (ell - 1.0) * y[:, 0]
        xi_h = self.x ** (ell - 1.0) * y[:, 1] / (c1 * omega**2) if ell else np.zeros_like(xi_r)
        xi_r, xi_h = xi_r / xi_r[-1], xi_h / xi_r[-1]
        square = xi_r**2 + ell * (ell + 1) * xi_h**2
        shell = u * self.x**3 / c1  # dm/dln r in units of M
        inertia = trapezoid(square * shell, np.log(self.x)) / square[-1]
        return xi_r, xi_h, inertia

    def count_nodes(self, ell, omega, y):
        """Numbers n_p and n_g of nodes with p and g character, and the radial order n_pg.

        A node of y1 is of p type when (y1, y2) turns anticlockwise there with increasing r, of g type otherwise
        (Eckart, Scuflaire, Osaki). Dipole modes need the displacement relative to the centre of mass of the sphere
        inside r (Takata 2006, PASJ 58, 893). The conventions for n_p and n_pg are those of GYRE.
        """
        _, _, _, u, c1 = self.coefficients
        y1, y2 = y[:, 0], y[:, 1]
        if ell == 1:
            shift = (u * y[:, 0] + y[:, 3] - y[:, 2]) / 3
            y1, y2 = y1 - shift, y2 - c1 * omega**2 * shift
        # Inside the innermost turning point the mode has no node, only rounding noise around zero. Radii closer than
        # 1e-7 in ln r are one place: MESA resolves a density jump with several of them, and y1 is continuous there.
        keep = np.append(True, self.step > 1e-7)
        keep[: np.argmax(dispersion(ell, omega**2, *self.coefficients) < 0)] = False
        y1, y2 = y1[keep], y2[keep]
        k = np.flatnonzero(y1[:-1] * y1[1:] < 0)
        rise = y1[k + 1] - y1[k]
        y2_node = y2[k] - y1[k] * (y2[k + 1] - y2[k]) / rise
        n_p, n_g = int(np.sum(rise * y2_node < 0)), int(np.sum(rise * y2_node > 0))
        if ell == 0:
            n_p += 1  # the node at the centre
        return n_p, n_g, n_p - n_g + int(ell == 1 and n_p >= n_g)


# ---------------------------------------------------------------------------------------------------------------------
# One model
# ---------------------------------------------------------------------------------------------------------------------


def read_frequencies(path):
    """GYRE summary table as a dictionary of columns."""
    with open(path) as stream:
        lines = [line.split() for line in stream if line.strip()]
    header = next(i for i, line in enumerate(lines) if "E_norm" in line)
    columns = dict(zip(lines[header], np.array(lines[header + 1 :], dtype=float).T))
    table = {name: columns[name].astype(int) for name in ("l", "n_p", "n_g", "n_pg")}
    return table | {"nu": columns["Re(freq)"], "E": columns["E_norm"]}


def classify(table, structure, max_order):
    """Reason to leave out each entry of the summary table, or 'keep', and the large separation in microhertz."""
    nu, ell, n_p, n_g = (table[name] for name in ("nu", "l", "n_p", "n_g"))
    radial = np.sort(nu[ell == 0])
    separation = np.median(np.diff(radial)) if len(radial) > 1 else structure.large_separation
    # The p nodes of a resolved mode follow nu = (n_p + l/2 + 1.2) dnu within a few orders.
    resolved = (ell == 0) | (np.abs(n_p - (nu / separation - 1.2 - ell / 2)) < 4)
    reason = np.full(len(nu), "keep", dtype=object)
    reason[(ell > 0) & (n_g > max_order)] = "g order above limit"
    reason[~resolved] = "unresolved by GYRE"
    # Far above the cut-off no atmosphere reflects a wave. The boundary condition still gives solutions there, but they
    # are not modes of the star: the range of the frequency scan was wrong.
    reason[nu > MAX_CUTOFF * structure.cutoff] = "far above acoustic cut-off"
    return reason, separation


def solve_model(job):
    """Solve the modes of one model, write its file and return the numbers for the validation."""
    model, path, output, points, max_order = job
    begin = time.time()
    structure = Structure.from_file(path)
    table = read_frequencies(f"{path}.freq")
    reason, separation = classify(table, structure, max_order)
    labels = ("l", "n_p", "n_g", "n_pg", "nu")
    listed = [dict(zip(labels, row)) for row in zip(*(table[name].tolist() for name in labels))]
    selected = np.flatnonzero(reason == "keep")
    guesses = [(listed[i]["l"], listed[i]["nu"] / structure.unit) for i in selected]
    solver = ModeSolver(structure, build_grid(structure, guesses, points))
    finer = ModeSolver(structure, build_grid(structure, guesses, 2 * points))

    modes, comparison = [], []
    for i, (ell, guess) in zip(selected, guesses):
        spacing = 1 / (structure.unit / separation + listed[i]["n_g"] / guess)  # local distance between modes
        omega = solver.eigenfrequency(ell, guess, spacing)
        y = solver.eigenvector(ell, omega) if np.isfinite(omega) else np.nan
        if not np.all(np.isfinite(y)):
            reason[i] = "not converged"
            continue
        n_p, n_g, n_pg = solver.count_nodes(ell, omega, y)
        xi_r, xi_h, inertia = solver.displacement(ell, omega, y)
        mode = {"l": ell, "n_p": n_p, "n_g": n_g, "n_pg": n_pg, "nu": omega * structure.unit, "E": inertia}
        mode |= {f"{name}_gyre": table[name][i].item() for name in ("n_p", "n_g", "n_pg", "nu", "E")}
        modes.append(mode | {"xi_r": xi_r, "xi_h": xi_h})
        ratios = {
            "difference": omega / guess - 1,
            "difference_in_spacings": (omega - guess) / spacing,
            "change_with_twice_the_points": finer.eigenfrequency(ell, omega, spacing) / omega - 1,
            "inertia_ratio": inertia / mode["E_gyre"],
        }
        comparison.append(mode | ratios)

    # Radial modes feel the surface most, so they tell which outer boundary condition GYRE has used.
    boundary_test = {}
    for boundary in BOUNDARIES:
        tested = ModeSolver(structure, solver.x, boundary)
        radial = [guess for ell, guess in guesses if ell == 0]
        boundary_test[boundary] = [
            tested.eigenfrequency(0, guess, separation / structure.unit) / guess - 1 for guess in radial
        ]

    if modes:
        # The centre itself is added to the grid. Only dipole modes move it.
        arrays = {name: np.array([mode[name] for mode in modes]) for name in modes[0]}
        for name in ("xi_r", "xi_h"):
            centre = np.where(arrays["l"] == 1, arrays[name][:, 0], 0.0)
            arrays[name] = np.column_stack([centre, arrays[name]]).astype(np.float32)
        np.savez(Path(output) / f"modes_{model}.npz", x=np.append(0.0, solver.x), **arrays)
    return {
        "model": model,
        "file": "/".join(Path(path).parts[-2:]),
        "large_separation": separation,
        "acoustic_cutoff": structure.cutoff,
        "grid_points": len(solver.x) + 1,
        "seconds": time.time() - begin,
        "listed_by_gyre": len(listed),
        "delivered": len(modes),
        "frequency_difference": spread([mode["difference"] for mode in comparison]) if modes else None,
        "inertia_ratio": distribution([mode["inertia_ratio"] for mode in comparison]) if modes else None,
        "boundary_test": boundary_test,
        "modes": comparison,
        "left_out": [mode | {"reason": why} for mode, why in zip(listed, reason) if why != "keep"],
    }


# ---------------------------------------------------------------------------------------------------------------------
# All models
# ---------------------------------------------------------------------------------------------------------------------


def spread(values):
    """Median, 95th percentile and maximum of the absolute values."""
    values = np.abs(values)
    return {"median": np.median(values), "p95": np.percentile(values, 95), "max": np.max(values)}


def distribution(values):
    """Extremes and percentiles of the values."""
    return dict(zip(("min", "p05", "median", "p95", "max"), np.percentile(values, [0, 5, 50, 95, 100])))


def summarise(reports):
    """Comparison with GYRE over all models."""
    modes = [{"model": report["model"]} | mode for report in reports for mode in report["modes"]]
    reasons = [mode["reason"] for report in reports for mode in report["left_out"]]
    orders = ("n_p", "n_g", "n_pg")
    recounted = [mode for mode in modes if any(mode[name] != mode[f"{name}_gyre"] for name in orders)]
    return {
        "counts": {
            "models": len(reports),
            "models_with_modes": sum(report["delivered"] > 0 for report in reports),
            "listed_by_gyre": sum(report["listed_by_gyre"] for report in reports),
            "delivered": len(modes),
            "left_out": {reason: reasons.count(reason) for reason in sorted(set(reasons))},
        },
        "frequency": {
            "relative_difference_from_gyre": spread([mode["difference"] for mode in modes]),
            "difference_in_mode_spacings": spread([mode["difference_in_spacings"] for mode in modes]),
            "relative_change_with_twice_the_points": spread([mode["change_with_twice_the_points"] for mode in modes]),
        },
        "outer_boundary_radial_modes_against_gyre": {
            boundary: spread(np.concatenate([report["boundary_test"][boundary] for report in reports]))
            for boundary in BOUNDARIES
        },
        "inertia": {
            "definition": "int xi^2 dm / (M xi(R)^2) with xi^2 = xi_r^2 + l(l+1) xi_h^2",
            "ratio_to_gyre": distribution([mode["inertia_ratio"] for mode in modes]),
        },
        "nodes": {"same_as_gyre": len(modes) - len(recounted), "different": recounted},
    }


def to_json(value, indent=""):
    """JSON text in which every innermost list or dictionary takes one line."""
    if isinstance(value, float):
        return f"{value:.7g}" if np.isfinite(value) else "null"
    if not isinstance(value, dict | list):
        return json.dumps(value)
    if isinstance(value, dict):
        opening, closing = "{}"
        rows = [f"{json.dumps(str(key))}: {to_json(item, indent + ' ')}" for key, item in value.items()]
        items = value.values()
    else:
        opening, closing = "[]"
        rows = [to_json(item, indent + " ") for item in value]
        items = value
    if not any(isinstance(item, dict | list) for item in items):
        return opening + ", ".join(rows) + closing
    return f"{opening}\n" + ",\n".join(f"{indent} {row}" for row in rows) + f"\n{indent}{closing}"


def find_profiles(folder):
    """Model number and path of every profile that has a GYRE summary file."""
    profiles = []
    for index in sorted(Path(folder).glob("LOGS_*/profiles.index")):
        for model, _, number in np.loadtxt(index, skiprows=1, dtype=int, ndmin=2):
            path = index.parent / f"profile{number}.data.GYRE"
            if path.exists() and Path(f"{path}.freq").exists():
                profiles.append((int(model), str(path)))
    return sorted(profiles)


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("input", type=Path, help="folder with the MESA folders LOGS_*")
    parser.add_argument("output", type=Path, help="folder for modes_<model number>.npz and validation.json")
    parser.add_argument("--points", type=int, default=POINTS, help="grid points per wavelength (default %(default)s)")
    parser.add_argument("--max-order", type=int, default=MAX_ORDER, help="largest n_g to solve (default %(default)s)")
    parser.add_argument(
        "--workers", type=int, default=min(3, os.cpu_count() or 1), help="processes (default %(default)s)"
    )
    options = parser.parse_args()

    begin = time.time()
    options.output.mkdir(parents=True, exist_ok=True)
    settings = (str(options.output), options.points, options.max_order)
    jobs = [(*profile, *settings) for profile in find_profiles(options.input)]
    # The matrices are small, so one thread per process is fastest.
    os.environ["OPENBLAS_NUM_THREADS"] = os.environ["OMP_NUM_THREADS"] = "1"
    with multiprocessing.get_context("spawn").Pool(options.workers) as pool:
        reports = pool.map(solve_model, jobs, chunksize=1)

    summary = summarise(reports)
    run = {"points_per_wavelength": options.points, "processes": options.workers, "seconds": time.time() - begin}
    text = to_json({"run": run} | summary | {"models": reports})
    (options.output / "validation.json").write_text(text + "\n")

    counts, difference = summary["counts"], summary["frequency"]["relative_difference_from_gyre"]
    print(f"{counts['delivered']} of {counts['listed_by_gyre']} modes in {counts['models_with_modes']} models")
    print("left out:", ", ".join(f"{number} {reason}" for reason, number in counts["left_out"].items()))
    print("frequency difference: median {median:.1e}, 95% {p95:.1e}, maximum {max:.1e}".format(**difference))
    print(f"{run['seconds']:.0f} s")


if __name__ == "__main__":
    main()
