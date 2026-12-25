// The cut star of Stellar Explorer, drawn with WebGL 2 in a worker (or in the page where a worker cannot draw).
// A sphere with a wedge taken out from pole to pole, so two half discs show the inside of the selected model:
//   colour             the model's temperature at that depth; the surface takes the colour of a black body at the
//                      effective temperature, darker and redder toward the edge as a grey atmosphere is
//   fine lines         surfaces of equal pressure, each half of the one below
//   moving gas         the convective envelope of the model, filled with the flow that convection.js computes
//   bright layers      where hydrogen (gold) and helium (pale blue) burn, from the model's energy generation
//   cells outside      granules at the size gravity and temperature give them, down to what a pixel can show
// Nothing is placed by hand: all of it is read from the profile through one texture that is even in the radius as drawn.
(() => {
  "use strict";
  const inWorker = typeof document === "undefined";
  const N = 2048;

  const VERT = `#version 300 es
in vec2 p; void main() { gl_Position = vec4(p, 0.0, 1.0); }`;

  // One tile of noise for everything, made once: r cells (1 at a cell's middle), g the lanes between them, b broad and a fine
  // gradient noise. All four repeat after one tile. h3 is the hash pcg3d (Jarzynski and Olano 2020, JCGT 9, 3).
  const BAKE = `#version 300 es
precision highp float; precision highp int;
uniform float uZ; uniform vec2 uSize; out vec4 o;
uvec3 h3(ivec3 v) { uvec3 x = uvec3(v); x = x * 1664525u + 1013904223u; x.x += x.y * x.z; x.y += x.z * x.x; x.z += x.x * x.y; x ^= x >> 16u; x.x += x.y * x.z; x.y += x.z * x.x; x.z += x.x * x.y; return x; }
vec3 rnd(ivec3 c, int n) { return vec3(h3(((c % n) + n) % n + n * 7) & 0xffffu) / 65535.0; }
float grad(vec3 q, int n) {
  ivec3 i = ivec3(floor(q)); vec3 f = q - vec3(i), u = f * f * f * (f * (f * 6.0 - 15.0) + 10.0); float s = 0.0;
  for (int k = 0; k < 8; k++) {
    ivec3 c = ivec3(k & 1, (k >> 1) & 1, k >> 2); vec3 g = rnd(i + c, n) * 2.0 - 1.0, w = mix(1.0 - u, u, vec3(c));
    s += w.x * w.y * w.z * dot(g, f - vec3(c));
  }
  return s;
}
void main() {
  vec3 q = vec3(gl_FragCoord.xy / uSize, uZ);
  const int C = 6; vec3 c = q * float(C); ivec3 i = ivec3(floor(c)); vec3 f = c - vec3(i); float a = 9.0, b = 9.0;
  for (int k = 0; k < 27; k++) {
    ivec3 d = ivec3(k % 3, (k / 3) % 3, k / 9) - 1; vec3 r = vec3(d) + 0.15 + 0.7 * rnd(i + d, C) - f; float l = dot(r, r);
    if (l < a) { b = a; a = l; } else if (l < b) b = l;
  }
  a = sqrt(a); b = sqrt(b);
  float broad = grad(q * 4.0, 4) + 0.5 * grad(q * 8.0, 8) + 0.25 * grad(q * 16.0, 16);
  float fine = grad(q * 16.0, 16) + 0.5 * grad(q * 32.0, 32);
  o = vec4(clamp(1.0 - a, 0.0, 1.0), smoothstep(0.0, 0.5, b - a), 0.5 + 0.75 * broad, 0.5 + 0.8 * fine);
}`;

  const STAR = `#version 300 es
precision highp float; precision highp sampler3D;
uniform vec2 uCentre; uniform float uR;
uniform vec3 uRight, uUp, uView;
uniform vec4 uCut;            // directions of the two faces of the wedge
uniform float uOpen, uTime, uSpin;
uniform sampler2D uProf, uBody, uSimA, uSimB; uniform sampler3D uNoise;
uniform vec3 uGas;            // size of a granule in radii, its contrast, share of the coarse look of a giant
uniform vec4 uSky;            // corona: strength, how streaked, how far it reaches, chromosphere
uniform vec3 uSkyCol;
uniform vec4 uOsc;            // degree, order, amplitude of the surface, phase
uniform float uLens;          // 0 the inside as it is, 1 the movement of a mode
uniform float uProbe, uSimMix, uSpan, uBase, uGain;
uniform vec2 uWave;           // turns of the gravity waves, their strength
uniform vec3 uGlow;           // the light around the core: reach, strength, 1 where the star is hot and the light blue
out vec4 o;

const float TAU = 6.2831853;
vec4 prof(float rho, float row) { return textureLod(uProf, vec2(rho, (row + 0.5) / 4.0), 0.0); }
vec3 body(float t) { return textureLod(uBody, vec2((t - 0.5) / 1.0, 0.5), 0.0).rgb; }

float wave(vec3 n) {
  float c = cos(uOsc.w), s = sin(uOsc.w);
  if (uOsc.x < 0.5) return c;
  if (uOsc.x < 1.5) return uOsc.y < 0.5 ? n.z * c : n.x * c + n.y * s;
  if (uOsc.y < 0.5) return 0.5 * (3.0 * n.z * n.z - 1.0) * c;
  if (uOsc.y < 1.5) return 2.0 * n.z * (n.x * c + n.y * s);
  return (n.x * n.x - n.y * n.y) * c + 2.0 * n.x * n.y * s;
}
// how fast the gas slides sideways in the same mode: the size of the gradient of that pattern along the sphere, at most 1
float slide(vec3 n) {
  float c = cos(uOsc.w), s = sin(uOsc.w); vec3 g;
  if (uOsc.x < 0.5) return 0.0;
  if (uOsc.x < 1.5) g = uOsc.y < 0.5 ? vec3(0.0, 0.0, c) : vec3(c, s, 0.0);
  else if (uOsc.y < 0.5) g = vec3(0.0, 0.0, 2.0 * n.z * c);
  else if (uOsc.y < 1.5) g = vec3(n.z * c, n.z * s, n.x * c + n.y * s);
  else g = vec3(n.x * c + n.y * s, n.x * s - n.y * c, 0.0);
  return length(g - dot(g, n) * n);
}
float edge(vec3 n) { return 1.0 + uOsc.z * wave(n); }
float side(vec2 a, vec2 b) { return a.x * b.y - a.y * b.x; }

// what a line of sight meets first: 0 sky, 1 the surface, 2 and 3 the two faces
int look(vec2 s, out vec3 P) {
  float d2 = dot(s, s), l = sqrt(d2);
  vec3 across = s.x * uRight + s.y * uUp;
  float r = uOsc.z == 0.0 ? 1.0 : edge(l > 1e-4 ? across / l : uView);
  P = across;
  if (d2 >= r * r) return 0;
  P = across + sqrt(r * r - d2) * uView;
  if (uOsc.z != 0.0) for (int k = 0; k < 3; k++) { r = edge(normalize(P)); P = across + sqrt(max(r * r - d2, 0.0)) * uView; }
  if (uOpen < 0.001 || side(uCut.xy, P.xy) <= 0.0 || side(P.xy, uCut.zw) <= 0.0) return 1;
  float best = 1e9; int hit = 0; vec3 Q;
  for (int k = 0; k < 2; k++) {
    vec2 e = k == 0 ? uCut.xy : uCut.zw, n = vec2(-e.y, e.x);
    float t = dot(n, P.xy) / dot(n, uView.xy);
    vec3 q = P - t * uView;
    // a little less than 0, or rounding loses the axis, where the faces meet
    if (t > 0.0 && t < best && dot(q.xy, e) > -1e-4) { best = t; hit = 2 + k; Q = q; }
  }
  if (hit == 0) return 0;
  float m = length(Q);
  if (m >= (uOsc.z == 0.0 ? 1.0 : edge(Q / m))) return 0;
  P = Q; return hit;
}

vec3 moved(float v) { // outward warm, inward cool
  float a = pow(abs(v), 0.62);
  return v > 0.0 ? a * mix(vec3(0.75, 0.22, 0.03), vec3(1.9, 1.15, 0.45), a) : a * mix(vec3(0.03, 0.14, 0.55), vec3(0.35, 0.95, 2.1), a);
}

vec3 sky(vec2 s) {
  float d = length(s); vec2 e = s / d;
  float h = abs(d - (uOsc.z == 0.0 ? 1.0 : edge(e.x * uRight + e.y * uUp)));
  float l = log(1.0 + h);
  // streamers: noise that hardly changes along a radius
  float wide = textureLod(uNoise, vec3(e * 0.21 + 0.4, 0.13 + uTime * 0.0011), 0.0).b;
  float mid = textureLod(uNoise, vec3(e * 0.55 + 0.2, l * 0.10 - uTime * 0.0035), 0.0).b;
  float thin = textureLod(uNoise, vec3(e * 1.35, l * 0.16 - uTime * 0.006), 0.0).a;
  float streak = smoothstep(0.32, 0.74, wide) * (0.45 + 1.0 * smoothstep(0.35, 0.72, mid)) * (0.86 + 0.28 * thin);
  float reach = mix(1.0, 0.40 + 1.5 * streak, uSky.y);
  float fall = 0.30 * exp(-h / (0.035 * uSky.z)) + 0.17 * exp(-h / (0.16 * uSky.z * reach)) + 0.060 * exp(-h / (0.52 * uSky.z * reach));
  vec3 c = uSkyCol * uSky.x * fall * mix(1.0, 0.35 + 1.1 * streak, uSky.y * smoothstep(0.0, 0.08, h));
  // the chromosphere, a thin red line
  float fringe = 0.4 + 1.5 * pow(textureLod(uNoise, vec3(e * 5.0, uTime * 0.01), 0.0).a, 2.0);
  c += vec3(1.0, 0.20, 0.09) * uSky.w * 0.42 * exp(-h / (0.0050 * fringe));
  return c * (1.0 - 0.35 * uLens);
}

// granules at one size: bright middles, dark lanes; the pattern renews itself as the slice moves through the tile
// (where a cell is only a few pixels wide its lanes would break up into threads, so there it is a soft spot)
float cells(vec3 n, float size, float lod) {
  float lace = smoothstep(7.0, 18.0, size * uR);
  vec3 q = n / (size * 6.0);
  vec4 a = textureLod(uNoise, q + vec3(0.0, 0.0, uTime * 0.0021 / max(size, 0.02)), lod);
  vec4 b = textureLod(uNoise, q.yzx * 0.83 + vec3(0.37, uTime * 0.0017 / max(size, 0.02), 0.71), lod);
  vec2 soft = 0.42 + 1.9 * (vec2(a.r, b.r) - 0.45), laced = vec2(a.g, b.g) * (0.55 + 0.45 * vec2(a.r, b.r));
  return mix(soft.x, soft.y, 0.42) * (2.0 - 2.0 * lace) + mix(laced.x, laced.y, 0.42) * 2.0 * lace - 1.05;
}

vec3 surface(vec3 P) {
  vec3 n = normalize(P); float mu = max(dot(n, uView), 0.0);
  float c = cos(uSpin), s = sin(uSpin); vec3 m = vec3(c * n.x - s * n.y, s * n.x + c * n.y, n.z);
  float seen = smoothstep(0.0, 0.35, mu), px = 1.0 / uR;
  float g = 0.0;
  if (uGas.y > 0.0) {
    vec3 broad = textureLod(uNoise, m * 0.31 + vec3(0.0, uTime * 0.0006, 0.0), 0.0).rgb;
    float coarse = uGas.z;
    if (coarse < 0.999) {
      float size = max(uGas.x, 4.2 * px), lod = log2(max(1.0, 128.0 * px / (size * 6.0))) - 0.5;
      vec3 z = m + 0.075 * (textureLod(uNoise, m * 0.9 + 0.2, 3.0).rgb - 0.5); // bent, so that the tile never shows as a weave
      // granules, seen only where the star makes them larger than a few pixels, and the soft mottling of their groups
      float fine = smoothstep(3.0, 8.0, uGas.x * uR), grain = fine > 0.0 ? cells(z, size, lod) : 0.0, group = cells(z.zxy + 1.7, size * 2.6, max(0.0, lod - 1.4));
      z = m + 0.060 * (textureLod(uNoise, m * 1.3, 0.0).bar - 0.5) + 0.022 * (textureLod(uNoise, m * 4.1, 0.0).rab - 0.5);
      float net = textureLod(uNoise, z / (0.05 * 6.0) + vec3(0.0, 0.0, uTime * 0.0012), 2.1).g; // the network between supergranules, some 0.04 of a radius on the Sun: bright, and seen best near the edge
      float lanes = smoothstep(0.62, 0.20, net) * smoothstep(0.42, 0.66, textureLod(uNoise, m * 0.62 + 0.3, 0.0).b);
      g += (1.0 - coarse) * (0.95 + 1.35 * fine * grain + mix(1.2, 0.75, fine) * group + lanes * mix(1.9, 0.4, smoothstep(0.0, 0.7, mu)) + 1.3 * (broad.b - 0.5));
    }
    if (coarse > 0.001) {
      vec3 w = m + 0.42 * uGas.x * (textureLod(uNoise, m * 0.9 + uTime * 0.0009, 0.0).rgb - 0.5) * 2.0 + 0.16 * uGas.x * (textureLod(uNoise, m * 2.7, 0.0).bar - 0.5) * 2.0;
      float big = cells(w, uGas.x, 0.0), small = cells(w + 3.1, uGas.x * 0.36, 0.0);
      float f = textureLod(uNoise, w / (uGas.x * 3.0), 0.0).a - 0.5;
      g += coarse * (0.95 * big + 0.34 * small + 0.5 * f + 0.5 * (broad.b - 0.5));
    }
  }
  // the source function of a grey atmosphere: hotter where the eye looks straight in
  float t = pow(0.75 * (mu + 0.6667), 0.25) * (1.0 + uGas.y * g * mix(0.45, 1.0, seen));
  vec3 col = body(t) * uGain * mix(0.80, 1.0, smoothstep(0.0, 0.45, mu));
  // in a mode the surface keeps its colour: brighter where it moves outward, darker where it moves inward
  if (uLens > 0.0) col *= exp(uLens * (wave(n) > 0.0 ? 0.55 : 0.95) * wave(n));
  return col;
}

float turn(float a) { return fract(a / TAU); }
// the computed flow between its two latest states, through a cubic spline: in a giant one computed cell spans several pixels
vec4 flow(float th, float v) {
  vec2 S = vec2(textureSize(uSimA, 0)), q = vec2(th, v) * vec2(S.x, S.y - 1.0) + vec2(-0.5, 0.0), i = floor(q), f = q - i;
  vec2 w0 = f * (f * (3.0 - f) - 3.0) + 1.0, w1 = f * f * (3.0 * f - 6.0) + 4.0, w3 = f * f * f, w2 = 6.0 - w0 - w1 - w3;
  vec2 g0 = w0 + w1, g1 = w2 + w3, a = (i - 0.5 + w1 / g0) / S, b = (i + 1.5 + w3 / g1) / S;
  vec4 w = vec4(g0.x * g0.y, g1.x * g0.y, g0.x * g1.y, g1.x * g1.y) / 36.0, s = vec4(0.0), r = vec4(0.0);
  s = w.x * textureLod(uSimA, a, 0.0) + w.y * textureLod(uSimA, vec2(b.x, a.y), 0.0) + w.z * textureLod(uSimA, vec2(a.x, b.y), 0.0) + w.w * textureLod(uSimA, b, 0.0);
  r = w.x * textureLod(uSimB, a, 0.0) + w.y * textureLod(uSimB, vec2(b.x, a.y), 0.0) + w.z * textureLod(uSimB, vec2(a.x, b.y), 0.0) + w.w * textureLod(uSimB, b, 0.0);
  return mix(s, r, uSimMix);
}

vec3 face(vec3 Q, int k) {
  float m = length(Q); vec3 n = Q / max(m, 1e-5);
  float y = uOsc.z == 0.0 ? 0.0 : wave(n), rho = m;
  if (uOsc.z != 0.0) { rho = m - uOsc.z * y * prof(m, 3.0).x; rho = clamp(m - uOsc.z * y * prof(rho, 3.0).x, 0.0, 0.9999); }
  vec4 a = prof(rho, 0.0), b = prof(rho, 1.0), c = prof(rho, 2.0);
  vec3 col = a.rgb;
  float th = atan(length(Q.xy), Q.z) * (k == 2 ? -1.0 : 1.0), px = 1.0 / uR;
  // the gas in motion
  if (a.a > 0.0) {
    float heat = 0.0, vig = 1.0;
    if (b.w >= 0.0) {
      float at = turn(th);
      vec4 f = flow(at, b.w);
      vec2 u = (f.yz - 0.5) * vec2(1.0, 1.0);
      // finer threads drawn out along the flow, below what the computed grid holds
      vec3 q = vec3(sin(th), cos(th), 0.0) * m;
      vec2 e = vec2(sin(th), cos(th)), w = e * u.x + vec2(e.y, -e.x) * u.y;
      float p1 = fract(uTime * 0.13), p2 = fract(p1 + 0.5), sc = 3.2 / uSpan;
      float t1 = textureLod(uNoise, vec3((q.xy - w * 0.35 * uSpan * p1) * sc * 0.34, 0.2), 0.0).a, t2 = textureLod(uNoise, vec3((q.xy - w * 0.35 * uSpan * p2) * sc * 0.34, 0.6), 0.0).a;
      float thread = mix(t1, t2, abs(p1 * 2.0 - 1.0)) - 0.5;
      heat = (f.x - 0.5) * 2.0 + 0.34 * thread;
    } else {
      float size = max(c.x, 5.0 * px);
      vec3 q = vec3(sin(th), cos(th), 0.0) * m + 0.35 * size * (textureLod(uNoise, vec3(sin(th), cos(th), 0.3) * m / (size * 9.0) + uTime * 0.004, 0.0).rgb - 0.5);
      heat = 0.75 * (textureLod(uNoise, vec3(q.xy / (size * 6.0), uTime * 0.006), 0.0).g * 2.0 - 1.1);
    }
    float back = clamp(heat, -1.0, 1.0) * a.a;
    col = mix(col, prof(b.w >= 0.0 ? clamp(rho - back * 0.10 * uSpan, uBase + 0.03 * uSpan, 0.999) : rho, 0.0).rgb, 0.8 * a.a);
    col *= exp(0.86 * back - 0.12 * a.a);
  }
  // Waves in the radiative zone, where gravity pulls displaced gas back: set off by the plumes above, they run inward as
  // spirals. Their winding follows the buoyancy frequency of the model, their strength is drawn far too large.
  if (a.a < 1.0 && uWave.x > 0.0) {
    float f = prof(rho, 3.0).w, df = abs(prof(min(rho + px, 1.0), 3.0).w - f), w = 0.0;
    for (int i = 0; i < 5; i++) {
      float q = float(i), l = 5.0 + 3.0 * q, turns = uWave.x * (1.0 + 0.21 * q) * TAU, dir = i % 2 == 0 ? 1.0 : -1.0;
      w += sin(l * th * dir + turns * f + uTime * (0.55 + 0.13 * q) + q * 1.7) * (1.0 - smoothstep(0.5, 1.6, turns * df));
    }
    w *= 0.2 * (1.0 - a.a);
    col *= 1.0 + uWave.y * w * smoothstep(0.02, 0.25, f);
  }
  // equal pressure
  float slope = abs(prof(min(rho + px, 1.0), 1.0).x - b.x) + 1e-5, ph = abs(fract(b.x) - 0.5);
  float line = smoothstep(0.5 - 0.95 * slope, 0.5 - 0.15 * slope, ph) * (1.0 - smoothstep(0.10, 0.30, slope));
  col *= 1.0 - 0.26 * line * (1.0 - 0.55 * a.a);
  // burning, and the light it spreads
  float flick = 0.92 + 0.16 * textureLod(uNoise, vec3(n.xz * 0.9, m * 2.0 - uTime * 0.01), 0.0).a;
  col += (vec3(1.55, 0.86, 0.30) * b.y + vec3(0.85, 1.05, 1.60) * b.z) * 2.6 * flick;
  col += mix(vec3(1.0, 0.62, 0.26), vec3(0.34, 0.60, 1.0), uGlow.z) * uGlow.y / (1.0 + pow(m / uGlow.x, 2.0));
  // a thin line where the transport of energy changes
  col *= 1.0 - 0.5 * c.w;
  if (uLens > 0.0) {
    vec3 grey = vec3(dot(col, vec3(0.3, 0.5, 0.2)));
    vec3 g = prof(rho, 3.0).xyz;
    col = mix(col, mix(grey, col, 0.6) * 0.09 + 1.7 * moved(clamp(g.y * y, -1.0, 1.0)) + vec3(0.80, 0.84, 1.0) * pow(g.z * slide(n), 1.7) * 0.62, uLens);
  }
  float axis = length(Q.xy);
  col *= (k == 2 ? 0.80 : 1.0) * (1.0 + 0.16 * exp(-axis / 0.16));
  // the skin of the star at the rim of the cut
  col += body(1.0) * 0.55 * smoothstep(1.0 - 2.2 * px, 1.0 - 0.6 * px, m / (uOsc.z == 0.0 ? 1.0 : edge(n)));
  if (uProbe >= 0.0) {
    float q = abs(m - uProbe) * uR;
    col = col * mix(0.82, 1.0, smoothstep(0.0, 18.0, q)) + vec3(1.35, 1.25, 1.1) * (1.0 - smoothstep(0.5, 1.6, q));
  }
  return col;
}

vec3 shade(vec2 s, int k, vec3 P) { return k == 0 ? sky(s) : k == 1 ? surface(P) : face(P, k); }

void main() {
  vec2 s = (gl_FragCoord.xy - uCentre) / uR; float px = 1.0 / uR; vec3 P, q; vec3 c = vec3(0.0);
  int k = look(s, P); bool same = true;
  if (abs(length(s) - 1.0) < 0.12 || k > 0) for (int i = 0; i < 4; i++) same = same && look(s + (vec2(i & 1, i >> 1) - 0.5) * px * 0.98, q) == k;
  // one sample, four where an edge runs through the pixel; one loop of a length the compiler cannot know keeps the shader small
  int n = same ? 1 : 4;
  for (int i = 0; i < n; i++) {
    vec2 z = same ? s : s + (vec2(i & 1, i >> 1) - 0.5) * px * 0.5; int j = look(z, q);
    c += min(shade(z, j, q), vec3(12.0 / float(n))) / float(n);
  }
  o = vec4(max(c, 0.0), 1.0);
}`;

  const DOWN = `#version 300 es
precision highp float; uniform sampler2D uTex; uniform vec2 uPx; uniform float uCap; out vec4 o;
vec3 f(vec2 d) { return min(texture(uTex, gl_FragCoord.xy * 2.0 * uPx + d * uPx).rgb, uCap); }
void main() {
  vec3 c = f(vec2(0)) * 0.25 + (f(vec2(1, 1)) + f(vec2(-1, 1)) + f(vec2(1, -1)) + f(vec2(-1, -1))) * 0.125;
  o = vec4(c + (f(vec2(2, 0)) + f(vec2(-2, 0)) + f(vec2(0, 2)) + f(vec2(0, -2))) * 0.0625, 1.0);
}`;
  const UP = `#version 300 es
precision highp float; uniform sampler2D uTex, uAdd; uniform vec2 uPx; uniform float uMix; out vec4 o;
void main() {
  vec2 p = gl_FragCoord.xy * 0.5 * uPx; vec3 c = vec3(0.0);
  for (int k = 0; k < 9; k++) { vec2 d = vec2(k % 3 - 1, k / 3 - 1); c += texture(uTex, p + d * uPx).rgb * (2.0 - abs(d.x)) * (2.0 - abs(d.y)) / 16.0; }
  o = vec4(mix(texelFetch(uAdd, ivec2(gl_FragCoord.xy), 0).rgb, c, uMix), 1.0);
}`;
  const LAST = `#version 300 es
precision highp float; uniform sampler2D uTex, uBloom; uniform vec2 uPx; uniform float uAmount, uExpose; out vec4 o;
void main() {
  vec3 c = texelFetch(uTex, ivec2(gl_FragCoord.xy), 0).rgb, b = texture(uBloom, gl_FragCoord.xy * uPx).rgb;
  c = (c + b * uAmount) * uExpose;
  c = 1.0 - exp(-pow(c, vec3(1.22)) * 1.45);
  c = mix(12.92 * c, 1.055 * pow(max(c, 1e-5), vec3(1.0 / 2.4)) - 0.055, step(0.0031308, c));
  float n = fract(52.9829189 * fract(dot(gl_FragCoord.xy, vec2(0.06711056, 0.00583715))));
  o = vec4(c + (n - 0.5) / 255.0, 1.0);
}`;

  // ---------------------------------------------------------------- colours, in linear light
  // a black body's colour in linear sRGB, brightest channel 1 (Planck's law through a Gaussian fit to the CIE 1931
  // matching functions, Wyman, Sloan and Shirley 2013, JCGT 2, 2)
  const lobe = (x, a, m, s1, s2) => a * Math.exp(-0.5 * ((x - m) / (x < m ? s1 : s2)) ** 2);
  function blackBody(T) {
    let X = 0, Y = 0, Z = 0;
    for (let w = 380; w <= 780; w += 5) {
      const B = 1 / (w ** 5 * (Math.exp(1.4387769e7 / (w * T)) - 1)) * 1e13;
      X += B * (lobe(w, 1.056, 599.8, 37.9, 31.0) + lobe(w, 0.362, 442.0, 16.0, 26.7) + lobe(w, -0.065, 501.1, 20.4, 26.2));
      Y += B * (lobe(w, 0.821, 568.8, 46.9, 40.5) + lobe(w, 0.286, 530.9, 16.3, 31.1));
      Z += B * (lobe(w, 1.217, 437.0, 11.8, 36.0) + lobe(w, 0.681, 459.0, 26.0, 13.8));
    }
    const rgb = [3.2406 * X - 1.5372 * Y - 0.4986 * Z, -0.9689 * X + 1.8758 * Y + 0.0415 * Z, 0.0557 * X - 0.204 * Y + 1.057 * Z].map((v) => Math.max(v, 0));
    const top = Math.max(...rgb);
    return { rgb: rgb.map((v) => v / top), Y };
  }
  // For the screen the white is that of a black body at 6504 K (daylight is greener, against it the Sun would look pink), the hue
  // is kept and the saturation raised, less for cool stars, which are saturated already.
  const WHITE = blackBody(6504).rgb;
  function starColour(T) {
    const raw = blackBody(Math.max(T, 1500)).rgb.map((v, i) => v / WHITE[i]), top = Math.max(...raw), rgb = raw.map((v) => v / top), k = T < 5772 ? 1.9 + 1.7 * Math.max(0, (T - 2800) / 2972) : 3.6 - 1.8 * Math.min(1, (T - 5772) / 6000);
    return rgb.map((v) => Math.max(v, 0.004) ** k);
  }
  // both as tables in log T, made when first asked for
  const TAB = { n: 400, a: Math.log(1300), b: Math.log(140000), rgb: null, Y: null };
  function table() {
    TAB.rgb = []; TAB.Y = [];
    for (let k = 0; k < TAB.n; k++) { const T = Math.exp(TAB.a + ((TAB.b - TAB.a) * k) / (TAB.n - 1)); TAB.rgb.push(starColour(T)); TAB.Y.push(Math.log(blackBody(T).Y)); }
  }
  const place = (T) => { if (!TAB.rgb) table(); const f = Math.min(TAB.n - 1.001, Math.max(0, ((Math.log(T) - TAB.a) / (TAB.b - TAB.a)) * (TAB.n - 1))); return [f | 0, f - (f | 0)]; };
  const tint = (T) => { const [k, f] = place(T), a = TAB.rgb[k], b = TAB.rgb[k + 1]; return [0, 1, 2].map((i) => a[i] + (b[i] - a[i]) * f); };
  const shine = (T) => { const [k, f] = place(T); return Math.exp(TAB.Y[k] + (TAB.Y[k + 1] - TAB.Y[k]) * f); };

  // colour of the interior by temperature, log T from 3.4 to 8.2: from dark red to white, and from blue to white for a star
  // whose surface is blue, so that no gas is drawn redder than the cooler gas above it
  const RAMP = [[3.4, 0.17, 0.010, 0.004], [4.2, 0.30, 0.022, 0.005], [5.0, 0.48, 0.045, 0.006], [5.7, 0.74, 0.095, 0.010], [6.15, 1.00, 0.165, 0.014], [6.45, 1.25, 0.28, 0.024], [6.7, 1.52, 0.46, 0.055], [6.9, 1.75, 0.74, 0.15], [7.08, 1.88, 1.06, 0.36], [7.25, 1.85, 1.32, 0.66], [7.5, 1.60, 1.38, 1.02], [7.8, 1.30, 1.36, 1.42], [8.2, 1.02, 1.32, 1.86]];
  const BLUE = [[3.4, 0.010, 0.030, 0.16], [4.4, 0.022, 0.075, 0.40], [5.0, 0.045, 0.14, 0.66], [5.7, 0.10, 0.27, 1.02], [6.15, 0.19, 0.42, 1.30], [6.45, 0.32, 0.60, 1.48], [6.7, 0.50, 0.80, 1.62], [6.9, 0.70, 0.98, 1.70], [7.08, 0.90, 1.13, 1.74], [7.25, 1.07, 1.25, 1.75], [7.5, 1.26, 1.37, 1.72], [7.8, 1.38, 1.44, 1.66], [8.2, 1.44, 1.47, 1.62]];
  const between = (S, t) => {
    let k = 1; while (k < S.length - 1 && t > S[k][0]) k++;
    const a = S[k - 1], b = S[k], f = Math.min(1, Math.max(0, (t - a[0]) / (b[0] - a[0]))); return [1, 2, 3].map((i) => a[i] + f * (b[i] - a[i]));
  };
  const ramp = (t, hot = 0) => { const a = between(RAMP, t); if (!hot) return a; const b = between(BLUE, t); return a.map((v, i) => v + hot * (b[i] - v)); };

  // ---------------------------------------------------------------- radius as drawn
  // drawn = ln(1 + x (e^L - 1)) / L: even in x for L = 0, close to logarithmic beyond the core for large L, and the centre
  // stays the centre. The plots beside the star use the same relation.
  const toDrawn = (x, L) => (L < 1e-3 ? x : Math.log1p(x * Math.expm1(L)) / L);
  const toRadius = (d, L) => (L < 1e-3 ? d : Math.expm1(d * L) / Math.expm1(L));

  // everything the shader reads from one model, on an even grid in the drawn radius
  const LEAST = 0.02; // a star that is convective down to its centre: the ring of the flow begins here
  const ripple = new Float32Array(N), loud = new Float32Array(N);
  function layers(p, L, mode, out, R) {
    const n = p.x.length, zone = p.envelope;
    const peakH = p.burnH ? Math.max(...p.eH) : 0, peakHe = p.burnHe ? Math.max(...p.eHe) : 0;
    const glowOf = (v, top) => { const f = 10 ** (v - top); return f < 1e-3 ? 0 : f ** 0.8; };
    let k = 0, mk = 0, before = null;
    const base = zone ? Math.max(toDrawn(zone[0], L), LEAST) : 1, span = zone ? Math.log(toDrawn(zone[1], L) / base) : 1; // of the envelope, as drawn
    // the winding of a gravity wave: the integral of N / r inward to outward, 1 over the whole star
    let wound = null;
    if (p.waves) {
      wound = new Float32Array(n);
      for (let q = 1; q < n; q++) { const N1 = p.N[q - 1], N2 = p.N[q]; wound[q] = wound[q - 1] + (isFinite(N1) && isFinite(N2) && p.x[q - 1] > 0 ? 0.5 * (10 ** N1 + 10 ** N2) * Math.log(p.x[q] / p.x[q - 1]) : 0); }
      let end = n - 1; // up to the base of the envelope: above it, only the thin layer at the surface is stable
      if (zone) while (end > 1 && p.x[end] > zone[0]) end--;
      const all = wound[end] || 1;
      for (let q = 0; q < n; q++) wound[q] /= all;
    }
    for (let j = 0; j < N; j++) {
      const x = toRadius((j + 0.5) / N, L), hi = toRadius((j + 1) / N, L);
      while (k < n - 2 && p.x[k + 1] < x) k++;
      const w = p.x[k + 1] - p.x[k], f = w > 0 ? Math.min(1, Math.max(0, (x - p.x[k]) / w)) : 0;
      const at = (a) => a[k] + (a[k + 1] - a[k]) * f, near = f < 0.5 ? k : k + 1;
      const c = ramp(at(p.T), p.hot), o = j * 4, dim = p.dim || 1, conv = p.conv[near];
      out[o] = c[0] * dim; out[o + 1] = c[1] * dim; out[o + 2] = c[2] * dim; out[o + 3] = conv;
      let h = peakH ? glowOf(at(p.eH), peakH) : 0, e = peakHe ? glowOf(at(p.eHe), peakHe) : 0;
      for (let q = k; q < n && p.x[q] < hi; q++) if (p.x[q] > x) { if (peakH) h = Math.max(h, glowOf(p.eH[q], peakH)); if (peakHe) e = Math.max(e, glowOf(p.eHe[q], peakHe)); }
      const b = (N + j) * 4;
      out[b] = at(p.P) / Math.log10(2) % 64; out[b + 1] = h * p.burnH; out[b + 2] = e * p.burnHe;
      out[b + 3] = zone && (x >= zone[0] || !conv) ? Math.min(1, Math.max(0, Math.log((j + 0.5) / N / base) / span)) : -1;
      const d = (2 * N + j) * 4;
      // a cell of an inner convective layer: the local pressure scale height, as drawn
      const H = 10 ** at(p.H), size = conv ? Math.min(0.22, 0.9 * (toDrawn(Math.min(1, x + H / 2), L) - toDrawn(Math.max(0, x - H / 2), L))) : 0;
      out[d] = size; out[d + 1] = out[d + 2] = 0; out[d + 3] = before !== null && before !== conv && x < 0.985 ? 1 : 0;
      before = conv;
      const g = (3 * N + j) * 4;
      if (mode) { // the motion averaged over the texel; what alternates within it counts by its strength
        const lo = toRadius(j / N, L), mx = mode.x; let sum = 0, square = 0, side = 0, count = 0;
        while (mk < mx.length - 2 && mx[mk + 1] < x) mk++;
        const mw = mx[mk + 1] - mx[mk], mf = mw > 0 ? Math.min(1, Math.max(0, (x - mx[mk]) / mw)) : 0, mid = (a) => a[mk] + (a[mk + 1] - a[mk]) * mf;
        for (let q = mk; q >= 0 && mx[q] >= lo; q--) { sum += mode.out[q]; square += mode.out[q] ** 2; side += mode.side[q] ** 2; count++; }
        for (let q = mk + 1; q < mx.length && mx[q] < hi; q++) { sum += mode.out[q]; square += mode.out[q] ** 2; side += mode.side[q] ** 2; count++; }
        const mean = count > 2 ? sum / count : mid(mode.out), rest = count > 2 ? (side + square) / count - mean * mean : mid(mode.side) ** 2;
        let turns = 0; for (let q = mk; q > 0 && mx[q] >= lo; q--) if (mode.side[q] * mode.side[q - 1] < 0) turns++; for (let q = mk + 1; q < mx.length && mx[q] < hi; q++) if (mode.side[q] * mode.side[q - 1] < 0) turns++;
        ripple[j] = turns; loud[j] = Math.max(0, rest);
        out[g] = mid(mode.move); out[g + 1] = Math.sign(mean) * Math.abs(mean) ** 0.6;
      } else out[g] = out[g + 1] = out[g + 2] = 0;
      out[g + 3] = wound ? wound[k] + (wound[k + 1] - wound[k]) * f : 0;
    }
    // the sideways motion: wave by wave where the screen can show the waves, their mean strength where it cannot
    if (mode) for (let j = 0; j < N; j++) {
      let r = 0, a = 0, c = 0; for (let q = Math.max(0, j - 5); q <= Math.min(N - 1, j + 5); q++) { r += ripple[q]; a += loud[q]; c++; }
      const s = Math.min(1, Math.max(0, ((r / c) * N / R - 0.13) / 0.12)), e = s * s * (3 - 2 * s);
      out[(3 * N + j) * 4 + 2] = (loud[j] * (1 - e) + (a / c) * e) ** 0.3;
    }
    // the line at a change of transport fades over a pixel to each side, so it is smooth and has no gaps
    const reach = Math.max(1.5, N / R), found = [];
    for (let j = 0; j < N; j++) { const o = (2 * N + j) * 4 + 3; if (out[o]) found.push(j - 0.5); out[o] = 0; }
    for (const j of found) for (let q = Math.max(0, Math.ceil(j - reach)); q <= Math.min(N - 1, j + reach); q++) { const o = (2 * N + q) * 4 + 3; out[o] = Math.max(out[o], 1 - Math.abs(q - j) / reach); }
  }

  // ---------------------------------------------------------------- the drawing, the same in the worker and in the page
  function painter(canvas, tell) {
    const gl = canvas.getContext("webgl2", { alpha: false, antialias: false, depth: false, stencil: false, powerPreference: "high-performance" });
    if (!gl) { tell({ ready: false }); return null; }
    const float = gl.getExtension("EXT_color_buffer_float") || gl.getExtension("EXT_color_buffer_half_float");
    const par = gl.getExtension("KHR_parallel_shader_compile");
    const vs = gl.createShader(gl.VERTEX_SHADER); gl.shaderSource(vs, VERT); gl.compileShader(vs);
    const make = (src) => { const f = gl.createShader(gl.FRAGMENT_SHADER), p = gl.createProgram(); gl.shaderSource(f, src); gl.compileShader(f); gl.attachShader(p, vs); gl.attachShader(p, f); gl.bindAttribLocation(p, 0, "p"); gl.linkProgram(p); return { p, f, u: {} }; };
    const prog = { bake: make(BAKE), star: make(STAR), down: make(DOWN), up: make(UP), last: make(LAST) };
    gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
    gl.enableVertexAttribArray(0); gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);
    const use = (q) => { gl.useProgram(q.p); return new Proxy(q.u, { get: (o, n) => (n in o ? o[n] : (o[n] = gl.getUniformLocation(q.p, n))) }); };
    const texture = (filter, wrapS, wrapT, target = gl.TEXTURE_2D) => { const t = gl.createTexture(); gl.bindTexture(target, t); gl.texParameteri(target, gl.TEXTURE_MIN_FILTER, filter); gl.texParameteri(target, gl.TEXTURE_MAG_FILTER, gl.LINEAR); gl.texParameteri(target, gl.TEXTURE_WRAP_S, wrapS); gl.texParameteri(target, gl.TEXTURE_WRAP_T, wrapT); return t; };
    const bind = (unit, t, target = gl.TEXTURE_2D) => { gl.activeTexture(gl.TEXTURE0 + unit); gl.bindTexture(target, t); };
    const fb = gl.createFramebuffer();

    let noise = null, ready = false;
    const C = gl.CLAMP_TO_EDGE, RP = gl.REPEAT;
    const prof = texture(gl.LINEAR, C, C), bodyTex = texture(gl.LINEAR, C, C), sims = [texture(gl.LINEAR, RP, C), texture(gl.LINEAR, RP, C)];
    const buf = new Float32Array(N * 4 * 4), old = new Float32Array(N * 4 * 4), shown = new Float32Array(N * 4 * 4);
    let fade = 1, sent = false;

    function bake() {
      const S = 128;
      noise = texture(gl.LINEAR_MIPMAP_LINEAR, RP, RP, gl.TEXTURE_3D);
      gl.texParameteri(gl.TEXTURE_3D, gl.TEXTURE_WRAP_R, RP);
      gl.texStorage3D(gl.TEXTURE_3D, 8, gl.RGBA8, S, S, S);
      const u = use(prog.bake);
      gl.bindFramebuffer(gl.FRAMEBUFFER, fb); gl.viewport(0, 0, S, S); gl.uniform2f(u.uSize, S, S);
      for (let z = 0; z < S; z++) { gl.framebufferTextureLayer(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, noise, 0, z); gl.uniform1f(u.uZ, (z + 0.5) / S); gl.drawArrays(gl.TRIANGLES, 0, 3); }
      gl.bindTexture(gl.TEXTURE_3D, noise); gl.generateMipmap(gl.TEXTURE_3D);
    }

    const begun = performance.now(), took = {};
    const poll = () => {
      if (par) for (const [name, q] of Object.entries(prog)) if (!(name in took) && gl.getProgramParameter(q.p, par.COMPLETION_STATUS_KHR)) took[name] = Math.round(performance.now() - begun);
      if (par && Object.values(prog).some((q) => !gl.getProgramParameter(q.p, par.COMPLETION_STATUS_KHR))) { setTimeout(poll, 30); return; }
      for (const [name, q] of Object.entries(prog)) {
        if (!gl.getProgramParameter(q.p, gl.LINK_STATUS)) { console.error(`star, ${name}: ${gl.getShaderInfoLog(q.f) || gl.getProgramInfoLog(q.p)}`); tell({ ready: false }); return; }
      }
      const b0 = performance.now(); bake(); ready = true; tell({ ready: true, took: { ...took, baked: Math.round(performance.now() - b0) } });
    };
    setTimeout(poll, 0);

    // buffers of the light and its halo
    let W = 0, H = 0, light = null, halo = [];
    function size(w, h) {
      if (w === W && h === H) return;
      W = canvas.width = w; H = canvas.height = h;
      for (const t of [light, ...halo]) if (t) gl.deleteTexture(t.t);
      const buffer = (bw, bh) => { const t = texture(gl.LINEAR, C, C); gl.texImage2D(gl.TEXTURE_2D, 0, float ? gl.RGBA16F : gl.RGBA8, bw, bh, 0, gl.RGBA, float ? gl.HALF_FLOAT : gl.UNSIGNED_BYTE, null); return { t, w: bw, h: bh }; };
      light = buffer(w, h); halo = [];
      for (let k = 1; k <= 7 && Math.min(w, h) >> k > 6; k++) halo.push(buffer(Math.max(1, w >> k), Math.max(1, h >> k)), buffer(Math.max(1, w >> k), Math.max(1, h >> k)));
    }
    const into = (b) => { if (b) { gl.bindFramebuffer(gl.FRAMEBUFFER, fb); gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, b.t, 0); gl.viewport(0, 0, b.w, b.h); } else { gl.bindFramebuffer(gl.FRAMEBUFFER, null); gl.viewport(0, 0, W, H); } };

    // ---- the model
    let p = null, mode = null, L = -1, conv = null, simFace = 0, simT = 0, dirty = true, made = 1;
    const Conv = self.Convection;
    function setModel(m) {
      p = m; dirty = true; ringFor = -1;
    }
    // The flow is computed in the envelope as it is drawn, so that its cells are as round there as gas rises and falls, for a
    // few depths of envelope. A depth near the present one takes the present flow over; after a jump the flow comes from the
    // nearest depth computed before, and runs faster for a second until it fits.
    const rings = new Map();
    let ringFor = -1, rush = 0;
    function ring(L, still) {
      ringFor = L; const z = p.envelope;
      if (!z || !Conv) return;
      const b = toDrawn(z[1], L), depth = Math.log(b / Math.max(toDrawn(z[0], L), LEAST)), step = Math.round(Math.log(depth / 0.3) / 0.3), rb = Math.exp(-0.3 * Math.exp(0.3 * step));
      if (conv && conv.step0 === step) return;
      const jump = !conv || Math.abs(conv.step0 - step) > 2;
      let next = jump && rings.get(step);
      if (!next) {
        const from = jump ? [...rings.values()].reverse().sort((v, w) => Math.abs(v.step0 - step) - Math.abs(w.step0 - step))[0] : conv;
        next = new Conv(rb > 0.55 ? 1024 : rb > 0.12 ? 512 : 256, rb); next.step0 = step;
        if (from && next.take(from)) rush = 1;
        for (let k = 0; k < (!from ? 150 : still ? 60 : 6); k++) next.step(3);
      }
      rings.delete(step); rings.set(step, next); if (rings.size > 5) rings.delete(rings.keys().next().value);
      conv = next; upload(0); upload(1); simT = 0;
    }
    let skin = null;
    function setSkin(s) {
      skin = s;
      const lut = new Float32Array(256 * 4), Y0 = shine(s.teff);
      for (let k = 0; k < 256; k++) {
        const T = s.teff * (0.5 + (k + 0.5) / 256), c = tint(T), g = 0.86 * Math.min(4, (shine(T) / Y0) ** 1.05);
        lut.set([c[0] * g, c[1] * g, c[2] * g, 1], k * 4);
      }
      bind(0, bodyTex); gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA16F, 256, 1, 0, gl.RGBA, gl.FLOAT, lut);
    }
    function upload(k) { bind(0, sims[k]); gl.pixelStorei(gl.UNPACK_ALIGNMENT, 1); gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA8, conv.nt, conv.ns, 0, gl.RGBA, gl.UNSIGNED_BYTE, conv.texture()); }

    // one frame
    function draw(f) {
      if (!ready || !p) return;
      size(f.w, f.h);
      if (f.mode !== undefined) { mode = f.mode; dirty = true; }
      if (f.skin) setSkin(f.skin);
      if (!skin) return;
      if (ringFor !== f.goal && !(f.hold && conv)) ring(f.goal, f.still);
      if (dirty || f.L !== L || Math.abs(f.R / made - 1) > 0.12) {
        if (dirty && L >= 0 && !f.still) { old.set(shown); fade = 0; }
        L = f.L; made = f.R; layers(p, L, mode, buf, f.R); dirty = false;
        if (fade >= 1) { shown.set(buf); sent = false; }
      }
      if (fade < 1) {
        fade = Math.min(1, fade + Math.min(f.dt, 0.1) / 0.28);
        const e = fade * fade * (3 - 2 * fade);
        for (let k = 0; k < buf.length; k++) shown[k] = old[k] + (buf[k] - old[k]) * e;
        sent = false;
      }
      if (!sent) { bind(0, prof); gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA16F, N, 4, 0, gl.RGBA, gl.FLOAT, shown); sent = true; }
      if (conv && !f.still) {
        simT += Math.min(f.dt, 0.1) * 24 * (1 + 3 * rush); rush = Math.max(0, rush - f.dt / 1.4); // 24 steps a second, drawn between two computed states
        if (simT >= 1) { if (simT >= 2) conv.step(3); conv.step(rush ? 3 : 2); simT = Math.min(simT % 1, 0.99); simFace = 1 - simFace; upload(simFace); }
      }
      // axes of the view: the camera at azimuth 0 before the star is turned
      const ce = Math.cos(f.tilt), se = Math.sin(f.tilt);
      const u = use(prog.star);
      gl.uniform2f(u.uCentre, f.cx, f.h - f.cy); gl.uniform1f(u.uR, f.R);
      gl.uniform3f(u.uView, ce, 0, se); gl.uniform3f(u.uRight, 0, 1, 0); gl.uniform3f(u.uUp, -se, 0, ce);
      gl.uniform4f(u.uCut, Math.cos(f.cut[0]), Math.sin(f.cut[0]), Math.cos(f.cut[1]), Math.sin(f.cut[1]));
      gl.uniform1f(u.uOpen, f.cut[1] - f.cut[0]); gl.uniform1f(u.uTime, f.t); gl.uniform1f(u.uSpin, f.spin);
      gl.uniform3f(u.uGas, skin.cell, skin.gas, skin.coarse);
      gl.uniform4f(u.uSky, ...skin.sky); gl.uniform3f(u.uSkyCol, ...skin.skyCol);
      gl.uniform4f(u.uOsc, ...(f.osc || [0, 0, 0, 0])); gl.uniform1f(u.uLens, f.lens); gl.uniform1f(u.uProbe, f.probe);
      gl.uniform1f(u.uSimMix, conv ? (simFace ? simT : 1 - simT) : 0);
      const z = p.envelope; gl.uniform1f(u.uSpan, z ? toDrawn(z[1], L) - toDrawn(z[0], L) : 1); gl.uniform1f(u.uBase, z ? toDrawn(z[0], L) : 0); gl.uniform1f(u.uGain, skin.gain);
      gl.uniform2f(u.uWave, p.waves ? 9 : 0, 0.36); gl.uniform3f(u.uGlow, Math.max(0.03, 2.2 * toDrawn(p.core, L)), 0.55, p.hot || 0);
      bind(0, prof); bind(1, bodyTex); bind(2, sims[0]); bind(3, sims[1]); bind(4, noise, gl.TEXTURE_3D);
      gl.uniform1i(u.uProf, 0); gl.uniform1i(u.uBody, 1); gl.uniform1i(u.uSimA, 2); gl.uniform1i(u.uSimB, 3); gl.uniform1i(u.uNoise, 4);
      into(light); gl.drawArrays(gl.TRIANGLES, 0, 3);
      // the halo: down through the sizes and up again
      const n = halo.length / 2, d = use(prog.down); gl.uniform1i(d.uTex, 0); gl.uniform1f(d.uCap, 12);
      for (let k = 0, src = light; k < n; src = halo[k * 2], k++) { bind(0, src.t); gl.uniform2f(d.uPx, 1 / src.w, 1 / src.h); into(halo[k * 2]); gl.drawArrays(gl.TRIANGLES, 0, 3); }
      const q = use(prog.up); gl.uniform1i(q.uTex, 0); gl.uniform1i(q.uAdd, 1); gl.uniform1f(q.uMix, 0.62);
      for (let k = n - 2, src = halo[(n - 1) * 2]; k >= 0; k--) { bind(0, src.t); bind(1, halo[k * 2].t); gl.uniform2f(q.uPx, 1 / src.w, 1 / src.h); into(halo[k * 2 + 1]); gl.drawArrays(gl.TRIANGLES, 0, 3); src = halo[k * 2 + 1]; }
      const l = use(prog.last); gl.uniform1i(l.uTex, 0); gl.uniform1i(l.uBloom, 1); gl.uniform2f(l.uPx, 1 / W, 1 / H); gl.uniform1f(l.uAmount, f.bloom ?? 0.32); gl.uniform1f(l.uExpose, f.expose ?? 1);
      bind(0, light.t); bind(1, halo[1].t); into(null); gl.drawArrays(gl.TRIANGLES, 0, 3);
    }
    return { setModel, draw };
  }

  if (inWorker) {
    importScripts("convection.js");
    let star = null, frame = null, before = 0;
    const gaps = []; // how much later than asked a frame comes: the page lowers the resolution where the graphics card cannot keep up
    const pace = (t, gap) => { if (before) gaps.push(t - before - gap); before = t; if (gaps.length === 40) { gaps.sort((a, b) => a - b); self.postMessage({ pace: gaps[20] }); gaps.length = 0; } };
    self.onmessage = ({ data }) => {
      if (data.canvas) star = painter(data.canvas, (m) => self.postMessage(m));
      else if (!star) return;
      else if (data.model) star.setModel(data.model);
      else {
        if (!frame) self.requestAnimationFrame((t) => { const f = frame; frame = null; star.draw(f); if (f.still) before = 0; else pace(t, f.gap); });
        const was = frame; // what a skipped frame brought along is kept
        frame = data.frame;
        if (was) frame.dt += was.dt;
        if (was && frame.mode === undefined) frame.mode = was.mode;
        if (was && !frame.skin) frame.skin = was.skin;
      }
    };
    self.postMessage({ able: typeof OffscreenCanvas !== "undefined" && !!self.requestAnimationFrame && !!new OffscreenCanvas(1, 1).getContext("webgl2") });
    return;
  }

  // ---------------------------------------------------------------- in the page
  const SRC = document.currentScript.src;
  function create(canvas, onReady) {
    let send = null, last = null;
    const star = { ready: false, onPace: null, model(m) { last = m; if (send) send({ model: m }); }, frame(f) { if (send) send({ frame: f }); } };
    const tell = (m) => { if ("pace" in m) { if (star.onPace) star.onPace(m.pace); } else if ("ready" in m) { star.ready = m.ready; star.took = m.took; onReady(m.ready); } };
    const connect = (f) => { send = f; if (last) send({ model: last }); };
    const inPage = () => {
      const go = () => { const s = painter(canvas, tell); if (s) connect((m) => (m.model ? s.setModel(m.model) : s.draw(m.frame))); };
      if (self.Convection) go(); else { const e = document.createElement("script"); e.src = new URL("convection.js", SRC).href; e.onload = e.onerror = go; document.head.append(e); }
    };
    let w = null;
    try { if (canvas.transferControlToOffscreen) w = new Worker(SRC); } catch (e) { /* opened from disk */ }
    if (!w) { inPage(); return star; }
    const give = () => { w.onerror = w.onmessage = null; w.terminate(); inPage(); };
    w.onerror = give;
    w.onmessage = ({ data }) => {
      if (!("able" in data)) { tell(data); return; }
      if (!data.able) { give(); return; }
      w.onerror = (e) => console.error("star:", e.message);
      const off = canvas.transferControlToOffscreen();
      w.postMessage({ canvas: off }, [off]);
      connect((m) => w.postMessage(m));
    };
    return star;
  }
  window.SEStar = { create, toDrawn, toRadius, starColour: tint, ramp };
})();
