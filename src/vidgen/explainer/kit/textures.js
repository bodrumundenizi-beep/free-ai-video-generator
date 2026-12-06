// 3D explainer materials, drawn by code (5.7). No image files: every texture is made here from
// tileable noise, so it can repeat across a wall without seams. Each material gets a colour map,
// a normal map (small bumps that catch the light) and a roughness map (shiny and matte spots).
// Built only when a scene asks for it, then kept. size: 1024 (Best) or 512 (laptops).
//
//   const mats = createMaterials(THREE, renderer, {size: 1024});
//   mesh.material = mats.get("brick", 3, 2);   // repeat 3 x 2 times

// ---------- tileable noise ----------
function rng(seed) {
  return () => { seed = seed + 0x6D2B79F5 | 0; let t = Math.imul(seed ^ seed >>> 15, 1 | seed);
    t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; };
}
const smooth = t => t * t * (3 - 2 * t);
const clamp = (x, a = 0, b = 1) => x < a ? a : x > b ? b : x;
const mix = (a, b, k) => a + (b - a) * k;

// value noise that repeats every `period` cells
function lattice(seed, period) {
  const r = rng(seed), g = new Float32Array(period * period);
  for (let i = 0; i < g.length; i++) g[i] = r();
  return (x, y) => {
    const xi = Math.floor(x), yi = Math.floor(y), u = smooth(x - xi), v = smooth(y - yi);
    const x0 = ((xi % period) + period) % period, y0 = ((yi % period) + period) % period;
    const x1 = (x0 + 1) % period, y1 = (y0 + 1) % period;
    const a = g[y0 * period + x0], b = g[y0 * period + x1], c = g[y1 * period + x0], d = g[y1 * period + x1];
    return mix(mix(a, b, u), mix(c, d, u), v);
  };
}
// fractal noise over the tile (u, v in 0..1), 0..1
function fbm(seed, base, octaves = 5, gain = 0.5) {
  const layers = [];
  for (let k = 0; k < octaves; k++) layers.push([lattice(seed + k * 101, base << k), base << k, Math.pow(gain, k)]);
  const total = layers.reduce((s, l) => s + l[2], 0);
  return (u, v) => { let s = 0; for (const [f, p, a] of layers) s += f(u * p, v * p) * a; return s / total; };
}
// cells (stones, leather grain): distance to the nearest of a grid of jittered points, tileable
function cells(seed, n) {
  const r = rng(seed), pts = [];
  for (let i = 0; i < n * n; i++) pts.push([r(), r()]);
  return (u, v) => {
    const cx = Math.floor(u * n), cy = Math.floor(v * n);
    let d1 = 9, d2 = 9;
    for (let j = -1; j <= 1; j++) for (let i = -1; i <= 1; i++) {
      const gx = cx + i, gy = cy + j, p = pts[(((gy % n) + n) % n) * n + (((gx % n) + n) % n)];
      const dx = (gx + p[0]) / n - u, dy = (gy + p[1]) / n - v, d = Math.sqrt(dx * dx + dy * dy) * n;
      if (d < d1) { d2 = d1; d1 = d; } else if (d < d2) d2 = d;
    }
    return [d1, d2];
  };
}
const hex = c => [(c >> 16 & 255) / 255, (c >> 8 & 255) / 255, (c & 255) / 255];
const mixc = (a, b, k) => [mix(a[0], b[0], k), mix(a[1], b[1], k), mix(a[2], b[2], k)];

// ---------- the recipes: (u, v) -> {c: [r,g,b] 0..1, h: height 0..1, r: roughness 0..1, e?: glow} ----------
// Each recipe is a function of the seed noises it builds once.
const RECIPES = {
  concrete() {
    const n = fbm(1, 4, 6), s = fbm(2, 2, 3), pits = fbm(3, 64, 2);
    return (u, v) => { const h = n(u, v) * .6 + (pits(u, v) > .72 ? -.4 : 0);
      const stain = clamp((s(u, v) - .45) * 2.5);
      return {c: mixc(mixc(hex(0xb6b0a6), hex(0x8d877e), n(u, v)), hex(0x6d655c), stain * .5), h, r: .9 - stain * .1}; };
  },
  plaster() {
    const n = fbm(4, 8, 6, .55), b = fbm(5, 2, 3);
    return (u, v) => ({c: mixc(hex(0xe2d6c2), hex(0xcdbfa8), b(u, v)), h: n(u, v), r: .85});
  },
  "painted wall"() {
    const n = fbm(6, 32, 4, .6), b = fbm(7, 2, 3);
    return (u, v) => ({c: mixc(hex(0xdfe4e8), hex(0xc9d0d6), b(u, v) * .7), h: n(u, v) * .3, r: .7});
  },
  "brushed steel"() {
    const n = lattice(8, 512), b = fbm(9, 4, 4);
    return (u, v) => { const streak = n(u * 4, v * 512) * .7 + n(u * 32, v * 512) * .3;
      return {c: mixc(hex(0x8e969f), hex(0xc8cfd6), streak * .7 + b(u, v) * .3), h: streak * .2, r: .25 + streak * .15}; };
  },
  "painted metal"() {
    const n = fbm(10, 16, 5), chips = fbm(11, 8, 5);
    return (u, v) => { const chip = chips(u, v) > .7;
      return chip ? {c: hex(0x8a8f95), h: .2, r: .35} : {c: mixc(hex(0x2f6fb3), hex(0x295f9a), n(u, v)), h: .55 + n(u, v) * .05, r: .45}; };
  },
  "rusty metal"() {
    const n = fbm(12, 4, 6), rust = fbm(13, 3, 6), fine = fbm(14, 64, 3);
    return (u, v) => { const k = clamp((rust(u, v) - .4) * 3);
      return {c: mixc(hex(0x7d838a), mixc(hex(0x8a3f17), hex(0x5a2a10), fine(u, v)), k),
              h: n(u, v) * .3 + k * fine(u, v) * .7, r: mix(.35, .95, k)}; };
  },
  "wood planks"() {
    const n = fbm(15, 4, 5), grain = lattice(16, 256), plank = rng(17), tones = [];
    for (let i = 0; i < 64; i++) tones.push([plank(), plank()]);
    return (u, v) => { const row = Math.floor(v * 8), t = tones[row % 64];
      const x = (u + t[1]) % 1, rings = Math.sin((x * 6 + n(x, v) * 3) * Math.PI * 4) * .5 + .5;
      const g = grain(x * 256, v * 8 * 3) * .5 + rings * .5, gap = (v * 8) % 1 < .04 || ((u + row * .37) % 1) < .006;
      const base = mixc(hex(0x9a6538), hex(0x6f4322), t[0] * .6 + g * .4);
      return gap ? {c: hex(0x2a170b), h: 0, r: .9} : {c: base, h: .6 + g * .2, r: .55 + g * .1}; };
  },
  "raw wood"() {
    const n = fbm(18, 2, 5), grain = lattice(19, 512);
    return (u, v) => { const ring = Math.sin((u * 3 + n(u, v) * 2.5) * Math.PI * 10) * .5 + .5, g = grain(u * 64, v * 512);
      return {c: mixc(hex(0xc8995f), hex(0x9c6a37), ring * .7 + g * .3), h: ring * .3 + g * .3, r: .75}; };
  },
  "rubber floor"() {
    const n = fbm(20, 32, 3);
    return (u, v) => { const N = 16, x = (u * N) % 1 - .5, y = (v * N) % 1 - .5, d = Math.sqrt(x * x + y * y);
      const stud = clamp((.28 - d) * 14);
      return {c: mixc(hex(0x2f3338), hex(0x41464d), stud * .6 + n(u, v) * .3), h: stud * .9 + n(u, v) * .1, r: .75 - stud * .2}; };
  },
  "marble tiles"() {
    const n = fbm(21, 4, 6), w = fbm(22, 2, 4), r = rng(23), tone = [];
    for (let i = 0; i < 16; i++) tone.push(r());
    return (u, v) => { const N = 2, tx = (u * N) % 1, ty = (v * N) % 1, edge = Math.min(tx, ty, 1 - tx, 1 - ty);
      if (edge < .008) return {c: hex(0xa39a8d), h: 0, r: .8};
      const vein = Math.pow(1 - Math.abs(Math.sin((u * 3 + v * 2 + n(u, v) * 4) * Math.PI)), 18);
      const t = tone[(Math.floor(u * N) + Math.floor(v * N) * N) % 16];
      return {c: mixc(mixc(hex(0xeee8dd), hex(0xdcd3c4), t * .5 + w(u, v) * .5), hex(0x8f877c), vein * .7), h: .7, r: .12 + vein * .1}; };
  },
  brick() {
    const n = fbm(24, 16, 5), r = rng(25), tone = [];
    for (let i = 0; i < 256; i++) tone.push(r());
    return (u, v) => { const rows = 16, cols = 8, row = Math.floor(v * rows), x = u * cols + (row % 2) * .5;
      const bx = x % 1, by = (v * rows) % 1, mortar = bx < .04 || by < .08;
      if (mortar) return {c: mixc(hex(0xb8b2a5), hex(0x9b968b), n(u, v)), h: .1 + n(u, v) * .1, r: .95};
      const t = tone[(row * cols + Math.floor(x)) % 256];
      return {c: mixc(mixc(hex(0xa4472d), hex(0x7d3220), t), hex(0x5a3a2c), n(u, v) * .4), h: .7 + n(u, v) * .2, r: .85}; };
  },
  asphalt() {
    const n = fbm(26, 8, 6), grit = lattice(27, 512), crack = fbm(28, 3, 5);
    return (u, v) => { const g = grit(u * 512, v * 512), c = Math.abs(crack(u, v) - .5) < .006;
      return {c: c ? hex(0x161718) : mixc(hex(0x2e3033), hex(0x4a4c4f), g * .7 + n(u, v) * .3), h: c ? 0 : .5 + g * .3, r: .9}; };
  },
  grass() {
    const n = fbm(29, 8, 5), blade = lattice(30, 512), b = fbm(31, 2, 3);
    return (u, v) => { const k = blade(u * 512, v * 96);
      return {c: mixc(mixc(hex(0x3f7a2a), hex(0x6a9e35), k), hex(0x8a8a3a), b(u, v) * .3), h: k * .8 + n(u, v) * .2, r: .85}; };
  },
  soil() {
    const n = fbm(32, 8, 6), pebble = cells(33, 24);
    return (u, v) => { const [d1] = pebble(u, v), p = clamp((.22 - d1) * 5) * (n(u * 2 % 1, v) > .5 ? 1 : 0);
      return {c: mixc(mixc(hex(0x4a3324), hex(0x6e4e37), n(u, v)), hex(0x6f655b), p * .7), h: n(u, v) * .6 + p * .4, r: .95}; };
  },
  rock() {
    const n = fbm(34, 4, 7, .55), c = cells(35, 6);
    return (u, v) => { const [d1, d2] = c(u, v), crack = clamp((d2 - d1) * 5), h = n(u, v) * .7 + crack * .3;
      return {c: mixc(hex(0x6e6a64), hex(0xa29d94), h), h, r: .8}; };
  },
  sand() {
    const n = fbm(36, 4, 5), grain = lattice(37, 512);
    return (u, v) => { const ripple = Math.sin((v * 22 + n(u, v) * 3) * Math.PI) * .5 + .5, g = grain(u * 512, v * 512);
      return {c: mixc(hex(0xd8c08e), hex(0xc4a46c), g * .5 + ripple * .3), h: ripple * .6 + g * .2, r: .9}; };
  },
  snow() {
    const n = fbm(38, 4, 6), sparkle = lattice(39, 512);
    return (u, v) => { const s = sparkle(u * 512, v * 512) > .93;
      return {c: mixc(hex(0xe9eef5), hex(0xffffff), n(u, v)), h: n(u, v), r: s ? .25 : .7}; };
  },
  fabric() {
    const n = fbm(40, 8, 4);
    return (u, v) => { const N = 128, wx = Math.sin(u * N * Math.PI * 2), wy = Math.sin(v * N * Math.PI * 2);
      const over = (Math.floor(u * N) + Math.floor(v * N)) % 2 ? wx : wy, k = over * .5 + .5;
      return {c: mixc(hex(0x3d5f8f), hex(0x4c73a8), k * .6 + n(u, v) * .4), h: k, r: .9}; };
  },
  leather() {
    const c = cells(41, 48), n = fbm(42, 4, 5);
    return (u, v) => { const [d1, d2] = c(u, v), crease = clamp((d2 - d1) * 3);
      return {c: mixc(hex(0x4a2b19), hex(0x6e4127), crease * .5 + n(u, v) * .5), h: crease, r: .45 + (1 - crease) * .25}; };
  },
  plastic() {
    const n = fbm(43, 16, 3);
    return (u, v) => ({c: mixc(hex(0xe8e8e6), hex(0xdcdcd8), n(u, v)), h: n(u, v) * .1, r: .3});
  },
  paper() {
    const n = fbm(44, 16, 6, .6), fibre = lattice(45, 256);
    return (u, v) => { const f = fibre(u * 256, v * 64);
      return {c: mixc(hex(0xf3efe4), hex(0xe5dfcf), n(u, v) * .6 + f * .2), h: n(u, v) * .4 + f * .2, r: .9}; };
  },
  bark() {
    const n = fbm(46, 4, 6), c = cells(47, 10);
    return (u, v) => { const [d1, d2] = c(u * 3 % 1, v), ridge = clamp((d2 - d1) * 2.5) * (Math.sin(u * 40 + n(u, v) * 8) * .5 + .5);
      return {c: mixc(hex(0x3a2a1e), hex(0x6b5340), ridge), h: ridge * .8 + n(u, v) * .2, r: .9}; };
  },
  leaves() {
    const c = cells(48, 20), n = fbm(49, 4, 4);
    return (u, v) => { const [d1, d2] = c(u, v), vein = clamp((d2 - d1) * 6);
      return {c: mixc(mixc(hex(0x2f6a22), hex(0x5c9a33), vein), hex(0x9aa33a), n(u, v) * .3), h: vein, r: .6}; };
  },
  "organ tissue"() {
    const n = fbm(50, 8, 6), c = cells(51, 16);
    return (u, v) => { const [d1, d2] = c(u, v), fold = clamp((d2 - d1) * 2), vessel = Math.pow(1 - Math.abs(Math.sin((u * 5 + n(u, v) * 3) * Math.PI)), 30);
      return {c: mixc(mixc(hex(0xc4555a), hex(0xe28b8b), fold), hex(0x7a1f2c), vessel * .6), h: fold * .7 + n(u, v) * .3, r: .35}; };
  },
  skin() {
    const n = fbm(52, 32, 5, .6), pore = lattice(53, 512);
    return (u, v) => ({c: mixc(hex(0xe0a47c), hex(0xd89570), n(u, v) * .4), h: pore(u * 512, v * 512) * .3 + n(u, v) * .2, r: .5});
  },
  water() {
    const n = fbm(54, 4, 5), m = fbm(55, 8, 4);
    return (u, v) => ({c: mixc(hex(0x1f5f86), hex(0x2c7fa8), n(u, v)), h: n(u, v) * .6 + m(u, v) * .4, r: .05});
  },
  ice() {
    const n = fbm(56, 4, 6), c = cells(57, 7);
    return (u, v) => { const [d1, d2] = c(u, v), crack = (d2 - d1) < .05;
      return {c: crack ? hex(0xf4fbff) : mixc(hex(0xb9dcf0), hex(0xdff1fb), n(u, v)), h: crack ? 0 : .6 + n(u, v) * .2, r: crack ? .6 : .08}; };
  },
  planet() {
    const n = fbm(60, 3, 7, .55), d = fbm(61, 12, 4), big = cells(62, 5), small = cells(63, 22), where = fbm(64, 2, 3);
    return (u, v) => {
      const [b1] = big(u, v), [s1] = small(u, v), on = clamp((where(u, v) - .52) * 8);
      const bowl = Math.max(clamp((.2 - b1) * 3), clamp((.22 - s1) * 4) * on);
      const rim = Math.max(clamp(1 - Math.abs(b1 - .21) * 14), clamp(1 - Math.abs(s1 - .23) * 16) * on) * .5;
      const h = n(u, v) * .7 + d(u, v) * .2 - bowl * .35 + rim * .25;
      const col = mixc(mixc(hex(0x6e3a22), hex(0xc86d3c), clamp(n(u, v) * 1.4 - .2)), hex(0xe9b48a), clamp((h - .55) * 3));
      return {c: mixc(col, hex(0x4a2a1c), bowl * .5), h, r: .85}; };
  },
  earth() {   // the space set's planet unless the story is about Mars: oceans, land, ice caps, clouds
    const land = fbm(70, 3, 7, .55), tone = fbm(71, 6, 5), cloud = fbm(72, 4, 6, .6), wisp = fbm(73, 16, 3);
    return (u, v) => {
      const lat = Math.abs(v - .5) * 2, l = land(u, v), onLand = clamp((l - .53) * 14);
      const sea = mixc(hex(0x0b2f6b), hex(0x1f63ad), clamp((l - .3) * 3));
      const ground = mixc(hex(0x2f6b2a), hex(0x9a8550), clamp((tone(u, v) - .42) * 2.5));
      const ice = clamp((lat - .8) * 8), sky = clamp((cloud(u, v) * .8 + wisp(u, v) * .2 - .56) * 4);
      const base = mixc(mixc(sea, ground, onLand), hex(0xf2f6fa), ice);
      return {c: mixc(base, hex(0xffffff), sky * .85), h: .4 + onLand * (.15 + l * .3) + sky * .1,
              r: mix(mix(.25, .9, onLand), .95, Math.max(sky, ice))}; };
  },
  lava() {
    const n = fbm(58, 4, 6), c = cells(59, 8);
    return (u, v) => { const [d1, d2] = c(u, v), seam = clamp(1 - (d2 - d1) * 6), hot = clamp(seam * .8 + (n(u, v) - .5));
      return {c: mixc(hex(0x1b1412), hex(0x3a2620), n(u, v)), h: (1 - seam) * .8, r: .9 - hot * .6, e: hot}; };
  },
};

// how each material is shaded (MeshStandard unless told otherwise)
const LOOK = {
  "brushed steel": {metalness: .9}, "painted metal": {metalness: .3}, "rusty metal": {metalness: .5},
  "marble tiles": {}, water: {physical: {transmission: .55, thickness: .6, ior: 1.33, clearcoat: 1}},
  ice: {physical: {transmission: .45, thickness: .8, ior: 1.31, clearcoat: .6}},
  "organ tissue": {physical: {clearcoat: 1, clearcoatRoughness: .25, sheen: .4, sheenColor: 0xff9aa0}},
  skin: {physical: {sheen: .5, sheenColor: 0xffc7a6, sheenRoughness: .5}},
  fabric: {physical: {sheen: 1, sheenColor: 0x9cc2ff, sheenRoughness: .6}},
  leather: {physical: {clearcoat: .3, clearcoatRoughness: .5}},
  plastic: {physical: {clearcoat: .5, clearcoatRoughness: .2}},
  lava: {emissive: 1},
};
const BUMP = {"rubber floor": 2.5, brick: 3, rock: 3, bark: 3.5, asphalt: 1.5, "wood planks": 2, grass: 2,
              soil: 2, leather: 1.5, "organ tissue": 2, lava: 3, concrete: 1.5, ice: 1, water: 1.2};

export const NAMES = Object.keys(RECIPES);

export function createMaterials(THREE, renderer, {size = 1024} = {}) {
  const aniso = Math.max(8, renderer.capabilities.getMaxAnisotropy());
  const cache = new Map();

  function bake(name) {
    const recipe = RECIPES[name]();
    const N = size, h = new Float32Array(N * N);
    const col = new ImageData(N, N), rough = new ImageData(N, N), glow = LOOK[name]?.emissive ? new ImageData(N, N) : null;
    for (let y = 0; y < N; y++) for (let x = 0; x < N; x++) {
      const p = recipe(x / N, y / N), i = y * N + x, o = i * 4;
      h[i] = p.h;
      col.data[o] = p.c[0] * 255; col.data[o + 1] = p.c[1] * 255; col.data[o + 2] = p.c[2] * 255; col.data[o + 3] = 255;
      const r = clamp(p.r) * 255; rough.data[o] = r; rough.data[o + 1] = r; rough.data[o + 2] = r; rough.data[o + 3] = 255;
      if (glow) { const e = clamp(p.e || 0); glow.data[o] = 255 * e; glow.data[o + 1] = 90 * e * e; glow.data[o + 2] = 10 * e; glow.data[o + 3] = 255; }
    }
    // normal map from the height, wrapping at the edges so it tiles
    const nor = new ImageData(N, N), k = (BUMP[name] || 1) * N / 256;
    for (let y = 0; y < N; y++) for (let x = 0; x < N; x++) {
      const l = h[y * N + (x + N - 1) % N], r = h[y * N + (x + 1) % N];
      const u = h[((y + N - 1) % N) * N + x], d = h[((y + 1) % N) * N + x];
      let nx = (l - r) * k, ny = (d - u) * k, nz = 1;
      const len = Math.hypot(nx, ny, nz); nx /= len; ny /= len; nz /= len;
      const o = (y * N + x) * 4;
      nor.data[o] = (nx * .5 + .5) * 255; nor.data[o + 1] = (ny * .5 + .5) * 255; nor.data[o + 2] = (nz * .5 + .5) * 255; nor.data[o + 3] = 255;
    }
    const tex = (img, srgb) => {
      const c = document.createElement("canvas"); c.width = c.height = N; c.getContext("2d").putImageData(img, 0, 0);
      const t = new THREE.CanvasTexture(c); t.wrapS = t.wrapT = THREE.RepeatWrapping; t.anisotropy = aniso;
      t.colorSpace = srgb ? THREE.SRGBColorSpace : THREE.NoColorSpace; return t;
    };
    return {map: tex(col, true), normalMap: tex(nor, false), roughnessMap: tex(rough, false), emissiveMap: glow ? tex(glow, true) : null};
  }

  function get(name, rx = 1, ry = 1) {
    if (!RECIPES[name]) throw new Error(`no material "${name}"`);
    if (!cache.has(name)) cache.set(name, bake(name));
    const base = cache.get(name), look = LOOK[name] || {};
    const rep = t => { if (!t) return null; const c = t.clone(); c.repeat.set(rx, ry); c.needsUpdate = true; return c; };
    const params = {map: rep(base.map), normalMap: rep(base.normalMap), roughnessMap: rep(base.roughnessMap),
                    roughness: 1, metalness: look.metalness || 0, normalScale: new THREE.Vector2(1, 1)};
    if (base.emissiveMap) Object.assign(params, {emissiveMap: rep(base.emissiveMap), emissive: 0xffffff, emissiveIntensity: 2.2});
    if (look.physical) {
      const ph = {...look.physical};
      if (ph.sheenColor !== undefined) ph.sheenColor = new THREE.Color(ph.sheenColor);
      return new THREE.MeshPhysicalMaterial({...params, ...ph});
    }
    return new THREE.MeshStandardMaterial(params);
  }

  return {get, names: NAMES, baked: () => [...cache.keys()]};
}
