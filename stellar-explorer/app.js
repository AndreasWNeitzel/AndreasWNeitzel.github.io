// Stellar Explorer: the page around the star. One state (the moment in the star's life, the depth pointed at, the view) and
// one draw per part: the star (star.js), the HR diagram, the plots, the river of time. The interiors are the 94 stored
// models of the run; between them only the surface moves on, step by step through the run's own history.
(() => {
  "use strict";
  const $ = (id) => document.getElementById(id), S = window.SEStar, D = Math.PI / 180;
  const root = document.documentElement, still = matchMedia("(prefers-reduced-motion: reduce)"), wide = matchMedia("(min-width: 1000px) and (min-height: 560px)");
  const clamp = (v, a, b) => Math.min(b, Math.max(a, v)), mix = (a, b, f) => a + (b - a) * f;
  const smooth = (a, b, x) => { x = clamp((x - a) / (b - a), 0, 1); return x * x * (3 - 2 * x); };
  const tex = (s) => window.katex.renderToString(s, { throwOnError: false });
  const G = { rsun: 6.957e10, teff: 5772 };

  const TEXT = window.SETEXT || {};
  const NAMES = ["Pre-main sequence", "Main sequence", "Subgiant", "Red giant", "Helium flash", "Red clump", "Asymptotic giant", "Post-AGB", "White dwarf"];
  const SHARE = [1.08, 1.08, 1.0, 1.75, 1.0, 1.0, 1.12, 1.04, 0.98]; // width of each phase on the river
  const STORY = TEXT.story || NAMES.map(() => "");

  // ---------------------------------------------------------------- numbers as people read them
  const sup = (n) => `<sup>${n < 0 ? "−" : ""}${Math.abs(n)}</sup>`;
  const group = (v) => Math.round(v).toLocaleString("en-GB");
  const digits = (v, n = 3) => { const a = Math.abs(v); if (a === 0) return "0"; const d = Math.max(0, n - 1 - Math.floor(Math.log10(a))); return a >= 1000 ? group(v) : v.toFixed(Math.min(d, 6)); };
  const sci = (lg, n = 2) => { if (lg > -2.01 && lg < 4) return digits(10 ** lg, n + 1); let e = Math.floor(lg), m = (10 ** (lg - e)).toFixed(n); if (+m >= 10) { e++; m = (1).toFixed(n); } return `${m} × 10${sup(e)}`; };
  const span = (y, short) => {
    const u = y >= 0.995e9 ? [y / 1e9, "billion years", "Gyr"] : y >= 0.995e6 ? [y / 1e6, "million years", "Myr"] : [Math.round(y / 1000) * 1000, "years", "yr"];
    const n = u[1] === "years" || (u[0] >= 9.95 && u[1] === "million years") ? group(u[0]) : u[0].toFixed(1);
    return `${n} ${short ? u[2] : u[1]}`;
  };

  // ---------------------------------------------------------------- the data
  let A = null, head = null, at = null, M = [], H = {}, B = [];
  async function read(url, onPart) {
    const r = await fetch(url);
    if (!r.ok) throw new Error(`${r.status} for ${url}`);
    let buf;
    const total = +r.headers.get("content-length");
    if (onPart && r.body && total) {
      const parts = [], rd = r.body.getReader(); let got = 0;
      for (;;) { const { done, value } = await rd.read(); if (done) break; parts.push(value); got += value.length; onPart(Math.min(1, got / total)); }
      buf = await new Blob(parts).arrayBuffer();
    } else buf = await r.arrayBuffer();
    const n = new DataView(buf).getUint32(4, true), h = JSON.parse(new TextDecoder().decode(new Uint8Array(buf, 8, n)));
    const T = { float32: Float32Array, float64: Float64Array, uint16: Uint16Array, int16: Int16Array, uint8: Uint8Array, int8: Int8Array, int32: Int32Array, float16: Uint16Array }, a = {};
    for (const [k, v] of Object.entries(h.arrays)) a[k] = { ...v, d: new T[v.type](buf, 8 + n + v.at, v.n) };
    return { head: h, arrays: a };
  }
  const half = (b) => { const e = (b >> 10) & 31, m = b & 1023, v = e ? (1 + m / 1024) * 2 ** (e - 15) : (m / 1024) * 2 ** -14; return b & 32768 ? -v : v; }; // a 16-bit float
  const kept = new Map();
  function column(name, i) {
    const key = name + i;
    if (kept.has(key)) return kept.get(key);
    const e = A[name], s = e.d.subarray(at[i], at[i + 1]);
    let v;
    if (!e.lo) v = Float32Array.from(s);
    else { const f = (e.hi[i] - e.lo[i]) / 65534; v = Float32Array.from(s, (q) => (q === 65535 ? NaN : e.lo[i] + q * f)); }
    if (kept.size > 1600) kept.clear();
    kept.set(key, v);
    return v;
  }
  const envelope = (m) => [...m.conv].reverse().find((z) => z[1] > 0.95 && z[1] - z[0] > 0.012) || null;
  // how much the core is drawn larger when it is enlarged: so that the helium core takes a fifth of the radius
  function stretch(m) {
    const x = m.he || 0.1;
    if (x > 0.19) return 0;
    let a = 0.01, b = 16;
    for (let k = 0; k < 40; k++) { const c = (a + b) / 2; if (S.toDrawn(x, c) < 0.2) a = c; else b = c; }
    return a;
  }
  // the zones by name, centre to surface
  function zones(m) {
    const out = [], env = envelope(m);
    if (m.co) out.push({ a: 0, b: m.co, name: "carbon and oxygen" });
    // once most of the helium at the centre has burnt, what is left of it is a layer
    const burnt = !m.co && m.he && column("Y", M.indexOf(m))[0] < 0.5 ? m.conv.find((z) => z[0] === 0) : null;
    const he = m.he && m.he > (m.co || 0) * 1.02 ? { a: burnt ? burnt[1] : m.co || 0, b: m.he, name: m.co || burnt ? "helium" : "helium core" } : null;
    if (he) out.push(he);
    const from = m.he || 0;
    for (const z of m.conv) if (z !== env && z[1] - z[0] > 0.3 * z[1] && z[1] > 1e-6) out.push({ a: z[0], b: z[1], name: z[0] === 0 ? "convective core" : "convective shell", inner: true });
    if (env) { if (env[0] - from > 0.05 * env[0]) out.push({ a: from, b: env[0], name: "radiative zone" }); out.push({ a: env[0], b: 1, name: "convective envelope" }); } else out.push({ a: from, b: 1, name: m.he > 0.5 ? "hydrogen and helium" : "radiative zone" });
    return out;
  }
  const zoneAt = (m, x) => { const z = zones(m), i = z.findIndex((q) => q.inner && x >= q.a && x <= q.b); return i >= 0 ? z[i] : z.find((q) => !q.inner && x >= q.a && x <= q.b) || z[z.length - 1]; };
  // 1 for a star with a blue surface: its inside is drawn from blue to white instead of from red to white
  const hotOf = (i) => smooth(4.0, 4.35, H.logTeff[M[i].row]);
  // what star.js needs of one stored model
  function interior(i) {
    const m = M[i], L = 10 ** H.logL[m.row], all = m.LH + m.LHe;
    return {
      x: column("x", i), T: column("logT", i), P: column("logP", i), eH: column("logEpsH", i), eHe: column("logEpsHe", i), H: column("logH", i), N: column("logN", i), conv: Array.from(A.conv.d.subarray(at[i], at[i + 1])),
      burnH: m.bh ? 0.35 + 0.65 * Math.sqrt(m.LH / all) : 0, burnHe: m.bhe ? 0.35 + 0.65 * Math.sqrt(m.LHe / all) : 0,
      envelope: envelope(m), core: (m.bhe && m.bhe[2]) || (m.bh && m.bh[2]) || 0.1, waves: true, hot: hotOf(i), dim: Math.max(H.logR[m.row] > -0.5 ? 0.9 : 0.74, Math.min(1, 0.5 + (0.5 * all) / (0.2 * L))), // a white dwarf has no fire left inside
    };
  }
  // and of the surface at one step of the history: granules grow with the scale height, T R / M in units of the Sun's
  function surface(row) {
    const T = 10 ** H.logTeff[row], R = 10 ** H.logR[row], c = S.starColour(T), cell = clamp((0.0021 * R * T) / (H.mass[row] * G.teff), 0.0005, 0.24);
    const cool = 1 - smooth(7000, 8600, T), giant = smooth(0.006, 0.026, cell), hot = smooth(7000, 16000, T);
    const sky = [0, 1, 2, 3].map((k) => mix(mix([1.0, 1.0, 1.0, 0.9][k], [0.55, 0.3, 0.7, 0.12][k], giant), [1.5, 0.2, 0.5, 0][k], hot));
    const warm = [1, 0.84, 0.62].map((v, k) => mix(v, c[k], mix(0.35, 0.8, giant))), blue = [0.8, 0.9, 1].map((v, k) => mix(v, c[k], 0.6));
    return { teff: T, cell, gas: cool * (0.035 + 0.075 * smooth(0.004, 0.09, cell)), coarse: smooth(0.012, 0.05, cell), gain: 1 + 1.6 * hot, sky, skyCol: warm.map((v, k) => mix(v, blue[k], hot)) };
  }

  // ---------------------------------------------------------------- state
  const st = { u: 0, row: 0, i: 5, lens: "inside", scale: "auto", L: 0, x: 0, mode: 0, play: false, yaw: 0, tilt: 16 * D, open: 0, cut: true, drag: null };
  let star = null, starOn = false, plain = false, look = "dark", quality = 1, skinRow = -1, sentMode, sentModel = -1, modes = null, pending, later = 0;
  const cache = new Map(); // the oscillation modes read so far

  // ---- moment in life: u from 0 to 1 along the river, a step of the history, a stored model
  const U = [0];
  { const all = SHARE.reduce((a, b) => a + b); for (const s of SHARE) U.push(U[U.length - 1] + s / all); }
  const phaseOf = (row) => { let k = 0; while (k < 8 && row >= B[k + 1]) k++; return k; };
  const uOf = (row) => { const k = phaseOf(row); return U[k] + ((U[k + 1] - U[k]) * (row - B[k])) / Math.max(1, B[k + 1] - B[k]); };
  const rowOf = (u) => { let k = 0; while (k < 8 && u >= U[k + 1]) k++; return Math.min(H.age.length - 1, Math.round(B[k] + ((u - U[k]) / (U[k + 1] - U[k])) * (B[k + 1] - B[k]))); };
  let uModel = [];
  const nearest = (u) => { let b = 0; for (let k = 1; k < uModel.length; k++) if (Math.abs(uModel[k] - u) < Math.abs(uModel[b] - u)) b = k; return b; };

  function setRow(row, u = uOf(row)) {
    st.u = u; st.row = row;
    const i = nearest(u);
    if (i !== st.i || sentModel !== i) setModel(i);
    now(); river(); hrNow(); wake();
  }
  function setModel(i) {
    st.i = i;
    if (star && sentModel !== i) { star.model(interior(i)); sentModel = i; }
    st.mode = -1; pending = undefined; clearTimeout(later); later = 0;
    if (st.lens === "modes" && cache.has(M[i].model) && !glide) loadModes();
    else { if (st.lens === "modes") later = setTimeout(loadModes, glide || st.scrub ? 110 : 0); plots(); } // the modes of a model that is only passed by are not read
    tools(); marks();
  }
  let glide = null;
  function goTo(i, ms = 520) { // to a stored model, through the steps between
    i = clamp(i, 0, M.length - 1);
    const from = st.u, to = uModel[i];
    if (still.matches || Math.abs(from - to) < 1e-6) { glide = null; setRow(M[i].row, to); return; }
    glide = { from, to, t: 0, ms, i };
  }

  const enlarged = () => { const m = M[st.i], L = stretch(m); if (L < 0.6) return 0; return st.scale === "core" || (st.scale === "auto" && m.he > 0 && m.he < 0.02) ? L : 0; };

  // ---------------------------------------------------------------- the star now
  let lastPhase = -1;
  function now() {
    const r = st.row, k = phaseOf(r), T = 10 ** H.logTeff[r], since = H.age[r] - H.age[B[k]];
    if (k !== lastPhase) { $("phase").textContent = NAMES[k]; $("story").textContent = STORY[k]; lastPhase = k; }
    const age = H.age[r], all = (k < 8 ? H.age[B[k + 1]] : H.age[H.age.length - 1]) - H.age[B[k]];
    $("age").innerHTML = `${age < 1 ? "The first model of the run" : `${span(age)} old`}<small>${since < 500 ? "This phase has just begun" : span(since) === span(age) ? `This phase lasts ${span(all)}` : `${span(since)} into this phase`}</small>`;
    $("f-t").innerHTML = `${group(T)} <small>K</small>`;
    $("f-l").innerHTML = `${digits(10 ** H.logL[r])} <small>L<sub>☉</sub></small>`;
    $("f-r").innerHTML = `${digits(10 ** H.logR[r])} <small>R<sub>☉</sub></small>`;
    $("f-m").innerHTML = `${H.mass[r].toFixed(3)} <small>M<sub>☉</sub></small>`;
  }

  // ---------------------------------------------------------------- drawing on canvases
  function board(c) { // a canvas at device resolution, in css units
    const b = c.getBoundingClientRect(), d = Math.min(window.devicePixelRatio || 1, 3), w = Math.max(1, b.width), h = Math.max(1, b.height);
    if (c.width !== Math.round(w * d) || c.height !== Math.round(h * d)) { c.width = Math.round(w * d); c.height = Math.round(h * d); }
    const g = c.getContext("2d"); g.setTransform(d, 0, 0, d, 0, 0); g.clearRect(0, 0, w, h); g.lineJoin = "round"; g.lineCap = "round";
    return { g, w, h };
  }
  const css = (n) => getComputedStyle(root).getPropertyValue(n).trim();
  let ink = {};
  function palette() {
    look = root.dataset.theme || (matchMedia("(prefers-color-scheme: light)").matches ? "light" : "dark"); root.dataset.look = look;
    const L = look === "light";
    ink = { ink: L ? "#1d1813" : "#f4ede2", ink2: L ? "#4d453c" : "#c3b9ab", muted: L ? "#6d6459" : "#9c9284", grid: L ? "rgba(60,40,20,.13)" : "rgba(255,236,210,.12)", axis: L ? "rgba(60,40,20,.42)" : "rgba(255,236,210,.38)", conv: L ? "rgba(214,96,28,.10)" : "rgba(255,122,48,.105)", ground: L ? "247,243,234" : "0,0,0", H: L ? "#985900" : "#ffc861", He: L ? "#2f62b8" : "#a9c6ff", Z: L ? "#5b6672" : "#c9d3dd", hot: L ? "#b34209" : "#ff9a4d", cool: L ? "#2463c0" : "#74b0ff" };
  }
  // linear light to a screen colour, as star.js does it; on paper the light tones are deepened until they can be read
  const show = (c) => {
    let v = c.map((q) => 1 - Math.exp(-(q ** 1.22) * 1.45));
    if (look === "light") { const y = 0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2], f = Math.min(1, 0.21 / y); v = v.map((q) => q * f); }
    return `rgb(${v.map((q) => Math.round(255 * (q <= 0.0031308 ? 12.92 * q : 1.055 * q ** (1 / 2.4) - 0.055))).join(",")})`;
  };
  const bodyOf = (T) => { const was = look; look = "dark"; const c = colourOf(T); look = was; return c; };
  const colourOf = (T) => { const h = smooth(6500, 14000, T), c = S.starColour(T); return show(look === "light" ? c : c.map((v, k) => v * 1.7 + h * [0.30, 0.34, 0.6][k])); };
  const font = (g, px, w = 400) => { g.font = `${w} ${px}px Geist, system-ui, sans-serif`; };
  function pow10(g, n, x, y, align = "right") { // 10 to the n
    font(g, 12); const a = g.measureText("10").width; const s = `${n < 0 ? "−" : ""}${Math.abs(n)}`; font(g, 10); const b = g.measureText(s).width;
    const x0 = align === "right" ? x - a - b : align === "center" ? x - (a + b) / 2 : x;
    g.textAlign = "left"; font(g, 12); g.fillText("10", x0, y); font(g, 10); g.fillText(s, x0 + a, y - 5);
  }

  // ---------------------------------------------------------------- the HR diagram
  const hr = { box: null, X: null, Y: null, pts: null };
  function hrTrack() {
    const { g, w, h } = board($("hr-track")), x0 = 40, x1 = w - 6, y0 = 22, y1 = h - 46, low = y1 - y0 < 110; // a low plot carries no radii and every second power of ten
    const lt = [5.06, 3.42], ll = [-1.75, 3.75], X = (t) => x0 + ((t - lt[0]) / (lt[1] - lt[0])) * (x1 - x0), Y = (l) => y1 - ((l - ll[0]) / (ll[1] - ll[0])) * (y1 - y0);
    hr.X = X; hr.Y = Y; hr.w = w; hr.h = h;
    g.save(); g.beginPath(); g.rect(x0, y0, x1 - x0, y1 - y0); g.clip();
    // constant radius
    g.setLineDash([2, 5]); g.strokeStyle = ink.axis; g.lineWidth = 1;
    if (!low) for (let k = -2; k <= 2; k++) { g.beginPath(); for (const t of lt) g.lineTo(X(t), Y(2 * k + 4 * (t - Math.log10(G.teff)))); g.stroke(); }
    g.setLineDash([]); g.restore();
    g.fillStyle = ink.muted; font(g, 12); g.textBaseline = "alphabetic";
    for (let l = -1; l <= 3; l++) { g.strokeStyle = ink.grid; g.beginPath(); g.moveTo(x0, Y(l)); g.lineTo(x1, Y(l)); g.stroke(); if (low && l % 2 === 0) continue; if (l === 0) { g.textAlign = "right"; font(g, 12); g.fillText("1", x0 - 6, Y(l) + 4); } else if (l === 1) { g.textAlign = "right"; font(g, 12); g.fillText("10", x0 - 6, Y(l) + 4); } else pow10(g, l, x0 - 6, Y(l) + 4); }
    g.textAlign = "center"; font(g, 12);
    const taken = [];
    for (const T of [100000, 3000, 10000, 30000, 5000]) { const x = X(Math.log10(T)); g.strokeStyle = ink.grid; g.beginPath(); g.moveTo(x, y0); g.lineTo(x, y1); g.stroke(); const s = group(T), half = g.measureText(s).width / 2, c = clamp(x, x0 + half - 6, x1 - half + 5); if (taken.some((q) => Math.abs(q[0] - c) < q[1] + half + 7)) continue; taken.push([c, half]); g.fillStyle = ink.muted; g.fillText(s, c, y1 + 17); }
    // radii, written where the lines leave the plot
    g.fillStyle = ink.muted; font(g, 12);
    const t0 = Math.log10(G.teff);
    if (!low) for (const [k, s] of [[-2, "0.01"], [-1, "0.1"]]) { g.textAlign = "right"; g.fillText(`${s} R☉`, X((ll[0] - 2 * k) / 4 + t0) - 6, y1 - 7); }
    if (!low) for (const [k, s] of [[0, "1"], [1, "10"], [2, "100"]]) { g.textAlign = "right"; g.fillText(`${s} R☉`, X((ll[1] - 2 * k) / 4 + t0) - 2, y0 + 12); }
    // the track, coloured by temperature, thinned to what the screen can show
    const pts = []; let px = -99, py = -99;
    for (let r = 0; r < H.age.length; r++) { const x = X(H.logTeff[r]), y = Y(H.logL[r]); if (Math.hypot(x - px, y - py) > 0.7 || r === H.age.length - 1) { pts.push([x, y, r]); px = x; py = y; } }
    hr.pts = pts;
    g.lineWidth = 1.9; g.lineCap = "butt";
    for (let k = 1; k < pts.length; k++) { g.strokeStyle = colourOf(10 ** H.logTeff[pts[k][2]]); g.beginPath(); g.moveTo(pts[k - 1][0], pts[k - 1][1]); g.lineTo(pts[k][0] + (pts[k][0] - pts[k - 1][0]) * 0.15, pts[k][1] + (pts[k][1] - pts[k - 1][1]) * 0.15); g.stroke(); }
    // names at the track, the more important first, each only where it is free
    font(g, 13); hr.names = [];
    for (const [s, T, l, dx, dy, al] of [["main sequence", 5786, 0.06, -10, 12, "right"], ["white dwarf", 38500, -0.3, -12, 4, "right"], ["red giant branch", 3700, 2.35, -16, 0, "right"], ["post-AGB", 26000, 2.97, 0, 20, "center"], ["red clump", 4628, 1.66, -12, -5, "right"]]) {
      const x = X(Math.log10(T)) + dx, y = Y(l) + dy, tw = g.measureText(s).width, l0 = al === "right" ? x - tw : x - tw / 2;
      if (l0 < x0 + 2 || hr.names.some((b) => l0 < b[1] + 8 && l0 + tw > b[0] - 8 && Math.abs(y - b[2]) < 17)) continue;
      hr.names.push([l0, l0 + tw, y, s]);
    }
    const ax = $("hr").querySelector(".ax-x"), ay = $("hr").querySelector(".ax-y");
    ax.style.left = `${(x0 + x1) / 2}px`; ax.style.top = `${y1 + 21}px`; ax.style.transform = "translateX(-50%)";
    ay.style.left = "0"; ay.style.top = "-4px";
    hrNow();
  }
  function hrNow() {
    if (!hr.X) return;
    const { g } = board($("hr-now")), r = st.row, x = hr.X(H.logTeff[r]), y = hr.Y(H.logL[r]); g.translate(40, 40);
    const c = bodyOf(10 ** H.logTeff[r]);
    // what is still to come stands back
    g.strokeStyle = `rgba(${ink.ground},${look === "dark" ? 0.26 : 0.42})`; g.lineWidth = 3.2; g.beginPath();
    let on = false; for (const p of hr.pts) if (p[2] > r) { if (on) g.lineTo(p[0], p[1]); else { g.moveTo(x, y); g.lineTo(p[0], p[1]); on = true; } }
    g.stroke();
    const R = 5 + 1.9 * (H.logR[r] + 1.8);
    font(g, 13); g.textAlign = "left"; g.textBaseline = "alphabetic";
    for (const [a, b, v, s] of hr.names) { if (Math.hypot(x - clamp(x, a, b), y - clamp(y, v - 11, v + 3)) < R + 7) continue; g.fillStyle = `rgba(${ink.ground},.72)`; g.fillRect(a - 3, v - 12, b - a + 6, 16); g.fillStyle = ink.ink2; g.fillText(s, a, v); }
    if (look === "dark") { const q = g.createRadialGradient(x, y, R * 0.6, x, y, R * 3.4); q.addColorStop(0, c.replace("rgb", "rgba").replace(")", ",.5)")); q.addColorStop(1, c.replace("rgb", "rgba").replace(")", ",0)")); g.fillStyle = q; g.beginPath(); g.arc(x, y, R * 3.4, 0, 7); g.fill(); }
    g.fillStyle = c; g.beginPath(); g.arc(x, y, R, 0, 7); g.fill(); g.strokeStyle = look === "dark" ? "rgba(0,0,0,.8)" : "#1d1813"; g.lineWidth = 1.3; g.stroke();
  }

  // ---------------------------------------------------------------- the river of time
  const rv = {};
  function riverBack() {
    const { g, w, h } = board($("river-back")), tight = h < 160, yTop = tight ? 38 : 42, half = tight ? 23 : 30, yc = yTop + half, y2 = yc + half + 7, y3 = y2 + (tight ? 16 : 22), bare = h < 130;
    Object.assign(rv, { w, h, yc, half, y2, y3, bare });
    rv.thick = (lr) => 2.4 + (half - 2.4) * clamp((lr + 1.81) / 4.1, 0, 1) ** 1.7;
    const n = Math.round(w * 2), end = H.age[H.age.length - 1], age0 = 0;
    // the star as a band: as thick as the star is large (log radius), in its own colour
    for (let k = 0; k < n; k++) { const r = rowOf((k + 0.5) / n), t = rv.thick(H.logR[r]); g.fillStyle = bodyOf(10 ** H.logTeff[r]); g.fillRect((k / n) * w, yc - t, w / n + 0.6, 2 * t); }
    { const q = g.createLinearGradient(0, yc - half, 0, yc + half), s = look === "dark" ? ["rgba(0,0,0,.5)", "rgba(0,0,0,.62)"] : ["rgba(120,60,10,.24)", "rgba(90,40,10,.4)"]; q.addColorStop(0, s[0]); q.addColorStop(0.42, "rgba(0,0,0,0)"); q.addColorStop(1, s[1]); g.globalCompositeOperation = "source-atop"; g.fillStyle = q; g.fillRect(0, yc - half, w, 2 * half); g.globalCompositeOperation = "source-over"; }
    if (look === "light") for (const s of [-1, 1]) { g.beginPath(); for (let k = 0; k <= n; k++) g.lineTo((k / n) * w, yc + s * rv.thick(H.logR[rowOf(Math.min(k / n, 0.99999))])); g.strokeStyle = "rgba(70,40,15,.55)"; g.lineWidth = 1; g.stroke(); }
    // the same phases in true time
    const X = (a) => ((a - age0) / (end - age0)) * w; rv.X = X;
    if (!bare) for (let k = 0; k < 9; k++) {
      const a = X(H.age[B[k]]), b = X(k < 8 ? H.age[B[k + 1]] : end);
      g.fillStyle = colourOf(10 ** H.logTeff[Math.round((B[k] + B[k + 1]) / 2)]); g.fillRect(a, y3, Math.max(b - a, 0.7), 4);
      if (k) { g.strokeStyle = ink.axis; g.lineWidth = 1; g.beginPath(); g.moveTo(U[k] * w, y2); g.lineTo(a, y3 - 2); g.stroke(); }
    }
    if (!bare) { g.fillStyle = ink.muted; font(g, 13); g.textBaseline = "alphabetic"; g.textAlign = "left"; const long = "The same phases in true time", fits = (a, b) => g.measureText(a + b).width < w - 14, brief = !fits(long, span(end)), truth = brief && !fits(long, span(end, true)) ? "In true time" : long; g.fillText(truth, 0, y3 + 20); g.textAlign = "right"; g.fillText(span(end, brief), w, y3 + 20); }
    // names
    const unit = Math.min(...SHARE.map((s, k) => (U[k + 1] - U[k]) * w)), short = unit < 124;
    $("chapters").innerHTML = NAMES.map((n, k) => `<span style="left:${(U[k] * 100).toFixed(2)}%" data-k="${k}"><b>${short ? ["Birth", "Main sequence", "Subgiant", "Red giant", "Flash", "Clump", "AGB", "Post-AGB", "White dwarf"][k] : n}</b>${span((k < 8 ? H.age[B[k + 1]] : end) - H.age[B[k]], short)}</span>`).join("");
    rv.solo = unit < 92; river();
  }
  function river() {
    if (!rv.w) return;
    const { g, w } = board($("river-now")), x = st.u * w, r = st.row, t = rv.thick(H.logR[r]), c = bodyOf(10 ** H.logTeff[r]);
    g.fillStyle = `rgba(${ink.ground},${look === "dark" ? 0.2 : 0.4})`; g.fillRect(x, rv.yc - rv.half - 1, w - x, 2 * rv.half + 2);
    const R = Math.max(t, 4.5);
    if (look === "dark") { const q = g.createRadialGradient(x, rv.yc, R * 0.8, x, rv.yc, R + 16); q.addColorStop(0, c.replace("rgb", "rgba").replace(")", ",.55)")); q.addColorStop(1, c.replace("rgb", "rgba").replace(")", ",0)")); g.fillStyle = q; g.beginPath(); g.arc(x, rv.yc, R + 16, 0, 7); g.fill(); }
    g.fillStyle = c; g.beginPath(); g.arc(x, rv.yc, R, 0, 7); g.fill(); g.strokeStyle = look === "dark" ? "#fff" : "#1d1813"; g.lineWidth = 1.3; g.stroke();
    if (!rv.bare) { const a = rv.X(H.age[r]); g.fillStyle = ink.ink; g.fillRect(a - 0.8, rv.y3 - 4, 1.6, 12); }
    const k = phaseOf(r); for (const e of $("chapters").children) { e.classList.toggle("on", +e.dataset.k === k); e.style.visibility = rv.solo && +e.dataset.k !== k ? "hidden" : ""; if (rv.solo) { e.style.left = "0"; } }
    $("river").setAttribute("aria-valuenow", st.i); $("river").setAttribute("aria-valuetext", `${NAMES[k]}, ${span(H.age[r])}`);
  }

  // ---------------------------------------------------------------- plots on one radius axis
  const PAD = 38; // room for the tick labels
  const rx = (x, w) => PAD + S.toDrawn(x, st.L) * (w - PAD), xr = (px, w) => S.toRadius(clamp((px - PAD) / (w - PAD), 0, 1), st.L);
  function radiusAxis(g, w, y, rows) {
    const c = [0, 1]; if (st.L >= 1) for (let k = -6; k < 0; k++) c.push(10 ** k); if (st.L < 4) c.push(0.2, 0.4, 0.6, 0.8);
    c.sort((a, b) => a - b); const used = [];
    const order = [0, 1, ...c.filter((v) => v > 0 && v < 1).sort((a, b) => (st.L < 1 ? (a >= 0.2 ? -1 : 1) - (b >= 0.2 ? -1 : 1) : Math.abs(Math.log10(b)) % 1 - Math.abs(Math.log10(a)) % 1 || b - a))];
    g.lineWidth = 1; g.fillStyle = ink.muted; g.textBaseline = "alphabetic";
    for (const v of order) {
      const x = rx(v, w); if (used.some((q) => Math.abs(q - x) < 34)) continue; used.push(x);
      if (v) { g.strokeStyle = ink.grid; g.beginPath(); for (const [a, b] of rows) { g.moveTo(x, a); g.lineTo(x, b); } g.stroke(); }
      if (v > 0 && v < 0.01) pow10(g, Math.round(Math.log10(v)), x, y + 17, "center"); else { font(g, 12); g.textAlign = v === 1 ? "right" : "center"; g.fillText(String(v), v === 1 ? w : x, y + 17); }
    }
  }
  function shade(g, w, rows) { // where the gas is convective
    const m = M[st.i]; g.fillStyle = ink.conv;
    for (const z of m.conv) { const a = rx(z[0], w), b = rx(z[1], w); if (b - a > 0.8) for (const [y0, y1] of rows) g.fillRect(a, y0, b - a, y1 - y0); }
  }
  function curve(g, w, x, v, Y, stroke, width = 1.9) {
    g.beginPath(); let on = false, lx = -9, ly = -9;
    for (let k = 0; k < x.length; k++) { const q = v[k]; if (!isFinite(q)) { on = false; continue; } const X = rx(x[k], w), y = Y(q); if (on && Math.abs(X - lx) < 0.25 && Math.abs(y - ly) < 0.25) continue; if (on) g.lineTo(X, y); else g.moveTo(X, y); on = true; lx = X; ly = y; }
    g.strokeStyle = stroke; g.lineWidth = width; g.stroke();
  }
  function depthColours(g, w, i, alpha = 1) { // the colours of the star's own inside, along the axis
    const q = g.createLinearGradient(PAD, 0, w, 0), x = column("x", i), T = column("logT", i), hot = hotOf(i), lift = look === "light" ? [0, 0, 0] : hot > 0.5 ? [0.03, 0.08, 0.18] : [0.16, 0.06, 0.02]; let k = 0;
    for (let j = 0; j <= 48; j++) { const r = S.toRadius(j / 48, st.L); while (k < x.length - 2 && x[k + 1] < r) k++; const c = show(S.ramp(alpha < 1 ? Math.min(T[k], 6.98) : T[k], hot).map((v, q) => v * 1.45 + lift[q])); q.addColorStop(j / 48, alpha < 1 ? c.replace("rgb", "rgba").replace(")", `,${alpha})`) : c); }
    return q;
  }
  // whole powers of ten along an axis: as many as have room, two at least
  function powers(g, lo, hi, Y, top, end) {
    const all = []; for (let e = Math.ceil(lo); e <= hi; e++) { const y = Y(e); if (y > top && y < end) all.push([e, y]); }
    let s = 1; while (s < all.length - 1 && Math.abs(all[s][1] - all[0][1]) < 17) s++;
    let some = all.filter(([e]) => e % s === 0); if (some.length < 2) some = [all[0], all[all.length - 1]].filter((v, k, a) => v && a.indexOf(v) === k);
    for (const [e, y] of some) if (e === 0 || e === 1) { font(g, 12); g.textAlign = "right"; g.fillText(e ? "10" : "1", PAD - 6, y + 4); } else pow10(g, e, PAD - 6, y + 4);
  }
  // a range that holds two whole powers of ten
  function decades(lo, hi) {
    const e = Math.max(0.05 * (hi - lo), 0.05); lo -= e; hi += e; if (Math.floor(hi) - Math.ceil(lo) >= 1) return [lo, hi];
    const cost = (a) => Math.max(0, lo - a) + Math.max(0, a + 1 - hi), a = [Math.floor(lo), Math.ceil(lo)].reduce((p, q) => (cost(q) < cost(p) ? q : p)); return [Math.min(lo, a - 0.12), Math.max(hi, a + 1.12)];
  }
  const spare = document.createElement("canvas");
  function under(g, w, y0, y1, colour, path) { // a fill that fades out towards the axis
    const d = Math.min(window.devicePixelRatio || 1, 3), h = y1 - y0; if (h < 2) return;
    spare.width = Math.round(w * d); spare.height = Math.round(h * d); const q = spare.getContext("2d"); q.setTransform(d, 0, 0, d, 0, -y0 * d);
    path(q); q.fillStyle = colour; q.fill(); const f = q.createLinearGradient(0, y0, 0, y1); f.addColorStop(0, "rgba(0,0,0,0)"); f.addColorStop(1, "rgba(0,0,0,.94)"); q.globalCompositeOperation = "destination-out"; q.fillStyle = f; q.fillRect(0, y0, w, h);
    g.drawImage(spare, 0, y0, w, h);
  }
  const near = (x, r) => { let a = 0, b = x.length - 1; while (b - a > 1) { const c = (a + b) >> 1; if (x[c] <= r) a = c; else b = c; } return r - x[a] < x[b] - r ? a : b; };
  const QUANTITIES = [
    { name: "Temperature", sym: "T", key: "logT", unit: "K" },
    { name: "Density", sym: "\\rho", key: "logRho", unit: "g cm" + sup(-3) },
    { name: "Pressure", sym: "P", key: "logP", unit: "dyn cm" + sup(-2) },
    { name: "Energy from fusion", sym: "\\varepsilon", key: "logEpsH", key2: "logEpsHe", name2: "Energy from contraction", sym2: "\\varepsilon_\\mathrm{grav}", unit: "erg g" + sup(-1) + " s" + sup(-1) },
    { name: "Opacity", sym: "\\kappa", key: "logKappa", unit: "cm" + sup(2) + " g" + sup(-1) },
    { name: "Composition", sym: "X_i", key: "X", unit: "" },
  ];
  function label(box, id, html, cls, x, y) {
    let e = box.querySelector(`[data-id="${id}"]`);
    if (!e) { e = document.createElement("span"); e.dataset.id = id; box.append(e); }
    if (e.className !== cls) e.className = cls;
    if (e.dataset.html !== html) { e.innerHTML = html; e.dataset.html = html; }
    if (x !== null) e.style.left = `${x}px`;
    e.style.top = `${y}px`;
  }
  const symbols = {};
  const sym = (s) => symbols[s] || (symbols[s] = tex(s));

  function plots() {
    if (!A) return;
    wake();
    if (st.lens === "modes") { modePlots(); return; }
    const box = $("strips"), { g, w, h } = board(box.firstElementChild), i = st.i, x = column("x", i), foot = 26, list = (h - foot) / QUANTITIES.length < 80 ? QUANTITIES.filter((q) => q.key !== "logP") : QUANTITIES, n = list.length, each = (h - foot) / n; // a low window leaves the pressure out
    for (const e of box.querySelectorAll("[data-id]")) if (+e.dataset.id.slice(1) >= n) e.remove();
    const m = M[i], k = near(x, st.x), top = 22, zone = zoneAt(m, st.x);
    const rows = list.map((_, j) => [j * each + top - 2, (j + 1) * each - 7]); shade(g, w, rows); radiusAxis(g, w, h - foot, rows);
    const fill = depthColours(g, w, i, look === "light" ? 0.30 : 0.42), line = depthColours(g, w, i);
    list.forEach((q, j) => {
      const y0 = j * each + top, y1 = (j + 1) * each - 7, shrinks = q.key2 && m.LH + m.LHe < 0.2 * 10 ** H.logL[m.row] && column("logEpsG", i).some(Number.isFinite), burnsH = m.bh || (m.LH > 0 && !m.bhe); let v = column(shrinks ? "logEpsG" : q.key, i), v2 = q.key2 && !shrinks ? column(q.key2, i) : null, lo, hi, val;
      if (q.name === "Composition") { lo = 0; hi = 1; } else if (v2) {
        const a = burnsH ? Math.max(...v) : -9, b = m.bhe ? Math.max(...v2) : -9; hi = Math.max(a, b); lo = hi - 6; if (hi < -8) { hi = 1; lo = -5; }
      } else if (shrinks) { hi = -99; for (const p of v) if (p > hi) hi = p; lo = hi - 5; hi += 0.4; } else { lo = Infinity; hi = -Infinity; for (let p = 0; p < v.length; p++) if (x[p] < 0.9995) { if (v[p] < lo) lo = v[p]; if (v[p] > hi) hi = v[p]; } [lo, hi] = decades(lo, hi); }
      const Y = (a) => y1 - ((clamp(a, lo - 0.5, hi + 0.5) - lo) / (hi - lo)) * (y1 - y0);
      g.save(); g.beginPath(); g.rect(PAD, y0 - 2, w - PAD, y1 - y0 + 3); g.clip();
      if (q.name === "Composition") { curve(g, w, x, column("X", i), Y, ink.H); curve(g, w, x, column("Y", i), Y, ink.He); curve(g, w, x, Float32Array.from(x, (_, p) => 1 - column("X", i)[p] - column("Y", i)[p]), Y, ink.Z, 1.5); } else if (v2) { if (burnsH) curve(g, w, x, v, Y, ink.H); if (m.bhe) curve(g, w, x, v2, Y, ink.He); } else if (shrinks) curve(g, w, x, v, Y, line, 2); else {
        under(g, w, y0 - 2, y1, fill, (q2) => { q2.beginPath(); q2.moveTo(PAD, y1); for (let p = 0; p < x.length; p++) q2.lineTo(rx(x[p], w), Y(v[p])); q2.lineTo(w, y1); q2.closePath(); }); curve(g, w, x, v, Y, line, 2);
      }
      g.restore();
      g.fillStyle = ink.muted; g.strokeStyle = ink.axis; g.lineWidth = 1; g.beginPath(); g.moveTo(PAD, y0 - 2); g.lineTo(PAD, y1); g.stroke();
      if (q.name === "Composition") { font(g, 12); g.textAlign = "right"; g.fillText("1", PAD - 6, Y(1) + 6); g.fillText("0", PAD - 6, Y(0) + 2); } else powers(g, lo, hi, Y, y0 + 2, y1);
      if (q.name === "Composition") { const a = column("X", i)[k], b = column("Y", i)[k], z = Math.max(0, 1 - a - b); val = `<span style="color:${ink.H}">H ${a.toFixed(2)}</span> &nbsp;<span style="color:${ink.He}">He ${b.toFixed(2)}</span> &nbsp;<span style="color:${ink.Z}">metals ${z.toFixed(2)}</span>`; } else if (v2) {
        const a = burnsH && v[k] > lo - 3, b = m.bhe && v2[k] > lo - 3; val = a || b ? `${a ? `<span style="color:${ink.H}">H ${sci(v[k], 1)}</span>` : ""}${a && b ? " &nbsp;" : ""}${b ? `<span style="color:${ink.He}">He ${sci(v2[k], 1)}</span>` : ""} <small>${q.unit}</small>` : "none at this depth";
      } else val = isFinite(v[k]) ? `${sci(v[k])} <small>${q.unit}</small>` : "none at this depth";
      label(box, "n" + j, shrinks ? `${q.name2}${sym(q.sym2)}` : `${q.name}${sym(q.sym)}`, "name", 0, j * each - 3); label(box, "v" + j, val, "val", null, j * each - 3);
    });
    if (st.x > 0) list.forEach((q, j) => cursor(g, w, j * each + top - 2, (j + 1) * each - 7));
    label(box, "ax", tex("r/R"), "tex", 2, h - 25);
    $("where").textContent = st.x <= 0 ? "At the centre of the star" : `${zone.name[0].toUpperCase()}${zone.name.slice(1)}, radius ${digits(st.x, 2)}, mass inside ${digits(clamp(column("m", i)[k], 0, 1), 2)}`;
  }
  function cursor(g, w, y0, y1) { const x = rx(st.x, w); g.strokeStyle = ink.ink; g.lineWidth = 1.1; g.beginPath(); g.moveTo(x, y0); g.lineTo(x, y1); g.stroke(); }

  // ---------------------------------------------------------------- oscillations
  async function loadModes() {
    later = 0; const m = M[st.i], id = m.model; pending = id; modes = cache.get(id) || null;
    if (!modes && head.withModes.includes(id)) {
      try {
        const q = await read(`data/modes/${id}.bin`), a = q.arrays, n = a.nu.n, g = a.x.n;
        modes = { n, x: a.x.d, l: a.l.d, np: a.np.d, ng: a.ng.d, nu: a.nu.d, E: a.E.d, xr: (k) => Float32Array.from(a.xr.d.subarray(k * g, (k + 1) * g), half), xh: (k) => Float32Array.from(a.xh.d.subarray(k * g, (k + 1) * g), half), sr: a.sr.d, sh: a.sh.d };
        cache.set(id, modes);
      } catch (e) { console.warn("modes of", id, e.message); }
      if (pending !== id) return;
    }
    if (modes) { // the dipole mode of least inertia near the frequency of maximum power, the one easiest to observe; else the nearest mode
      const off = (k) => Math.abs(modes.nu[k] - m.numax); let b = -1, c = 0;
      for (let k = 0; k < modes.n; k++) { if (modes.l[k] === 1 && off(k) < 0.55 * m.dnu && (b < 0 || modes.E[k] < modes.E[b])) b = k; if (off(k) < off(c)) c = k; }
      setMode(b < 0 ? c : b);
    } else { st.mode = -1; sentMode = null; plots(); tools(); }
  }
  let wave = null;
  function setMode(k) {
    if (!modes) return;
    st.mode = (k + modes.n) % modes.n; k = st.mode;
    // for the star: the movement itself for its shape; weighted by the square root of the density, as the energy is, for the colours
    const i = st.i, x = column("x", i), rho = column("logRho", i), xr = modes.xr(k), xh = modes.xh(k), n = modes.x.length, l = modes.l[k];
    const sr = modes.sr[k], sh = modes.sh[k] * Math.sqrt(l * (l + 1)), move = new Float32Array(n), out = new Float32Array(n), side = new Float32Array(n), surf = xr[n - 1] * sr || 1; let top = 0, j = 0;
    for (let q = 0; q < n; q++) { const r = modes.x[q]; while (j < x.length - 2 && x[j + 1] < r) j++; const f = clamp((r - x[j]) / (x[j + 1] - x[j] || 1), 0, 1), w = r * 10 ** (mix(rho[j], rho[j + 1], f) / 2); move[q] = clamp((xr[q] * sr) / surf, -1.2, 1.2); out[q] = xr[q] * sr * w; side[q] = xh[q] * sh * w; if (r < 0.9985) top = Math.max(top, Math.abs(out[q]), Math.abs(side[q])); }
    for (let q = 0; q < n; q++) { out[q] = clamp(out[q] / top, -1.15, 1.15); side[q] = clamp(side[q] / top, -1.15, 1.15); }
    wave = { x: modes.x, out, side }; sentMode = { x: modes.x, move, out, side };
    plots(); tools();
  }
  const ec = {};
  function modePlots() {
    const m = M[st.i], i = st.i, k = st.mode, has = modes && k >= 0, [unit, per] = m.dnu > 1000 ? ["mHz", 1e-3] : ["μHz", 1], solar = m.chapter < 7, waiting = !has && (later || head.withModes.includes(m.model)); // the scaling relation of nu_max holds for stars with convection at the surface
    const none = !has && !waiting; $("m-prev").disabled = $("m-next").disabled = !has; $("m-prev").hidden = $("m-next").hidden = $("echelle").hidden = none; // without modes the cavities have the whole height
    $("mode-now").innerHTML = has ? `<b>${sym(`\\ell = ${modes.l[k]}`)}${sym(`n_p = ${modes.np[k]}`)}${modes.ng[k] ? sym(`n_g = ${modes.ng[k]}`) : ""}</b>${digits(modes.nu[k] * per, 5)} ${unit}, period ${beat(1e6 / modes.nu[k])}` : waiting ? "" : `${TEXT.noModes}<button type="button" id="m-near">Nearest model with modes</button>`;
    // the échelle diagram
    if (none) ec.pts = []; else { const box = $("echelle"), { g, w, h } = board(box.firstElementChild), x0 = 46, y0 = 45, y1 = h - 36, dn = m.dnu;
      let lo = m.numax * 0.55, hi = m.numax * 1.45; if (has) { lo = Math.min(...modes.nu); hi = Math.max(...modes.nu); const e = 0.06 * (hi - lo) + 0.3 * dn; lo -= e; hi += e; }
      // folded where the fewest points fall on the edge, so that no ridge is cut in two
      const fold = (v, s) => (((v / dn + s) % 1) + 1) % 1, e0 = has ? Math.min(...modes.E) : 1, big = (q) => (e0 / modes.E[q]) ** 0.17;
      let s0 = 0.25, least = Infinity; if (has) for (const s of [0.25, 0.5, 0, 0.75]) { let c = 0; for (let q = 0; q < modes.n; q++) { const f = fold(modes.nu[q], s); c += big(q) * Math.max(0, 0.13 - Math.min(f, 1 - f)); } if (c < least - 1e-3) { least = c; s0 = s; } }
      const X = (v) => x0 + 8 + fold(v, s0) * (w - x0 - 18), Y = (v) => y1 - ((v - lo) / (hi - lo)) * (y1 - y0);
      g.strokeStyle = ink.axis; g.lineWidth = 1; g.beginPath(); g.moveTo(x0, y0); g.lineTo(x0, y1); g.lineTo(w, y1); g.stroke();
      const wide = (hi - lo) * per, st1 = [1, 2, 5].map((q) => q * 10 ** Math.floor(Math.log10(wide) - 0.7)).concat([10 ** (Math.floor(Math.log10(wide) - 0.7) + 1)]).find((q) => wide / q < 6) || wide;
      g.fillStyle = ink.muted; font(g, 12); g.textAlign = "right"; if (has || solar) for (let v = Math.ceil((lo * per) / st1) * st1; v < hi * per; v += st1) { const y = Y(v / per); if (y < y0 + 4) continue; g.strokeStyle = ink.grid; g.beginPath(); g.moveTo(x0, y); g.lineTo(w, y); g.stroke(); g.fillText(st1 >= 1 ? group(v) : v.toFixed(Math.ceil(-Math.log10(st1))), x0 - 6, y + 4); }
      { const all = dn * per, e = 10 ** Math.floor(Math.log10(all / 4)), step = [1, 2, 5, 10].map((q) => q * e).find((q) => all / q <= 5); g.textAlign = "center"; for (let q = 0; q * step <= all; q++) g.fillText(q ? String(+(q * step).toPrecision(4)) : "0", x0 + 8 + ((q * step) / all) * (w - x0 - 18), y1 + 16); }
      label(box, "y", sym(`\\nu\\;[${per === 1 ? "\\mu" : "\\mathrm{m}"}\\mathrm{Hz}]`), "tex", 0, y0 - 23);
      const yn = Y(m.numax); if (solar && yn > y0 && yn < y1) { g.setLineDash([5, 5]); g.strokeStyle = ink.ink2; g.beginPath(); g.moveTo(x0, yn); g.lineTo(w, yn); g.stroke(); g.setLineDash([]); }
      label(box, "nm", solar ? `${sym("\\nu_\\mathrm{max}")} ${digits(m.numax, 4)} μHz` : "", "val", null, 0); label(box, "dn", `<span class="lead">${sym("\\Delta\\nu")}</span> ${digits(dn * per, 4)} ${unit}`, "name", 0, 0);
      label(box, "x", sym(`${s0 ? `(\\nu + \\tfrac${{ 0.25: "14", 0.5: "12", 0.75: "34" }[s0]}\\Delta\\nu)` : "\\nu"}\\;\\mathrm{mod}\\;\\Delta\\nu\\;[${per === 1 ? "\\mu" : "\\mathrm{m}"}\\mathrm{Hz}]`), "tex", (x0 + w) / 2 - (s0 ? 78 : 58), y1 + 18);
      ec.pts = []; if (has) {
        const most = clamp((0.42 * dn * (y1 - y0)) / (hi - lo), 2.6, 6.6); font(g, 13);
        for (let q = 0; q < modes.n; q++) {
          const x = X(modes.nu[q]), y = Y(modes.nu[q]), l = modes.l[q], s = Math.max(2.1, most * big(q)), on = q === k; ec.pts.push([x, y]);
          g.beginPath(); if (l === 0) g.arc(x, y, s, 0, 7); else if (l === 1) { g.moveTo(x, y - s * 1.25); g.lineTo(x + s * 1.15, y + s * 0.8); g.lineTo(x - s * 1.15, y + s * 0.8); g.closePath(); } else g.rect(x - s * 0.88, y - s * 0.88, s * 1.76, s * 1.76);
          g.fillStyle = [ink.ink, ink.hot, ink.cool][l] || ink.ink; g.globalAlpha = on ? 1 : 0.86; g.fill(); g.globalAlpha = 1;
          if (on) { g.strokeStyle = ink.ink; g.lineWidth = 1.5; g.beginPath(); g.arc(x, y, s + 6, 0, 7); g.stroke(); }
        }
        // what the shapes mean, inside the plot
        const top = y0 - 12; [["ℓ = 0", 0], ["ℓ = 1", 1], ["ℓ = 2", 2]].filter(([, l]) => modes.l.includes(l)).forEach(([t, l], q) => { const x = x0 + 32 + q * 54; g.fillStyle = [ink.ink, ink.hot, ink.cool][l]; g.beginPath(); if (l === 0) g.arc(x, top, 4.4, 0, 7); else if (l === 1) { g.moveTo(x, top - 5.4); g.lineTo(x + 5, top + 3.6); g.lineTo(x - 5, top + 3.6); } else g.rect(x - 4, top - 4, 8, 8); g.fill(); g.fillStyle = ink.ink2; g.textAlign = "left"; g.fillText(t, x + 8, top + 4.5); });
      }
      ec.k = k; }
    // where the mode can travel, and how far the gas moves
    { const box = $("cavity"), { g, w, h } = board(box.firstElementChild), foot = 26, mid = none ? h - foot + 3 : Math.round((h - foot) * 0.56), x = column("x", i), N = column("logN", i), c = column("logC", i), l = has ? modes.l[k] : 1, nu = has ? modes.nu[k] : m.numax;
      const Ls = Math.max(l, 1), Sl = Float32Array.from(x, (r, q) => (r > 0 ? Math.log10((Math.sqrt(Ls * (Ls + 1)) * 10 ** (c[q] + 5)) / (2 * Math.PI * r * m.R * G.rsun) * 1e6) : NaN));
      const known = has || solar, ln = known ? Math.log10(nu) : N.reduce((a, v) => (v > a ? v : a), -9), y0 = 24, y1 = mid - 8, peak = N.reduce((a, v, q) => (v > a && x[q] < 0.98 ? v : a), -9), low = ln - (known ? 1.2 : 3), high = Math.max(ln + (known ? 1 : 0), peak) + 0.25, a0 = mid + 20, a1 = h - foot - 5, rows = none ? [[y0, y1]] : [[y0, y1], [a0 - 2, a1]]; shade(g, w, rows); radiusAxis(g, w, h - foot, rows);
      const Y = (v) => y1 - ((clamp(v, low - 1, high + 1) - low) / (high - low)) * (y1 - y0);
      g.save(); g.beginPath(); g.rect(PAD, y0, w - PAD, y1 - y0); g.clip();
      const kind = (q) => { const nq = isFinite(N[q]) ? N[q] : -99; return ln > Sl[q] && ln > nq ? 1 : l && ln < Sl[q] && ln < nq ? 2 : 0; };
      if (known) for (let q = 1, from = 1; q <= x.length; q++) if (q === x.length || kind(q) !== kind(from)) { const f = kind(from), a = rx(x[from - 1], w), b = rx(x[q - 1], w); if (f && b - a > 0.4) { g.fillStyle = f === 1 ? (look === "light" ? "rgba(194,74,16,.20)" : "rgba(255,154,77,.24)") : look === "light" ? "rgba(36,99,192,.20)" : "rgba(116,176,255,.26)"; g.fillRect(a, y0, b - a, y1 - y0); } from = q; }
      curve(g, w, x, N, Y, ink.cool, 1.7); if (l) curve(g, w, x, Sl, Y, ink.hot, 1.7);
      if (known) { g.strokeStyle = ink.ink; g.lineWidth = 1.3; g.setLineDash([5, 4]); g.beginPath(); g.moveTo(PAD, Y(ln)); g.lineTo(w, Y(ln)); g.stroke(); g.setLineDash([]); } g.restore();
      g.fillStyle = ink.muted; g.strokeStyle = ink.axis; g.lineWidth = 1; g.beginPath(); g.moveTo(PAD, y0); g.lineTo(PAD, y1); g.stroke(); powers(g, low, high, Y, y0 + 2, y1 + 1);
      label(box, "c", `Cavities <span style="color:${ink.cool}">${sym("N")}</span>${l ? ` <span style="color:${ink.hot}">${sym(`S_{${l}}`)}</span>` : ""}`, "name", 0, 0); label(box, "cu", none && solar ? `${sym("\\nu_\\mathrm{max}")} ${digits(m.numax, 4)} <small>μHz</small>` : "<small>μHz</small>", "val", null, 1);
      const Z = (v) => (a0 + a1) / 2 - v * ((a1 - a0) / 2 - 2); label(box, "ax", tex("r/R"), "tex", 2, h - 25);
      if (none) { label(box, "d", "", "name", 0, 0); label(box, "dv", "", "val", null, 0); if (st.x > 0) cursor(g, w, y0, y1); return; }
      g.strokeStyle = ink.axis; g.beginPath(); g.moveTo(PAD, Z(0)); g.lineTo(w, Z(0)); g.stroke(); g.beginPath(); g.moveTo(PAD, a0); g.lineTo(PAD, a1); g.stroke();
      label(box, "d", "Displacement" + sym("\\xi\\,r\\sqrt{\\rho}"), "name", 0, mid - 3); label(box, "dv", has ? `radial${l ? ` <span style="color:${look === "light" ? "#46629a" : "#b0c4ec"}">horizontal</span>` : ""}` : "", "val", null, mid - 3);
      if (has && wave) {
        g.save(); g.beginPath(); g.rect(PAD, a0 - 2, w - PAD, a1 - a0 + 4); g.clip();
        if (modes.l[k]) curve(g, w, wave.x, wave.side, Z, look === "light" ? "rgba(70,98,150,.85)" : "rgba(176,196,236,.8)", 1);
        for (const [up, col] of [[true, look === "light" ? "rgba(194,74,16,.42)" : "rgba(255,150,70,.55)"], [false, look === "light" ? "rgba(36,99,192,.40)" : "rgba(96,164,255,.55)"]]) { g.save(); g.beginPath(); g.rect(PAD, up ? a0 - 2 : Z(0), w - PAD, up ? Z(0) - a0 + 2 : a1 - Z(0) + 2); g.clip(); g.beginPath(); g.moveTo(PAD, Z(0)); for (let q = 0; q < wave.x.length; q++) g.lineTo(rx(wave.x[q], w), Z(wave.out[q])); g.lineTo(w, Z(0)); g.closePath(); g.fillStyle = col; g.fill(); g.restore(); }
        curve(g, w, wave.x, wave.out, Z, ink.ink, 1.4); g.restore();
      }
      if (st.x > 0) { cursor(g, w, y0, y1); cursor(g, w, a0, a1); } }
  }
  const beat = (s) => (s < 100 ? `${digits(s, 3)} seconds` : s < 7200 ? `${digits(s / 60, 3)} minutes` : s < 172800 ? `${digits(s / 3600, 3)} hours` : `${digits(s / 86400, 3)} days`);

  // ---------------------------------------------------------------- the stage: geometry, names on the star, sizes to scale
  const FACES = [-34 * D, 90 * D];
  const cutNow = () => { const mid = (FACES[0] + FACES[1]) / 2, half = ((FACES[1] - FACES[0]) / 2) * st.open; return [mid - half + st.yaw, mid + half + st.yaw]; };
  function frame() { // where the star stands, in css units of the stage
    const b = $("stage").getBoundingClientRect(), w = b.width, h = b.height;
    let x0 = 0, x1 = w, y0 = 0, y1 = h;
    if (wide.matches && look === "dark") { x0 = $("life").getBoundingClientRect().right; x1 = $("lens").getBoundingClientRect().left; y1 = $("time").getBoundingClientRect().top; }
    y0 += wide.matches ? 30 : 26; y1 -= 42;
    const lr = H.logR ? H.logR[st.row] : 0, full = Math.min((x1 - x0) / 2 - 18, (y1 - y0) / 2 - 4) / 1.04, small = 1 - smooth(-1.6, -0.7, lr), size = lr > 0 ? 0.93 + 0.11 * (lr / 2.29) : mix(0.93 + 0.12 * lr, 0.62, small);
    return { w, h, cx: (x0 + x1) / 2 + 0.58 * small * full * 0.62, cy: (y0 + y1) / 2, R: Math.max(60, full * size), x0, x1, y0, y1 };
  }
  function onFace(phi, rho, th, f) { const s = Math.sin(th), se = Math.sin(st.tilt), ce = Math.cos(st.tilt); return [f.cx + f.R * rho * s * Math.sin(phi), f.cy - f.R * (ce * rho * Math.cos(th) - se * rho * s * Math.cos(phi))]; }
  // The names on the star. A wide layer carries its name along its own arc. What is too small for that is named level beside
  // the core, the inner layers first, each with a line to its place.
  const ruler = document.createElement("canvas").getContext("2d");
  const length = (s) => { const px = wide.matches ? 15 : 14; ruler.font = `${px}px ${css("--serif")}`; return ruler.measureText(s).width + 0.045 * px * s.length; };
  function names(f, m, phi) {
    const T = column("logT", st.i), x = column("x", st.i), hot = hotOf(st.i), at = (r) => S.toDrawn(r, st.L) * f.R, ce = Math.cos(st.tilt), se = Math.sin(st.tilt); let out = "", n = 0;
    const put = (X, Y) => `${(f.cx + X * Math.sin(phi)).toFixed(1)} ${(f.cy + ce * Y + se * X * Math.cos(phi)).toFixed(1)}`, [pale, deep, night] = hot > 0.5 ? ["#eaf1ff", "#04102c", "#04102c"] : ["#ffe9cf", "#2a1002", "#2a0a02"];
    // how bright the ground is at a radius, on the screen; the cool plumes of a convective layer are darker than its mean
    const ground = (r) => { if (r > f.R) return 0; const u = S.toRadius(r / f.R, st.L), [a, b, c] = S.ramp(T[near(x, u)], hot).map((q) => 1 - Math.exp(-(q ** 1.22) * 1.45)); return (0.21 * a + 0.72 * b + 0.07 * c) * (m.conv.some((z) => u > z[0] && u < z[1]) ? 0.45 : 1); };
    const dark = (r) => ground(r) > 0.24, ink = (on, rim) => (on ? `fill="${deep}" ${rim ? `style="paint-order:stroke;stroke:${pale};stroke-opacity:.5;stroke-width:3px"` : 'fill-opacity=".88"'}` : `fill="${pale}" style="paint-order:stroke;stroke:${night};stroke-opacity:.72;stroke-width:3px"`);
    const all = zones(m).map((z) => ({ name: z.name, a: at(z.a), b: at(z.b) })).map((z) => ({ ...z, r: z.a < 2 ? z.b * 0.62 : (z.a + z.b) / 2 }));
    for (const [z, name] of [[m.bh, "hydrogen burning"], [m.bhe, "helium burning"]]) if (z) { const r = z[0] > 0 ? at(z[1]) : at(z[2]) * 0.5; all.push({ name, a: r, b: z[0] > 0 ? r : at(z[2]), r, fire: true }); }
    const row = wide.matches ? 20 : 18, inside = (z) => { // the lines in which a name fits into a core, or none
      const w = z.name.split(" "), half = Math.ceil(w.length / 2);
      return [[z.name], [w.slice(0, -half).join(" "), w.slice(-half).join(" ")], w].find((s) => s[0] && Math.max(...s.map(length)) + 10 < Math.sqrt(Math.max(0, z.b * z.b - (row * s.length) ** 2 / 4)));
    };
    const core = all.find((z) => z.a < 2 && z.b < 0.8 * f.R && !all.some((q) => q.fire && q.r < z.b) && inside(z)); // a core in which nothing burns has its name inside
    if (core) inside(core).forEach((s, k, w) => { out += `<text class="zone" ${ink(dark(core.b * 0.4))} x="${put(6, 5 + row * (k - (w.length - 1) / 2)).replace(" ", '" y="')}">${s}</text>`; });
    const broad = all.filter((z) => z !== core && !z.fire && z.b - z.a >= 24 && z.r > 0.24 * f.R && length(z.name) / z.r < 1.75), tight = all.filter((z) => z !== core && !broad.includes(z) && z.b < 0.32 * f.R && (z.fire || z.b - z.a > 3)).sort((p, q) => p.r - q.r);
    const left = Math.max(...tight.map((z) => z.b)) + 17, small = tight.filter((z) => f.cx + left + length(z.name) < f.x1 - 4); // a name that would leave the stage is left out
    let first = small.length ? Math.max(4 - small[0].r, Math.min(12, ...small.map((z, k) => z.r - 4 - row * k))) : 40; // the first line, so that every one runs level to its layer
    for (const z of broad) {
      const reach = length(z.name) / 2 / z.r, low = Math.acos(clamp((22 - first) / z.r, -1, 1)), mid = Math.max(reach + 0.1, Math.min(0.36 * Math.PI, low - reach)), d = reach + 14 / z.r, pts = [], end = -z.r * Math.cos(mid + reach) + 23;
      if (small.length && mid + reach > low + 0.02 && z.r * Math.sin(mid + reach) + 12 > left) first = Math.max(first, end); // where the arc comes down into the lines, they begin below it
      for (let k = 0; k <= 28; k++) { const e = mid - d + (2 * d * k) / 28; pts.push(put((z.r - 5) * Math.sin(e), (5 - z.r) * Math.cos(e))); }
      out += `<path id="arc${n}" d="M${pts.join("L")}" fill="none"/><text class="zone" ${ink(dark(z.r))} text-anchor="middle"><textPath href="#arc${n}" startOffset="50%">${z.name}</textPath></text>`; n++;
    }
    const ends = small.map((z) => left + length(z.name)), lit = dark(left) && Math.max(...ends) < 0.97 * f.R, rim = lit && !ends.every(dark); // one tone for all of them: dark on the bright inside, with a pale rim where the ground gets darker towards their end
    small.forEach((z, k) => {
      const y = first + row * k, on = z.r > y + 2 ? [Math.sqrt(z.r * z.r - y * y), y] : [z.r * 0.74, z.r * 0.67], line = dark((on[0] + left) / 2) ? deep : pale;
      out += `<path d="M${put(...on)}L${on[1] === y ? "" : `${put(Math.max(on[0] + 6, left - 16), y)}L`}${put(left - 5, y)}" fill="none" stroke="${line}" stroke-opacity=".8"/><circle cx="${put(...on).replace(" ", '" cy="')}" r="2" fill="${line}"/><text class="zone" ${ink(lit, rim)} x="${put(left, y + 5).replace(" ", '" y="')}">${z.name}</text>`;
    });
    return out;
  }
  function marks() {
    const f = frame(), svg = $("marks"), m = M[st.i], phi = cutNow()[1]; if (!m) return;
    let out = st.lens === "inside" && st.open > 0.98 && !st.drag && Math.sin(phi) > 0.86 ? names(f, m, phi) : "";
    // something of known size beside it, at the star's own scale
    const Rs = 10 ** H.logR[st.row], unit = f.R / Rs, sx = f.x0 + (wide.matches ? 26 : 20), sy = Math.min(f.y1 + 4, f.cy + f.R * 0.98), two = !wide.matches;
    const said = (s) => { ruler.font = "13px Geist, sans-serif"; return ruler.measureText(s).width; };
    const disc = (r, x, y, name) => { // a circle that stands on y, its name inside it, under it or beside it
      const q = Math.max(r * unit, 1.1), [a, b] = name.split(/(?<=,) /), one = 2 * q > said(name) + 16, two = !one && b && 2 * q > Math.max(said(a), said(b)) + 24, under = !one && !two && q > 9; if (under) y -= 17;
      const say = (s, u, v, mid) => `<text class="size-name" x="${u.toFixed(1)}" y="${v.toFixed(1)}"${mid ? ' text-anchor="middle"' : ""}>${s}</text>`;
      return `<circle class="size${q < 5 ? " solid" : ""}" cx="${x + q}" cy="${y - q}" r="${q}"/>${!name ? "" : one ? say(name, x + q, y - q + 5, 1) : two ? say(a, x + q, y - q - 3, 1) + say(b, x + q, y - q + 13, 1) : under ? say(name, x, y + 19) : say(name, x + 2 * q + 9, y - q + 5)}`;
    };
    const earth = (x, y) => { const q = 0.00917 * unit, one = 2 * q > said("Earth, to scale") + 16; return `${q > 14 && window.SELAND ? `<path class="land" transform="translate(${x + q} ${y - q - (one ? 0 : 17)}) scale(${q / 200})" d="${window.SELAND}"/>` : ""}${disc(0.00917, x, y, "Earth, to scale")}`; };
    if (Rs < 0.06) out += earth(f.cx - f.R - 0.01834 * unit - 20, f.cy + f.R); else if (Rs < 0.4) out += earth(sx, sy);
    else if (Rs < 3.2) { const y = f.cy + f.R * (two ? 0.86 : 0.92); out += disc(0.1028, sx, y, "") + disc(0.00917, sx + 0.2056 * unit + 10, y, "") + (two ? `<text class="size-name" x="${sx}" y="${y + 18}">Jupiter, Earth</text><text class="size-name" x="${sx}" y="${y + 34}">to scale</text>` : `<text class="size-name" x="${sx}" y="${y + 19}">Jupiter and Earth, to scale</text>`); }
    else { const q = unit, free = [[0, 0], [-8, 8], [-14, 20]].find(([u, v]) => Math.hypot(sx + u + q - f.cx, sy + v - q - f.cy) > f.R + q + 5); out += free ? disc(1, sx + free[0], sy + free[1], "The Sun, to scale") : disc(0.1028, sx, sy, "Jupiter, to scale"); }
    // the orbits of the inner planets around the largest giants, each with its name along the line where the picture has room for it
    if (Rs > 45) { // it fades out before it reaches the panels and the band
      const w = f.x1 - f.x0, stops = (s) => s.map(([o, c]) => `<stop offset="${o}" stop-color="${c}"/>`).join(""), box = `x="${f.x0}" y="0" width="${w}" height="${f.y1}"`;
      out += `<defs><linearGradient id="edge-x">${stops([[0, "#000"], [0.12, "#fff"], [0.88, "#fff"], [1, "#000"]])}</linearGradient><linearGradient id="edge-y" x2="0" y2="1">${stops([[0, "#000"], [0.08, "#0000"], [0.86, "#0000"], [1, "#000"]])}</linearGradient><mask id="stage-edge" maskUnits="userSpaceOnUse" ${box}><rect ${box} fill="url(#edge-x)"/><rect ${box} fill="url(#edge-y)"/></mask></defs>`;
    }
    if (Rs > 45) for (const [a, name] of [[83.2, "Mercury’s orbit"], [155.5, "Venus’s orbit"], [215, "Earth’s orbit"]]) {
      const q = a * unit, half = (name.length * 3.7 + 6) / q, on = (e) => [f.cx + (q + 6) * Math.sin(e), f.cy - (q + 6) * Math.cos(e)]; if (q < f.R * 1.03 || q > f.R * 1.6) continue;
      const e = [40, 48, 56, 64, 32, -40, -48, -56].map((v) => v * D).find((v) => [v - half, v, v + half].every((s) => { const [x, y] = on(s); return x > f.x0 + 10 && x < f.x1 - 10 && y > (wide.matches ? 62 : 34) && y < f.y1; })); if (e === undefined) continue;
      out += `<circle class="orbit" cx="${f.cx}" cy="${f.cy}" r="${q}" mask="url(#stage-edge)"/><path id="orb${a | 0}" d="M${on(e - half).join(" ")}A${q + 6} ${q + 6} 0 0 1 ${on(e + half).join(" ")}" fill="none"/><text class="size-name" text-anchor="middle"><textPath href="#orb${a | 0}" startOffset="50%">${name}</textPath></text>`;
    }
    if (plain) { let stops = ""; const T = column("logT", st.i), x = column("x", st.i); for (let k = 0; k <= 30; k++) stops += `<stop offset="${(k / 30).toFixed(3)}" stop-color="${show(S.ramp(T[near(x, S.toRadius(k / 30, st.L))], hotOf(st.i)))}"/>`; out = `<defs><radialGradient id="cross">${stops}</radialGradient></defs><circle cx="${f.cx}" cy="${f.cy}" r="${f.R}" fill="url(#cross)"/>${out}`; }
    svg.innerHTML = out;
    const t = $("stage-tools").style; t.left = `${f.cx}px`; t.top = `${Math.min(f.y1 + 4, f.cy + f.R + 18)}px`; t.transform = "translateX(-50%)"; t.maxWidth = wide.matches ? `${Math.round(f.x1 - f.x0) - 8}px` : "";
    for (const e of [$("hint"), $("key")]) { // between narrow panels it stands above their tabs, beside the name of the page
      const half = e.offsetWidth / 2 + 6, above = wide.matches && f.x1 - f.x0 < 400, least = above ? document.querySelector(".by").getBoundingClientRect().right - $("stage").getBoundingClientRect().left + 8 : 0;
      e.style.left = `${2 * half > f.w ? f.w / 2 : clamp(f.cx, least + half, f.w - half)}px`; e.style.top = `${above ? 14 : Math.max(8, f.cy - f.R * 1.04 - 40)}px`;
    }
  }
  function tools() {
    const L = stretch(M[st.i]), b = $("btn-scale"), on = enlarged() > 0; b.hidden = L < 0.6 || !st.cut; b.textContent = on ? "Show true scale" : "Enlarge the core"; b.setAttribute("aria-pressed", on);
    const x = M[st.i].he || 0.1, note = $("scale-note"); const more = digits(S.toDrawn(x, L) / x, 2); const f = frame(); note.textContent = !(on && st.cut) ? "" : f.x1 - f.x0 > 520 ? `Core drawn ${more} times larger` : `Core ×${more}`; note.hidden = !(on && st.cut);
    const moving = st.lens === "modes" && st.mode >= 0 && st.cut && !plain; $("key").hidden = !moving; $("hint").hidden = moving;
    $("btn-cut").textContent = st.cut ? "Close the star" : "Cut the star open"; const [turn, point, tap] = TEXT.hint, read = matchMedia("(hover: none)").matches ? tap : point; $("hint").textContent = plain ? read : st.cut ? `${turn} ${read}` : turn;
  }
  // what the pointer meets, as the shader sees it
  function pick(px, py) {
    const f = frame(), sx = (px - f.cx) / f.R, sy = (f.cy - py) / f.R, d2 = sx * sx + sy * sy; if (d2 >= 1) return null; if (plain) return { x: S.toRadius(Math.sqrt(d2), st.L), face: true };
    const se = Math.sin(st.tilt), ce = Math.cos(st.tilt), z = Math.sqrt(1 - d2), P = [-se * sy + ce * z, sx, ce * sy + se * z], cut = cutNow(), E = cut.map((a) => [Math.cos(a), Math.sin(a)]);
    const side = (a, b) => a[0] * b[1] - a[1] * b[0];
    if (st.open < 0.5 || side(E[0], P) <= 0 || side(P, E[1]) <= 0) return { x: 1 };
    let best = 1e9, q = null; for (const e of E) { const nx = -e[1], ny = e[0], t = (nx * P[0] + ny * P[1]) / (nx * ce); const Q = [P[0] - t * ce, P[1], P[2] - t * se]; if (t > 0 && t < best && Q[0] * e[0] + Q[1] * e[1] > 0) { best = t; q = Q; } }
    if (!q) return null; const m = Math.hypot(...q); return m < 1 ? { x: S.toRadius(m, st.L), face: true } : null;
  }

  // ---------------------------------------------------------------- one frame
  // The star is work for a graphics card, so it is drawn no more often than the eye needs: 60 times a second while something
  // moves under the hand, 30 times while it only boils, and after two minutes without a touch it rests.
  const REST = 120000;
  let last = 0, drawn = 0, owed = 0, touched = 0, clock = 40, oscPhase = 0;
  for (const e of ["pointermove", "pointerdown", "keydown", "wheel", "scroll", "focus", "resize"]) addEventListener(e, () => { touched = performance.now(); }, { passive: true, capture: true });
  document.addEventListener("visibilitychange", () => { touched = performance.now(); });
  function tick(t) {
    requestAnimationFrame(tick);
    if (t - last < 12.6) return; // screens with more than 75 pictures a second
    const dt = Math.min(0.1, (t - last) / 1000); last = t;
    if (!A || document.hidden) return;
    const quiet = still.matches;
    if (glide) { glide.t += dt * 1000; const f = clamp(glide.t / glide.ms, 0, 1), e = f * f * (3 - 2 * f), u = mix(glide.from, glide.to, e); if (f >= 1) { const g = glide; glide = null; setRow(M[g.i].row, g.to); } else setRow(rowOf(u), u); } else if (st.play && !st.drag) { const u = Math.min(1, st.u + dt / 75); setRow(rowOf(u), u); if (u >= 1) play(false); }
    const want = enlarged(); let moved = false;
    if (Math.abs(st.L - want) > 1e-3) { const k = quiet ? 1 : 1 - Math.exp(-dt / 0.16); st.L = Math.abs(st.L - want) < 0.01 ? want : mix(st.L, want, k); moved = true; }
    const wantOpen = st.cut ? 1 : 0; if (Math.abs(st.open - wantOpen) > 1e-3 && starOn) { st.open = quiet ? wantOpen : clamp(st.open + Math.sign(wantOpen - st.open) * dt * (0.35 + 1.5 * (1 - Math.abs(2 * st.open - 1))), 0, 1); moved = true; }
    if (moved) { plots(); marks(); }
    const busy = dirty || moved || glide || st.play || st.drag || (lens > 0 && lens < 1); owed = Math.min(0.1, owed + dt);
    if (!star || !starOn || !inView || (quiet && !dirty) || (!busy && (t - drawn < 26 || t - touched > REST))) return;
    const ds = quiet ? 0 : owed; dirty = false; drawn = t; owed = 0; clock += ds;
    const f = frame(), d = Math.min(window.devicePixelRatio || 1, 2, Math.sqrt(3.6e6 / (f.w * f.h))) * quality, osc = st.lens === "modes" && st.mode >= 0 && modes, e = st.open * st.open * (3 - 2 * st.open), mid = (FACES[0] + FACES[1]) / 2, half = ((FACES[1] - FACES[0]) / 2) * e;
    lens = quiet ? (osc ? 1 : 0) : clamp(lens + (osc ? 1 : -1) * ds / 0.45, 0, 1); oscPhase += ds * 2.1;
    const m = { w: Math.round(f.w * d), h: Math.round(f.h * d), cx: f.cx * d, cy: f.cy * d, R: f.R * d, tilt: st.tilt, hold: !!glide, cut: [mid - half + st.yaw, mid + half + st.yaw], spin: -st.yaw + clock * 0.012, t: clock, dt: ds, gap: busy ? 17 : 33, L: st.L, goal: want, lens: lens * lens * (3 - 2 * lens), osc: lens > 0 && osc ? [modes.l[st.mode], Math.min(1, modes.l[st.mode]), 0.05 * lens, quiet ? (modes.l[st.mode] ? mid + st.yaw : 0) : oscPhase] : null, probe: st.x > 0 && st.x < 1 && st.cut ? S.toDrawn(st.x, st.L) : -1, still: quiet };
    if (skinRow !== st.row) { m.skin = surface(st.row); skinRow = st.row; }
    if (sentMode !== undefined) { m.mode = sentMode; sentMode = undefined; }
    star.frame(m);
  }
  let lens = 0, dirty = true, inView = true, settle = 0;
  const slower = (late) => { if (settle-- > 0 || late < 11 || quality < 0.45) return; quality *= late > 29 ? 0.7 : 0.84; settle = 1; };
  const wake = () => { dirty = true; };

  // ---------------------------------------------------------------- hands on
  function probe(x) { st.x = clamp(x, 0, 1); plots(); wake(); }
  function play(on) { st.play = on; if (on && st.u > 0.999) setRow(0, 0); if (!on) goTo(nearest(st.u)); $("btn-play").setAttribute("aria-pressed", on); $("btn-play").setAttribute("aria-label", on ? "Pause" : "Play the life of the star"); }
  function openLens(name) {
    st.lens = name; for (const n of ["inside", "modes"]) { $(n).hidden = n !== name; $("tab-" + n).setAttribute("aria-pressed", n === name); }
    if (name === "modes") loadModes(); else plots(); marks(); tools();
  }
  function wire() {
    const stage = $("stage"), cv = $("star"), spot = $("spot"); let used = false;
    const seen = () => { if (!used) { used = true; $("hint").classList.add("gone"); } };
    cv.addEventListener("pointerdown", (e) => { if (e.button) return; st.press = { x: e.clientX, y: e.clientY, yaw: st.yaw, tilt: st.tilt, touch: e.pointerType === "touch" }; if (!st.press.touch) cv.setPointerCapture(e.pointerId); else { const b = cv.getBoundingClientRect(); readAt(e.clientX - b.left, e.clientY - b.top); } });
    cv.addEventListener("pointermove", (e) => {
      const b = cv.getBoundingClientRect(), px = e.clientX - b.left, py = e.clientY - b.top;
      if (st.press) {
        const dx = e.clientX - st.press.x, dy = e.clientY - st.press.y;
        if (!st.drag && !plain && Math.hypot(dx, dy) > 5) { st.drag = true; cv.classList.add("turning"); spot.classList.remove("on"); marks(); seen(); }
        if (st.drag) { const f = frame(); st.yaw = st.press.yaw + (dx / f.R) * 1.1; if (!st.press.touch) st.tilt = clamp(st.press.tilt + (dy / f.R) * 0.9, -40 * D, 62 * D); wake(); return; }
      }
      readAt(px, py);
    });
    const readAt = (px, py) => {
      const q = pick(px, py);
      if (q && q.face) { probe(q.x); const m = M[st.i], z = zoneAt(m, q.x); spot.textContent = `${z.name}, ${digits(q.x, 2)} R`; spot.style.transform = `translate(${px + 16}px,${py + 14}px)`; spot.classList.add("on"); } else { spot.classList.remove("on"); if (st.x > 0) probe(0); }
    };
    const end = () => { if (st.drag) { st.drag = null; cv.classList.remove("turning"); marks(); } st.press = null; };
    cv.addEventListener("pointerup", end); cv.addEventListener("pointercancel", end);
    cv.addEventListener("pointerleave", (e) => { if (e.pointerType === "touch") return; spot.classList.remove("on"); if (!st.press && st.x > 0) probe(0); });
    cv.addEventListener("dblclick", () => { st.yaw = 0; st.tilt = 16 * D; marks(); wake(); });
    for (const id of ["strips", "cavity"]) { const c = $(id).firstElementChild; const f = (e) => { const b = c.getBoundingClientRect(); probe(xr(e.clientX - b.left, b.width)); seen(); }; c.addEventListener("pointermove", f); c.addEventListener("pointerdown", f); c.addEventListener("pointerleave", (e) => { if (e.pointerType !== "touch") probe(0); }); }
    const ech = $("echelle").firstElementChild; ech.addEventListener("click", (e) => { const b = ech.getBoundingClientRect(), x = e.clientX - b.left, y = e.clientY - b.top; let q = -1, d = 26; (ec.pts || []).forEach((p, k) => { const r = Math.hypot(p[0] - x, p[1] - y); if (r < d) { d = r; q = k; } }); if (q >= 0) setMode(q); });
    $("mode-now").addEventListener("click", (e) => { if (e.target.id !== "m-near") return; let b = -1; M.forEach((m, i) => { if (head.withModes.includes(m.model) && (b < 0 || Math.abs(i - st.i) < Math.abs(b - st.i))) b = i; }); if (b >= 0) goTo(b); });
    $("m-prev").onclick = () => stepMode(-1); $("m-next").onclick = () => stepMode(1);
    $("tab-inside").onclick = () => openLens("inside"); $("tab-modes").onclick = () => openLens("modes");
    $("btn-scale").onclick = () => { st.scale = enlarged() > 0 ? "true" : "core"; tools(); wake(); };
    $("btn-cut").onclick = () => { st.cut = !st.cut; tools(); marks(); wake(); };
    $("btn-play").onclick = () => play(!st.play);
    const riv = $("river"), to = (e) => { const b = riv.getBoundingClientRect(), u = clamp((e.clientX - b.left) / b.width, 0, 1); glide = null; setRow(rowOf(u), u); wake(); };
    riv.addEventListener("pointerdown", (e) => { if (st.play) { st.play = false; $("btn-play").setAttribute("aria-pressed", "false"); } riv.setPointerCapture(e.pointerId); st.scrub = true; to(e); seen(); });
    riv.addEventListener("pointermove", (e) => { if (st.scrub) to(e); });
    const drop = () => { if (st.scrub) { st.scrub = false; goTo(nearest(st.u), 260); } }; riv.addEventListener("pointerup", drop); riv.addEventListener("pointercancel", drop);
    $("hr").addEventListener("click", (e) => { const b = $("hr").getBoundingClientRect(), x = e.clientX - b.left, y = e.clientY - b.top; let q = null, d = 1e9; for (const p of hr.pts) { const r = Math.hypot(p[0] - x, p[1] - y); if (r < d) { d = r; q = p; } } if (q && d < 40) { if (st.play) play(false); goTo(nearest(uOf(q[2]))); } });
    $("btn-theme").onclick = () => { root.dataset.theme = look === "light" ? "dark" : "light"; try { localStorage.setItem("theme", root.dataset.theme); } catch (e) { /* private window */ } palette(); layout(); };
    const info = $("info"), shut = () => { info.classList.remove("on"); $("btn-info").focus(); };
    $("btn-info").onclick = () => { info.classList.add("on"); info.querySelector(".close").focus(); }; info.querySelector(".close").onclick = shut; info.addEventListener("click", (e) => { if (e.target === info) shut(); });
    addEventListener("keydown", (e) => {
      if (info.classList.contains("on")) { if (e.key === "Escape") shut(); return; }
      if (e.metaKey || e.ctrlKey || e.altKey) return;
      const k = e.key, onButton = e.target.closest && e.target.closest("button, a");
      if (k === "ArrowLeft" || k === "ArrowRight") { if (st.play) play(false); goTo((glide ? glide.i : st.i) + (k === "ArrowLeft" ? -1 : 1), 260); } else if (k === "[" || k === "]") stepMode(k === "[" ? -1 : 1); else if (k === " " && !onButton) play(!st.play); else return;
      e.preventDefault();
    });
    let rs = 0; addEventListener("resize", () => { clearTimeout(rs); rs = setTimeout(layout, 60); });
    matchMedia("(prefers-color-scheme: light)").addEventListener("change", () => { palette(); layout(); });
  }
  function stepMode(d) { if (st.lens !== "modes") openLens("modes"); if (!modes) return; const order = [...modes.nu.keys()].sort((a, b) => modes.nu[a] - modes.nu[b]); setMode(order[(order.indexOf(st.mode) + d + order.length) % order.length]); wake(); }
  function columns() { // the longest name and sentence decide the size, so nothing moves from phase to phase
    const h = $("phase"), s = $("story"), was = [h.textContent, s.textContent], room = $("facts").clientWidth; let need = 0, big = wide.matches ? clamp(innerWidth * 0.031, 34, 50) : 38;
    h.style.whiteSpace = "nowrap"; h.style.width = "max-content"; h.style.fontSize = `${big}px`; s.style.minHeight = "0";
    let widest = 0; for (const n of NAMES) { h.textContent = n; widest = Math.max(widest, h.offsetWidth); } if (widest > room) big = Math.floor((big * room) / widest); h.style.fontSize = `${big}px`; h.style.width = "";
    for (const q of STORY) { s.textContent = q; need = Math.max(need, s.offsetHeight); } s.style.minHeight = wide.matches ? `${need}px` : "0"; h.textContent = was[0]; s.textContent = was[1];
  }
  function layout() { columns(); hrTrack(); riverBack(); plots(); marks(); tools(); wake(); }

  // ---------------------------------------------------------------- start
  async function start() {
    palette();
    for (const e of document.querySelectorAll("[data-tex]")) e.innerHTML = tex(e.dataset.tex);
    if (TEXT.about) $("info-text").innerHTML = TEXT.about;
    const bar = $("ov-bar").firstElementChild, msg = $("ov-msg");
    try { const q = await read("data/explorer.bin", (f) => { bar.style.width = `${Math.round(100 * f)}%`; }); head = q.head; A = q.arrays; } catch (e) { console.error(e); msg.textContent = "The models could not be loaded. Reload the page to try again."; $("spinner").style.animation = "none"; return; }
    M = head.models; B = head.bounds; at = head.zones.reduce((a, n) => (a.push(a[a.length - 1] + n), a), [0]);
    for (const k of Object.keys(A)) if (k.startsWith("h_")) H[k.slice(2)] = A[k].d; H.age = A.age.d;
    uModel = M.map((m) => uOf(m.row));
    const linked = () => { // a link may name a model by its place (#i12) or by its number in the run (#m3400)
      const q = /^#(m|i)(\d+)$/.exec(location.hash); if (!q) return -1; const v = +q[2]; return q[1] === "i" ? clamp(v, 0, M.length - 1) : M.reduce((b, m, k) => (Math.abs(m.model - v) < Math.abs(M[b].model - v) ? k : b), 0);
    };
    const i = linked() < 0 ? 5 : linked(); addEventListener("hashchange", () => { const k = linked(); if (k >= 0) { if (st.play) play(false); goTo(k); } });
    await document.fonts.ready;
    st.row = M[i].row; st.u = uModel[i]; st.i = i; st.L = enlarged();
    let gone = false; const show = () => { if (gone) return; gone = true; $("overlay").classList.add("hidden"); setTimeout(() => $("overlay").remove(), 700); };
    star = S.create($("star"), (ok) => { starOn = ok; if (!ok) { plain = true; st.open = 1; st.yaw = 0; $("btn-cut").hidden = true; tools(); marks(); } wake(); setTimeout(show, 120); });
    star.onPace = slower;
    new IntersectionObserver((e) => { inView = e[e.length - 1].isIntersecting; wake(); }).observe($("stage"));
    msg.textContent = "lighting the star"; setTimeout(show, 9000);
    if (still.matches) st.open = 1;
    wire(); setRow(st.row, st.u); layout();
    window.SEApp = { st, goTo, openLens, probe, play, setMode, M, star, get quality() { return quality; } };
    requestAnimationFrame(tick);
  }
  start();
})();
