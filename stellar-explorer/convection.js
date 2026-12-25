// Convection in a ring, for the boiling layer of the cut star. Two dimensions, Boussinesq, on a grid that is even in
// angle and in log radius, where the equations have the same form at every depth: vorticity and temperature are carried
// by the flow (semi-Lagrangian, cubic), the stream function follows from the vorticity by a Fourier transform in angle
// and a tridiagonal solve in radius. The gas is heated throughout and cooled at the top, as in a star: narrow cool plumes
// fall, broad warm gas rises between them. It shows the motion, not the speeds of the model.
(() => {
  "use strict";

  class Convection {
    // nt cells in angle (a power of two), inner edge at the fraction rb of the outer radius
    constructor(nt, rb, seed = 7) {
      this.nt = nt;
      this.L = this.fit = Math.log(1 / rb); // fit: the depth of ring that the width of the present cells belongs to
      this.ns = Math.max(24, Math.min(nt, Math.round((this.L * nt) / (2 * Math.PI)) + 1));
      this.ds = this.L / (this.ns - 1);
      this.dth = (2 * Math.PI) / nt;
      const n = nt * this.ns;
      this.T = new Float32Array(n); this.W = new Float32Array(n); this.P = new Float32Array(n);
      this.T2 = new Float32Array(n); this.W2 = new Float32Array(n);
      this.us = new Float32Array(n); this.ut = new Float32Array(n);
      this.mean = new Float32Array(this.ns); this.rms = new Float32Array(this.ns);
      this.re = new Float64Array(n); this.im = new Float64Array(n);
      this.out = new Uint8Array(n * 4);
      this.g = 0.002;
      // in two dimensions the energy gathers in one swirl around the whole ring, which a star does not show: the widest orders are held back
      this.calm = rb > 0.4 ? [0, 0.2, 0.4, 0.6, 0.8] : [0, 0.08, 0.2, 0.35, 0.5, 0.7, 0.85];
      let s = seed >>> 0; // mulberry32, so that every visit starts from the same flow
      this.rand = () => { s = (s + 0x6d2b79f5) >>> 0; let t = Math.imul(s ^ (s >>> 15), 1 | s); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
      // twiddles, bit reversal, and the elimination factors of the radial solve for every angular order
      this.cos = new Float64Array(nt / 2); this.sin = new Float64Array(nt / 2);
      for (let k = 0; k < nt / 2; k++) { this.cos[k] = Math.cos((2 * Math.PI * k) / nt); this.sin[k] = Math.sin((2 * Math.PI * k) / nt); }
      this.rev = new Uint16Array(nt);
      const bits = Math.log2(nt);
      for (let k = 0; k < nt; k++) { let r = 0; for (let b = 0; b < bits; b++) if (k & (1 << b)) r |= 1 << (bits - 1 - b); this.rev[k] = r; }
      const { ns } = this;
      this.cp = new Float64Array((nt / 2 + 1) * ns);
      for (let m = 0; m <= nt / 2; m++) {
        const d = -2 - m * m * this.ds * this.ds;
        let c = 0;
        for (let j = 1; j < ns - 1; j++) { c = 1 / (d - c); this.cp[m * ns + j] = c; }
      }
      this.r2 = new Float64Array(ns);
      for (let j = 0; j < ns; j++) this.r2[j] = Math.exp(2 * (j * this.ds - this.L));
      for (let j = 0; j < ns; j++) for (let i = 0; i < nt; i++) this.T[j * nt + i] = 0.5 + 0.2 * (this.rand() - 0.5);
    }

    // go on from the flow of another ring, at the same share of the depth. In a ring of quite another depth the cells are made
    // wider or narrower in angle to stay as round as they were: many copies side by side, or a part of the old ring closed
    // with a soft seam at the pole.
    take(b) {
      const { nt, ns, T, W } = this, r = b.fit / this.L, wide = r > 1.5 ? Math.round(r) : r < 0.62 ? r : 1, seam = 0.06, slow = b.ns / ns;
      const at = (q, j0, fy, turn) => { const x = (turn - Math.floor(turn)) * b.nt, i0 = Math.min(x | 0, b.nt - 1), fx = x - i0, i1 = (i0 + 1) % b.nt; return (1 - fy) * ((1 - fx) * q[j0 * b.nt + i0] + fx * q[j0 * b.nt + i1]) + fy * ((1 - fx) * q[(j0 + 1) * b.nt + i0] + fx * q[(j0 + 1) * b.nt + i1]); };
      for (let j = 0; j < ns; j++) {
        const y = Math.min((j / (ns - 1)) * (b.ns - 1), b.ns - 1.001), j0 = y | 0, fy = y - j0;
        for (let i = 0; i < nt; i++) {
          const a = i / nt, k = j * nt + i, f = wide < 1 ? Math.max(0, (a - 1 + seam) / seam) : 0;
          T[k] = at(b.T, j0, fy, a * wide); W[k] = at(b.W, j0, fy, a * wide);
          if (f > 0) { T[k] += f * (at(b.T, j0, fy, (a - 1) * wide) - T[k]); W[k] += f * (at(b.W, j0, fy, (a - 1) * wide) - W[k]); }
          W[k] *= slow; // as many cells a step as before
        }
      }
      this.fit = b.fit / wide; this.g = Math.max(1e-5, Math.min(0.02, (b.g * this.L * b.ns * b.ns) / (b.L * ns * ns)));
      if (wide !== 1) for (let k = 0; k < 14; k++) this.stir(); // fine structure, which the old ring did not have at this size
      return wide !== 1;
    }

    fft(re, im, o, dir) {
      const { nt, rev, cos, sin } = this;
      for (let k = 0; k < nt; k++) {
        const r = rev[k];
        if (r > k) { let t = re[o + k]; re[o + k] = re[o + r]; re[o + r] = t; t = im[o + k]; im[o + k] = im[o + r]; im[o + r] = t; }
      }
      for (let len = 2; len <= nt; len <<= 1) {
        const half = len >> 1, step = nt / len;
        for (let a = o; a < o + nt; a += len) {
          for (let k = 0, t = 0; k < half; k++, t += step) {
            const wr = cos[t], wi = dir * sin[t], p = a + k, q = p + half;
            const xr = re[q] * wr - im[q] * wi, xi = re[q] * wi + im[q] * wr;
            re[q] = re[p] - xr; im[q] = im[p] - xi; re[p] += xr; im[p] += xi;
          }
        }
      }
    }

    // stream function from vorticity: psi_ss - m^2 psi = -r^2 w for every order m, zero at both edges
    solve() {
      const { nt, ns, re, im, W, P, r2, ds, cp } = this;
      for (let j = 0; j < ns; j++) {
        const o = j * nt, f = -r2[j] * ds * ds;
        for (let i = 0; i < nt; i++) { re[o + i] = W[o + i] * f; im[o + i] = 0; }
      }
      // two real rows at a time as one complex row
      for (let j = 1; j + 1 < ns; j += 2) {
        const a = j * nt, b = a + nt;
        for (let i = 0; i < nt; i++) im[a + i] = re[b + i];
        this.fft(re, im, a, -1);
        for (let k = 0; k <= nt / 2; k++) {
          const q = (nt - k) % nt, xr = re[a + k], xi = im[a + k], yr = re[a + q], yi = im[a + q];
          re[b + k] = 0.5 * (xi + yi); im[b + k] = -0.5 * (xr - yr);
          re[a + k] = 0.5 * (xr + yr); im[a + k] = 0.5 * (xi - yi);
        }
      }
      for (let m = 0; m <= nt / 2; m++) {
        const c = m * ns, w = m < this.calm.length ? this.calm[m] : 1;
        let pr = 0, pi = 0;
        for (let j = 1; j < ns - 1; j++) {
          const k = j * nt + m, g = cp[c + j];
          pr = (re[k] - pr) * g; pi = (im[k] - pi) * g;
          re[k] = pr; im[k] = pi;
        }
        pr = 0; pi = 0;
        for (let j = ns - 2; j > 0; j--) {
          const k = j * nt + m, g = cp[c + j];
          pr = re[k] - g * pr; pi = im[k] - g * pi;
          re[k] = pr * w; im[k] = pi * w;
        }
      }
      const inv = 1 / nt;
      for (let j = 1; j + 1 < ns; j += 2) {
        const a = j * nt, b = a + nt, last = j + 1 === ns - 1;
        for (let k = 0; k <= nt / 2; k++) {
          const q = (nt - k) % nt, ar = re[a + k], ai = im[a + k], br = last ? 0 : re[b + k], bi = last ? 0 : im[b + k];
          re[a + k] = ar - bi; im[a + k] = ai + br;
          if (q !== k) { re[a + q] = ar + bi; im[a + q] = -ai + br; }
        }
        this.fft(re, im, a, 1);
        for (let i = 0; i < nt; i++) { P[a + i] = re[a + i] * inv; if (!last) P[b + i] = im[a + i] * inv; }
      }
    }

    // one step; the buoyancy is steered so that the fastest gas crosses about two cells
    step(pace = 2) {
      const { nt, ns, T, W, P, T2, W2, us, ut, r2, ds, dth } = this, m = nt - 1;
      let fast = 0; this.fit += (this.L - this.fit) * 0.02;
      // speed in cells per step
      for (let j = 0; j < ns; j++) {
        const o = j * nt, u = j < ns - 1 ? o + nt : o, d = j ? o - nt : o, fs = 0.5 / (dth * ds * r2[j]), ft = (j && j < ns - 1 ? 0.5 : 1) / (ds * dth * r2[j]);
        for (let i = 0; i < nt; i++) {
          us[o + i] = (P[o + ((i + 1) & m)] - P[o + ((i - 1) & m)]) * fs;
          ut[o + i] = -(P[u + i] - P[d + i]) * ft;
          const v = us[o + i] * us[o + i];
          if (v > fast) fast = v;
        }
      }
      this.g = Math.max(1e-5, Math.min(0.02, this.g * (fast > pace * pace ? 0.97 : 1.02)));
      for (let j = 0; j < ns; j++) {
        const o = j * nt;
        for (let i = 0; i < nt; i++) {
          const c = o + i;
          let y = j - us[c], x = i - ut[c];
          y = y < 0 ? 0 : y > ns - 1.001 ? ns - 1.001 : y;
          const j0 = y | 0, fy = y - j0, i0 = Math.floor(x), fx = x - i0;
          const wx0 = fx * (-0.5 + fx * (1 - 0.5 * fx)), wx1 = 1 + fx * fx * (1.5 * fx - 2.5), wx2 = fx * (0.5 + fx * (2 - 1.5 * fx)), wx3 = 0.5 * fx * fx * (fx - 1);
          const wy0 = fy * (-0.5 + fy * (1 - 0.5 * fy)), wy1 = 1 + fy * fy * (1.5 * fy - 2.5), wy2 = fy * (0.5 + fy * (2 - 1.5 * fy)), wy3 = 0.5 * fy * fy * (fy - 1);
          const a0 = (i0 - 1) & m, a1 = i0 & m, a2 = (i0 + 1) & m, a3 = (i0 + 2) & m;
          const b0 = (j0 ? j0 - 1 : 0) * nt, b1 = j0 * nt, b2 = b1 + nt, b3 = (j0 + 2 < ns ? j0 + 2 : ns - 1) * nt;
          let v = wy0 * (wx0 * T[b0 + a0] + wx1 * T[b0 + a1] + wx2 * T[b0 + a2] + wx3 * T[b0 + a3]) + wy1 * (wx0 * T[b1 + a0] + wx1 * T[b1 + a1] + wx2 * T[b1 + a2] + wx3 * T[b1 + a3])
            + wy2 * (wx0 * T[b2 + a0] + wx1 * T[b2 + a1] + wx2 * T[b2 + a2] + wx3 * T[b2 + a3]) + wy3 * (wx0 * T[b3 + a0] + wx1 * T[b3 + a1] + wx2 * T[b3 + a2] + wx3 * T[b3 + a3]);
          T2[c] = v < 0 ? 0 : v > 1.2 ? 1.2 : v;
          const gx = 1 - fx, gy = 1 - fy;
          W2[c] = gy * (gx * W[b1 + a1] + fx * W[b1 + a2]) + fy * (gx * W[b2 + a1] + fx * W[b2 + a2]);
        }
      }
      // buoyancy, a little friction, cooling at the top, heating everywhere that keeps the mean where it is
      let sum = 0;
      for (let k = nt; k < nt * (ns - 1); k++) sum += T2[k];
      const heat = 0.02 * (0.55 - sum / (nt * (ns - 2))), gb = (this.g * 0.5) / dth, base = this.L < 1 ? 0.05 : 0.012;
      for (let j = 0; j < ns; j++) {
        const o = j * nt, edge = j === 0 || j === ns - 1;
        const top = Math.exp(-(ns - 1 - j) / 1.6) * 0.3, low = Math.exp(-j / 1.6) * base;
        for (let i = 0; i < nt; i++) {
          const c = o + i, l = o + ((i - 1) & m), r = o + ((i + 1) & m), u = edge ? c : c + nt, d = edge ? c : c - nt;
          T[c] = T2[c] + 0.015 * (T2[l] + T2[r] + T2[u] + T2[d] - 4 * T2[c]) + heat - top * T2[c] + low * (1 - T2[c]);
          W[c] = edge ? 0 : (W2[c] + 0.03 * (W2[l] + W2[r] + W2[u] + W2[d] - 4 * W2[c]) - gb * (T2[r] - T2[l])) * 0.998;
        }
      }
      for (let k = 0; k < 3; k++) T[(ns - 3) * nt + ((this.rand() * nt) | 0)] -= 0.12 * this.rand();
      if (this.L > 1) this.stir();
      this.solve();
    }

    // In a deep envelope the plumes from the surface lose themselves long before the base, though the gas there is just as
    // unstable: warm and cool patches of a width that goes with the radius keep every depth moving.
    stir() {
      const { nt, ns, T } = this, m = nt - 1;
      for (let k = 0; k < (nt * ns) / 5000; k++) {
        const j0 = 3 + this.rand() * (ns - 6), i0 = this.rand() * nt, w = 3 + 5 * this.rand(), a = 0.11 * (this.rand() - 0.55);
        const n = Math.ceil(2.2 * w);
        for (let j = Math.max(1, Math.ceil(j0 - n)); j < Math.min(ns - 1, j0 + n); j++) {
          for (let i = Math.ceil(i0 - n); i < i0 + n; i++) T[j * nt + (i & m)] += a * Math.exp(-((j - j0) ** 2 + (i - i0) ** 2) / (w * w));
        }
      }
    }

    // temperature against the mean of its depth, in units of its usual spread, and the velocity in cells a step, as bytes
    texture() {
      const { nt, ns, T, us, ut, out, mean } = this;
      let all = 0;
      for (let j = 0; j < ns; j++) {
        let s = 0, v = 0;
        for (let i = 0; i < nt; i++) s += T[j * nt + i];
        s /= nt;
        for (let i = 0; i < nt; i++) v += (T[j * nt + i] - s) ** 2;
        mean[j] = s; this.rms[j] = Math.sqrt(v / nt); all += this.rms[j] / ns;
      }
      for (let j = 0; j < ns; j++) {
        const f = 52 / (0.6 * this.rms[j] + 0.4 * all + 1e-3);
        for (let i = 0; i < nt; i++) {
          const c = j * nt + i, q = c * 4, a = 128 + f * (T[c] - mean[j]), b = 128 + 50 * us[c], d = 128 + 50 * ut[c];
          out[q] = a < 0 ? 0 : a > 255 ? 255 : a;
          out[q + 1] = b < 0 ? 0 : b > 255 ? 255 : b;
          out[q + 2] = d < 0 ? 0 : d > 255 ? 255 : d;
          out[q + 3] = 255;
        }
      }
      return out;
    }
  }

  if (typeof module !== "undefined") module.exports = Convection;
  else self.Convection = Convection;
})();
