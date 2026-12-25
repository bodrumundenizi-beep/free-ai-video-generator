// 3D explainer sets (5.7): the places a scene happens in, built from shapes and the code-drawn
// materials (textures.js). Units are metres. The person stands at the origin facing +z; the camera
// looks from the open side (+x / +z), so indoor sets leave those walls out (a cut-away).
//
//   const set = buildSet("street", {THREE, mats});
//   scene.add(set.root); scene.background = set.background; scene.fog = set.fog;
//   set.anchors.person / .props[] / .sticker / .look  (Vector3s)
//   set.anchors.view: [[x, y, z], [x, y, z]], the establishing shot from the open side (camera, target)
//   set.anchors.ceiling: the roof height of a closed set (the camera stays under it)
//   set.moments / set.update(ctx) -> {shot, part, facing, action, walk} / set.fit(person): sets with moments

import {facing} from "./camera.js";
import {createPerson} from "./person.js";

// what each set can show happening, by name (a scene picks 0-2): parts move, the camera has its own shot
export const MOMENTS = {
  "home": ["lights out", "tv", "fire", "smoke alarm", "door open", "walk out", "flood"],
  "elevator": ["ride", "stop", "cables", "brakes", "air", "alarm", "lower", "doors open", "walk out"],
  "street": ["night", "power out", "traffic", "car brakes", "traffic light", "crowd", "rain", "snow", "lightning", "flood"],
  "outdoors": ["sunset", "night", "campfire", "tree falls", "plants grow", "rain", "snow", "lightning", "flood", "lava"],
  "space": ["asteroid", "drift", "orbit", "satellite", "sun grows", "rocket"],
  "lab": ["bubbling", "boom", "screen", "sparks"],
  "inside body": ["blood flow", "heartbeat", "germs", "defenders", "signal"],
  "underwater": ["go deep", "fish", "shark", "bubbles", "submarine"],
  "classroom": ["bell", "board", "students", "hands up", "paper plane", "clock"],
  "airplane": ["turbulence", "oxygen masks", "seatbelt sign", "clouds", "landing"],
  "arctic": ["aurora", "ice cracks", "iceberg", "polar bear", "breath", "snow"],
  "desert": ["heat", "sandstorm", "mirage", "vultures", "night"],
  "castle": ["gate", "torches", "catapult", "soldiers", "rain", "snow", "lightning"],
  "hospital": ["heart monitor", "doctor", "x-ray", "drip", "siren"]
};

const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
const ease = x => { x = clamp(x); return x < .5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2; };
const smooth = (a, b, x) => ease((x - a) / (b - a));
const mix1 = (a, b, k) => a + (b - a) * k;
let GREY, FLASH;   // storm sky colours (THREE.Color), made in buildSet

const R = (seed => () => { seed = seed + 0x6D2B79F5 | 0; let t = Math.imul(seed ^ seed >>> 15, 1 | seed);
  t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; });

// ---------- detailed natural shapes (5.7 polish): rocks and mountains ----------
// smooth 3D noise from a few sine waves, about -1..1 (enough for rock lumps and mountain ridges)
function waves(seed) {
  const r = R(seed), w = [];
  for (let i = 0; i < 6; i++) { const f = 1.3 * (i + 1); w.push([(r() - .5) * 2 * f, (r() - .5) * 2 * f, (r() - .5) * 2 * f, r() * 6.3, 1 / (i + 1)]); }
  return (x, y, z) => w.reduce((t, [a, b, c, ph, k]) => t + Math.sin(a * x + b * y + c * z + ph) * k, 0) / 2.45;
}
let ROCKS = 0;
// a lumpy rock (500 faces instead of a 12-sided block), with a flatter base so it sits on the ground
export function rockGeo(THREE, size, _detail, seed = ++ROCKS) {
  const g = new THREE.IcosahedronGeometry(size, 4), p = g.attributes.position, n = waves(seed * 97 + 13), v = new THREE.Vector3();
  for (let i = 0; i < p.count; i++) {
    v.fromBufferAttribute(p, i).normalize();
    const d = 1 + .22 * n(v.x * 1.6, v.y * 1.6, v.z * 1.6) + .07 * n(v.x * 5 + 9, v.y * 5, v.z * 5);
    v.multiplyScalar(size * d);
    if (v.y < -size * .35) v.y = -size * .35 + (v.y + size * .35) * .3;
    p.setXYZ(i, v.x, v.y, v.z);
  }
  g.computeVertexNormals();
  return g;
}
// a mountain range: a height map with several peaks, a jagged skyline, rock on the steep parts and
// snow on the high ones (vertex colours). w x d metres, h the tallest peak; it stands on y = 0.
export function rangeGeo(THREE, w, d, h, seed) {
  const g = new THREE.PlaneGeometry(w, d, 240, 60), p = g.attributes.position, n = waves(seed), m = waves(seed + 7);
  g.rotateX(-Math.PI / 2);
  const ridged = (x, z) => { let s = 0, a = 1, f = 1; for (let k = 0; k < 4; k++) { s += (1 - Math.abs(n(x * f, k * 3.1, z * f))) * a; a *= .5; f *= 2.1; } return s / 1.875; };
  for (let i = 0; i < p.count; i++) {
    const x = p.getX(i), z = p.getZ(i), across = 1 - Math.abs(z / (d / 2));   // 0 at the front and back edges, 1 in the middle
    const peaks = .55 + .45 * m(x / w * 6, 0, 0);                               // some peaks taller than others
    p.setY(i, Math.pow(Math.max(0, ridged(x / w * 9, z / d * 2.5)), 2.2) * h * peaks * Math.pow(across, .7));
  }
  g.computeVertexNormals();
  const nor = g.attributes.normal, c = new Float32Array(p.count * 3);
  const rock = new THREE.Color(0xa3afc2), dark = new THREE.Color(0x76829a), snow = new THREE.Color(0xf6f9fc), col = new THREE.Color();
  for (let i = 0; i < p.count; i++) {
    const y = p.getY(i) / h, steep = 1 - nor.getY(i), x = p.getX(i), z = p.getZ(i);
    const line = .55 + .1 * n(x / w * 20, 5, z / d * 4);
    col.copy(rock).lerp(dark, Math.min(1, steep * 1.6)).lerp(snow, Math.min(1, Math.max(0, (y - line) * 6)) * (1 - Math.min(1, steep * .5)));
    c.set([col.r, col.g, col.b], i * 3);
  }
  g.setAttribute("color", new THREE.BufferAttribute(c, 3));
  return g;
}

// a desert mesa: a flat-topped rock with an uneven outline, a scree slope at its foot and coloured
// layers of rock (vertex colours). r: radius, h: height; it stands centred on its middle.
export function mesaGeo(THREE, r, h, seed) {
  const g = new THREE.CylinderGeometry(r, r, h, 96, 32), p = g.attributes.position, n = waves(seed), c = new Float32Array(p.count * 3);
  const bands = [0xc98a5a, 0xa8623d, 0xd9a676, 0x8f5236].map(x => new THREE.Color(x)), col = new THREE.Color();
  for (let i = 0; i < p.count; i++) {
    const x = p.getX(i), y = p.getY(i), z = p.getZ(i), t = (y + h / 2) / h, a = Math.atan2(z, x), ca = Math.cos(a), sa = Math.sin(a);
    const k = (1 + .22 * n(ca * 2, 0, sa * 2) + .08 * n(ca * 7, t * 3, sa * 7)) * (1 + Math.pow(1 - t, 3) * .55);
    p.setXYZ(i, x * k, y, z * k);
    const b = Math.floor(t * 7 + .35 * n(ca * 3, t * 2, sa * 3) + 7) % 4;
    col.copy(bands[b]).lerp(bands[(b + 1) % 4], .3 * (.5 + .5 * n(ca * 5, t * 9, sa * 5)));
    c.set([col.r, col.g, col.b], i * 3);
  }
  g.setAttribute("color", new THREE.BufferAttribute(c, 3));
  g.computeVertexNormals();
  return g;
}

// an ice cliff: a wall of ice w long and h high, with a jagged top, cracks and vertical grooves,
// white snow on top and deep blue lower down (vertex colours). Its face looks toward +z.
export function iceCliffGeo(THREE, w, h, seed) {
  const g = new THREE.PlaneGeometry(w, h, 300, 16), p = g.attributes.position, n = waves(seed), c = new Float32Array(p.count * 3);
  const snow = new THREE.Color(0xf4f9fd), ice = new THREE.Color(0xa9d6ee), deep = new THREE.Color(0x3f86b8), col = new THREE.Color();
  for (let i = 0; i < p.count; i++) {
    const x = p.getX(i), y = p.getY(i), t = (y + h / 2) / h;
    const top = t > .99 ? -Math.abs(n(x * .35, 0, 0)) * h * .25 : 0;               // a broken, uneven top edge
    const groove = Math.abs(n(x * 2.2, 1, 0)), z = .35 * n(x * .3, t, 0) + .12 * (1 - Math.min(1, groove * 3));
    p.setXYZ(i, x, y + top, z);
    col.copy(deep).lerp(ice, Math.min(1, t * 1.4 + .15 * n(x * .8, t * 3, 0))).lerp(snow, t > .85 ? (t - .85) / .15 : 0);
    c.set([col.r, col.g, col.b], i * 3);
  }
  g.setAttribute("color", new THREE.BufferAttribute(c, 3));
  g.computeVertexNormals();
  return g;
}
// a cactus arm or trunk: a capsule with 12 ribs, the grooves between them darker (vertex colours)
export function cactusGeo(THREE, r, len) {
  const g = new THREE.CapsuleGeometry(r, len, 8, 72), p = g.attributes.position, c = new Float32Array(p.count * 3);
  const ridge = new THREE.Color(0x5f9446), groove = new THREE.Color(0x2f5a2a), col = new THREE.Color();
  for (let i = 0; i < p.count; i++) {
    const x = p.getX(i), y = p.getY(i), z = p.getZ(i), a = Math.atan2(z, x), rib = Math.pow(Math.abs(Math.cos(a * 6)), .6);
    const k = .86 + .14 * rib;
    p.setXYZ(i, x * k, y, z * k);
    col.copy(groove).lerp(ridge, rib);
    c.set([col.r, col.g, col.b], i * 3);
  }
  g.setAttribute("color", new THREE.BufferAttribute(c, 3));
  g.computeVertexNormals();
  return g;
}
// brain coral: a dome with winding grooves (ridged noise pressed into the surface)
export function brainGeo(THREE, r, seed) {
  const g = new THREE.SphereGeometry(r, 96, 48, 0, Math.PI * 2, 0, Math.PI / 2), p = g.attributes.position, n = waves(seed), v = new THREE.Vector3();
  for (let i = 0; i < p.count; i++) {
    v.fromBufferAttribute(p, i);
    const d = v.clone().normalize(), groove = Math.abs(n(d.x * 7, d.y * 7, d.z * 7));
    v.multiplyScalar(1 - .07 * (1 - Math.min(1, groove * 4)) + .03 * n(d.x * 3, d.y * 3, d.z * 3)); v.y *= .8;
    p.setXYZ(i, v.x, v.y, v.z);
  }
  g.computeVertexNormals();
  return g;
}
// a tube sponge: a vase that narrows, bulges and flares into a lip, with small bumps
export function spongeGeo(THREE, h, seed) {
  const n = waves(seed), pts = [];
  for (let k = 0; k <= 24; k++) { const t = k / 24; pts.push(new THREE.Vector2(.05 + .04 * Math.sin(t * Math.PI) + .06 * Math.pow(t, 5) + .006 * n(t * 9, 0, 0), t * h)); }
  const g = new THREE.LatheGeometry(pts, 28), p = g.attributes.position;
  for (let i = 0; i < p.count; i++) { const x = p.getX(i), y = p.getY(i), z = p.getZ(i), b = 1 + .06 * n(x * 40, y * 12, z * 40); p.setXYZ(i, x * b, y, z * b); }
  g.computeVertexNormals();
  return g;
}

// ---------- round shapes at least MIN_TRIS triangles (Deniz, 2026-12-05: "make each at least 357") ----------
// Balls, cylinders, cones, discs and rings with fewer triangles are rebuilt with more segments, so they
// look round up close. Only shapes nobody reshaped by hand (their points still match a fresh copy made
// from the same settings); not boxes or flat planes (more triangles would change nothing you can see)
// and not instanced copies (9000 grass blades).
export const MIN_TRIS = 357;
const tris = g => (g.index ? g.index.count : g.attributes.position.count) / 3;
function denser(THREE, g) {
  const P = g.parameters, T = g.type, n = tris(g);
  const make = q => new THREE[T](...Object.values(q));
  if (T === "SphereGeometry") {
    const k = Math.sqrt(MIN_TRIS / n) * 1.05;
    return make({...P, widthSegments: Math.ceil(P.widthSegments * k), heightSegments: Math.ceil(P.heightSegments * k)});
  }
  if (T === "CylinderGeometry" || T === "ConeGeometry") {
    const caps = P.openEnded ? 0 : (T === "ConeGeometry" ? 1 : (P.radiusTop > 0) + (P.radiusBottom > 0));
    return make({...P, radialSegments: Math.ceil(MIN_TRIS / (2 * P.heightSegments + caps))});
  }
  if (T === "CircleGeometry") return make({...P, segments: MIN_TRIS});
  if (T === "IcosahedronGeometry" || T === "OctahedronGeometry" || T === "DodecahedronGeometry") {
    let detail = P.detail;
    while (n * ((detail + 2) / (P.detail + 1)) ** 2 < MIN_TRIS) detail++;   // triangles grow with (detail + 1) squared
    return make({...P, detail: detail + 1});
  }
  if (T === "TorusGeometry") {
    const k = Math.sqrt(MIN_TRIS / n) * 1.05;
    return make({...P, radialSegments: Math.ceil(P.radialSegments * k), tubularSegments: Math.ceil(P.tubularSegments * k)});
  }
  return null;
}
function untouched(THREE, g) {
  const fresh = new THREE[g.type](...Object.values(g.parameters)), a = fresh.attributes.position.array, b = g.attributes.position.array;
  if (a.length !== b.length) return false;
  for (let i = 0; i < a.length; i += 7) if (Math.abs(a[i] - b[i]) > 1e-6) return false;
  return true;
}
export function smoothen(THREE, root) {
  const done = new Map();
  root.traverse(o => {
    if (!o.isMesh || o.isInstancedMesh || !o.geometry.parameters || tris(o.geometry) >= MIN_TRIS) return;
    if (o.geometry.parameters.radialSegments <= 4) return;   // a prism or pyramid on purpose: a roof, a fin
    if (!done.has(o.geometry)) done.set(o.geometry, untouched(THREE, o.geometry) ? denser(THREE, o.geometry) : null);
    const g = done.get(o.geometry);
    if (g) o.geometry = g;
  });
}

export function buildSet(name, {THREE, mats, seed = 1, planet = "earth", light = false, crowd = null, place = null}) {
  // the n-th person of a crowd: a realistic one (people.js, .real) when the page loaded some, else a drawn one
  const someone = (n, look) => crowd ? crowd(n) : createPerson(THREE, look);
  const maker = place ? H => place.build(H, place) : SETS[name];   // a photo place (kit/places.js): data, not code
  if (!maker) throw new Error(`no set "${name}"`);
  const root = new THREE.Group(); root.name = `set:${name}`;
  const rnd = R(seed * 7919 + name.length);
  GREY = new THREE.Color(0x56606c); FLASH = new THREE.Color(0xe8eeff);
  const V = (x, y, z) => new THREE.Vector3(x, y, z);

  // a box whose texture keeps its real size on every face (tile = metres per texture repeat)
  function box(w, h, d, mat, x = 0, y = 0, z = 0, {tile = 1, parent = root, shadow = true} = {}) {
    const g = new THREE.BoxGeometry(w, h, d), uv = g.attributes.uv;
    const face = [[d, h], [d, h], [w, d], [w, d], [w, h], [w, h]];   // +x -x +y -y +z -z
    for (let f = 0; f < 6; f++) for (let k = 0; k < 4; k++) {
      const i = f * 4 + k; uv.setXY(i, uv.getX(i) * face[f][0] / tile, uv.getY(i) * face[f][1] / tile);
    }
    const m = new THREE.Mesh(g, typeof mat === "string" ? mats.get(mat) : mat);
    m.position.set(x, y, z); m.castShadow = shadow; m.receiveShadow = true; parent.add(m); return m;
  }
  function mesh(geo, mat, x = 0, y = 0, z = 0, parent = root) {
    const m = new THREE.Mesh(geo, typeof mat === "string" ? mats.get(mat) : mat);
    m.position.set(x, y, z); m.castShadow = m.receiveShadow = true; parent.add(m); return m;
  }
  const plain = (color, o = {}) => new THREE.MeshStandardMaterial({color, roughness: .6, ...o});
  const glow = (color, k = 2) => new THREE.MeshStandardMaterial({color: 0x000000, emissive: color, emissiveIntensity: k});
  function gradient(top, bottom, mid = null) {
    const c = document.createElement("canvas"); c.width = 4; c.height = 256;
    const g = c.getContext("2d"), gr = g.createLinearGradient(0, 0, 0, 256);
    gr.addColorStop(0, top); if (mid) gr.addColorStop(.6, mid); gr.addColorStop(1, bottom);
    g.fillStyle = gr; g.fillRect(0, 0, 4, 256);
    const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; return t;
  }
  function sun(color, k, x, y, z, size = 12) {
    const l = new THREE.DirectionalLight(color, k); l.position.set(x, y, z); l.castShadow = true;
    l.shadow.mapSize.set(2048, 2048); l.shadow.bias = -.0004;
    Object.assign(l.shadow.camera, {left: -size, right: size, top: size, bottom: -size, near: .5, far: 60});
    root.add(l, l.target); return l;
  }
  const sky = (a, b, k) => { const h = new THREE.HemisphereLight(a, b, k); root.add(h); return h; };
  const lamp = (color, k, x, y, z, dist = 8) => { const p = new THREE.PointLight(color, k, dist, 1.6); p.position.set(x, y, z); root.add(p); return p; };
  // A tree with real branches and leaf cards (Deniz, 2026-12-05): a tapered trunk that splits three
  // times, then hundreds of small cards at the branch ends, each a picture of a few leaves with
  // see-through edges (the "hair cards" trick from games). The wood is one mesh, the leaves one
  // instanced mesh, so a forest stays a few dozen draw calls. Shadows follow the leaf shapes.
  let leafMat = null;
  function leafMaterial() {
    if (leafMat) return leafMat;
    const tex = canvasTex(256, 256, g => {
      // soft, round leaves in an overlapping clump (pointed leaves looked spiky up close)
      g.filter = "blur(.7px)";
      for (let i = 0; i < 34; i++) {
        const a = rnd() * 6.3, d = Math.sqrt(rnd()) * 92, L = 12 + rnd() * 10, hue = 80 + rnd() * 28;
        g.save(); g.translate(128 + Math.cos(a) * d, 128 + Math.sin(a) * d); g.rotate(rnd() * 6.3);
        const gr = g.createRadialGradient(-L * .3, -L * .3, 1, 0, 0, L);
        gr.addColorStop(0, `hsl(${hue},40%,${40 + rnd() * 10}%)`); gr.addColorStop(1, `hsl(${hue},38%,${24 + rnd() * 8}%)`);
        g.fillStyle = gr; g.beginPath(); g.ellipse(0, 0, L, L * .62, 0, 0, Math.PI * 2); g.fill();
        g.restore();
      }
      g.filter = "none";
    });
    leafMat = new THREE.MeshStandardMaterial({map: tex, alphaTest: .5, alphaToCoverage: true, side: THREE.DoubleSide, roughness: .8});
    leafMat.userData.depth = new THREE.MeshDepthMaterial({depthPacking: THREE.RGBADepthPacking, map: tex, alphaTest: .5});
    return leafMat;
  }
  // a leaf card's colour from where it sits in its canopy: 0 = deep inside / underneath, 1 = outside top
  function leafShade(col, inside, base) {
    const k = .42 + .58 * Math.min(1, Math.max(0, inside)), warm = rnd() * .08;
    return col.setRGB((base[0] + warm) * k, base[1] * k, (base[2] - warm) * k);
  }
  // several shapes as one (their points already moved into place)
  function merged(parts) {
    const pos = [], nor = [], uv = [], idx = [];
    let off = 0;
    for (const g of parts) {
      for (const v of g.attributes.position.array) pos.push(v);
      for (const v of g.attributes.normal.array) nor.push(v);
      for (const v of g.attributes.uv.array) uv.push(v);
      for (const k of g.index.array) idx.push(k + off);
      off += g.attributes.position.count;
    }
    const out = new THREE.BufferGeometry();
    out.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
    out.setAttribute("normal", new THREE.Float32BufferAttribute(nor, 3));
    out.setAttribute("uv", new THREE.Float32BufferAttribute(uv, 2));
    out.setIndex(idx);
    return out;
  }
  function tree(x, z, s = 1, parent = root) {
    const parts = [], tips = [], up = V(0, 1, 0), m = new THREE.Matrix4(), q = new THREE.Quaternion(), one = V(1, 1, 1);
    const grow = (from, dir, len, r, depth) => {
      const to = from.clone().addScaledVector(dir, len), g = new THREE.CylinderGeometry(r * .62, r, len, 10, 2, true);
      q.setFromUnitVectors(up, dir); m.compose(from.clone().addScaledVector(dir, len / 2), q, one); g.applyMatrix4(m);
      parts.push(g);
      if (depth >= 1) tips.push(to);   // leaves along the branches, not only at the very ends
      if (depth === 3) return;
      const kids = depth === 0 ? 4 : 3;
      for (let k = 0; k < kids; k++) {
        const a = k / kids * Math.PI * 2 + rnd() * .8, tilt = depth === 0 ? .6 + rnd() * .3 : .45 + rnd() * .35;
        const d = V(Math.cos(a) * Math.sin(tilt), Math.cos(tilt), Math.sin(a) * Math.sin(tilt)).lerp(dir, .35).normalize();
        grow(to, d, len * (.62 + rnd() * .15), r * .62, depth + 1);
      }
    };
    grow(V(0, 0, 0), V((rnd() - .5) * .1, 1, (rnd() - .5) * .1).normalize(), 1.6 * s, .14 * s, 0);
    mesh(merged(parts), mats.get("bark", 1, 2), x, 0, z, parent);
    const per = light ? 16 : 22, cs = .42;   // light mode: a few fewer cards (fewer and bigger looked flat)
    const im = new THREE.InstancedMesh(new THREE.PlaneGeometry(cs * s, cs * s), leafMaterial(), tips.length * per);
    const mid = tips.reduce((a, t) => a.add(t), V(0, 0, 0)).multiplyScalar(1 / tips.length);
    const reach = Math.max(...tips.map(t => t.distanceTo(mid))) + .4 * s, base = [.92 + rnd() * .08, 1, .85 + rnd() * .1];
    im.customDepthMaterial = leafMat.userData.depth;
    const M = new THREE.Matrix4(), e = new THREE.Euler(), p = V(0, 0, 0), sc = V(1, 1, 1), col = new THREE.Color();
    let i = 0;
    for (const t of tips) for (let k = 0; k < per; k++) {
      p.set(t.x + x + (rnd() - .5) * .9 * s, t.y + (rnd() - .3) * .7 * s, t.z + z + (rnd() - .5) * .9 * s);
      e.set(rnd() * 6.3, rnd() * 6.3, rnd() * 6.3); q.setFromEuler(e);
      const k2 = .7 + rnd() * .6; sc.set(k2, k2, k2);
      M.compose(p, q, sc); im.setMatrixAt(i, M);
      const out = V(p.x - x - mid.x, p.y - mid.y, p.z - z - mid.z);
      im.setColorAt(i, leafShade(col, out.length() / reach * .75 + out.y / reach * .45 + .1, base)); i++;
    }
    im.castShadow = !light; im.receiveShadow = true; parent.add(im);
  }
  // A meadow (5.7 polish): curved grass blades, dark at the root and light at the tip, in soft mixed
  // greens; and flowers with a stem, five petals and a yellow middle. near() gives a spot [x, z].
  function meadow(blades, flowers, near) {
    if (light) { blades = Math.round(blades / 4); flowers = Math.round(flowers / 2); }
    const blade = new THREE.PlaneGeometry(.028, .24, 1, 4), bp = blade.attributes.position, bc = [];
    for (let i = 0; i < bp.count; i++) {
      const t = (bp.getY(i) + .12) / .24, k = .45 + .55 * t;
      bp.setXYZ(i, bp.getX(i) * (1 - t * .85), bp.getY(i) + .12, t * t * .07);   // narrows and bends over
      bc.push(k, k, k);
    }
    blade.setAttribute("color", new THREE.Float32BufferAttribute(bc, 3)); blade.computeVertexNormals();
    const greens = [0x5f9a3a, 0x6fa843, 0x7aa64a, 0x88b25a, 0x56893a];
    scatter(blade, plain(0xffffff, {roughness: .85, side: THREE.DoubleSide, vertexColors: true}), blades,
            () => { const [x, z] = near(); return [x, 0, z, rnd() * 6.3, .6 + rnd() * .7, greens[Math.floor(rnd() * greens.length)]]; });
    const colours = [0xffffff, 0xffd23f, 0xe8456b, 0xb36bff, 0xff8c2e];
    const spots = Array.from({length: flowers}, () => { const [x, z] = near(); return [x, z, rnd() * 6.3, .8 + rnd() * .5, colours[Math.floor(rnd() * colours.length)]]; });
    const stem = new THREE.CylinderGeometry(.004, .006, .22, 6, 1, true); stem.translate(0, .11, 0);
    scatter(stem, plain(0x4f8a35, {roughness: .9}), flowers, i => [spots[i][0], 0, spots[i][1], spots[i][2], spots[i][3], null]);
    const parts = [];
    for (let k = 0; k < 5; k++) { const g = new THREE.SphereGeometry(.022, 10, 6); g.scale(1, .25, .55); g.translate(.024, 0, 0); g.rotateY(k / 5 * Math.PI * 2); parts.push(g); }
    const mid = new THREE.SphereGeometry(.012, 10, 6); mid.scale(1, .6, 1); mid.translate(0, .004, 0); parts.push(mid);
    const head = merged(parts), hc = [];
    for (const g of parts) for (let i = 0; i < g.attributes.position.count; i++) hc.push(...(g === mid ? [1, .8, .25] : [1, 1, 1]));
    head.setAttribute("color", new THREE.Float32BufferAttribute(hc, 3)); head.translate(0, .225, 0);
    scatter(head, plain(0xffffff, {roughness: .6, vertexColors: true}), flowers, i => [spots[i][0], 0, spots[i][1], spots[i][2], spots[i][3], spots[i][4]]);
  }
  // a bush (or a pot plant): leaf cards in a dome, r metres across, centred at x, y, z
  function bush(x, y, z, r, parent = root) {
    const n = Math.round((60 + r * r * 400) * (light ? .8 : 1)), im = new THREE.InstancedMesh(new THREE.PlaneGeometry(.42 * r + .12, .42 * r + .12), leafMaterial(), n);
    im.customDepthMaterial = leafMat.userData.depth;
    const M = new THREE.Matrix4(), q = new THREE.Quaternion(), e = new THREE.Euler(), p = V(0, 0, 0), sc = V(1, 1, 1), col = new THREE.Color();
    for (let i = 0; i < n; i++) {
      const a = rnd() * 6.3, up = Math.acos(rnd() * 1.2 - .2), d = r * (.55 + .45 * Math.cbrt(rnd()));
      p.set(x + Math.cos(a) * Math.sin(up) * d, y + Math.cos(up) * d * .75, z + Math.sin(a) * Math.sin(up) * d);
      e.set(rnd() * 6.3, rnd() * 6.3, rnd() * 6.3); q.setFromEuler(e);
      const k = .7 + rnd() * .6; sc.set(k, k, k); M.compose(p, q, sc); im.setMatrixAt(i, M);
      im.setColorAt(i, leafShade(col, d / r * .6 + Math.cos(up) * .5, [.9, 1, .85]));
    }
    im.castShadow = !light; im.receiveShadow = true; parent.add(im); return im;
  }

  // many copies of one shape in one draw call: place(i) -> [x, y, z, turn, scale, colour|null]
  function scatter(geo, mat, n, place) {
    const im = new THREE.InstancedMesh(geo, mat, n), m = new THREE.Matrix4(), q = new THREE.Quaternion(), p = new THREE.Vector3(), sc = new THREE.Vector3();
    for (let i = 0; i < n; i++) {
      const [x, y, z, ry = 0, s = 1, col = null] = place(i);
      q.setFromAxisAngle(new THREE.Vector3(0, 1, 0), ry); p.set(x, y, z); sc.set(s, s, s); m.compose(p, q, sc); im.setMatrixAt(i, m);
      if (col !== null) im.setColorAt(i, new THREE.Color(col));
    }
    im.castShadow = im.receiveShadow = true; root.add(im); return im;
  }
  // a texture drawn on a canvas (signs, posters, sky details); asMaterial: a ready material
  function canvasTex(w, h, draw, asMaterial = false) {
    const c = document.createElement("canvas"); c.width = w; c.height = h; draw(c.getContext("2d"), w, h);
    const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 8;
    return asMaterial ? new THREE.MeshStandardMaterial({map: t, roughness: .55}) : t;
  }

  // ---- pieces for moments ----
  const hash = (i, k) => { const x = Math.sin(i * 127.1 + k * 311.7) * 43758.5453; return x - Math.floor(x); };
  const SOFT = canvasTex(64, 64, g => { const gr = g.createRadialGradient(32, 32, 0, 32, 32, 32);
    gr.addColorStop(0, "rgba(255,255,255,1)"); gr.addColorStop(.45, "rgba(255,255,255,.5)"); gr.addColorStop(1, "rgba(255,255,255,0)");
    g.fillStyle = gr; g.fillRect(0, 0, 64, 64); });
  const FLAME = canvasTex(64, 128, g => {   // a teardrop: round at the bottom, a point at the top
    const gr = g.createRadialGradient(32, 92, 2, 32, 86, 40);
    gr.addColorStop(0, "rgba(255,255,255,1)"); gr.addColorStop(.5, "rgba(255,255,255,.65)"); gr.addColorStop(1, "rgba(255,255,255,0)");
    g.fillStyle = gr; g.beginPath(); g.moveTo(32, 4); g.bezierCurveTo(44, 40, 60, 70, 58, 92); g.bezierCurveTo(56, 124, 8, 124, 6, 92);
    g.bezierCurveTo(4, 70, 20, 40, 32, 4); g.fill(); });
  function sprite(color, {add = true, parent = root, map = SOFT} = {}) {
    const s = new THREE.Sprite(new THREE.SpriteMaterial({map, color, transparent: true, depthWrite: false,
                                                          blending: add ? THREE.AdditiveBlending : THREE.NormalBlending}));
    parent.add(s); return s;
  }
  // a fire that grows from nothing (k = 0) to full (k = 1): rising flame sprites and a flickering warm light
  // (lights stay in the scene at intensity 0: switching them on and off would rebuild every shader)
  function fire(x, y, z, size = 1, parent = root) {
    const g = new THREE.Group(); g.position.set(x, y, z); parent.add(g);
    // stacked additive flames turn white, so each is faint and cools from orange to deep red as it rises
    const flames = Array.from({length: 18}, () => sprite(0xff6010, {parent: g, map: FLAME}));
    const HOT = new THREE.Color(0xff9a20), COOL = new THREE.Color(0xb01800);
    const light = new THREE.PointLight(0xff8a2a, 0, 8 * size, 1.6); light.position.set(x, y + .6 * size, z); parent.add(light);
    return {group: g, light, set(k, t) {
      g.visible = k > 0; light.intensity = k > 0 ? 7 * size * k * (.8 + .2 * Math.sin(t * 23) * Math.sin(t * 7.3)) : 0;
      if (k <= 0) return;
      flames.forEach((s, i) => {
        const life = (t * 1.7 + hash(i, 1)) % 1, w = (1 - life) * .5 * size;
        s.position.set((hash(i, 2) - .5) * w + Math.sin(t * 9 + i) * .03 * size, life * 1.1 * size * k, (hash(i, 3) - .5) * w);
        const sc = size * k * (.25 + .55 * (1 - life)) * (.8 + hash(i, 4) * .5);
        s.scale.set(sc * .6, sc * 1.3, 1); s.material.opacity = .6 * (1 - life);
        s.material.color.copy(HOT).lerp(COOL, Math.min(1, life * 1.5));
      });
    }};
  }
  // smoke or steam rising from a point; k fades it in and out
  function smoke(x, y, z, {n = 22, rise = 2.4, spread = .9, color = 0x3c3c3c, size = 1, speed = .22, add = false, parent = root} = {}) {
    const g = new THREE.Group(); g.position.set(x, y, z); parent.add(g);
    const puffs = Array.from({length: n}, () => sprite(color, {add, parent: g}));
    return {group: g, set(k, t) {
      g.visible = k > 0; if (k <= 0) return;
      puffs.forEach((s, i) => {
        const life = (t * speed + hash(i, 5)) % 1;
        s.position.set((hash(i, 6) - .5) * spread * life + Math.sin(t * .7 + i) * .12 * life, life * rise, (hash(i, 7) - .5) * spread * life);
        s.scale.setScalar(size * (.3 + life * 1.2)); s.material.opacity = .65 * k * Math.sin(life * Math.PI);
      });
    }};
  }
  // a burst (explosion, impact, dust): e runs 0 -> 1 through it; a flash, then smoke rolling out and fading
  function burst(x, y, z, {color = 0xffb060, smokeColor = 0x3a3a3a, size = 1, flash = true, parent = root} = {}) {
    const g = new THREE.Group(); g.position.set(x, y, z); parent.add(g);
    const glow = sprite(color, {parent: g}), puffs = Array.from({length: 20}, () => sprite(smokeColor, {add: false, parent: g}));
    const dirs = puffs.map((_, i) => new THREE.Vector3(hash(i, 8) - .5, hash(i, 9) * .7 + .05, hash(i, 10) - .5).normalize());
    const light = new THREE.PointLight(color, 0, 12 * size, 1.5); light.position.set(x, y, z); parent.add(light);
    return {group: g, set(e) {
      const live = e > 0 && e < 1; g.visible = live;
      light.intensity = live && flash ? 40 * size * Math.exp(-e * 10) : 0;
      if (!live) return;
      glow.visible = flash; glow.scale.setScalar(size * 3.2 * Math.sin(Math.min(1, e * 5) * Math.PI));
      puffs.forEach((s, i) => {
        s.position.copy(dirs[i]).multiplyScalar(size * 1.5 * (1 - Math.exp(-e * 5)));
        s.scale.setScalar(size * (.5 + e * 1.4)); s.material.opacity = .8 * (1 - e) * Math.min(1, e * 12);
      });
    }};
  }
  // a sky gradient whose colours can change every frame
  function skyGradient(top, bottom) {
    const c = document.createElement("canvas"); c.width = 4; c.height = 256;
    const g = c.getContext("2d"), tex = new THREE.CanvasTexture(c); tex.colorSpace = THREE.SRGBColorSpace;
    let last = "";
    const set = (a, b) => {
      const key = a.getHexString() + b.getHexString(); if (key === last) return; last = key;
      const gr = g.createLinearGradient(0, 0, 0, 256); gr.addColorStop(0, "#" + a.getHexString()); gr.addColorStop(1, "#" + b.getHexString());
      g.fillStyle = gr; g.fillRect(0, 0, 4, 256); tex.needsUpdate = true;
    };
    set(new THREE.Color(top), new THREE.Color(bottom)); return {tex, set};
  }
  // a colour along a list of stops (hex numbers), at level 0 .. stops.length - 1
  function along(stops, level) {
    const n = Math.max(0, Math.min(stops.length - 2, Math.floor(level)));
    return new THREE.Color(stops[n]).lerp(new THREE.Color(stops[n + 1]), clamp(level - n));
  }
  // ---- weather (B4): rain, snow, lightning, flood, lava, for the sets that list them ----
  // weather(kinds, {...}) -> {defs, sky()}: spread defs into withMoments (after the set's own); the
  // set's every() calls sky() once a frame -> {storm 0..1 (grey sky, dim sun), flash 0..1}.
  //   x, z: the area it covers; top: where rain and snow start; floor: ground height;
  //   cover: [[y, x0, x1, z0, z1], ...] flat ground the snow settles on; level: how high a flood rises;
  //   bolt: [x, z] where lightning strikes (inside the view); lava: [z far, z near] it flows between.
  function weather(kinds, {x = [-12, 12], z = [-10, 9], top = 12, floor = 0, cover = [], level = .8,
                           bolt = [6, -22], boltCam = null, lava = [-14, -3], water = 0x5f6e5a} = {}) {
    let storm = 0, flash = 0;
    const defs = {}, W = x[1] - x[0], D = z[1] - z[0];
    if (kinds.includes("rain")) {
      const n = 4200, pos = new Float32Array(n * 6), geo = new THREE.BufferGeometry();
      geo.setAttribute("position", new THREE.BufferAttribute(pos, 3));
      const mat = new THREE.LineBasicMaterial({color: 0xe4ecf7, transparent: true, opacity: 0, depthWrite: false});
      const lines = new THREE.LineSegments(geo, mat); lines.frustumCulled = false; lines.visible = false; root.add(lines);
      defs["rain"] = {run(st) {
        const k = st.hold(.02, .25); storm = Math.max(storm, .75 * k); lines.visible = k > 0; if (k <= 0) return;
        mat.opacity = .9 * k;
        for (let i = 0; i < n; i++) {   // half of it close to the person, where the camera looks
          const near = i % 2, px = near ? (hash(i, 1) - .5) * 9 : x[0] + hash(i, 1) * W, pz = near ? -2 + hash(i, 2) * 10 : z[0] + hash(i, 2) * D;
          const py = floor + top - ((st.t * 11 + hash(i, 3) * top) % top);
          pos.set([px - .06, py + .75, pz, px, py, pz], i * 6);   // slanted by the wind
        }
        geo.attributes.position.needsUpdate = true;
      }};
    }
    if (kinds.includes("snow")) {
      const n = 3000, pos = new Float32Array(n * 3), geo = new THREE.BufferGeometry();
      geo.setAttribute("position", new THREE.BufferAttribute(pos, 3));
      const mat = new THREE.PointsMaterial({map: SOFT, size: .09, transparent: true, opacity: 0, depthWrite: false, color: 0xffffff});
      const flakes = new THREE.Points(geo, mat); flakes.frustumCulled = false; flakes.visible = false; root.add(flakes);
      const white = mats.get("snow", 4, 4).clone(); white.transparent = true; white.opacity = 0; white.depthWrite = false;
      const sheets = cover.map(([y, x0, x1, z0, z1]) => {
        const m = mesh(new THREE.PlaneGeometry(x1 - x0, z1 - z0), white, (x0 + x1) / 2, y + .012, (z0 + z1) / 2);
        m.rotation.x = -Math.PI / 2; m.castShadow = false; m.visible = false; return m; });
      defs["snow"] = {run(st) {
        const k = st.hold(.02, .3); storm = Math.max(storm, .45 * k); flakes.visible = k > 0;
        white.opacity = .92 * (st.past ? 1 : st.on ? smooth(.1, .95, st.u) : 0); sheets.forEach(m => m.visible = white.opacity > 0);
        if (k <= 0) return;
        mat.opacity = .95 * k;
        for (let i = 0; i < n; i++) {
          const fall = (st.t * .9 + hash(i, 3) * top) % top;
          pos.set([x[0] + hash(i, 1) * W + Math.sin(st.t * .8 + i) * .3, floor + top - fall, z[0] + hash(i, 2) * D + Math.cos(st.t * .6 + i * 1.7) * .3], i * 3);
        }
        geo.attributes.position.needsUpdate = true;
      }};
    }
    if (kinds.includes("lightning")) {
      // a jagged bolt from the clouds to the ground, a flash that lights everything, then dark again
      const boltMat = new THREE.MeshBasicMaterial({color: 0xeef4ff, transparent: true, blending: THREE.AdditiveBlending, depthWrite: false, fog: false});
      const haloMat = new THREE.MeshBasicMaterial({color: 0x7fa8ff, transparent: true, opacity: .35, blending: THREE.AdditiveBlending, depthWrite: false, fog: false});
      const parts = [];
      for (let i = 0; i < 16; i++) for (const [mat, r] of [[boltMat, .07], [haloMat, .3]]) {
        const m = mesh(new THREE.CylinderGeometry(r, r, 1, 6), mat); m.castShadow = m.receiveShadow = false; m.visible = false; parts.push([m, i]);
      }
      const light = new THREE.HemisphereLight(0xdde8ff, 0x445066, 0); root.add(light);
      const TOP = V(bolt[0], floor + 30, bolt[1]), GROUND = V(bolt[0] + 2, floor, bolt[1]);
      defs["lightning"] = {run(st) {
          const strike = st.on ? [.25, .62].map(a => clamp((st.u - a) / .06)).find(e => e > 0 && e < 1) : undefined;
          storm = Math.max(storm, st.hold(.02, .2));
          const on = strike !== undefined && Math.sin(strike * 30) > -.3;
          flash = on ? 1 - strike * .6 : 0; light.intensity = 6 * flash;
          parts.forEach(([m]) => m.visible = on); if (!on) return;
          const seed = st.u < .5 ? 3 : 7; let prev = TOP.clone();
          for (let i = 0; i < 16; i++) {
            const next = TOP.clone().lerp(GROUND, (i + 1) / 16);
            if (i < 15) next.add(V((hash(seed, i) - .5) * 3, 0, (hash(seed, i + 20) - .5) * 2));
            for (const [m, j] of parts) if (j === i) {
              m.position.lerpVectors(prev, next, .5); m.scale.y = prev.distanceTo(next);
              m.quaternion.setFromUnitVectors(V(0, 1, 0), next.clone().sub(prev).normalize());
            }
            prev = next;
          }
        },
        shot: () => { const c = boltCam || [bolt[0] * .3 + 2.5, floor + 1.4, bolt[1] + 13];   // looking up at the strike
          return [c, [bolt[0], floor + 8, bolt[1]], [c[0] - .3, c[1] - .1, c[2] - 1], [bolt[0], floor + 9, bolt[1]]]; },
        part: () => V(bolt[0], floor + 14, bolt[1])};
    }
    if (kinds.includes("flood")) {
      // muddy water rising over the ground, with gentle waves and a few floating planks
      const geo = new THREE.PlaneGeometry(W, D, 48, 48); geo.rotateX(-Math.PI / 2);
      const base = geo.attributes.position.array.slice();
      const wat = new THREE.MeshPhysicalMaterial({color: water, roughness: .12, metalness: .1, transparent: true, opacity: .82, clearcoat: 1});
      const sea = mesh(geo, wat, (x[0] + x[1]) / 2, floor, (z[0] + z[1]) / 2); sea.castShadow = false; sea.visible = false;
      const planks = [0, 1, 2, 3].map(i => { const p = box(1.1, .06, .22, "raw wood", 0, 0, 0); p.visible = false; return p; });
      defs["flood"] = {run(st) {
          const k = st.hold(.05, .9); sea.visible = k > 0; planks.forEach(p => p.visible = k > .15); if (k <= 0) return;
          const y = floor - .05 + level * k, a = geo.attributes.position;
          for (let i = 0; i < a.count; i++) a.setY(i, base[i * 3 + 1] + .03 * Math.sin(base[i * 3] * 1.3 + st.t * 1.6) * Math.cos(base[i * 3 + 2] * 1.1 + st.t));
          a.needsUpdate = true; sea.position.y = y;
          planks.forEach((p, i) => { p.position.set(x[0] + W * (.2 + .2 * i) + Math.sin(st.t * .3 + i) * .4, y + .03, z[0] + D * (.25 + .15 * i));
            p.rotation.set(Math.sin(st.t + i) * .05, i + st.t * .05, 0); });
        },
        part: () => V((x[0] + x[1]) / 2 + 1.2, floor + level + .4, .8)};
    }
    if (kinds.includes("lava")) {
      // glowing lava creeping toward the camera, its crust cracking, smoke rising off it
      // the kit's "lava" material is cooled rock with glowing cracks (it read as a red carpet): this is molten
      const molten = canvasTex(512, 512, (g, w) => {   // dark crust with glowing rivers running down the flow
        g.fillStyle = "#2a0d05"; g.fillRect(0, 0, w, w);
        g.lineCap = "round"; g.shadowColor = "#ff4a00";
        for (let i = 0; i < 150; i++) {
          const x0 = hash(i, 40) * w, y0 = hash(i, 41) * w, len = 60 + hash(i, 42) * 220, sway = (hash(i, 43) - .5) * 80;
          g.strokeStyle = ["#ff5a00", "#ff8a1a", "#ffc23a", "#ff7010"][i % 4]; g.lineWidth = 2 + hash(i, 44) * 9; g.shadowBlur = 14;
          for (const oy of [0, w, -w]) {   // copies above and below, so it tiles along the flow
            g.beginPath(); g.moveTo(x0, y0 + oy);
            g.bezierCurveTo(x0 + sway, y0 + oy + len / 3, x0 - sway, y0 + oy + len * 2 / 3, x0 + sway / 2, y0 + oy + len); g.stroke();
          }
        }
      });
      molten.wrapS = molten.wrapT = THREE.RepeatWrapping; molten.repeat.set(W / 5, 1);
      const lmat = new THREE.MeshStandardMaterial({color: 0x120604, emissive: 0xffffff, emissiveMap: molten, emissiveIntensity: 2, roughness: .9});
      const flow = mesh(new THREE.BoxGeometry(W, .3, 1), lmat, (x[0] + x[1]) / 2, floor + .15, lava[0]);   // thick: over grass and flowers
      flow.castShadow = false; flow.visible = false;
      const heat = [0, 1, 2].map(i => { const l = new THREE.PointLight(0xff5a1a, 0, 14, 1.4); root.add(l); return l; });
      const fumes = smoke((x[0] + x[1]) / 2, floor + .4, lava[0] + 2, {n: 26, rise: 6, size: 2.4, spread: W * .6, color: 0x2e2622});
      defs["lava"] = {run(st) {
          const k = st.hold(.05, .9), front = mix1(lava[0], lava[1], k); flow.visible = k > 0;
          heat.forEach((l, i) => { l.intensity = 9 * clamp(k * 4) * (.85 + .15 * Math.sin(st.t * 5 + i)); l.position.set(x[0] + W * (.25 + .25 * i), floor + 1, front - 1.5); });
          fumes.set(clamp(k * 3), st.t); if (k <= 0) return;
          const len = Math.max(.01, front - lava[0]);
          flow.scale.z = len; flow.position.z = lava[0] + len / 2; molten.repeat.y = len / 5;
          molten.offset.y = -st.t * .05;
          lmat.emissiveIntensity = 1.9 + .3 * Math.sin(st.t * 2);
          storm = Math.max(storm, .35 * k);
        },
        shot: st => { const f = mix1(lava[0], lava[1], st.hold(.05, .9)); return [[3.5, 3.2, 7], [0, .6, f], [3, 3, 6.2], [0, .5, f]]; },
        part: st => V(0, floor + 1.4, mix1(lava[0], lava[1], st.hold(.05, .9)))};
    }
    // the sky the set should show this frame (then it starts again for the next frame)
    const sky = () => { const out = {storm, flash}; storm = 0; flash = 0; return out; };
    return {defs, sky};
  }
  // A set's moments. defs: name -> {run(st) every frame, shot(st) -> [from pos, from target, to pos, to target],
  // part(st) -> Vector3 (where the label points), rig(st) -> {facing, action, walk}}. st is the page's frame
  // (t, i, u, since, scenes, flick, action) plus on (this scene has it), past (an earlier scene did),
  // hold(a, b) (0 before, eases in at a..b of its scene, 1 after) and pulse(a, b) (only in its scene).
  // every(sts, ctx) runs after the moments, for things several of them share (the sky).
  function withMoments(anchors, defs, every) {
    const home = anchors.person.clone();
    return {moments: Object.keys(defs), update(ctx) {
      const {i, u, scenes: S} = ctx, mine = S[i].moments || [], rig = {env: 1}, sts = {};
      anchors.person.copy(home);
      for (const name of Object.keys(defs)) {
        const on = mine.includes(name), past = S.some((x, k) => k < i && (x.moments || []).includes(name));
        // hold: a state that has already happened stays (dark stays dark, deep stays deep)
        sts[name] = {...ctx, on, past, hold: (a = .05, b = .3) => past ? 1 : on ? smooth(a, b, u) : 0,
                     pulse: (a = .03, b = .15) => on ? smooth(a, b, u) * (1 - smooth(.9, .99, u)) : 0,
                     dim: v => { rig.env = Math.min(rig.env, v); }};   // the studio reflections fade (dark scenes)
      }
      for (const [name, d] of Object.entries(defs)) d.run?.(sts[name]);
      every?.(sts, ctx);
      const shots = [];
      for (const name of mine) {
        const d = defs[name]; if (!d) continue;
        if (d.shot) shots.push(d.shot(sts[name]));
        if (d.part && !rig.part) rig.part = d.part(sts[name]);
        if (d.rig) Object.assign(rig, d.rig(sts[name]));
      }
      if (shots.length) {   // two moments with shots share the scene: the first until 58%
        const two = shots.length > 1, first = !two || u < .58, k = ease(two ? (first ? u / .58 : (u - .58) / .42) : u);
        const [p0, t0, p1, t1] = shots[first ? 0 : 1];
        rig.shot = {pos: p0.map((v, n) => mix1(v, p1[n], k)), target: t0.map((v, n) => mix1(v, t1[n], k))};
      }
      return rig;
    }};
  }

  const out = maker({THREE, mats, root, rnd, V, box, mesh, plain, glow, gradient, sun, sky, lamp, tree, bush, meadow, scatter, canvasTex,
                     hash, sprite, fire, smoke, burst, skyGradient, along, withMoments, createPerson, someone, weather, planet, light});
  if (!place && JSON.stringify(out.moments ?? []) !== JSON.stringify(MOMENTS[name] ?? []))
    throw new Error(`set "${name}": its moments don't match MOMENTS`);
  smoothen(THREE, root);
  const anchors = out.anchors;   // the same object: a set with moments moves its anchors every frame
  anchors.person ??= V(0, 0, 0); anchors.look ??= V(0, 1.2, 0);
  return {root, anchors, background: out.background ?? null, fog: out.fog ?? null, exposure: out.exposure ?? 1,
          moments: out.moments ?? [], update: out.update ?? null, fit: out.fit ?? null, views: out.views ?? null, near: out.near ?? null,
          environment: out.environment ?? null};
}

// Places where nobody can be (5.8): no person is shown, and the scenes without a moment's own shot tour the
// place instead (views: [from pos, from target, to pos, to target], taken in turn). The same list as NOBODY in __init__.py.
export const NOBODY = ["space", "inside body", "underwater"];

// where a realistic person sits: the pupils' chairs and the plane's seats (metres from the chair's middle)
const KID_Y = 0, KID_Z = 0, FLY_X = 0, FLY_Y = .05;

const SETS = {
  home({THREE, root, box, mesh, bush, plain, sky, sun, lamp, gradient, V, mats, canvasTex, fire, smoke, withMoments, weather}) {
    box(8, .1, 7, "wood planks", 0, -.05, 0, {tile: 2});
    box(8, 3, .15, "painted wall", 0, 1.5, -3.5, {tile: 2});
    // the left wall, with the front door's opening at z 1.4 .. 2.4
    box(.15, 3, 4.9, "painted wall", -4, 1.5, -1.05, {tile: 2}); box(.15, 3, 1.1, "painted wall", -4, 1.5, 2.95, {tile: 2});
    box(.15, .9, 1, "painted wall", -4, 2.55, 1.9, {tile: 2});
    box(8, .12, .03, plain(0xf3f0ea), 0, .06, -3.41);                      // skirting board
    // window with daylight behind it
    box(1.8, 1.4, .05, plain(0xffffff), 1.6, 1.7, -3.44);
    const pane = box(1.6, 1.2, .02, new THREE.MeshBasicMaterial({map: gradient("#9cc9f2", "#e8f2fb")}), 1.6, 1.7, -3.41);
    box(.05, 1.2, .04, plain(0xffffff), 1.6, 1.7, -3.39); box(1.6, .05, .04, plain(0xffffff), 1.6, 1.7, -3.39);
    // sofa, rug, table, lamp, plant, picture
    box(2.4, .45, .9, "fabric", -1.6, .35, -2.8, {tile: .8}); box(2.4, .55, .25, "fabric", -1.6, .8, -3.15, {tile: .8});
    box(.25, .35, .9, "fabric", -2.85, .55, -2.8, {tile: .8}); box(.25, .35, .9, "fabric", -.35, .55, -2.8, {tile: .8});
    box(3, .02, 2, mats.get("fabric", 3, 2), -1.2, .01, -1.2);
    box(1.2, .06, .6, "raw wood", -1.4, .45, -1.4, {tile: .8});
    for (const [x, z] of [[-1.9, -1.6], [-.9, -1.6], [-1.9, -1.2], [-.9, -1.2]]) box(.05, .42, .05, "raw wood", x, .21, z);
    box(.06, 1.5, .06, "brushed steel", -3.5, .75, -2.9);
    const shade = mesh(new THREE.ConeGeometry(.3, .35, 24, 1, true), plain(0xf4e7cf, {side: THREE.DoubleSide, emissive: 0xffe3b0, emissiveIntensity: .6}), -3.5, 1.6, -2.9);
    mesh(new THREE.CylinderGeometry(.2, .16, .4, 20), "painted metal", 3.2, .2, -3); bush(3.2, .72, -3, .4);
    box(.9, .65, .04, plain(0x2b2b2b), -1.6, 1.85, -3.42); box(.8, .55, .02, new THREE.MeshBasicMaterial({map: gradient("#e7a36b", "#3c6a8c", "#f2cf8a")}), -1.6, 1.85, -3.39);
    const hemi = sky(0xdfe8ff, 0x6b5440, .5), day = sun(0xfff1dc, 2.2, 5, 7, 4, 8), floorLamp = lamp(0xffd9a0, 3, -3.5, 1.5, -2.6, 6);

    // a TV on the left wall (dark until the "tv" moment)
    box(.45, .5, 1.6, "raw wood", -3.7, .25, -1.2, {tile: .8});
    box(.06, .78, 1.34, plain(0x111214, {roughness: .3}), -3.95, 1.35, -1.2);
    const tvMat = new THREE.MeshBasicMaterial({color: 0x000000, map: canvasTex(320, 180, (g, w, h) => {
      const gr = g.createLinearGradient(0, 0, w, h); gr.addColorStop(0, "#1d4f9c"); gr.addColorStop(1, "#0b1f45"); g.fillStyle = gr; g.fillRect(0, 0, w, h);
      g.fillStyle = "rgba(255,255,255,.85)"; g.fillRect(16, 20, 120, 80);
      g.fillStyle = "#8fb0d8"; g.fillRect(150, 28, 150, 10); g.fillRect(150, 50, 120, 10); g.fillRect(150, 72, 140, 10);
      g.fillStyle = "#d91e2a"; g.fillRect(0, h - 56, w, 32); g.fillStyle = "#fff"; g.font = "bold 22px Arial"; g.fillText("BREAKING NEWS", 12, h - 32);
      g.fillStyle = "#111"; g.fillRect(0, h - 24, w, 24); g.fillStyle = "#ddd"; g.font = "14px Arial"; g.fillText("LIVE  •  latest updates", 10, h - 7); })});
    const tv = mesh(new THREE.PlaneGeometry(1.24, .7), tvMat, -3.915, 1.35, -1.2); tv.rotation.y = Math.PI / 2; tv.castShadow = false;
    const tvLight = new THREE.PointLight(0x9cc2ff, 0, 5, 1.6); tvLight.position.set(-3.3, 1.35, -1.2); root.add(tvLight);
    // a smoke alarm high on the back wall, with sound rings
    mesh(new THREE.CylinderGeometry(.1, .1, .04, 32), plain(0xf4f4f2, {roughness: .4}), .6, 2.65, -3.4).rotation.x = Math.PI / 2;
    const led = new THREE.MeshStandardMaterial({color: 0x330000, emissive: 0xff2020, emissiveIntensity: 0});
    mesh(new THREE.SphereGeometry(.014, 12, 8), led, .6, 2.65, -3.375);
    const rings = [0, 1, 2].map(() => { const r = mesh(new THREE.TorusGeometry(.12, .008, 8, 48), new THREE.MeshBasicMaterial({color: 0xffffff, transparent: true, opacity: 0, depthWrite: false}), .6, 2.65, -3.36); r.castShadow = false; return r; });
    // a fire on the sofa, its smoke rising
    const blaze = fire(-.9, .6, -2.6, 1.05), fumes = smoke(-.9, 1.3, -2.6, {rise: 2.4, size: 1.1, spread: 1.4});
    // the front door, swinging out, with daylight behind it
    const hinge = new THREE.Group(); hinge.position.set(-3.97, 0, 1.4); root.add(hinge);
    box(.05, 2.1, 1, plain(0x7a4a2a, {roughness: .5}), 0, 1.05, .5, {parent: hinge});
    mesh(new THREE.SphereGeometry(.035, 12, 8), "brushed steel", .05, 1, .88, hinge);
    const outside = mesh(new THREE.PlaneGeometry(2.4, 3), new THREE.MeshBasicMaterial({color: 0xfff1d0}), -4.6, 1.5, 1.9);
    outside.rotation.y = Math.PI / 2; outside.castShadow = outside.receiveShadow = false;
    const doorLight = new THREE.PointLight(0xfff0cc, 0, 6, 1.6); doorLight.position.set(-4.4, 1.6, 1.9); root.add(doorLight);

    const anchors = {person: V(0, 0, 0), view: [[4.2, 2.4, 5.2], [-.8, 1, -1.4]], props: [V(-1.4, .48, -1.4), V(1.2, 0, -.8), V(-.8, 0, .9)],
                     sticker: V(1.6, 0, -2.2), look: V(0, 1.1, -.5)};
    const WHITE = new THREE.Color(0xffffff), DARK = new THREE.Color(0x1a2440), DOOR = V(-4.3, 0, 1.9);
    let open = 0, dark = 0;
    const W = weather(["flood"], {x: [-3.92, 4], z: [-3.42, 3.5], level: .55, water: 0x6a6448});   // muddy water inside
    return {anchors, background: new THREE.Color(0x2a2f38), ...withMoments(anchors, {
      "lights out": {run(st) {
        const k = dark = st.hold(.2, .3);
        hemi.intensity = .5 * (1 - .75 * k); day.intensity = 2.2 * (1 - .93 * k); floorLamp.intensity = 3 * (1 - k);
        shade.material.emissiveIntensity = .6 * (1 - k); pane.material.color.copy(WHITE).lerp(DARK, k);
        st.dim(1 - .85 * k);
      }},
      "tv": {run(st) {   // stays on once it's on, until the power goes
          const k = st.hold(.08, .2) * (1 - dark);
          tvMat.color.setScalar(k); tvLight.intensity = 2.5 * k * (.8 + .2 * Math.sin(st.t * 13) * Math.sin(st.t * 3.1));
        },
        shot: () => [[1.6, 1.6, 2.6], [-3.2, 1.3, -1], [1.2, 1.55, 2.2], [-3.4, 1.3, -1.1]], part: () => V(-3.92, 1.82, -1.2)},
      "fire": {run(st) { const k = st.hold(.05, .5); blaze.set(k, st.t); fumes.set(k, st.t); },
        shot: () => [[3.2, 1.9, 3.2], [-.45, 1, -1.35], [2.7, 1.7, 2.7], [-.45, 1.05, -1.45]], part: () => V(-.9, 1.4, -2.6)},
      "smoke alarm": {run(st) {
          const on = st.on && st.u > .1;
          led.emissiveIntensity = on && (st.t * 4) % 1 < .5 ? 3 : 0;
          rings.forEach((r, n) => { const life = (st.t * .9 + n / 3) % 1; r.visible = on; r.scale.setScalar(1 + life * 4); r.material.opacity = on ? .6 * (1 - life) : 0; });
        },
        shot: () => [[1.8, 1.9, 1.6], [.5, 2.3, -3.2], [1.4, 2, 1], [.6, 2.5, -3.3]], part: () => V(.6, 2.78, -3.4)},
      "door open": {run(st) { open = st.hold(.1, .45); },
        shot: () => [[2.6, 1.8, 3.8], [-3.2, 1.2, 1.4], [2, 1.7, 3.4], [-3.6, 1.2, 1.8]], part: () => V(-3.95, 2.3, 1.9)},
      "walk out": {run(st) {   // the door opens first if nobody opened it
          if (st.on) open = Math.max(open, smooth(0, .2, st.u)); else if (st.past) open = 1;
          hinge.rotation.y = -1.6 * open; doorLight.intensity = 4 * open;
        },
        shot: () => [[2.4, 1.7, 3.6], [-2.5, 1.1, 1.3], [1.4, 1.6, 3.4], [-3.6, 1.1, 1.8]],
        rig: () => ({facing: Math.atan2(DOOR.x, DOOR.z), action: "walk", walk: DOOR.length()})},
      ...W.defs,
    })};
  },

  // the hand-made elevator test as a set: a shaft with two floors and a lobby, a car that rides on
  // rails, cables up to the machine, safety brakes, a counterweight and doors that open. Its
  // moments (MOMENTS.elevator) move the car and the parts; update() runs every frame.
  elevator({THREE, root, box, mesh, plain, sky, sun, V}) {
    const CW = 2, CD = 1.8, CH = 2.45, SX = 1.7, SZ = 1.45, TOP = 15, FLOORS = [0, 4];
    const DW = 1, DH = 2.15, CDW = .9, CDH = 2.1, RAIL_X = 1.32, STUCK = 2, PRESS = -1.45;
    const steel = "brushed steel";
    // the shaft, its front wall with a door on each floor, and the lobby floors
    box(.3, TOP + 4, SZ * 2 + .6, "concrete", -SX - .15, TOP / 2 - 2, 0, {tile: 2});
    box(SX * 2 + .6, TOP + 4, .3, "concrete", 0, TOP / 2 - 2, -SZ - .15, {tile: 2});
    box(SX * 2 + .6, .4, SZ * 2 + .6, "concrete", 0, -2.2, 0, {tile: 2});
    const doorMat = plain(0x3d5f8c, {metalness: .6, roughness: .35});
    const landing = [];
    // the front wall stops at x = FX on the camera side: wider, the car's own camera moves end up inside it
    const FX = 2, WL = -3.2, WW = FX - WL, WC = (FX + WL) / 2;
    for (const fy of FLOORS) {
      box(-DW / 2 - WL, DH, .3, "plaster", (WL - DW / 2) / 2, fy + DH / 2, SZ + .15, {tile: 2});
      box(FX - DW / 2, DH, .3, "plaster", (FX + DW / 2) / 2, fy + DH / 2, SZ + .15, {tile: 2});
      box(WW, 4 - DH, .3, "plaster", WC, fy + DH + (4 - DH) / 2, SZ + .15, {tile: 2});
      box(6.4, .3, 6, "marble tiles", 0, fy - .15, SZ + 3.3, {tile: 1.2});
      box(.5, .36, .04, plain(0x22303f), 0, fy + DH + .35, SZ + .32);
      landing.push([box(DW / 2, DH, .05, doorMat, -DW / 4, fy + DH / 2, SZ + .02), box(DW / 2, DH, .05, doorMat, DW / 4, fy + DH / 2, SZ + .02)]);
    }
    box(WW, 2.2, .3, "plaster", WC, -1.1, SZ + .15, {tile: 2});
    box(WW, TOP - 8, .3, "plaster", WC, 8 + (TOP - 8) / 2, SZ + .15, {tile: 2});
    const lobby = new THREE.PointLight(0xffd7a0, 2, 9, 1.6); lobby.position.set(0, 2.6, SZ + 2.2); root.add(lobby);
    const rails = [-1, 1].map(s => box(.08, TOP + 4, .14, steel, s * RAIL_X, TOP / 2 - 2, 0));
    const sheave = mesh(new THREE.CylinderGeometry(.55, .55, .6, 40), steel, 0, TOP - .6, 0);
    sheave.rotation.x = Math.PI / 2; sheave.rotation.z = Math.PI / 2;
    const cw = box(.9, 1.6, .3, plain(0x5a5f66, {metalness: .4}), -.8, 8, -SZ + .25);   // counterweight

    // the car (its floor top is .12 above its origin)
    const car = new THREE.Group(); root.add(car);
    const o = {parent: car};
    box(CW, .12, CD, "rubber floor", 0, .06, 0, {...o, tile: .5});
    box(CW, .1, CD, steel, 0, CH + .05, 0, o);
    box(CW, CH, .06, "wood planks", 0, CH / 2, -CD / 2, {...o, tile: 1.2});
    box(.06, CH, CD, steel, -CW / 2, CH / 2, 0, o);
    const fs = (CW - CDW) / 2;
    box(fs, CH, .06, steel, -CDW / 2 - fs / 2, CH / 2, CD / 2, o); box(fs, CH, .06, steel, CDW / 2 + fs / 2, CH / 2, CD / 2, o);
    box(CDW, CH - CDH, .06, steel, 0, CDH + (CH - CDH) / 2, CD / 2, o);
    const carDoors = [box(CDW / 2, CDH, .04, doorMat, -CDW / 4, CDH / 2, CD / 2 - .06, o), box(CDW / 2, CDH, .04, doorMat, CDW / 4, CDH / 2, CD / 2 - .06, o)];
    const trim = plain(0xf2b233, {roughness: .5});   // bright edge so the cut-away side reads
    box(.05, .05, CD, trim, CW / 2, .12, 0, o); box(.05, .05, CD, trim, CW / 2, CH, 0, o);
    box(.05, CH, .05, trim, CW / 2, CH / 2, -CD / 2, o); box(.05, CH, .05, trim, CW / 2, CH / 2, CD / 2, o);
    const bar = mesh(new THREE.CylinderGeometry(.025, .025, CW - .3, 16), steel, 0, .95, -CD / 2 + .1, car); bar.rotation.z = Math.PI / 2;
    const lampMat = new THREE.MeshStandardMaterial({color: 0xffffff, emissive: 0xfff3d6, emissiveIntensity: 2});
    box(1, .03, .7, lampMat, 0, CH - .02, 0, {...o, shadow: false});
    const carLight = new THREE.PointLight(0xfff0d0, 5, 5, 1.5); carLight.position.set(0, CH - .3, 0); car.add(carLight);
    box(.6, .02, .5, plain(0x8d939b, {metalness: .6, roughness: .4}), 0, CH + .11, -.25, o);   // roof hatch
    const beam = plain(0x40464f, {metalness: .5});
    box(CW + .5, .18, .2, beam, 0, CH + .35, 0, o); box(.12, .35, .12, beam, -CW / 2 - .15, CH + .18, 0, o); box(.12, .35, .12, beam, CW / 2 + .15, CH + .18, 0, o);
    const cableMat = new THREE.MeshStandardMaterial({color: 0x3c3f44, metalness: .8, roughness: .35, emissive: 0xff8a1f, emissiveIntensity: 0});
    const cables = [];
    for (let i = 0; i < 8; i++) cables.push(mesh(new THREE.CylinderGeometry(.016, .016, 1, 10), cableMat, 0, 0, -.28 + i * .08));
    const jawMat = new THREE.MeshStandardMaterial({color: 0x6d737c, metalness: .7, roughness: .35, emissive: 0xff2a00, emissiveIntensity: 0});
    const jaws = [];
    for (const s of [-1, 1]) {
      box(.3, .32, .42, plain(0x2f3540, {metalness: .5}), s * (RAIL_X - .12), -.12, 0, o);
      for (const z of [-1, 1]) jaws.push([z, box(.12, .26, .06, jawMat, s * RAIL_X, -.12, z * .16, o)]);
    }
    const panel = box(.03, .5, .22, plain(0x2b3038, {metalness: .4}), -CW / 2 + .05, 1.2, 0, o);
    for (let i = 0; i < 4; i++) mesh(new THREE.SphereGeometry(.028, 16, 12), plain(0xe9e9e9, {emissive: 0x9fd2ff, emissiveIntensity: .4}), .02, .15 - i * .08, 0, panel);
    const alarmMat = new THREE.MeshStandardMaterial({color: 0xc81e1e, emissive: 0xff1a1a, emissiveIntensity: 0});
    mesh(new THREE.SphereGeometry(.045, 16, 12), alarmMat, .02, -.18, 0, panel);
    // air drifting in through the door gaps and the roof edge
    const hash = (i, k) => { const x = Math.sin(i * 127.1 + k * 311.7) * 43758.5453; return x - Math.floor(x); };
    const airMat = new THREE.MeshBasicMaterial({color: 0xbfe6ff, transparent: true, opacity: 0, depthWrite: false});
    const air = [];
    for (let i = 0; i < 70; i++) { const m = mesh(new THREE.SphereGeometry(.018 + hash(i, 1) * .02, 10, 8), airMat, 0, 0, 0, car); m.castShadow = false; air.push(m); }
    sky(0xbcd2ff, 0x2a2118, .45); sun(0xffffff, 1.6, 7, 14, 9, 10);
    const rim = new THREE.DirectionalLight(0x7fb4ff, .9); rim.position.set(-6, 6, -8); root.add(rim);

    const anchors = {person: V(0, 0, 0), view: [[4.6, 1.6, 1.2], [-.1, 1.2, 0]], ceiling: CH,
                     props: [V(-.72, 1.2, 0), V(.5, 0, -.6)], sticker: V(0, CH + 1.2, 0), look: V(0, 1.2, 0)};
    const has = (s, m) => (s.moments || []).includes(m);
    const pressK = u => smooth(.05, .28, u) * (1 - smooth(.62, .78, u));   // the same reach as person.js "press"

    // where the car's floor is: rides down to the stop, hangs there with a bounce, is lowered to floor 1
    function floorY(S, t, i, u) {
      const stop = S.findIndex(s => has(s, "stop")), ride = S.findIndex(s => has(s, "ride"));
      let low = S.findIndex(s => has(s, "lower"));
      // the doors can only open at a floor: a stopped car is lowered in that scene if nobody said so
      if (low < 0 && stop >= 0) low = S.findIndex((s, k) => k > stop && (has(s, "doors open") || has(s, "walk out")));
      if (low >= 0 && i >= low) return i > low ? 0 : mix1(stop >= 0 ? STUCK : 0, 0, smooth(.05, .55, u));
      if (stop >= 0 && i >= stop) {
        const k = t - S[stop].start;
        return STUCK + .06 * Math.exp(-k * 6) * Math.cos(k * 24) - .06 * Math.exp(-k * 30);
      }
      if (ride < 0 || i < ride) return stop >= 0 ? STUCK + .25 * (ride >= 0) : 0;
      const end = stop >= 0 ? S[stop].start : S[ride].end;
      return mix1(7.5, stop >= 0 ? STUCK + .25 : 0, clamp((t - S[ride].start) / (end - S[ride].start)));
    }
    function doorsOpen(S, i, u) {
      const d = S.findIndex(s => has(s, "doors open") || has(s, "walk out"));
      if (d < 0 || i < d) return 0;
      if (i > d) return 1;
      const from = has(S[d], "lower") ? .62 : has(S[d], "doors open") ? .1 : 0;
      return smooth(from, from + .3, u);
    }
    // the moments' own camera shots ([from pos, from target, to pos, to target]; y = the car's origin)
    const SHOTS = {
      "ride": () => [[9.5, 7.8, 3.2], [0, 4.6, .2], [8.2, 4.4, 2.6], [0, 2.7, .2]],
      "cables": y => [[4.4, y + 1.5, .9], [0, y + 1.6, 0], [7, y + 5, 1.2], [0, y + 3.9, 0]],
      "brakes": y => [[3.6, y + .4, 1.2], [1.2, y - .1, 0], [3, y + .1, .8], [1.25, y - .12, 0]],
      "air": y => [[4.6, y + 1.3, 1.1], [0, y + 1.2, .4], [3.9, y + 1.4, .7], [0, y + 1.2, .5]],
      "alarm": y => [[3.8, y + 1.45, 1.3], [-.7, y + 1.3, -.2], [4.3, y + 1.8, 1], [-.2, y + 1.9, -.1]],
      "lower": () => [[8.8, 3.8, 1.4], [0, 2.1, .3], [7.8, 2.6, 1.1], [0, 1.3, .3]],
      "doors open": () => [[2.4, 1.6, 6.4], [0, 1.2, 1.2], [1.5, 1.5, 4.8], [0, 1.1, 1]],
      "walk out": () => [[2, 1.5, 4.6], [0, 1, 1.4], [3.6, 2.2, 7.6], [0, 1, 2.6]],
    };
    // where a scene's label points
    const PARTS = {
      "cables": y => V(.3, y + CH + 2.2, 0), "brakes": y => V(RAIL_X, y - .1, .2), "air": y => V(.2, y + 1.2, CD / 2),
      "alarm": () => panel.getWorldPosition(V(0, 0, 0)).add(V(.05, .3, 0)),
    };
    let reach = 0;   // how far he steps toward the panel to press the alarm

    return {anchors, background: new THREE.Color(0x141c27), fog: new THREE.Fog(0x141c27, 14, 34), moments: MOMENTS.elevator,
      // the alarm panel goes where his right hand lands when he presses, turned to the side wall
      fit(person) {
        person.root.position.set(0, 0, 0); person.root.rotation.set(0, PRESS + 1.2, 0);
        person.pose("press", {u: .45}); person.root.updateMatrixWorld(true);
        const hand = person.hands[0].getWorldPosition(V(0, 0, 0));
        reach = (-CW / 2 + .11) - hand.x;
        panel.position.set(-CW / 2 + .05, hand.y + .12 + .18, hand.z);
        person.pose("stand");
      },
      update({t, i, u, scenes: S, flick = 1, action}) {
        const s = S[i], floor = floorY(S, t, i, u), y = floor - .12;
        car.position.y = y; cw.position.y = 9 - floor * .8;
        for (const c of cables) { const lo = y + CH + .44, hi = TOP - .6; c.scale.y = hi - lo; c.position.y = (hi + lo) / 2; }
        cableMat.emissiveIntensity = has(s, "cables") ? 1.6 * smooth(.2, .4, u) * (.75 + .25 * Math.sin(t * 9)) : 0;
        const grip = has(s, "brakes") ? smooth(.35, .5, u) : 0;
        for (const [z, m] of jaws) m.position.z = z * mix1(.16, .085, grip);
        jawMat.emissiveIntensity = 1.4 * grip;
        rails[1].visible = has(s, "brakes");   // the near rail is cut away except for the brakes shot
        lampMat.emissiveIntensity = 2 * flick;
        const open = doorsOpen(S, i, u), atFloor = floor < .05 ? open : 0;
        carDoors[0].position.x = -CDW / 4 - open * (CDW / 2 - .02); carDoors[1].position.x = CDW / 4 + open * (CDW / 2 - .02);
        landing[0][0].position.x = -DW / 4 - atFloor * (DW / 2 - .02); landing[0][1].position.x = DW / 4 + atFloor * (DW / 2 - .02);
        lobby.intensity = 2 + 4 * atFloor;
        alarmMat.emissiveIntensity = has(s, "alarm") && u > .33 ? 1.5 + Math.sin(t * 14) : 0;
        const airOn = has(s, "air") ? smooth(0, .15, u) * (1 - smooth(.9, 1, u)) : 0;
        airMat.opacity = .75 * airOn;
        air.forEach((m, k) => {
          m.visible = airOn > 0;
          if (!m.visible) return;
          const life = (t * .35 + hash(k, 2)) % 1, door = k % 3 !== 0;
          const sx = door ? (hash(k, 3) - .5) * .08 : (hash(k, 3) - .5) * 1.8, sy = door ? .2 + hash(k, 4) * 1.8 : CH + .05;
          const sz = door ? CD / 2 + .05 : (hash(k, 5) - .5) * 1.6;
          m.position.set(mix1(sx, (hash(k, 6) - .5) * 1.6, life) + Math.sin(life * 9 + k) * .04,
                         mix1(sy, .5 + hash(k, 7) * 1.6, life), mix1(sz, (hash(k, 8) - .3) * 1.2, life));
          m.scale.setScalar(Math.sin(life * Math.PI));
        });

        // the person rides with the car; the camera's own moves follow him
        const pk = action === "press" && has(s, "alarm") ? pressK(u) : 0;
        anchors.person.set(reach * pk, floor, 0);
        anchors.view = [[4.6, floor + 1.6, 1.2], [-.1, floor + 1.2, 0]]; anchors.ceiling = floor + CH;
        const rig = {};
        if (pk) rig.facing = mix1(facing(anchors), PRESS + 1.2, pk);
        if (has(s, "walk out")) Object.assign(rig, {facing: 0, action: "walk", walk: 3.2});
        const shots = (s.moments || []).filter(m => SHOTS[m]);
        if (shots.length) {   // two moments with shots share the scene: the first until 58%
          const two = shots.length > 1, first = !two || u < .58;
          const k = ease(two ? (first ? u / .58 : (u - .58) / .42) : u);
          const [p0, t0, p1, t1] = SHOTS[shots[first ? 0 : 1]](y);
          rig.shot = {pos: p0.map((v, n) => mix1(v, p1[n], k)), target: t0.map((v, n) => mix1(v, t1[n], k))};
        }
        const part = (s.moments || []).find(m => PARTS[m]);
        if (part) rig.part = PARTS[part](y);
        return rig;
      }};
  },

  street({THREE, root, box, mesh, plain, glow, sky, sun, tree, canvasTex, rnd, V, hash, skyGradient, along, withMoments, someone, weather, light}) {
    box(40, .1, 8, "asphalt", 0, -.05, 6, {tile: 3});
    box(.12, .02, 1.2, plain(0xf2f2f2), 0, .01, 6);                               // lane marks
    for (let x = -18; x <= 18; x += 3) box(1.4, .012, .14, plain(0xf2f2f2), x, .006, 6);
    box(40, .18, 3.5, "concrete", 0, .04, .5, {tile: 1}); box(40, .2, .25, "concrete", 0, .1, 2.3, {tile: 1});
    // a row of buildings behind the pavement; some windows have a light on
    const lit = [];
    let x = -14;
    while (x < 14) {
      const w = 3 + rnd() * 3, h = 6 + rnd() * 14, mat = rnd() < .5 ? "brick" : rnd() < .5 ? "painted wall" : "concrete";
      box(w, h, 4, mat, x + w / 2, h / 2, -3.3, {tile: mat === "brick" ? 1.5 : 2.5});
      // a ledge along the roof and a darker base, so a building isn't one flat block
      const trim = plain(mat === "brick" ? 0xd9d2c4 : 0x8d949c, {roughness: .7});
      box(w + .12, .28, .32, trim, x + w / 2, h - .14, -1.3); box(w + .04, .5, .1, plain(0x4a4f55, {roughness: .8}), x + w / 2, .25, -1.27);
      const frame = plain(rnd() < .5 ? 0xf2efe8 : 0x2f3338, {roughness: .5});
      for (let fy = 1.6; fy < h - 1; fy += 2.2) for (let fx = x + .8; fx < x + w - .6; fx += 1.3) {
        if (fy < 4.2 && fx + .2 > .24 && fx + .2 < 3.76) continue;   // the shop front and its sign are there
        const cx = fx + .2, on = rnd() < .25;
        const win = box(.8, 1.1, .04, on ? glow(0xffd28a, .8) : plain(0x7f98b0, {metalness: .7, roughness: .1}), cx, fy, -1.3, {shadow: false});
        if (on) lit.push(win.material);
        // frame, cross bars and a sill
        box(.92, .07, .08, frame, cx, fy + .58, -1.26); box(.92, .07, .08, frame, cx, fy - .58, -1.26);
        box(.07, 1.2, .08, frame, cx - .43, fy, -1.26); box(.07, 1.2, .08, frame, cx + .43, fy, -1.26);
        box(.04, 1.1, .05, frame, cx, fy, -1.27); box(.8, .04, .05, frame, cx, fy + .12, -1.27);
        box(1.02, .07, .18, trim, cx, fy - .64, -1.2);
      }
      x += w + .15;
    }
    // a shop front: framed glass, a door, a striped awning and a sign
    const metal = plain(0x2b3036, {metalness: .6, roughness: .35});
    box(1.5, 1.9, .04, plain(0x8fa8bd, {metalness: .75, roughness: .06}), 1.45, 1.35, -1.29, {shadow: false});
    box(.75, 2.1, .05, plain(0x5b4636, {roughness: .55}), 2.75, 1.05, -1.28);
    box(.06, .06, .08, plain(0xd8c08a, {metalness: .8, roughness: .2}), 2.5, 1.05, -1.22);
    for (const [w, h, fx, fy] of [[2.4, .1, 2, 2.35], [2.4, .1, 2, .38], [.1, 2.05, .8, 1.35], [.1, 2.05, 3.2, 1.35], [.08, 2.05, 2.25, 1.35]]) box(w, h, .1, metal, fx, fy, -1.25);
    const stripes = canvasTex(256, 64, (g, w, h) => { for (let i = 0; i < 8; i++) { g.fillStyle = i % 2 ? "#f4efe6" : "#2f7d5b"; g.fillRect(i * w / 8, 0, w / 8, h); } });
    // flat panels, not boxes: a box repeats its texture by the metre, which cut the stripes and the sign
    const awning = mesh(new THREE.PlaneGeometry(2.7, 1), new THREE.MeshStandardMaterial({map: stripes, roughness: .8, side: THREE.DoubleSide}), 2, 2.72, -.85);
    awning.rotation.x = -Math.PI / 2 + .32;
    const sign = canvasTex(512, 96, (g, w, h) => { g.fillStyle = "#1f2a33"; g.fillRect(0, 0, w, h); g.fillStyle = "#f2d38a"; g.font = "bold 58px Georgia, serif"; g.textAlign = "center"; g.textBaseline = "middle"; g.fillText("CORNER CAFE", w / 2, h / 2 + 2); });
    box(2.5, .5, .05, metal, 2, 3.3, -1.28);
    mesh(new THREE.PlaneGeometry(2.4, .42), new THREE.MeshStandardMaterial({map: sign, roughness: .5}), 2, 3.3, -1.25);
    // street lamp, traffic light (red, amber, green), trees, bench
    box(.12, 4.5, .12, "painted metal", 4, 2.25, 2); box(.9, .08, .2, "painted metal", 3.6, 4.45, 2);
    const bulb = box(.4, .1, .25, glow(0xfff2cc, 1.5), 3.25, 4.38, 2, {shadow: false}).material;
    const lampLight = new THREE.PointLight(0xffe2b0, 0, 8, 1.6); lampLight.position.set(3.25, 4.1, 2); root.add(lampLight);
    box(.1, 3, .1, "painted metal", -2.4, 1.5, 2.1); box(.35, .9, .3, plain(0x1c1f24), -2.4, 3.2, 2.1);
    const signal = [[0xff3b30, 3.48], [0xffcc00, 3.2], [0x34c759, 2.92]].map(([c, y]) => mesh(new THREE.SphereGeometry(.09, 16, 12), glow(c, .15), -2.4, y, 2.27).material);
    tree(-7, 1.5); tree(7.5, 1.6, .9);
    box(1.6, .08, .45, "raw wood", -1.5, .5, -.4); box(.08, .45, .4, "painted metal", -2.2, .27, -.4); box(.08, .45, .4, "painted metal", -.8, .27, -.4);
    const hemi = sky(0xcfe3ff, 0x5a5048, .7), day = sun(0xfff4e0, 2.6, 8, 14, 10, 16);
    const bg = skyGradient("#6fa8e0", "#dceaf6"), fog = new THREE.Fog(0xcfe0f0, 25, 60);

    // cars (front +x): the traffic, and one that brakes hard in front of the person
    function car(color) {
      const g = new THREE.Group(); g.visible = false; root.add(g);
      const paint = plain(color, {metalness: .5, roughness: .3}), dark = plain(0x1c2630, {metalness: .6, roughness: .12}), tyre = plain(0x141414, {roughness: .8});
      // a car's side profile (front at +x), pushed out across its width with rounded edges, and its glass
      const side = (pts, depth, bevel) => {
        const sh = new THREE.Shape(); sh.moveTo(...pts[0]); for (const q of pts.slice(1)) q.length === 4 ? sh.quadraticCurveTo(...q) : sh.lineTo(...q);
        const geo = new THREE.ExtrudeGeometry(sh, {depth, bevelEnabled: true, bevelThickness: bevel, bevelSize: bevel, bevelSegments: 4, curveSegments: 10});
        geo.translate(0, 0, -depth / 2); return geo;
      };
      mesh(side([[-2, .32], [2, .32], [2.06, .62, 1.96, .82], [1.15, .9], [.5, 1.36], [-.75, 1.4, -.95, 1.38], [-1.6, .96], [-2.04, .9, -2.06, .6]], 1.6, .08), paint, 0, 0, 0, g);
      mesh(side([[1.02, .92], [.48, 1.31], [-.72, 1.35], [-1.47, .97]], 1.72, .02), dark, 0, 0, 0, g);   // the windows, just proud of the body
      for (const [wx, wz] of [[-1.3, -.8], [-1.3, .8], [1.3, -.8], [1.3, .8]]) {
        mesh(new THREE.CylinderGeometry(.34, .34, .24, 32), tyre, wx, .34, wz, g).rotation.x = Math.PI / 2;
        mesh(new THREE.CylinderGeometry(.2, .2, .25, 24), plain(0xbfc5cc, {metalness: .8, roughness: .3}), wx, .34, wz, g).rotation.x = Math.PI / 2;   // hubcaps
      }
      const tail = new THREE.MeshStandardMaterial({color: 0x400000, emissive: 0xff1a1a, emissiveIntensity: .4});
      for (const tz of [-.6, .6]) { box(.05, .14, .35, tail, -2.02, .7, tz, {parent: g, shadow: false}); box(.05, .14, .32, glow(0xfff6dd, 1.5), 2.02, .7, tz, {parent: g, shadow: false}); }
      return {g, tail};
    }
    const traffic = [0x2f6fd8, 0xe8e8e8, 0x222222, 0xd8a12f, 0x2f9a5a, 0x8a2fd8].map(car);
    const braker = car(0xc8231e);
    const skid = [-.6, .6].map(z => { const m = mesh(new THREE.PlaneGeometry(1, .2), new THREE.MeshBasicMaterial({color: 0x111111, transparent: true, opacity: .55, depthWrite: false}), 0, .012, 4.6 + z);
      m.rotation.x = -Math.PI / 2; m.castShadow = false; m.visible = false; return m; });
    // people walking by on the pavement: always a few behind the person (two lanes in front of the shops,
    // clear of the bench), more out front in a crowd. All share one walk; every video dresses them
    // differently (Math.random, not the set's seed): shirt, trousers, skin, hair, a hat, glasses, a bag.
    const any = a => a[Math.floor(Math.random() * a.length)];
    const SHIRTS = [0xe8456b, 0x3fa34d, 0xf2c12e, 0x8a5cd8, 0xffffff, 0x2bb3c0, 0xd9773a, 0x2f2f35, 0x9c2f3f, 0x6f8fd8, 0xc9b79c, 0x4b6b3a];
    const PANTS = [0x2a3140, 0x5b4636, 0x1d1d1d, 0x3d5a80, 0x7a7065, 0x2e4a3b], HAIRS = [0x2e2018, 0x8a5a2b, 0x111111, 0xc9a35a, 0x6b3a1f, 0x9a9a9a];
    const SKINS = [0xe0a47c, 0x8d5a3b, 0xf1c6a5, 0xc68a5f, 0x5e3b26, 0xf3d0b0], HATS = [null, null, null, "cap", "beanie", "sunhat"];
    const behind = light ? 3 : 6;
    const walkers = [[-.85, 1, 0], [-1.07, -1, 4], [-.85, 1, 9], [-1.07, -1, 14], [-.85, 1, 18], [-1.07, -1, 23],
                     [1.6, 1, 2], [1.9, -1, 7], [1.3, -1, 12], [1.75, 1, 16], [1.45, 1, 21], [1.95, -1, 25]]
      .filter((_, n) => n < behind || n >= 6 && n < (light ? 8 : 12))
      .map(([z, dir, off], n) => {
        const p = someone(n, {shirt: any(SHIRTS), pants: any(PANTS), hair: any(HAIRS), skin: any(SKINS), hat: any(HATS),
                                       hatColor: any(SHIRTS), glasses: Math.random() < .25, bag: Math.random() < .3 ? any(PANTS) : null});
        p.root.visible = false; root.add(p.root);
        return {p, z, dir, off, always: z < 0, speed: 1.15 + Math.random() * .4, phase: Math.random() * 5};
      });

    const anchors = {person: V(0, .12, 0), view: [[5, 2.4, 9.5], [0, 2.2, -1]], props: [V(-1.5, .55, -.4), V(1.4, .14, 1), V(-2.6, .14, 1.2)],
                     sticker: V(-2.5, .14, -.6), look: V(0, 1.3, .5)};
    let night = 0, cut = 0;
    const W = weather(["rain", "snow", "lightning", "flood"], {x: [-14, 14], z: [-1.25, 10], top: 14, level: .45,
      cover: [[.13, -20, 20, -1.25, 2.25], [0, -20, 20, 2.3, 10]], bolt: [-10, 5]});   // strikes the road, in front of the houses
    return {anchors, background: bg.tex, fog, ...withMoments(anchors, {
      "night": {run(st) { night = st.hold(.05, .6); },
        shot: () => [[3, 1.3, 7.5], [0, 4, -2], [2.6, 1.3, 6.6], [0, 4.4, -2]]},   // low, so the sky and the windows show
      "power out": {run(st) { cut = st.hold(.12, .2) * (st.on && st.u < .25 && Math.sin(st.t * 60) < 0 ? .3 : 1); },   // flickers, then out
        shot: () => [[4.2, 1.8, 6.5], [0, 3.2, -1.5], [3.6, 1.7, 5.8], [0, 3.2, -1.5]]},
      "traffic": {shot: () => [[4, 9, 14.5], [0, .3, 3.2], [3.4, 8, 13], [0, .3, 3]], run(st) {   // high, so the cars don't fill the frame
        const on = st.on;
        traffic.forEach((c, n) => {
          c.g.visible = on; if (!on) return;
          const fwd = n % 2 === 0, d = (st.t * (fwd ? 11 : 9) + n * 7.7) % 46;
          c.g.position.set(fwd ? d - 23 : 23 - d, 0, fwd ? 4.6 : 7.4); c.g.rotation.y = fwd ? 0 : Math.PI;
        });
      }},
      "car brakes": {run(st) {
          braker.g.visible = st.on; skid.forEach(m => m.visible = false);
          if (!st.on) return;
          const p = clamp(st.u / .55), x = 1.6 - 26 * (1 - p) * (1 - p);   // steady braking: it stops at p = 1
          braker.g.position.set(x, 0, 4.6);
          braker.g.rotation.z = p < 1 ? -.035 : -.035 * Math.exp(-(st.u - .55) * 9) * Math.cos((st.u - .55) * 40);   // the nose dips, then rocks back
          braker.tail.emissiveIntensity = p > .25 ? 3 : .4;
          const from = 1.6 - 26 * .75 * .75 - 1.3;   // where the tyres locked (p = .25)
          if (p > .25) skid.forEach(m => { const to = x - 1.3; m.visible = true; m.scale.x = Math.max(.01, to - from); m.position.x = (from + to) / 2; });
        },
        shot: () => [[9, 3.6, 15], [1, .8, 3.8], [8, 3.3, 13.5], [1.2, .8, 3.9]], part: () => V(braker.g.position.x, 1.9, 4.6)},
      "traffic light": {run(st) {   // red, then amber, then green (and it stays green)
          const phase = st.on ? (st.u < .4 ? 0 : st.u < .55 ? 1 : 2) : st.past ? 2 : 0;
          signal.forEach((m, n) => m.emissiveIntensity = (n === phase ? 2.2 : .12) * (1 - cut));
        },
        shot: () => [[3.2, 1.9, 9.5], [-1.4, 2, 1.4], [2.6, 1.8, 8.6], [-1.6, 2.2, 1.6]], part: () => V(-2.4, 3.85, 2.2)},
      "crowd": {shot: () => [[8, 3.2, 5], [-3, 1, .2], [7, 3, 4.6], [-3, 1, .2]], run(st) {   // along the pavement
        walkers.forEach(({p, z, dir, off, speed, always, phase}) => {
          p.root.visible = always || st.on; if (!p.root.visible) return;
          const d = (st.t * speed + off) % 26;
          p.root.position.set(dir > 0 ? d - 13 : 13 - d, .12, z); p.root.rotation.y = dir * Math.PI / 2;
          if (p.real) p.pose("stroll", {t: st.t * speed + phase}); else p.pose("walk", {u: .5, t: st.t * speed / 1.3 + phase, walk: 0});
        });
      }},
      ...W.defs,
    }, sts => {
      const dusk = Math.max(night, cut * .85), city = 1 - cut;   // a power cut is shown at dusk, so the dark lights read
      const {storm, flash} = W.sky(), grey = c => c.lerp(GREY, storm * .7).lerp(FLASH, flash * .6);
      sts["night"].dim((1 - .9 * dusk) * (1 - .45 * storm));
      bg.set(grey(along([0x6fa8e0, 0x0b1530], dusk)), grey(along([0xdceaf6, 0x2a3550], dusk))); fog.color.copy(grey(along([0xcfe0f0, 0x1a2238], dusk)));
      hemi.intensity = .7 * (1 - .8 * dusk) * (1 - .4 * storm); day.intensity = 2.6 * (1 - .96 * dusk) * (1 - .75 * storm);
      lampLight.intensity = 6 * dusk * city; bulb.emissiveIntensity = 1.5 * city;
      for (const m of lit) m.emissiveIntensity = (.8 + 1.4 * dusk) * city;
    })};
  },

  outdoors({THREE, box, mesh, plain, sky, sun, tree, bush, meadow, scatter, root, rnd, V, mats, hash, sprite, fire, burst, skyGradient, along, withMoments, weather}) {
    mesh(new THREE.CircleGeometry(60, 64), mats.get("grass", 40, 40), 0, 0, 0).rotation.x = -Math.PI / 2;
    const path = mesh(new THREE.PlaneGeometry(1.6, 30), mats.get("soil", 1, 15), .6, .006, -6); path.rotation.x = -Math.PI / 2; path.rotation.z = .12;
    // pond with stones round it
    const pond = mesh(new THREE.CircleGeometry(2.4, 48), mats.get("water", 2, 2), -4.6, .015, -5); pond.rotation.x = -Math.PI / 2; pond.scale.x = 1.5;
    for (let a = 0; a < Math.PI * 2; a += .35) {
      const s = mesh(rockGeo(THREE, .18 + rnd() * .14, 0), mats.get("rock", 1, 1), -4.6 + Math.cos(a) * 3.6, .06, -5 + Math.sin(a) * 2.45);
      s.scale.y = .55; s.rotation.y = rnd() * 6;
    }
    // snowy mountains far away
    const range = mesh(rangeGeo(THREE, 320, 60, 62, 11), mats.get("rock", 60, 12), 0, -2, -128);
    range.material.vertexColors = true; range.material.fog = false; range.material.map = null; range.castShadow = false;   // the haze hid every ridge
    for (const [hx, hz, s] of [[-16, -26, 9], [12, -30, 12], [28, -22, 8], [-30, -18, 7]]) {
      const hill = mesh(new THREE.SphereGeometry(s, 48, 24), mats.get("grass", 12, 6), hx, -s * .55, hz); hill.scale.y = .7;
    }
    // forest edge, scattered trees and bushes
    for (let i = 0; i < 28; i++) tree((rnd() - .5) * 44, -11 - rnd() * 12, .9 + rnd() * .6);
    for (let i = 0; i < 6; i++) tree((rnd() < .5 ? -1 : 1) * (5 + rnd() * 6), -3 - rnd() * 6, .8 + rnd() * .4);
    for (let i = 0; i < 18; i++) {
      const r = .35 + rnd() * .35; bush((rnd() - .5) * 18, r * .45, -2 - rnd() * 9, r);
    }
    // wooden fence along the path
    for (let x = -9; x <= -2; x += 1.4) box(.1, 1, .1, "raw wood", x, .5, -2.6, {tile: .5});
    box(7.1, .08, .05, "raw wood", -5.5, .78, -2.6, {tile: .8}); box(7.1, .08, .05, "raw wood", -5.5, .42, -2.6, {tile: .8});
    // a small cottage farther back
    const cx = 7.5, cz = -10;
    box(4, 2.6, 3.2, "plaster", cx, 1.3, cz, {tile: 2});
    const roof = mesh(new THREE.CylinderGeometry(2.45, 2.45, 4.4, 3, 1), mats.get("wood planks", 2, 2), cx, 3.3, cz);
    roof.rotation.set(0, 0, Math.PI / 2); roof.scale.set(1, 1, .75);
    box(.8, 1.7, .06, "raw wood", cx - .6, .85, cz + 1.62); box(.7, .6, .05, plain(0x8fb3cf, {metalness: .4, roughness: .15}), cx + .9, 1.5, cz + 1.62);
    box(.4, 1.2, .4, "brick", cx + 1.2, 3.9, cz - .5, {tile: .5});
    // grass tufts and flowers, instanced so there can be thousands
    const near = () => { let x, z; do { x = (rnd() - .5) * 26; z = 3 - rnd() * 16; } while (Math.abs(x - .6 - (z + 6) * .12) < 1.1); return [x, z]; };
    meadow(12000, 700, near);
    for (let i = 0; i < 7; i++) {
      const g = new THREE.Group(); g.position.set((rnd() - .5) * 60, 16 + rnd() * 6, -35 - rnd() * 15);
      for (let k = 0; k < 5; k++) mesh(new THREE.SphereGeometry(1.6 + rnd() * 1.6, 20, 14), new THREE.MeshStandardMaterial({color: 0xffffff, roughness: 1}), k * 1.9 - 3.8, rnd() * .8, rnd(), g);
      g.children.forEach(c => c.castShadow = false); g.scale.y = .6; root.add(g);
    }
    const hemi = sky(0xcfe6ff, 0x55703a, .8), day = sun(0xfff1d6, 2.8, 10, 16, 8, 18);
    const bg = skyGradient("#4f8fd6", "#d7e8f7"), fog = new THREE.Fog(0xd7e8f7, 40, 170);

    // the night sky: stars and the moon (hidden by day)
    const starPos = new Float32Array(1500 * 3);
    for (let i = 0; i < 1500; i++) {
      const a = hash(i, 11) * Math.PI * 2, y = .08 + hash(i, 12) * .9, sxz = Math.sqrt(1 - y * y);
      starPos.set([Math.cos(a) * sxz * 150, y * 150, Math.sin(a) * sxz * 150], i * 3);
    }
    const starGeo = new THREE.BufferGeometry(); starGeo.setAttribute("position", new THREE.BufferAttribute(starPos, 3));
    const starMat = new THREE.PointsMaterial({color: 0xffffff, size: 2, sizeAttenuation: false, transparent: true, opacity: 0, depthWrite: false, fog: false});
    root.add(new THREE.Points(starGeo, starMat));
    const moonDisc = mesh(new THREE.CircleGeometry(3, 40), new THREE.MeshBasicMaterial({color: 0xf4f1e4, transparent: true, opacity: 0, fog: false}), -40, 45, -110);
    moonDisc.lookAt(0, 0, 0); moonDisc.castShadow = moonDisc.receiveShadow = false;
    const moonGlow = sprite(0xb8c8ff); moonGlow.position.set(-40, 45, -110); moonGlow.material.fog = false;
    // a campfire beside the person: a ring of stones, logs, flames and sparks
    const camp = new THREE.Group(); camp.position.set(1.5, 0, -.5); root.add(camp);
    for (let a = 0; a < Math.PI * 2; a += Math.PI / 5) { const st = mesh(rockGeo(THREE, .11, 0), mats.get("rock", 1, 1), Math.cos(a) * .42, .06, Math.sin(a) * .42, camp); st.scale.y = .6; }
    for (const a of [0, 1.6, 3.2, 4.7]) {
      const log = mesh(new THREE.CylinderGeometry(.045, .06, .6, 10), mats.get("bark", 1, 1), Math.cos(a) * .12, .2, Math.sin(a) * .12, camp);
      log.rotation.order = "YXZ"; log.rotation.set(-.75, -a + Math.PI / 2, 0);
    }
    const campFire = fire(0, .15, 0, .75, camp);
    const embers = Array.from({length: 16}, () => sprite(0xffa040, {parent: camp}));
    // a tree that falls over, raising dust
    const fallen = new THREE.Group(); fallen.position.set(2.6, 0, -3.2); root.add(fallen);
    tree(0, 0, 1.15, fallen);
    const thud = burst(5.9, .3, -3.2, {flash: false, smokeColor: 0x9a8a6a, size: 1.3});
    // flowers and saplings that grow up around the person
    const sprouts = Array.from({length: 30}, (_, i) => {
      const a = hash(i, 17) * Math.PI * 2, r = .7 + hash(i, 18) * 2.6, g = new THREE.Group(), h = .25 + hash(i, 19) * .5;
      g.position.set(Math.cos(a) * r, 0, Math.sin(a) * r); root.add(g);
      mesh(new THREE.CylinderGeometry(.012, .018, h, 6), plain(0x4f8f2f), 0, h / 2, 0, g);
      if (i % 3) mesh(new THREE.SphereGeometry(.06 + hash(i, 20) * .04, 10, 8), plain([0xffd23f, 0xe8456b, 0xb36bff, 0xffffff, 0xff8c2e][i % 5], {roughness: .5}), 0, h, 0, g);
      else { const l = mesh(new THREE.IcosahedronGeometry(.14, 1), mats.get("leaves", 1, 1), 0, h, 0, g); l.scale.y = .8; }
      g.scale.setScalar(1e-4); return g;
    });

    const anchors = {person: V(0, 0, 0), view: [[3.5, 2.2, 7], [0, 1.6, -4]], props: [V(1.6, 0, -.6), V(-1.6, 0, -.4)], sticker: V(2.8, 0, -3.5), look: V(0, 1.2, -1)};
    const W = weather(["rain", "snow", "lightning", "flood", "lava"], {x: [-16, 16], z: [-16, 8], top: 14, level: .9,
      cover: [[0, -30, 30, -30, 9]], bolt: [5, -26], lava: [-16, -3.5], water: 0x55705f});
    const treeTop = () => { const a = fallen.rotation.z; return V(2.6 - 3.4 * Math.sin(a), 3.4 * Math.cos(a), -3.2); };
    return {anchors, background: bg.tex, fog, ...withMoments(anchors, {
      "sunset": {},
      "night": {},
      "campfire": {run(st) {
          const k = st.hold(.05, .3);
          camp.scale.setScalar(Math.max(1e-4, Math.min(1, k * 3))); campFire.set(k, st.t);
          embers.forEach((e, n) => { const life = (st.t * .8 + hash(n, 21)) % 1; e.visible = k > 0;
            e.position.set((hash(n, 22) - .5) * .4 + Math.sin(st.t * 3 + n) * .05, .2 + life * 1.8, (hash(n, 23) - .5) * .4); e.scale.setScalar(.07 * (1 - life) * k); });
        },
        shot: () => [[3.4, 1.6, 3.8], [.7, .8, -.3], [2.9, 1.4, 3.2], [.8, .7, -.4]], part: () => V(1.5, 1.3, -.5)},
      "tree falls": {run(st) {   // it leans, falls faster and faster, bounces once, and stays down
          const f = st.on ? clamp((st.u - .2) / .35) : st.past ? 1 : 0, after = st.on ? Math.max(0, st.u - .55) : 1;
          fallen.rotation.z = -(1.48 * f * f - (f >= 1 ? .07 * Math.exp(-after * 10) * Math.abs(Math.sin(after * 30)) : 0));
          thud.set(st.on ? clamp((st.u - .55) / .4) : 0);
        },
        shot: () => [[1, 2.4, 6.5], [4, 1.5, -3.2], [1.2, 2.3, 6.1], [4.1, 1.3, -3.2]], part: () => treeTop().add(V(0, .9, 0))},   // side on, so the whole fall shows
      "plants grow": {run(st) {
          sprouts.forEach((g, i) => { const d = hash(i, 24) * .5, k = st.on ? smooth(.05 + d, .3 + d, st.u) : st.past ? 1 : 0;
            g.scale.setScalar(Math.max(1e-4, k)); g.rotation.y = (1 - k) * 2; });
        },
        shot: () => [[2.2, .6, 2.6], [0, .4, 0], [1.9, .9, 2.3], [0, .8, -.4]]},
      ...W.defs,
    }, sts => {
      // day (0) -> sunset (1) -> night (2); night without a sunset passes through the sunset colours
      const level = Math.max(sts["sunset"].hold(.05, .9), 2 * sts["night"].hold(.05, .8));
      const lv = (a, b, c) => level <= 1 ? mix1(a, b, level) : mix1(b, c, level - 1);
      const {storm, flash} = W.sky(), grey = c => c.lerp(GREY, storm * .7).lerp(FLASH, flash * .6);
      bg.set(grey(along([0x4f8fd6, 0x3b3f7a, 0x050a1c], level)), grey(along([0xd7e8f7, 0xff9a5a, 0x1b2645], level)));
      fog.color.copy(grey(along([0xd7e8f7, 0xe8916a, 0x141c33], level)));
      day.color.copy(along([0xfff1d6, 0xff9a4a, 0x7f93c9], level)); day.intensity = lv(2.8, 1.7, .45) * (1 - .75 * storm);
      day.position.set(lv(10, 16, -12), lv(16, 3.5, 20), lv(8, -12, 10)); hemi.intensity = lv(.8, .5, .16) * (1 - .4 * storm);
      const dark = clamp(level - 1);
      sts["night"].dim(lv(1, .7, .15) * (1 - .45 * storm));
      starMat.opacity = dark; moonDisc.material.opacity = dark; moonGlow.scale.setScalar(26 * dark); moonGlow.material.opacity = .5 * dark;
    })};
  },

  space({THREE, box, mesh, plain, sky, sun, root, rnd, V, mats, canvasTex, hash, sprite, fire, burst, withMoments, planet}) {
    const dot = canvasTex(64, 64, (g, w) => { const gr = g.createRadialGradient(32, 32, 0, 32, 32, 32);
      gr.addColorStop(0, "rgba(255,255,255,1)"); gr.addColorStop(.25, "rgba(255,255,255,.8)"); gr.addColorStop(1, "rgba(255,255,255,0)"); g.fillStyle = gr; g.fillRect(0, 0, 64, 64); });
    const tint = [[1, 1, 1], [.75, .85, 1], [1, .9, .7], [1, .75, .6], [.8, .9, 1]];
    function stars(count, px, band) {   // band: share of the stars packed into the Milky Way
      const pos = new Float32Array(count * 3), col = new Float32Array(count * 3);
      for (let i = 0; i < count; i++) {
        let t = rnd() * Math.PI * 2, y = rnd() < band ? (rnd() + rnd() + rnd() - 1.5) * .18 : rnd() * 2 - 1;
        const r = 90, s = Math.sqrt(1 - y * y), v = new THREE.Vector3(Math.cos(t) * s, y, Math.sin(t) * s).applyAxisAngle(new THREE.Vector3(1, 0, .4).normalize(), .9);
        pos.set([v.x * r, v.y * r, v.z * r], i * 3);
        const c = tint[Math.floor(rnd() * tint.length)], b = .6 + rnd() * .4; col.set([c[0] * b, c[1] * b, c[2] * b], i * 3);
      }
      const g = new THREE.BufferGeometry(); g.setAttribute("position", new THREE.BufferAttribute(pos, 3)); g.setAttribute("color", new THREE.BufferAttribute(col, 3));
      root.add(new THREE.Points(g, new THREE.PointsMaterial({size: px, sizeAttenuation: false, map: dot, vertexColors: true, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending})));
    }
    stars(9000, 2, .55); stars(1600, 4, .4); stars(220, 7, .2);
    // Milky Way glow and coloured nebula clouds on a big sky sphere
    const neb = canvasTex(1024, 512, (g, w, h) => {
      g.fillStyle = "#000"; g.fillRect(0, 0, w, h);
      g.globalCompositeOperation = "lighter";
      for (let i = 0; i < 260; i++) {
        const x = rnd() * w, y = h / 2 + (rnd() + rnd() - 1) * 70 + Math.sin(x / w * Math.PI * 2) * 40, r = 20 + rnd() * 90;
        const c = [[110, 80, 190], [60, 110, 200], [200, 90, 160], [230, 200, 170]][Math.floor(rnd() * 4)];
        const gr = g.createRadialGradient(x, y, 0, x, y, r); gr.addColorStop(0, `rgba(${c},${.06 + rnd() * .08})`); gr.addColorStop(1, `rgba(${c},0)`);
        g.fillStyle = gr; g.fillRect(x - r, y - r, r * 2, r * 2);
      }
      g.globalCompositeOperation = "source-over";
      for (let i = 0; i < 70; i++) {   // dark dust lanes
        const x = rnd() * w, y = h / 2 + (rnd() - .5) * 30 + Math.sin(x / w * Math.PI * 2) * 40, r = 10 + rnd() * 40;
        const gr = g.createRadialGradient(x, y, 0, x, y, r); gr.addColorStop(0, "rgba(0,0,0,.35)"); gr.addColorStop(1, "rgba(0,0,0,0)");
        g.fillStyle = gr; g.fillRect(x - r, y - r, r * 2, r * 2);
      }
    });
    const skyBall = mesh(new THREE.SphereGeometry(95, 64, 32), new THREE.MeshBasicMaterial({map: neb, side: THREE.BackSide, transparent: true, opacity: .9, depthWrite: false, blending: THREE.AdditiveBlending}));
    skyBall.rotation.set(.9, 0, .4); skyBall.castShadow = skyBall.receiveShadow = false;
    // a far spiral galaxy
    const gal = canvasTex(256, 256, (g) => {
      g.translate(128, 128);
      for (let i = 0; i < 1400; i++) { const a = rnd() * 4 * Math.PI, arm = (i % 2) * Math.PI, d = a * 12 + rnd() * 10, x = Math.cos(a + arm) * d, y = Math.sin(a + arm) * d * .5;
        g.fillStyle = `rgba(${200 + rnd() * 55 | 0},${190 + rnd() * 50 | 0},255,${.15 + rnd() * .3})`; g.fillRect(x, y, 2, 2); }
      const gr = g.createRadialGradient(0, 0, 0, 0, 0, 40); gr.addColorStop(0, "rgba(255,240,210,.9)"); gr.addColorStop(1, "rgba(255,240,210,0)"); g.fillStyle = gr; g.fillRect(-40, -40, 80, 80);
    });
    const galaxy = mesh(new THREE.PlaneGeometry(14, 14), new THREE.MeshBasicMaterial({map: gal, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending}), 22, 26, -70);
    galaxy.lookAt(0, 0, 0); galaxy.castShadow = false;
    // planet with atmosphere, a moon, the sun with a glow, asteroids near the camera
    // Earth unless the story names Mars (the red, cratered one)
    const mars = planet === "mars";
    const globe = mesh(new THREE.SphereGeometry(9, 96, 64), mars ? mats.get("planet", 2, 1) : mats.get("earth", 1, 1), -10, -8, -40);
    const atmo = mesh(new THREE.SphereGeometry(9.35, 64, 48), new THREE.MeshBasicMaterial({color: mars ? 0xff9a6a : 0x4f9cff, transparent: true, opacity: mars ? .25 : .45, side: THREE.BackSide, blending: THREE.AdditiveBlending, depthWrite: false}), -10, -8, -40);
    atmo.castShadow = false;
    // the moon: grey, with dark plains and craters (the camera comes close)
    const face = canvasTex(1024, 512, (g, w, h) => {
      g.fillStyle = "#a9a7a2"; g.fillRect(0, 0, w, h);
      const blot = (x, y, r, rgb, a) => { const gr = g.createRadialGradient(x, y, 0, x, y, r); gr.addColorStop(0, `rgba(${rgb},${a})`); gr.addColorStop(1, `rgba(${rgb},0)`);
        g.fillStyle = gr; g.fillRect(x - r, y - r, r * 2, r * 2); };
      for (let i = 0; i < 46; i++) blot(hash(i, 80) * w, h * (.2 + hash(i, 81) * .6), 30 + hash(i, 82) * 80, "78,78,82", .35);
      for (let i = 0; i < 420; i++) { const x = hash(i, 83) * w, y = h * (.06 + hash(i, 84) * .88), r = 2 + Math.pow(hash(i, 85), 5) * 26;
        g.fillStyle = "rgba(70,70,74,.35)"; g.beginPath(); g.arc(x, y, r, 0, 7); g.fill();
        g.strokeStyle = "rgba(226,224,218,.55)"; g.lineWidth = Math.max(1, r * .16); g.beginPath(); g.arc(x, y, r, 2.6, 5.6); g.stroke(); }
    });
    const moon = mesh(new THREE.SphereGeometry(1.6, 64, 48), new THREE.MeshStandardMaterial({map: face, bumpMap: face, bumpScale: 1.5, roughness: 1}), 9, 6, -26);
    const glowTex = canvasTex(128, 128, (g) => { const gr = g.createRadialGradient(64, 64, 0, 64, 64, 64); gr.addColorStop(0, "rgba(255,244,214,1)"); gr.addColorStop(.2, "rgba(255,220,160,.6)"); gr.addColorStop(1, "rgba(255,200,120,0)"); g.fillStyle = gr; g.fillRect(0, 0, 128, 128); });
    const sunGlow = new THREE.Sprite(new THREE.SpriteMaterial({map: glowTex, blending: THREE.AdditiveBlending, depthWrite: false}));
    sunGlow.position.set(34, 20, -50); sunGlow.scale.set(16, 16, 1); root.add(sunGlow);
    const rocks = [];
    for (let i = 0; i < 9; i++) {
      const a = mesh(rockGeo(THREE, .15 + rnd() * .5, 1), mats.get(rnd() < .5 ? "rock" : "planet", 1, 1), (rnd() - .5) * 12, rnd() * 4 - .5, -2 - rnd() * 10);
      a.scale.set(1, .6 + rnd() * .5, .8); a.rotation.set(rnd() * 3, rnd() * 3, 0); rocks.push([a, a.position.clone(), a.rotation.x, a.rotation.y]);
    }
    sky(0x4a5a80, 0x090b12, .25); const sunLight = sun(0xfff4dd, 3.2, 30, 18, -10, 10);

    // an asteroid that hits the planet: a glowing trail, a flash, a shock ring
    const PLANET = V(-10, -8, -40), HIT = PLANET.clone().add(V(6, 5, 8).normalize().multiplyScalar(9.1)), FROM = V(3, 13, -33);   // in the shot all the way
    const rock = mesh(rockGeo(THREE, 1.1, 1), mats.get("rock", 1, 1), 0, 0, 0); rock.scale.set(2, 1.5, 1.7); rock.visible = false;
    const trail = Array.from({length: 8}, () => sprite(0xffa060));   // far away, so big and bright enough to read
    const impact = burst(HIT.x, HIT.y, HIT.z, {color: 0xffc070, smokeColor: 0x7a4a2a, size: 4});
    const shock = mesh(new THREE.TorusGeometry(1, .12, 8, 64), new THREE.MeshBasicMaterial({color: 0xffb060, transparent: true, opacity: 0, blending: THREE.AdditiveBlending, depthWrite: false}), HIT.x, HIT.y, HIT.z);
    shock.lookAt(PLANET); shock.castShadow = false;
    // the moon's orbit round the planet, drawn as a ring
    const MOON0 = moon.position.clone(), R = MOON0.distanceTo(PLANET), e1 = MOON0.clone().sub(PLANET).normalize();
    const e2 = new THREE.Vector3().crossVectors(e1, V(.25, 1, .1).normalize()).normalize();
    const onRing = a => PLANET.clone().addScaledVector(e1, R * Math.cos(a)).addScaledVector(e2, R * Math.sin(a));
    const ring = new THREE.Line(new THREE.BufferGeometry().setFromPoints(Array.from({length: 129}, (_, n) => onRing(n / 128 * Math.PI * 2))),
                                new THREE.LineBasicMaterial({color: 0x8fd0ff, transparent: true, opacity: 0, depthWrite: false}));
    root.add(ring);
    // a satellite: gold body, two solar panels, a dish
    const sat = new THREE.Group(); root.add(sat); sat.visible = false; sat.scale.setScalar(.55);
    box(.9, .9, 1.3, plain(0xd4a640, {metalness: .9, roughness: .35}), 0, 0, 0, {parent: sat});
    for (const s of [-1, 1]) { box(2.6, .03, .9, plain(0x1d3f8f, {metalness: .4, roughness: .25}), s * 1.85, 0, 0, {parent: sat}); box(.5, .05, .05, "brushed steel", s * .7, 0, 0, {parent: sat}); }
    mesh(new THREE.ConeGeometry(.4, .25, 24, 1, true), plain(0xeeeeee, {side: THREE.DoubleSide, metalness: .3}), 0, .6, 0, sat);
    // a rocket with its exhaust (scaled to nothing when it isn't flying: it carries a light)
    const rocket = new THREE.Group(); root.add(rocket); rocket.scale.setScalar(1e-4);
    mesh(new THREE.CylinderGeometry(.32, .36, 2.6, 24), plain(0xf2f2f2, {roughness: .35, metalness: .2}), 0, 0, 0, rocket);
    mesh(new THREE.ConeGeometry(.32, .9, 24), plain(0xd8342b, {roughness: .4}), 0, 1.75, 0, rocket);
    for (let n = 0; n < 3; n++) { const f = box(.04, .7, .5, plain(0xd8342b), Math.cos(n * 2.09) * .38, -1.05, Math.sin(n * 2.09) * .38, {parent: rocket}); f.rotation.y = Math.PI / 2 - n * 2.09; }
    mesh(new THREE.CylinderGeometry(.11, .11, .04, 20), plain(0x7fc8ff, {emissive: 0x3f8fff, emissiveIntensity: .6}), 0, .6, .33, rocket).rotation.x = Math.PI / 2;
    const nozzle = new THREE.Group(); nozzle.position.y = -1.3; nozzle.rotation.x = Math.PI; rocket.add(nozzle);
    const exhaust = fire(0, 0, 0, 1.1, nozzle);

    const anchors = {person: V(0, 1.2, 0), view: [[3.5, 2, 6], [-1, .5, -6]], props: [V(1.4, 1.6, -.6)], sticker: V(-2.5, 2, -4), look: V(0, 1.5, 0)};
    const views = [[[3.5, 2, 6], [-4, -2, -30], [2.5, 1.6, 3], [-6, -4, -32]],          // the planet behind the asteroids
                   [[5, 3.5, -12], [9, 6, -26], [7.4, 5.2, -17], [9, 6, -26]],            // the moon
                   [[0, 1, -4], [-9, -7, -40], [-4, -1.5, -13], [-10, -7.5, -40]],        // down to the planet
                   [[2, 1.4, 3], [-.6, .8, -8], [-1.6, 2, 2], [-2, -.2, -9]],             // past the asteroids
                   [[0, 2, 2], [10, 14, -60], [0, 2, 2], [21, 25, -70]]];                 // along the Milky Way to a far galaxy
    return {anchors, views, background: new THREE.Color(0x02030a), ...withMoments(anchors, {
      "asteroid": {run(st) {
          const f = st.on ? Math.pow(clamp((st.u - .04) / .56), 1.4) : 2, fly = st.on && f < 1;
          rock.visible = fly; trail.forEach(s => s.visible = fly);
          if (fly) {
            rock.position.lerpVectors(FROM, HIT, f); rock.rotation.set(st.t * .7, st.t * .4, 0);
            trail.forEach((s, n) => { s.position.lerpVectors(FROM, HIT, Math.max(0, f - (n + 1) * .012)); s.scale.setScalar(4.5 * (1 - n / 10)); s.material.opacity = .9 * (1 - n / 8); });
          }
          const e = st.on ? clamp((st.u - .6) / .4) : 0;
          impact.set(e); shock.material.opacity = e > 0 && e < 1 ? .8 * (1 - e) : 0; shock.scale.setScalar(1 + e * 9);
        },
        shot: () => [[1.6, 2.2, 5], [-6, -3, -30], [1.4, 2.1, 4.4], [-5.5, -3.2, -31]],
        part: st => (st.u < .6 ? rock.position.clone() : HIT.clone()).add(V(0, 2, 0))},
      "drift": {shot: () => [[2.2, 1.2, 2], [-.5, 1.4, -7], [-.6, 2.4, .8], [-1.6, .2, -9]]},   // floating between the asteroids
      "orbit": {run(st) {   // the moon moves along its orbit (and stays where it got to)
          moon.position.copy(onRing(st.on ? -.5 * smooth(.1, .95, st.u) : st.past ? -.5 : 0)); ring.material.opacity = .55 * st.pulse();
        },
        shot: () => [[1, 1, 32], [2, -1, -35], [.5, 1.2, 28], [2, -1, -35]], part: () => moon.position.clone().add(V(0, 2.6, 0))},
      "satellite": {run(st) {
          sat.visible = st.on; if (!st.on) return;
          sat.position.lerpVectors(V(-3.5, 3.1, -6), V(3.5, 2.6, -5), st.u); sat.rotation.set(.3, st.t * .3, .2);
        },
        shot: () => [[3, 2, 5.5], [-.3, 2.2, -4.5], [2.6, 2, 5], sat.position.clone().lerp(V(0, 2, -3), .3).toArray()], part: () => sat.position.clone().add(V(0, .8, 0))},
      "sun grows": {run(st) {
          const k = st.hold(.1, .85);
          sunGlow.scale.setScalar(16 + 60 * k); sunGlow.material.color.setRGB(1, 1 - .35 * k, 1 - .65 * k);
          sunLight.intensity = 3.2 + 3 * k; sunLight.color.setRGB(1, .96 - .3 * k, .87 - .5 * k);
        },
        shot: () => [[1.6, 2.2, 5], [26, 16, -46], [1.4, 2, 4.4], [28, 17, -47]], part: () => V(34, 20, -50)},
      "rocket": {run(st) {
          rocket.scale.setScalar(st.on ? 1 : 1e-4); exhaust.set(st.on ? 1 : 0, st.t);
          if (!st.on) return;
          const a = V(-12, -3, -10), b = V(12, 6, -8);
          rocket.position.lerpVectors(a, b, st.u); rocket.quaternion.setFromUnitVectors(V(0, 1, 0), b.clone().sub(a).normalize());
        },
        shot: () => [[3, 1.8, 6], rocket.position.toArray(), [2.4, 2, 5], rocket.position.toArray()],
        part: () => { rocket.updateMatrixWorld(); return rocket.localToWorld(V(0, 2.4, 0)); }},
    }, (_sts, {t}) => {   // nothing stands still out here: the planet turns, the asteroids tumble
      globe.rotation.y = t * .02;
      rocks.forEach(([a, at, rx, ry], n) => { a.rotation.set(rx + t * (.1 + hash(n, 70) * .25), ry + t * .15, 0);
        a.position.set(at.x + Math.sin(t * .2 + n) * .25, at.y + Math.cos(t * .17 + n * 2) * .2, at.z); });
    })};
  },

  lab({THREE, root, box, mesh, plain, glow, sky, sun, lamp, V, mats, canvasTex, hash, sprite, smoke, burst, withMoments}) {
    const floor = mats.get("marble tiles", 1, 1); floor.color = new THREE.Color(0xaeb8c2);
    box(10, .1, 8, floor, 0, -.05, 0, {tile: 1});
    const wall = mats.get("painted wall", 1, 1); wall.color = new THREE.Color(0x9db3c6);
    box(10, 3.2, .15, wall, 0, 1.6, -3.5, {tile: 2}); box(.15, 3.2, 8, wall, -5, 1.6, 0, {tile: 2});
    box(10, .9, .02, plain(0xe9eef2, {roughness: .3}), 0, 1.45, -3.42);                           // tiled splash band
    const top = plain(0x15181b, {roughness: .25}), cab = plain(0x56677a, {roughness: .5}), handle = mats.get("brushed steel");
    function bench(x, z, w) {
      box(w, .06, .85, top, x, .94, z); box(w - .1, .86, .78, cab, x, .45, z);
      for (let dx = -w / 2 + .5; dx < w / 2 - .2; dx += .7) { box(.6, .02, .01, plain(0x2d3742), x + dx, .62, z + .395); box(.18, .03, .03, handle, x + dx, .7, z + .41); }
    }
    bench(-2.2, -3, 5.4); bench(-1.4, -.6, 4.2);
    // fume hood
    box(1.7, 2.3, .95, "brushed steel", 2.9, 1.15, -3, {tile: 1});
    box(1.5, .9, .02, new THREE.MeshPhysicalMaterial({color: 0xdfefff, transmission: .9, roughness: .05, thickness: .1}), 2.9, 1.45, -2.5);
    box(1.4, .04, .7, glow(0xf2f7ff, 1.2), 2.9, 2.05, -3, {shadow: false});
    box(1.2, .18, .03, canvasTex(256, 40, (g) => { g.fillStyle = "#ffd400"; g.fillRect(0, 0, 256, 40); g.fillStyle = "#111"; g.font = "bold 22px Arial"; g.fillText("FUME HOOD", 62, 28); }, true), 2.9, 2.18, -2.51);
    // glassware and colored liquids
    const glass = new THREE.MeshPhysicalMaterial({color: 0xffffff, transmission: 1, roughness: .05, thickness: .2, ior: 1.5});
    const liquid = c => new THREE.MeshStandardMaterial({color: c, emissive: c, emissiveIntensity: .25, roughness: .2});
    [[-4.2, 0x3fd27a], [-3.8, 0x4aa3ff], [-3.4, 0xff7a3d], [-.4, 0xb46cff], [0, 0xffd23f]].forEach(([x, c]) => {
      mesh(new THREE.CylinderGeometry(.08, .08, .26, 24, 1, true), glass, x, 1.1, -3.05); mesh(new THREE.CylinderGeometry(.075, .075, .15, 24), liquid(c), x, 1.05, -3.05);
    });
    mesh(new THREE.SphereGeometry(.16, 24, 16), glass, .45, 1.13, -2.95); mesh(new THREE.SphereGeometry(.13, 24, 16), liquid(0x3fd27a), .45, 1.1, -2.95);
    mesh(new THREE.CylinderGeometry(.03, .03, .18, 12), glass, .45, 1.32, -2.95);
    // microscope
    const mx = -2.6, mz = -.6, my = .97, dark = plain(0x23272c, {roughness: .4}), white = plain(0xeef0f2, {roughness: .35});
    box(.26, .05, .3, white, mx, my + .025, mz); box(.06, .36, .08, white, mx, my + .23, mz - .1);
    box(.2, .02, .16, dark, mx, my + .18, mz + .02); mesh(new THREE.CylinderGeometry(.035, .03, .22, 20), dark, mx, my + .42, mz - .02).rotation.x = -.5;
    mesh(new THREE.CylinderGeometry(.02, .02, .08, 16), white, mx, my + .5, mz - .08).rotation.x = -.5;
    // centrifuge and a computer
    mesh(new THREE.CylinderGeometry(.24, .26, .26, 32), white, -.2, 1.1, -.6); mesh(new THREE.CylinderGeometry(.2, .2, .03, 32), dark, -.2, 1.24, -.6);
    box(.6, .38, .03, dark, .9, 1.25, -.75); box(.06, .2, .06, dark, .9, 1.05, -.78);   // its screen is the "screen" moment's graph
    box(.45, .02, .15, dark, .9, .98, -.45);
    // sink with a tall tap at the end of the front bench
    box(.5, .04, .4, "brushed steel", -3.2, .98, -.6); mesh(new THREE.TorusGeometry(.12, .015, 10, 24, Math.PI), handle, -3.2, 1.22, -.78).rotation.y = Math.PI / 2;
    mesh(new THREE.CylinderGeometry(.015, .015, .25, 12), handle, -3.2, 1.08, -.9);
    // lab fridge against the left wall
    box(.75, 1.9, .7, white, -4.55, .95, 1.2); box(.02, 1.6, .55, new THREE.MeshPhysicalMaterial({color: 0xcfe5f5, transmission: .8, roughness: .1, thickness: .05}), -4.17, 1.05, 1.2);
    for (const y of [.5, .9, 1.3, 1.7]) { box(.6, .02, .55, plain(0xd8dde2), -4.55, y, 1.2); for (let k = 0; k < 4; k++) mesh(new THREE.CylinderGeometry(.04, .04, .16, 12), liquid([0x4aa3ff, 0xff7a3d, 0x3fd27a, 0xe8e8e8][k]), -4.4, y + .09, 1.0 + k * .13); }
    // shelves of chemical bottles
    for (const y of [1.95, 2.45]) {
      box(3.4, .04, .32, "raw wood", -2.4, y, -3.32, {tile: .8});
      for (let k = 0; k < 11; k++) {
        const c = [0x7a3b12, 0xe6e6e6, 0x2b5fa8, 0x8a5a14, 0x3a7d3a][k % 5], h = .16 + (k % 3) * .04;
        mesh(new THREE.CylinderGeometry(.05, .05, h, 16), plain(c, {roughness: .2, metalness: .1}), -3.95 + k * .3, y + h / 2 + .02, -3.32);
        mesh(new THREE.CylinderGeometry(.025, .025, .04, 12), plain(0x111111), -3.95 + k * .3, y + h + .04, -3.32);
      }
    }
    // whiteboard with formulas, periodic table poster, safety signs
    box(2.2, 1.1, .03, canvasTex(512, 256, (g, w, h) => { g.fillStyle = "#f8f9fa"; g.fillRect(0, 0, w, h); g.strokeStyle = "#9aa"; g.lineWidth = 8; g.strokeRect(0, 0, w, h);
      g.fillStyle = "#1a3f8f"; g.font = "bold 34px Segoe Print, Comic Sans MS"; g.fillText("E = mc²", 30, 60); g.fillText("PV = nRT", 260, 60);
      g.fillStyle = "#b21f2d"; g.fillText("2H₂ + O₂ → 2H₂O", 30, 130); g.fillStyle = "#1d6b34"; g.fillText("pH = -log[H⁺]", 30, 200);
      g.strokeStyle = "#1a3f8f"; g.lineWidth = 3; g.beginPath(); for (let i = 0; i < 6; i++) { const a = i / 6 * Math.PI * 2; g.lineTo(400 + Math.cos(a) * 40, 175 + Math.sin(a) * 40); } g.closePath(); g.stroke(); }, true),
      .6, 2.2, -3.41);
    box(1.3, .8, .02, canvasTex(512, 300, (g, w, h) => { g.fillStyle = "#fdfdfd"; g.fillRect(0, 0, w, h); g.fillStyle = "#222"; g.font = "bold 22px Arial"; g.fillText("PERIODIC TABLE OF THE ELEMENTS", 70, 28);
      const cols = ["#ff8a80", "#ffd180", "#ccff90", "#80d8ff", "#b388ff", "#a7ffeb"];
      for (let r = 0; r < 7; r++) for (let c = 0; c < 18; c++) { if (r === 0 && c > 0 && c < 17) continue; if ((r === 1 || r === 2) && c > 1 && c < 12) continue;
        g.fillStyle = cols[(c + r) % 6]; g.fillRect(14 + c * 27, 44 + r * 34, 24, 30); } }, true), 3.4, 2.5, -3.41);
    box(.32, .28, .02, canvasTex(128, 112, (g) => { g.fillStyle = "#ffd400"; g.beginPath(); g.moveTo(64, 4); g.lineTo(124, 108); g.lineTo(4, 108); g.closePath(); g.fill();
      g.strokeStyle = "#111"; g.lineWidth = 6; g.stroke(); g.fillStyle = "#111"; g.font = "bold 64px Arial"; g.fillText("!", 52, 96); }, true), 1.95, 1.6, -3.41);
    box(.36, .24, .02, canvasTex(128, 84, (g) => { g.fillStyle = "#0a8a3a"; g.fillRect(0, 0, 128, 84); g.fillStyle = "#fff"; g.font = "bold 20px Arial"; g.fillText("EYE WASH", 14, 50); }, true), -4.92, 1.7, -1.2).rotation.y = Math.PI / 2;
    // stools
    for (const x of [-2.4, -.6]) { mesh(new THREE.CylinderGeometry(.18, .18, .05, 24), plain(0x23272c), x, .72, .25); mesh(new THREE.CylinderGeometry(.025, .025, .7, 12), handle, x, .36, .25); mesh(new THREE.CylinderGeometry(.2, .2, .02, 24), handle, x, .01, .25); }
    // ceiling light panels
    for (const z of [-2.2, .6]) box(2.6, .04, .55, glow(0xffffff, 1.6), -.5, 3.15, z, {shadow: false});
    sky(0xe2ecf7, 0x5a6168, .55); sun(0xffffff, 1.3, 4, 8, 6, 8); lamp(0xeaf3ff, 3.2, -.5, 2.9, -.8, 9);

    // the computer's screen: a graph that climbs (redrawn only when it changes)
    const graph = document.createElement("canvas"); graph.width = 320; graph.height = 184;
    const graphTex = new THREE.CanvasTexture(graph); graphTex.colorSpace = THREE.SRGBColorSpace;
    let drawn = -1;
    function drawGraph(p) {
      const q = Math.round(p * 60); if (q === drawn) return; drawn = q;
      const g = graph.getContext("2d"), w = 320, h = 184;
      g.fillStyle = "#0c1a2e"; g.fillRect(0, 0, w, h); g.strokeStyle = "rgba(120,170,230,.25)"; g.lineWidth = 1;
      for (let x = 20; x < w; x += 30) { g.beginPath(); g.moveTo(x, 10); g.lineTo(x, h - 20); g.stroke(); }
      for (let y = 20; y < h - 15; y += 30) { g.beginPath(); g.moveTo(10, y); g.lineTo(w - 10, y); g.stroke(); }
      g.strokeStyle = "#ffcf3f"; g.lineWidth = 5; g.beginPath();
      const n = Math.max(1, Math.round(q / 60 * 40));
      for (let k = 0; k <= n; k++) { const x = 16 + k * 7.2, y = h - 26 - Math.pow(k / 40, 2.4) * (h - 50) + Math.sin(k * 1.7) * 3; k ? g.lineTo(x, y) : g.moveTo(x, y); }
      g.stroke(); g.fillStyle = "#e8f1ff"; g.font = "bold 26px Arial"; g.fillText(Math.round(Math.pow(q / 60, 2.4) * 100) + "%", w - 86, 40);
      graphTex.needsUpdate = true;
    }
    drawGraph(0);
    mesh(new THREE.PlaneGeometry(.55, .32), new THREE.MeshBasicMaterial({map: graphTex}), .9, 1.25, -.733).castShadow = false;
    // a big flask of green liquid on the front bench: it bubbles, steams, glows (and can blow up)
    const FX = -1.25, FY = .97, FZ = -.45;
    const flask = new THREE.Group(); flask.position.set(FX, FY, FZ); root.add(flask);
    mesh(new THREE.SphereGeometry(.17, 32, 24), glass, 0, .17, 0, flask); mesh(new THREE.CylinderGeometry(.045, .05, .26, 20, 1, true), glass, 0, .44, 0, flask);
    const brew = new THREE.MeshStandardMaterial({color: 0x37d67a, emissive: 0x37d67a, emissiveIntensity: .3, roughness: .2});
    mesh(new THREE.SphereGeometry(.15, 32, 24, 0, Math.PI * 2, Math.PI * .35, Math.PI * .65), brew, 0, .17, 0, flask);
    mesh(new THREE.CircleGeometry(.134, 24), brew, 0, .17 + .068, 0, flask).rotation.x = -Math.PI / 2;
    const fizz = Array.from({length: 14}, (_, n) => mesh(new THREE.SphereGeometry(.012 + hash(n, 21) * .01, 8, 6), plain(0xd9ffe6, {emissive: 0x7dffb0, emissiveIntensity: .6}), 0, 0, 0, flask));
    const vapour = smoke(0, .6, 0, {parent: flask, color: 0x9dffc0, size: .35, rise: 1, spread: .4, speed: .35, n: 14});
    const brewLight = new THREE.PointLight(0x5dff9a, 0, 3, 1.6); brewLight.position.set(FX, FY + .3, FZ); root.add(brewLight);
    const scorch = mesh(new THREE.CircleGeometry(.3, 24), new THREE.MeshBasicMaterial({color: 0x0a0a0a, transparent: true, opacity: .8, depthWrite: false}), FX, FY + .006, FZ);
    scorch.rotation.x = -Math.PI / 2; scorch.visible = false;
    const blast = burst(FX, FY + .35, FZ, {size: 1.2, color: 0xffd090, smokeColor: 0x2e2e2e});
    // two electrodes with lightning jumping between them
    const E1 = V(-2.15, 1.32, -.5), E2 = V(-1.7, 1.32, -.5);
    for (const e of [E1, E2]) {
      mesh(new THREE.CylinderGeometry(.015, .015, .35, 10), handle, e.x, FY + .175, e.z); mesh(new THREE.SphereGeometry(.05, 20, 14), "brushed steel", e.x, e.y, e.z);
      mesh(new THREE.CylinderGeometry(.06, .07, .04, 20), dark, e.x, FY + .02, e.z);
    }
    const boltMat = new THREE.MeshBasicMaterial({color: 0xcfe8ff, transparent: true, blending: THREE.AdditiveBlending, depthWrite: false});
    const bolt = Array.from({length: 10}, () => { const m = mesh(new THREE.CylinderGeometry(.012, .012, 1, 6), boltMat, 0, 0, 0); m.castShadow = false; m.visible = false; return m; });
    const haloMat = new THREE.MeshBasicMaterial({color: 0x5f9fff, transparent: true, opacity: .25, blending: THREE.AdditiveBlending, depthWrite: false});
    const halo = bolt.map(() => { const m = mesh(new THREE.CylinderGeometry(.035, .035, 1, 8), haloMat, 0, 0, 0); m.castShadow = false; m.visible = false; return m; });
    const boltGlow = sprite(0x8fc4ff); boltGlow.position.lerpVectors(E1, E2, .5); boltGlow.visible = false;
    const boltLight = new THREE.PointLight(0x9fd0ff, 0, 4, 1.6); boltLight.position.copy(boltGlow.position); root.add(boltLight);

    const anchors = {person: V(0, 0, 0), view: [[4.4, 2.4, 5], [-1, 1.1, -1.5]], props: [V(-1.4, .97, -.6), V(.6, .97, -.6)], sticker: V(1.8, 1, -2.6), look: V(-.6, 1.25, -1.2)};
    return {anchors, background: new THREE.Color(0x1d242c), ...withMoments(anchors, {
      "bubbling": {shot: () => [[-.6, 1.6, 1.6], [-1.2, 1.15, -.45], [-.75, 1.5, 1.25], [-1.22, 1.2, -.45]], part: () => V(FX, FY + .75, FZ)},   // the flask alone, not half a person
      "boom": {shot: () => [[-.5, 2.1, 4.4], [-.6, 1.1, -.4], [-.55, 2.3, 5], [-.6, 1.1, -.4]], part: () => V(FX, FY + 1.1, FZ)},   // wide: the person and the flask side by side
      "screen": {shot: () => [[2, 1.6, 1.4], [.5, 1.2, -.5], [1.7, 1.5, 1], [.75, 1.25, -.65]], part: () => V(.9, 1.47, -.74)},
      "sparks": {run(st) {
          const seed = Math.floor(st.t * 24), on = st.on && st.u > .08 && hash(seed, 22) > .25;   // it crackles: not every frame
          bolt.forEach(m => m.visible = on); halo.forEach(m => m.visible = on); boltGlow.visible = on; boltLight.intensity = on ? 2 : 0;
          if (!on) return;
          let prev = E1.clone();
          bolt.forEach((m, n) => {
            const next = E1.clone().lerp(E2, (n + 1) / bolt.length);
            if (n < bolt.length - 1) next.add(V((hash(seed, n) - .5) * .04, (hash(seed, n + 20) - .5) * .12, (hash(seed, n + 40) - .5) * .08));
            m.position.lerpVectors(prev, next, .5); m.scale.y = prev.distanceTo(next);
            m.quaternion.setFromUnitVectors(V(0, 1, 0), next.clone().sub(prev).normalize()); prev = next;
            halo[n].position.copy(m.position); halo[n].quaternion.copy(m.quaternion); halo[n].scale.y = m.scale.y;
          });
          boltGlow.scale.setScalar(.22 + hash(seed, 60) * .1);
        },
        shot: () => [[-1.5, 1.55, 1.3], [-1.93, 1.3, -.5], [-1.6, 1.5, .95], [-1.93, 1.32, -.5]], part: () => V(-1.93, 1.55, -.5)},   // from the front, past the flask
    }, sts => {
      // the flask bubbles in its scene and up to the bang; after the bang it's gone, leaving a scorch mark
      const t = sts["boom"].t, bub = sts["bubbling"], b = sts["boom"], broke = b.past || (b.on && b.u > .27);
      const k = broke ? 0 : Math.max(bub.on ? smooth(.02, .15, bub.u) : 0, b.on ? smooth(0, .1, b.u) : 0);
      flask.visible = !broke; scorch.visible = broke;
      brewLight.intensity = 2.5 * k * (.8 + .2 * Math.sin(t * 17)); brew.emissiveIntensity = .3 + 1.2 * k; vapour.set(k, t);
      fizz.forEach((m, n) => { const life = (t * (.8 + hash(n, 23)) + hash(n, 24)) % 1; m.visible = k > 0;
        m.position.set((hash(n, 25) - .5) * .12 * (1 - life), .05 + life * .55, (hash(n, 26) - .5) * .12 * (1 - life)); });
      blast.set(b.on ? clamp((b.u - .25) / .55) : 0);
      drawGraph(sts["screen"].hold(.1, .85));
    })};
  },

  "inside body"({THREE, mesh, plain, sky, lamp, root, rnd, V, mats, hash, sprite, withMoments}) {
    const tunnel = mesh(new THREE.CylinderGeometry(4, 4, 40, 64, 40, true), mats.get("organ tissue", 6, 10), 0, 2, -10);
    tunnel.rotation.x = Math.PI / 2; tunnel.material.side = THREE.BackSide;
    const pos = tunnel.geometry.attributes.position;   // lumpy walls
    for (let i = 0; i < pos.count; i++) {
      const x = pos.getX(i), y = pos.getY(i), z = pos.getZ(i), k = 1 + .08 * Math.sin(y * 1.3 + Math.atan2(z, x) * 3) + .05 * Math.sin(y * 3.1);
      pos.setXYZ(i, x * k, y, z * k);
    }
    tunnel.geometry.computeVertexNormals();
    const cell = new THREE.TorusGeometry(.32, .16, 20, 40), red = new THREE.MeshPhysicalMaterial({color: 0xb3121f, roughness: .35, clearcoat: .6, sheen: .5, sheenColor: new THREE.Color(0xff6670)});
    const cells = [];
    for (let i = 0; i < 26; i++) {
      const c = mesh(cell, red, (rnd() - .5) * 5, 2 + (rnd() - .5) * 4, -2 - rnd() * 22);
      c.rotation.set(rnd() * 3, rnd() * 3, 0); c.scale.z = .55; cells.push([c, c.position.z, c.rotation.x]);
    }
    sky(0xffb0b0, 0x401018, .6); const glowA = lamp(0xffc6b8, 14, 1.5, 3.5, 2, 20); lamp(0xff7f7f, 10, -1, 1, -10, 25);

    // germs: green spiky balls that drift in
    const GERMS = [V(-1.3, 2.7, -3.2), V(1.2, 1.5, -4), V(.3, 3.1, -5.2), V(-.9, 1.3, -4.8), V(1.6, 2.6, -2.8)];
    const germMat = plain(0x5fc23a, {roughness: .45}), spikeMat = plain(0xa6e36a, {roughness: .4});
    const germs = GERMS.map((at, n) => {
      const g = new THREE.Group(); root.add(g); g.visible = false;
      mesh(new THREE.IcosahedronGeometry(.22, 2), germMat, 0, 0, 0, g);
      for (let k = 0; k < 18; k++) {
        const d = V(hash(n * 20 + k, 27) - .5, hash(n * 20 + k, 28) - .5, hash(n * 20 + k, 29) - .5).normalize();
        mesh(new THREE.ConeGeometry(.035, .16, 6), spikeMat, d.x * .26, d.y * .26, d.z * .26, g).quaternion.setFromUnitVectors(V(0, 1, 0), d);
        mesh(new THREE.SphereGeometry(.035, 8, 6), spikeMat, d.x * .35, d.y * .35, d.z * .35, g);
      }
      return {g, at, from: V(at.x * 2, at.y + (hash(n, 30) - .5) * 2, -18)};
    });
    // white blood cells: lumpy white blobs that come from behind the camera and swallow the germs
    const blob = new THREE.IcosahedronGeometry(.42, 3), bp = blob.attributes.position;
    for (let i = 0; i < bp.count; i++) {
      const x = bp.getX(i), y = bp.getY(i), z = bp.getZ(i), k = 1 + .08 * Math.sin(x * 17) * Math.sin(y * 13 + z * 11);
      bp.setXYZ(i, x * k, y * k, z * k);
    }
    blob.computeVertexNormals();
    const whiteMat = new THREE.MeshPhysicalMaterial({color: 0xf4f1ea, roughness: .55, sheen: .6, sheenColor: new THREE.Color(0xffffff), clearcoat: .3});
    const guards = GERMS.map((at, n) => { const m = mesh(blob, whiteMat, 0, 0, 0); m.visible = false; return {m, from: V(at.x * 1.6 + (n % 2 ? .8 : -.8), at.y + .4, 5.5)}; });
    // a nerve along the wall, with signals running down it
    const nerve = new THREE.CatmullRomCurve3([V(-2.9, .6, 4), V(-3.1, 1.4, 0), V(-2.8, 2.6, -4), V(-3.2, 3.1, -9), V(-2.7, 2.2, -14), V(-3, 1.2, -20)]);
    const nerveMat = new THREE.MeshStandardMaterial({color: 0xe8d9a0, emissive: 0xffe08a, emissiveIntensity: .15, roughness: .5});
    mesh(new THREE.TubeGeometry(nerve, 120, .06, 10), nerveMat);
    const pulses = Array.from({length: 5}, () => { const s = sprite(0xfff0a0); s.visible = false; return s; });

    const anchors = {person: V(0, 2, 0), view: [[1.3, 2.1, 4.4], [0, 1.9, -5]], props: [V(1.2, 2.2, -1)], sticker: V(0, 2, -3), look: V(0, 2, -2)};
    // how far the blood has rushed by time t: slow all the time, fast in "blood flow" scenes
    const rushed = (S, t) => S.reduce((d, s) => d + ((s.moments || []).includes("blood flow") ? clamp(t - s.start, 0, s.end - s.start) : 0), 0);
    const views = [[[1.3, 2.1, 4.4], [0, 1.9, -5], [.8, 2.1, .5], [0, 2, -9]],            // with the flow
                   [[2, .9, 2], [-1, 2.8, -6], [1.9, 1.3, -.5], [-.8, 2.6, -8]],          // low along the wall
                   [[-.8, 2.8, 1.5], [.3, 1.8, -8], [-.4, 2.4, -4], [.2, 1.9, -14]],      // flying down the vessel
                   [[-2, 2.2, 1], [1.6, 2.1, -6], [-1.5, 3.1, -1], [1.2, 1.8, -8]],       // across it
                   [[.6, 3, -2], [0, 1.9, -12], [1, 3.1, 3.5], [0, 1.9, -7]]];            // drawing back
    // a cell that comes close to the camera shrinks away, so it never fills the picture
    const near = eye => { for (const [c] of cells) { const k = Math.max(1e-4, smooth(.7, 1.9, c.position.distanceTo(eye))); c.scale.set(k, k, .55 * k); } };
    return {anchors, views, near, background: new THREE.Color(0x2a070c), fog: new THREE.Fog(0x4a0f17, 6, 26), ...withMoments(anchors, {
      "blood flow": {},
      "heartbeat": {run(st) {
        const k = st.pulse(), ph = st.t % .9, beat = Math.exp(-Math.pow(ph / .07, 2)) + .7 * Math.exp(-Math.pow((ph - .26) / .07, 2));
        const sc = 1 + .1 * beat * k; tunnel.scale.set(sc, 1, sc); glowA.intensity = 14 * (1 + .6 * beat * k);
      },
        shot: () => [[1.2, 2.8, 4.2], [0, 2, -6], [1.8, 3.2, 6], [0, 2, -6]]},   // back down the vessel, so the walls show
      "germs": {shot: () => [[1.4, 2.2, 4.6], [0, 2, -6], [1.1, 2.1, 3.8], [0, 2.1, -5]], part: () => germs[0].g.position.clone().add(V(0, .55, 0))},
      "defenders": {shot: () => [[1.8, 2.4, 4.8], [0, 2, -3], [1.4, 2.2, 4.2], [0, 2.1, -3.6]], part: () => guards[0].m.position.clone().add(V(0, .65, 0))},
      "signal": {run(st) {
          const k = st.pulse(); nerveMat.emissiveIntensity = .15 + .6 * k;
          pulses.forEach((s, n) => { s.visible = k > 0; s.position.copy(nerve.getPoint(1 - ((st.t * .45 + n / 5) % 1))); s.scale.setScalar(.55 * k); });
        },
        shot: () => [[.6, 2, 3.6], [-2.6, 2.2, -4], [.2, 2, 3.2], [-2.7, 2.3, -5]], part: () => nerve.getPoint(.25).add(V(.3, .3, 0))},
    }, (sts, {t, scenes: S}) => {
      const d = .5 * t + 3.5 * rushed(S, t);
      for (const [c, z0, rx] of cells) { c.position.z = -24 + ((z0 + 24 + d) % 28 + 28) % 28; c.rotation.x = rx + d * .4; }
      // germs come in (or are already there when the defenders arrive); each is swallowed in turn
      const G = sts["germs"], D = sts["defenders"], come = G.on ? smooth(0, .75, G.u) : 1;
      germs.forEach(({g, at, from}, n) => {
        const eaten = D.on ? smooth(.5 + n * .07, .62 + n * .07, D.u) : D.past ? 1 : 0;
        g.visible = (G.on || G.past || D.on) && eaten < 1;
        g.position.lerpVectors(from, at, come).add(V(Math.sin(t * .8 + n) * .08, Math.cos(t * .7 + n * 2) * .08, 0));
        g.rotation.set(t * .4 + n, t * .3, 0); g.scale.setScalar(Math.max(1e-4, 1 - eaten));
      });
      guards.forEach(({m, from}, n) => {
        m.visible = D.on; if (!D.on) return;
        m.position.lerpVectors(from, germs[n].g.position, smooth(.03, .5 + n * .07, D.u));
        m.scale.setScalar(1 + .05 * Math.sin(t * 3 + n)); m.rotation.y = t * .3;
      });
    })};
  },

  underwater({THREE, mesh, box, plain, glow, sky, sun, scatter, root, rnd, V, mats, canvasTex, hash, sprite, skyGradient, along, withMoments}) {
    const floor = mesh(new THREE.PlaneGeometry(70, 70, 80, 80), mats.get("sand", 24, 24), 0, 0, -12); floor.rotation.x = -Math.PI / 2;
    const p = floor.geometry.attributes.position;
    for (let i = 0; i < p.count; i++) p.setZ(i, Math.sin(p.getX(i) * .4) * .25 + Math.cos(p.getY(i) * .3) * .3 + Math.max(0, -p.getY(i) - 18) * .15);
    floor.geometry.computeVertexNormals();
    // dancing light on the sand (caustics), from a light shining through the surface
    const caustic = canvasTex(512, 512, (g, w) => { g.fillStyle = "#000"; g.fillRect(0, 0, w, w); g.strokeStyle = "rgba(255,255,255,.9)";
      const pts = []; for (let i = 0; i < 90; i++) pts.push([rnd() * w, rnd() * w]);
      for (let y = 0; y < w; y += 3) for (let x = 0; x < w; x += 3) { let d1 = 1e9, d2 = 1e9;
        for (const [px, py] of pts) { let dx = Math.abs(px - x), dy = Math.abs(py - y); dx = Math.min(dx, w - dx); dy = Math.min(dy, w - dy); const d = dx * dx + dy * dy; if (d < d1) { d2 = d1; d1 = d; } else if (d < d2) d2 = d; }
        const e = Math.sqrt(d2) - Math.sqrt(d1); if (e < 4) { g.fillStyle = `rgba(255,255,255,${1 - e / 4})`; g.fillRect(x, y, 3, 3); } } });
    caustic.wrapS = caustic.wrapT = THREE.RepeatWrapping; caustic.repeat.set(4, 4);
    const spot = new THREE.SpotLight(0xbff4ff, 60, 40, .7, .4, 1.2); spot.position.set(0, 18, -4); spot.target.position.set(0, 0, -5);
    spot.map = caustic; spot.castShadow = true; spot.shadow.mapSize.set(1024, 1024); root.add(spot, spot.target);
    // the water surface far above, bright
    const surf = mesh(new THREE.PlaneGeometry(120, 120, 1, 1), new THREE.MeshBasicMaterial({color: 0x9fe8ff, side: THREE.DoubleSide, transparent: true, opacity: .55}), 0, 16, -10);
    surf.rotation.x = Math.PI / 2; surf.castShadow = false;
    // rocks
    for (let i = 0; i < 14; i++) { const r = mesh(rockGeo(THREE, .4 + rnd() * 1.1, 1), mats.get("rock", 1, 1), (rnd() - .5) * 20, .2, -2 - rnd() * 16); r.scale.y = .6; r.rotation.y = rnd() * 6; }
    // kelp forest: ribbons that sway, in greens and browns
    const kelpCols = [0x3f7d2a, 0x5a7d22, 0x6b5a1f, 0x2f6a3a];
    for (let i = 0; i < 55; i++) {
      const h = 2.5 + rnd() * 6, k = mesh(new THREE.PlaneGeometry(.22 + rnd() * .15, h, 1, 16), plain(kelpCols[i % 4], {side: THREE.DoubleSide, roughness: .55}),
                                          (rnd() < .5 ? -1 : 1) * (2.5 + rnd() * 9), h / 2, -4 - rnd() * 14);
      const q = k.geometry.attributes.position; for (let j = 0; j < q.count; j++) q.setX(j, q.getX(j) + Math.sin(q.getY(j) * 1.3 + i) * .3);
      k.rotation.y = rnd() * 3;
    }
    // corals: branching, brain coral, sea fans, tube sponges, anemones
    const coralCols = [0xff6f61, 0xffb347, 0xb85cff, 0xff4f8b, 0x4fd1c5];
    function branch(x, y, z, len, r, depth, col, dir) {
      const end = dir.clone().multiplyScalar(len).add(new THREE.Vector3(x, y, z));
      const c = mesh(new THREE.CylinderGeometry(r * .7, r, len, 8), plain(col, {roughness: .7}), (x + end.x) / 2, (y + end.y) / 2, (z + end.z) / 2);
      c.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), dir.clone().normalize());
      if (depth > 0) for (let k = 0; k < 2; k++) branch(end.x, end.y, end.z, len * .72, r * .7, depth - 1, col,
        dir.clone().add(new THREE.Vector3((rnd() - .5) * 1.2, .3, (rnd() - .5) * 1.2)).normalize());
    }
    for (let i = 0; i < 9; i++) branch((rnd() - .5) * 12, 0, -1.5 - rnd() * 10, .35, .06, 3, coralCols[i % 5], new THREE.Vector3(0, 1, 0));
    for (let i = 0; i < 6; i++) { const b = mesh(brainGeo(THREE, .35 + rnd() * .3, i + 3), mats.get("organ tissue", 2, 2), (rnd() - .5) * 12, 0, -1.5 - rnd() * 10);
      b.material.color = new THREE.Color([0xe8b04a, 0xd98a5a, 0xc6a3e0][i % 3]); }
    const fanTex = canvasTex(256, 256, (g) => { g.strokeStyle = "#c65bd8"; g.lineWidth = 3;
      for (let i = 0; i < 40; i++) { g.beginPath(); g.moveTo(128, 256); let x = 128, y = 256; const a = -Math.PI / 2 + (i / 40 - .5) * 2.4;
        for (let s = 0; s < 12; s++) { x += Math.cos(a + (rnd() - .5) * .5) * 11; y += Math.sin(a) * 11; g.lineTo(x, y); } g.stroke(); }
      g.lineWidth = 1.2; for (let i = 0; i < 300; i++) { const x = rnd() * 256, y = rnd() * 220; g.beginPath(); g.moveTo(x, y); g.lineTo(x + 12, y + 6); g.stroke(); } });
    for (let i = 0; i < 5; i++) { const f = mesh(new THREE.PlaneGeometry(1.4, 1.4), new THREE.MeshStandardMaterial({map: fanTex, alphaTest: .2, transparent: true, side: THREE.DoubleSide, roughness: .8}), (rnd() - .5) * 14, .7, -3 - rnd() * 9); f.rotation.y = rnd() * 3; }
    for (let i = 0; i < 7; i++) for (let k = 0; k < 4; k++) { const h = .3 + rnd() * .5;
      mesh(spongeGeo(THREE, h, i * 4 + k), plain([0xffd23f, 0xff7a3d, 0x9a6bff][i % 3], {side: THREE.DoubleSide, roughness: .85}), (i % 2 ? 3.5 : -4) + (rnd() - .5) * 2.5 + k * .15, 0, -2.5 - i * 1.3); }
    for (let i = 0; i < 6; i++) { const a = new THREE.Group(); a.position.set((rnd() - .5) * 10, 0, -1 - rnd() * 8); root.add(a);
      for (let k = 0; k < 14; k++) { const t = mesh(new THREE.ConeGeometry(.025, .3, 6), plain(0xff8fb8, {roughness: .6}), Math.cos(k) * .06, .15, Math.sin(k) * .06, a); t.rotation.set(Math.cos(k * 2) * .6, 0, Math.sin(k * 2) * .6); } }
    // starfish and shells on the sand
    const star = new THREE.Shape(); for (let i = 0; i < 10; i++) { const a = i / 10 * Math.PI * 2, r = i % 2 ? .07 : .2; i ? star.lineTo(Math.cos(a) * r, Math.sin(a) * r) : star.moveTo(r, 0); }
    const starGeo = new THREE.ExtrudeGeometry(star, {depth: .03, bevelEnabled: true, bevelThickness: .02, bevelSize: .02, bevelSegments: 3});
    for (let i = 0; i < 6; i++) { const s = mesh(starGeo, plain([0xff7a3d, 0xe8456b, 0xffb347][i % 3], {roughness: .7}), (rnd() - .5) * 8, .08, -.5 - rnd() * 6); s.rotation.x = -Math.PI / 2; s.rotation.z = rnd() * 6; }
    for (let i = 0; i < 10; i++) { const s = mesh(new THREE.SphereGeometry(.08, 16, 10, 0, Math.PI * 2, 0, Math.PI / 2), plain(0xf3e3cf, {roughness: .4}), (rnd() - .5) * 9, .02, -.5 - rnd() * 7); s.scale.set(1, .5, 1.3); s.rotation.y = rnd() * 6; }
    // part of a sunken wooden ship, a barrel and an anchor
    const wreck = new THREE.Group(); wreck.position.set(-4.5, .3, -8); wreck.rotation.set(.12, .7, .35); root.add(wreck);
    const oldWood = mats.get("wood planks", 1, 1); oldWood.color = new THREE.Color(0x7d8a72);
    for (let k = 0; k < 7; k++) box(4.2, .14, .28, oldWood, 0, k * .3, -Math.sin(k / 6 * Math.PI) * .5, {tile: 1.5, parent: wreck});
    box(.18, 3.2, .18, oldWood, .6, 2, -.2, {parent: wreck}).rotation.z = .5;
    const barrel = mesh(new THREE.CylinderGeometry(.32, .32, .8, 24), mats.get("raw wood", 2, 1), -1.8, .32, -5.2); barrel.rotation.z = Math.PI / 2; barrel.rotation.y = .5;
    for (const dx of [-.25, .25]) { const hoop = mesh(new THREE.TorusGeometry(.33, .025, 8, 32), mats.get("rusty metal", 1, 1), -1.8 + dx * Math.cos(.5), .32, -5.2 - dx * Math.sin(.5)); hoop.rotation.y = Math.PI / 2 + .5; }
    const anc = new THREE.Group(); anc.position.set(2.6, .15, -4.2); anc.rotation.set(-Math.PI / 2 + .1, 0, .6); root.add(anc);
    const rust = mats.get("rusty metal", 1, 1);
    box(.1, 1.3, .1, rust, 0, 0, 0, {parent: anc}); mesh(new THREE.TorusGeometry(.45, .06, 10, 32, Math.PI), rust, 0, -.55, 0, anc).rotation.z = Math.PI;
    mesh(new THREE.TorusGeometry(.12, .035, 8, 20), rust, 0, .75, 0, anc); box(.6, .08, .08, rust, 0, .45, 0, {parent: anc});
    // schools of fish (instanced bodies and tails share the same placements)
    const bodyGeo = new THREE.SphereGeometry(.12, 16, 10); bodyGeo.scale(1.6, .8, .45);
    const tailGeo = new THREE.ConeGeometry(.08, .14, 4); tailGeo.rotateZ(Math.PI / 2); tailGeo.translate(-.24, 0, 0); tailGeo.scale(1, 1, .3);
    const fish = [];
    for (const [cx, cy, cz, col, n, s] of [[2.5, 2.4, -4, 0xffd23f, 30, 1], [-3, 3.2, -7, 0x4aa3ff, 40, .8], [4, 4.5, -10, 0xff7a3d, 24, 1.3], [-1, 1.4, -2.5, 0xf2f2f2, 14, .7]])
      for (let i = 0; i < n; i++) fish.push([cx + (rnd() - .5) * 2.4, cy + (rnd() - .5) * 1.2, cz + (rnd() - .5) * 2.4, .4 + (rnd() - .5) * .3, s * (.8 + rnd() * .4), col]);
    const place = i => fish[i];
    const schools = [scatter(bodyGeo, plain(0xffffff, {roughness: .3, metalness: .2}), fish.length, place),
                     scatter(tailGeo, plain(0xffffff, {roughness: .4}), fish.length, place)];
    schools.forEach(m => m.frustumCulled = false);
    // rising bubbles
    scatter(new THREE.SphereGeometry(.035, 10, 8), new THREE.MeshPhysicalMaterial({color: 0xffffff, transmission: .9, roughness: 0, thickness: .02}), 160,
            i => { const col = i % 8; return [-2 + col * .9 + (rnd() - .5) * .3, rnd() * 9, -3.5 - (col % 3) * 2, 0, .5 + rnd(), null]; });
    const shafts = [];
    for (let i = 0; i < 6; i++) {   // light shafts
      const s = mesh(new THREE.ConeGeometry(1.4, 22, 24, 1, true), new THREE.MeshBasicMaterial({color: 0x9fe3ff, transparent: true, opacity: .07, side: THREE.DoubleSide, depthWrite: false, blending: THREE.AdditiveBlending}),
                     (rnd() - .5) * 16, 10, -4 - rnd() * 12);
      s.rotation.z = .2; s.castShadow = false; shafts.push(s);
    }
    const hemi = sky(0x7fd3ff, 0x0a3550, .9), sunL = sun(0xbff0ff, 1.2, 3, 20, 4, 14);
    const bg = skyGradient("#3fa7d6", "#0a3550"), fog = new THREE.Fog(0x0e4a6b, 5, 30);

    // a school of fish circling in front of the camera
    const school = [bodyGeo, tailGeo].map(g => { const m = new THREE.InstancedMesh(g, plain(0x3fd9c0, {roughness: .3, metalness: .4}), 40);   // teal: not like the fish already there
      m.frustumCulled = false; m.castShadow = true; m.visible = false; root.add(m); return m; });
    const M4 = new THREE.Matrix4(), Q = new THREE.Quaternion(), P3 = V(0, 0, 0), S3 = V(1, 1, 1), UP = V(0, 1, 0);
    // a shark (head +x): body, white belly, fins, a tail that sways
    const shark = new THREE.Group(); root.add(shark); shark.visible = false;
    const sharkSkin = plain(0x6f8797, {roughness: .45});
    mesh(new THREE.SphereGeometry(1, 40, 24), sharkSkin, 0, 0, 0, shark).scale.set(2.1, .46, .5);
    mesh(new THREE.SphereGeometry(1, 40, 24), plain(0xe9eef0, {roughness: .5}), .1, -.12, 0, shark).scale.set(1.9, .34, .44);
    const fin = (w, h, x, y, z, rz, rx = 0, parent = shark) => { const f = mesh(new THREE.ConeGeometry(w, h, 4), sharkSkin, x, y, z, parent); f.scale.z = .18; f.rotation.set(rx, 0, rz); return f; };
    fin(.32, .8, .1, .62, 0, -.35);                                            // dorsal
    for (const sd of [-1, 1]) fin(.16, .65, .55, -.22, sd * .45, -.3, sd * (Math.PI / 2 + .6));   // pectorals
    for (const sd of [-1, 1]) mesh(new THREE.SphereGeometry(.045, 12, 8), plain(0x0a0a0a, {roughness: .2}), 1.62, .1, sd * .28, shark);
    const tailFin = new THREE.Group(); tailFin.position.x = -1.95; shark.add(tailFin);
    fin(.22, .9, -.25, .38, 0, .75, 0, tailFin); fin(.18, .6, -.18, -.25, 0, Math.PI - .8, 0, tailFin);
    // bubbles from a crack in the seabed
    const bubbleMat = new THREE.MeshPhysicalMaterial({color: 0xffffff, transmission: .9, roughness: 0, thickness: .02});
    const breath = Array.from({length: 24}, (_, n) => { const b = mesh(new THREE.SphereGeometry(.03 + hash(n, 35) * .03, 12, 8), bubbleMat, 0, 0, 0); b.castShadow = false; b.visible = false; return b; });
    // a diver's torch beside the camera, for the deep
    const torch = new THREE.SpotLight(0xfff2d8, 0, 14, .45, .5, 1.5); torch.position.set(0, 2.2, .7);   // ahead of the face: on top of it, it lit the breath bubbles white torch.target.position.set(0, 1.6, -6); root.add(torch, torch.target);
    // a yellow submarine with lit windows and a headlight (scaled to nothing when away: it carries lights)
    const sub = new THREE.Group(); root.add(sub); sub.scale.setScalar(1e-4);
    const yellow = plain(0xf2c12e, {roughness: .4, metalness: .3});
    mesh(new THREE.CapsuleGeometry(.75, 2.6, 10, 24), yellow, 0, 0, 0, sub).rotation.z = Math.PI / 2;
    box(1, .75, .55, yellow, .2, .85, 0, {parent: sub}); mesh(new THREE.CylinderGeometry(.04, .04, .6, 8), "brushed steel", .4, 1.45, 0, sub);
    for (const x of [-.8, 0, .8]) mesh(new THREE.CylinderGeometry(.17, .17, .05, 20), glow(0xffe9a8, 1.2), x, .05, .74, sub).rotation.x = Math.PI / 2;
    const prop = new THREE.Group(); prop.position.x = -2.15; sub.add(prop);
    for (let n = 0; n < 3; n++) box(.04, .6, .14, "brushed steel", 0, 0, 0, {parent: prop}).rotation.x = n * 2.09;
    const subLamp = new THREE.SpotLight(0xfff4d6, 0, 16, .4, .5, 1.4); subLamp.position.set(2.1, 0, 0); subLamp.target.position.set(8, -1, 0); sub.add(subLamp, subLamp.target);
    sprite(0xfff4d6, {parent: sub}).position.set(2.15, 0, 0);

    const anchors = {person: V(0, 1, 0), view: [[3, 1.8, 5.5], [0, 1.2, -4]], props: [V(1.4, .3, -1)], sticker: V(-2.4, 1, -3.5), look: V(0, 1.4, -2)};
    const views = [[[3, 1.8, 5.5], [0, 1.2, -4], [2, 1.6, 2.5], [-.5, 1.2, -6]],          // over the reef
                   [[-1.2, 1.9, -1], [-4.5, 1, -8], [-2.6, 1.5, -2.6], [-4.6, .9, -8]],   // the wreck
                   [[.2, 2, .6], [2.5, 2.3, -4], [1.1, 2.3, .2], [2.4, 2.5, -4.6]],       // a school of fish
                   [[1.2, .7, 2], [-1, .4, -4], [-.8, .65, .8], [-1, .5, -5]],            // low over the corals
                   [[0, .8, 1], [0, 4, -9], [0, 1.4, 0], [0, 8, -13]]];                   // up to the light
    return {anchors, views, background: bg.tex, fog, ...withMoments(anchors, {
      "go deep": {run(st) {   // the light fades to almost black; the head torch comes on
        const k = st.hold(.05, .85);
        bg.set(along([0x3fa7d6, 0x06121f], k), along([0x0a3550, 0x01040a], k)); fog.color.copy(along([0x0e4a6b, 0x020a14], k)); fog.far = 30 - 14 * k;
        hemi.intensity = .9 * (1 - .85 * k); sunL.intensity = 1.2 * (1 - .9 * k); spot.intensity = 60 * (1 - .93 * k);
        surf.material.opacity = .55 * (1 - k); shafts.forEach(m => m.material.opacity = .07 * (1 - k)); torch.intensity = 40 * smooth(.3, .7, k);
        st.dim(1 - .85 * k);
      }},
      "fish": {shot: () => [[3.2, 3.4, 5.2], [0, 1.5, -.6], [2.6, 3, 4.4], [0, 1.6, -.6]], run(st) {
        const k = st.pulse(.02, .2); school.forEach(m => m.visible = k > 0);
        if (k <= 0) return;
        for (let n = 0; n < 40; n++) {
          const a = st.t * .55 + n / 40 * Math.PI * 2.6 + hash(n, 31) * .4, r = 1.7 + hash(n, 32) * .9;
          P3.set(Math.cos(a) * r, 1.9 + (hash(n, 33) - .5) * 1.2 + Math.sin(st.t + n) * .1, -.6 + Math.sin(a) * r * .8);
          Q.setFromAxisAngle(UP, Math.atan2(-.8 * Math.cos(a), -Math.sin(a))); S3.setScalar(k * (.8 + hash(n, 34) * .4));
          M4.compose(P3, Q, S3); school.forEach(m => m.setMatrixAt(n, M4));
        }
        school.forEach(m => m.instanceMatrix.needsUpdate = true);
      }},
      "shark": {run(st) {   // swims past, left to right
          shark.visible = st.on; if (!st.on) return;
          const a = -2.6 + 2.1 * st.u, r = 3.8;
          shark.position.set(Math.cos(a) * r, 1.35 + Math.sin(st.t * .8) * .15, -3.2 + Math.sin(a) * r * .7);   // below the yellow school
          shark.rotation.set(0, Math.atan2(-Math.cos(a) * .7, -Math.sin(a)), Math.sin(st.t * 1.3) * .04);
          tailFin.rotation.y = Math.sin(st.t * 5) * .4;
        },
        shot: () => [[3, 1.7, 5], [0, 1.6, -3.5], [2.6, 1.7, 4.4], shark.position.clone().lerp(V(0, 1.6, -1), .5).toArray()],
        part: () => shark.position.clone().add(V(0, 1.1, 0))},
      "bubbles": {run(st) {
          const on = st.pulse() > 0, head = V(.3, .1, -1.6);
          breath.forEach((b, n) => { b.visible = on; if (!on) return; const life = (st.t * .5 + hash(n, 36)) % 1;
            b.position.copy(head).add(V(Math.sin(life * 12 + n) * .18 * life, life * 3.2, Math.cos(life * 9 + n) * .18 * life)); });
        },
        shot: () => [[1.4, .9, 2.2], [.1, 1, -2], [1, 1.3, 1.4], [.2, 1.9, -2]], part: () => V(.3, 2.9, -1.6)},
      "submarine": {run(st) {
          sub.scale.setScalar(st.on ? 1 : 1e-4); subLamp.intensity = st.on ? 30 : 0;
          if (!st.on) return;
          sub.position.lerpVectors(V(-10, 3.4, -6), V(10, 2.8, -5), st.u); prop.rotation.x = st.t * 12;
        },
        shot: () => [[3.5, 2, 7], [0, 2.4, -5], [3, 2, 6.2], sub.position.clone().lerp(V(0, 1.6, -2), .15).toArray()],
        part: () => sub.position.clone().add(V(0, 1.9, 0))},
    }, (_sts, {t}) => {   // every school swims its own round
      let n = 0;
      for (const [count, way, at] of [[30, 1, 0], [40, -1, 2], [24, 1, 4], [14, -1, 1]]) {
        const a = at + way * t * .22, dx = Math.cos(a) * 1.3, dz = Math.sin(a) * 1.3;
        Q.setFromAxisAngle(UP, Math.atan2(-way * Math.cos(a), -way * Math.sin(a)));
        for (let k = 0; k < count; k++, n++) {
          const [x, y, z, , s] = fish[n];
          P3.set(x + dx, y + Math.sin(t * .9 + n) * .06, z + dz); S3.setScalar(s); M4.compose(P3, Q, S3);
          schools.forEach(m => m.setMatrixAt(n, M4));
        }
      }
      schools.forEach(m => m.instanceMatrix.needsUpdate = true);
    })};
  },
  classroom({THREE, root, box, mesh, plain, glow, sky, sun, lamp, V, mats, canvasTex, gradient, hash, withMoments, someone}) {
    const floor = mats.get("wood planks", 1, 1); floor.color = new THREE.Color(0xd9c4a3);
    box(10, .1, 9, floor, 0, -.05, 0, {tile: 2});
    const wall = mats.get("painted wall", 1, 1); wall.color = new THREE.Color(0xf1e6c8);
    box(10, 3.2, .15, wall, 0, 1.6, -4.3, {tile: 2});
    // the left wall with three windows (daylight in them)
    box(.15, 1, 9, wall, -5, .5, 0, {tile: 2}); box(.15, .6, 9, wall, -5, 2.9, 0, {tile: 2});
    for (const z of [-4.1, -1.4, 1.3, 4.1]) box(.15, 1.6, z === -4.1 || z === 4.1 ? .5 : 1, wall, -5, 1.8, z, {tile: 2});
    const pane = new THREE.MeshBasicMaterial({map: gradient("#8ec3ef", "#e6f1fa")});
    for (const z of [-2.75, 0, 2.75]) { box(.04, 1.6, 1.7, pane, -5.02, 1.8, z, {shadow: false}); box(.06, .05, 1.7, plain(0xffffff), -4.95, 1.8, z); box(.06, 1.6, .05, plain(0xffffff), -4.95, 1.8, z); }
    box(.25, .06, 9, plain(0xffffff), -4.85, 1, 0);   // window sill
    // the chalkboard: the "board" moment writes on it, chalk stroke by chalk stroke
    box(4.4, 1.5, .08, plain(0x6b4a2b), 0, 1.75, -4.18);
    const chalkC = document.createElement("canvas"); chalkC.width = 1024; chalkC.height = 512;
    const full = document.createElement("canvas"); full.width = 1024; full.height = 512;
    const fg = full.getContext("2d");
    fg.strokeStyle = fg.fillStyle = "rgba(245,245,235,.92)"; fg.lineWidth = 5; fg.font = "bold 74px 'Comic Sans MS', 'Segoe Print', cursive";
    // in the middle of the board: a 9:16 shot shows about 3 of its 4.2 metres
    fg.fillText("Today:", 150, 110); fg.fillText("E = mc²", 170, 230); fg.fillText("a² + b² = c²", 170, 350);
    fg.beginPath(); fg.moveTo(690, 430); fg.lineTo(910, 430); fg.lineTo(690, 190); fg.closePath(); fg.stroke();   // a right triangle
    fg.font = "bold 50px 'Comic Sans MS', cursive"; fg.fillText("a", 650, 320); fg.fillText("b", 790, 490); fg.fillText("c", 810, 300);
    const cg = chalkC.getContext("2d"), boardTex = new THREE.CanvasTexture(chalkC); boardTex.colorSpace = THREE.SRGBColorSpace;
    let shown = -1;
    const write = k => {   // the board shows the writing up to k (0..1), left to right
      const n = Math.round(k * 60); if (n === shown) return; shown = n;
      cg.fillStyle = "#2f4a3a"; cg.fillRect(0, 0, 1024, 512);
      for (let i = 0; i < 300; i++) { cg.fillStyle = `rgba(255,255,255,${.015 + hash(i, 50) * .03})`; cg.fillRect(hash(i, 51) * 1024, hash(i, 52) * 512, 30 + hash(i, 53) * 90, 6 + hash(i, 54) * 20); }   // old smudges
      if (n) cg.drawImage(full, 0, 0, 1024 * n / 60, 512, 0, 0, 1024 * n / 60, 512);
      boardTex.needsUpdate = true;
    };
    write(0);
    // a plane, not a box: box() tiles textures by the metre, which squeezed the writing into the left quarter
    const slate = mesh(new THREE.PlaneGeometry(4.2, 1.32), new THREE.MeshStandardMaterial({map: boardTex, roughness: .95}), 0, 1.75, -4.13); slate.castShadow = false;
    box(4.2, .05, .1, plain(0x6b4a2b), 0, 1.0, -4.08);   // chalk ledge
    box(.12, .03, .03, plain(0xffffff), .8, 1.04, -4.06);
    // a wall clock (its hands race in the "clock" moment) and a school bell
    const face = canvasTex(256, 256, (g) => { g.fillStyle = "#fff"; g.beginPath(); g.arc(128, 128, 124, 0, 7); g.fill(); g.fillStyle = "#222";
      for (let h = 0; h < 12; h++) { const a = h / 12 * Math.PI * 2; g.fillRect(128 + Math.sin(a) * 100 - 4, 128 - Math.cos(a) * 100 - 10, 8, 20); } });
    mesh(new THREE.CylinderGeometry(.3, .3, .05, 40), plain(0x222222), 2.9, 2.55, -4.2).rotation.x = Math.PI / 2;
    mesh(new THREE.CircleGeometry(.27, 40), new THREE.MeshStandardMaterial({map: face, roughness: .5}), 2.9, 2.55, -4.17);
    const hand = (len, w) => { const g = new THREE.Group(); g.position.set(2.9, 2.55, -4.15); root.add(g); box(w, len, .01, plain(0x111111), 0, len / 2 - .03, 0, {parent: g, shadow: false}); return g; };
    const hourH = hand(.15, .025), minH = hand(.23, .015);
    const bell = new THREE.Group(); bell.position.set(-2.9, 2.6, -4.15); root.add(bell);
    mesh(new THREE.SphereGeometry(.16, 24, 12, 0, Math.PI * 2, 0, Math.PI / 2), plain(0xc8282a, {metalness: .6, roughness: .3}), 0, 0, .08, bell).rotation.x = Math.PI / 2;
    mesh(new THREE.SphereGeometry(.035, 12, 8), "brushed steel", 0, 0, .2, bell);
    const rings = [0, 1, 2].map(() => { const r = mesh(new THREE.TorusGeometry(.22, .01, 8, 40), new THREE.MeshBasicMaterial({color: 0xffffff, transparent: true, opacity: 0, depthWrite: false}), -2.9, 2.6, -4.05); r.castShadow = false; return r; });
    // the teacher's desk with books and an apple, ceiling lights
    box(1.6, .06, .8, "raw wood", -2.7, .76, -3.1, {tile: .8}); box(1.5, .7, .05, "raw wood", -2.7, .38, -2.75, {tile: .8});
    for (const [x, c] of [[-3.2, 0xb8322e], [-3.05, 0x2f5fa8], [-2.92, 0xe0a43a]]) box(.1, .28, .22, plain(c), x, .93, -3.2);
    mesh(new THREE.SphereGeometry(.06, 16, 12), plain(0xd8262a, {roughness: .35}), -2.3, .85, -3.0);
    for (const x of [-2.5, 0, 2.5]) for (const z of [-2.2, 1]) box(1.2, .05, .25, glow(0xfffbf0, 1.3), x, 3.05, z, {shadow: false});
    const hemi = sky(0xfff6e6, 0x8a7a66, .8), day = sun(0xfff2dc, 2.2, -12, 9, 2, 10);
    lamp(0xfff6e8, 3, 0, 2.9, -1, 10);
    // desks and chairs in rows facing the board; the aisle in the middle is the person's
    const deskTop = plain(0xd8b98a, {roughness: .5}), metal = plain(0x6c7480, {metalness: .5, roughness: .4}), seat = plain(0x3f74b8, {roughness: .5});
    const SEATS = [];
    for (const x of [-2.7, -1.35, 1.35, 2.7]) for (const z of [-1.9, -.2, 1.5]) {
      box(.9, .05, .55, deskTop, x, .72, z); for (const [dx, dz] of [[-.4, -.23], [.4, -.23], [-.4, .23], [.4, .23]]) box(.04, .7, .04, metal, x + dx, .35, z + dz);
      box(.42, .04, .42, seat, x, .45, z + .55); box(.42, .4, .03, seat, x, .7, z + .76); for (const dx of [-.18, .18]) box(.03, .45, .03, metal, x + dx, .22, z + .74);
      SEATS.push(V(x, 0, z + .55));
    }
    // classmates (sitting: lowered, their legs under the chair) who raise their hands
    const kids = SEATS.filter((_, i) => i % 3 !== 1 || i === 4).map((at, n) => {
      const p = someone(n, {shirt: [0xe8456b, 0x3fa34d, 0xf2c12e, 0x8a5cd8, 0xff8c2e, 0x2bb3c0, 0xffffff, 0xd8342b, 0x4a7bd8][n % 9],
        pants: [0x2a3140, 0x5b4636, 0x1d1d1d][n % 3], hair: [0x2e2018, 0x8a5a2b, 0x111111, 0xc99a5a][n % 4], skin: [0xe0a47c, 0x8d5a3b, 0xf1c6a5, 0xc68a62][n % 4]});
      if (p.real) p.root.position.set(at.x, KID_Y, at.z + KID_Z);   // really sitting on the chair
      else { p.root.scale.setScalar(.78); p.root.position.set(at.x, -.22, at.z); }
      p.root.rotation.y = Math.PI; p.root.visible = false; root.add(p.root);
      return {p, n};
    });
    // a paper plane thrown from the back row to the front
    const planeGeo = new THREE.BufferGeometry();
    planeGeo.setAttribute("position", new THREE.Float32BufferAttribute([0, 0, .22, -.13, .02, -.1, 0, -.02, -.1, 0, 0, .22, 0, -.02, -.1, .13, .02, -.1], 3)); planeGeo.computeVertexNormals();
    const plane = mesh(planeGeo, new THREE.MeshStandardMaterial({color: 0xfafafa, side: THREE.DoubleSide, roughness: .7}), 0, 0, 0); plane.visible = false;
    plane.scale.setScalar(1.8);   // a big sheet, so it reads in a wide shot
    const FLY = new THREE.CatmullRomCurve3([V(2.6, 1.2, 2.2), V(1.4, 2.3, .5), V(-.4, 2.1, -1.6), V(-2.3, 1.1, -3.0)]);

    const anchors = {person: V(0, 0, .2), view: [[4.2, 2.6, 6], [-.4, 1.2, -1.8]], props: [V(-2.7, .8, -3.1), V(1.35, .75, -.2)], sticker: V(1.5, 1.2, -3), look: V(0, 1.4, -2), ceiling: 3.0,
      avoid: ["low"]};   // the low shot ends inside the front-right chair (seen 2026-12-05)
    return {anchors, background: new THREE.Color(0x2c2a27), ...withMoments(anchors, {
      "bell": {run(st) {
          const on = st.on && st.u > .08 && st.u < .8;
          bell.rotation.z = on ? Math.sin(st.t * 40) * .08 : 0;
          rings.forEach((r, n) => { const life = (st.t * 1.4 + n / 3) % 1; r.visible = on; r.scale.setScalar(1 + life * 3); r.material.opacity = on ? .7 * (1 - life) : 0; });
        },
        shot: () => [[-.6, 2, 1.2], [-2.9, 2.4, -4.1], [-1, 2.1, .4], [-2.9, 2.5, -4.1]], part: () => V(-2.9, 2.95, -4.1)},
      "board": {run(st) { write(st.hold(.08, .85)); },
        shot: () => [[-1.4, 1.8, 1.3], [-.5, 1.75, -4.2], [-1.25, 1.8, .7], [-.5, 1.75, -4.2]], part: () => V(-.6, 2.55, -4.15)},   // left of the person, not past his head
      "students": {run(st) { kids.forEach(({p}) => p.root.visible = st.on || st.past); },
        shot: () => [[4.5, 3, 5.2], [0, .8, -1], [3.8, 2.8, 4.4], [0, .8, -1.2]], part: () => V(1.35, 1.6, 1.3)},
      "hands up": {run(st) {
          const up = st.on ? smooth(.1, .3, st.u) : 0;
          kids.forEach(({p, n}) => { p.root.visible = p.root.visible || up > 0;
            if (p.real) p.pose(n % 3 === 2 ? "sit" : "hand up", {u: clamp(st.u - n % 4 * .05), t: st.t + n * 2, mood: "happy"});
            else p.pose(up > 0 && (n % 2 === 0 || st.u > .5) ? "cheer" : "stand", {u: st.on ? st.u : 0, t: st.t + n * .3, since: st.since - n * .15, mood: "happy"}); });
        },
        shot: () => [[-3.9, 2.3, -3.5], [-.4, 1, 1.3], [-3.6, 2.2, -3.2], [-.2, 1, 1.4]]},   // from the board's corner: the class faces us, the person isn't in the way
      "paper plane": {run(st) {
          const f = st.on ? clamp((st.u - .1) / .7) : 0; plane.visible = st.on && f > 0;
          if (!plane.visible) return;
          plane.position.copy(FLY.getPoint(f)); const ahead = FLY.getPoint(Math.min(1, f + .02));
          plane.lookAt(ahead); plane.rotateZ(Math.sin(f * 9) * .3);
        },
        shot: () => [[4, 2.4, 5.4], [1.6, 1.7, .6], [3.6, 2.3, 4.8], plane.position.toArray()], part: () => plane.position.clone().add(V(0, .4, 0))},
      "clock": {run(st) {   // hours go by in seconds
          const hours = 9 + (st.past ? 6 : 0) + (st.on ? smooth(.1, .9, st.u) * 6 : 0);   // it never runs backwards
          minH.rotation.z = -hours * Math.PI * 2; hourH.rotation.z = -hours / 12 * Math.PI * 2;
          day.color.setRGB(1, .95 - .1 * clamp(hours - 13), .86 - .2 * clamp(hours - 13));   // afternoon light
        },
        shot: () => [[1.6, 2.3, -1.2], [2.9, 2.5, -4.2], [2.1, 2.4, -2.2], [2.9, 2.55, -4.2]], part: () => V(2.9, 2.95, -4.15)},
    }, (sts) => {
      // the kids sit still (facing the board) unless the hands are up
      if (!sts["hands up"].on) kids.forEach(({p, n}) => p.root.visible && p.pose(p.real ? "sit" : "stand", {u: 0, t: sts["bell"].t + n * (p.real ? 2 : .3), since: 9, mood: "calm"}));
    })};
  },
  airplane({THREE, root, box, mesh, plain, glow, sky, sun, lamp, V, mats, canvasTex, hash, withMoments, someone}) {
    // a cut-away cabin: the plane flies toward -x; we look in from the aisle side (+z)
    const cabin = new THREE.Group(); root.add(cabin);   // turbulence shakes all of it
    const B = (w, h, d, m, x, y, z, o = {}) => box(w, h, d, m, x, y, z, {parent: cabin, ...o});
    const carpet = mats.get("fabric", 1, 1).clone(); carpet.color = new THREE.Color(0x4a5568);
    B(16, .1, 3.4, carpet, 0, -.05, -.3, {tile: 1.2});
    const shell = plain(0xeef0f2, {roughness: .45});
    B(16, 1.05, .12, shell, 0, .52, -1.95); B(16, .75, .12, shell, 0, 2.0, -1.95);   // under and over the windows
    for (let x = -7.5; x <= 7.5; x += .9) B(.5, .62, .12, shell, x + .45, 1.36, -1.95);   // between the windows
    for (let x = -6.6; x <= 7; x += .9) {   // rounded window frames, in the gaps between the pillars
      const f = mesh(new THREE.TorusGeometry(.19, .04, 8, 24), plain(0xd5d9de), x, 1.36, -1.88, cabin); f.scale.y = 1.35; f.castShadow = false;
    }
    B(16, .08, 2.8, shell, 0, 2.42, -.55);   // ceiling
    const bins = plain(0xe2e5e9, {roughness: .4});
    B(16, .42, .62, bins, 0, 2.15, -1.6); B(16, .03, .62, plain(0xc9ced4), 0, 1.93, -1.6);
    // the sky outside, a tall picture: sky on top, ground under the horizon (landing scrolls down to it)
    const outside = canvasTex(1024, 1024, (g, w, h) => {
      let gr = g.createLinearGradient(0, 0, 0, h * .5); gr.addColorStop(0, "#1f5fb8"); gr.addColorStop(1, "#8fc1ee"); g.fillStyle = gr; g.fillRect(0, 0, w, h * .5);
      for (let i = 0; i < 12; i++) { const x = hash(i, 60) * w, y = h * (.2 + hash(i, 61) * .25), r = 18 + hash(i, 62) * 34;   // a few clouds: the sky stays blue
        for (let k = 0; k < 5; k++) { g.fillStyle = "rgba(255,255,255,.85)"; g.beginPath(); g.arc(x + (k - 2) * r * .6, y + hash(i, k) * r * .3, r * (.5 + hash(i, k + 9) * .5), 0, 7); g.fill(); } }
      gr = g.createLinearGradient(0, h * .5, 0, h); gr.addColorStop(0, "#8fa88a"); gr.addColorStop(1, "#4d7a3a"); g.fillStyle = gr; g.fillRect(0, h * .5, w, h * .5);
      for (let i = 0; i < 60; i++) { g.fillStyle = ["#5f8f45", "#a5a25a", "#6f9a50", "#8a7a4a"][i % 4]; g.fillRect(hash(i, 63) * w, h * (.52 + hash(i, 64) * .45), 40 + hash(i, 65) * 120, 14 + hash(i, 66) * 40); }
      g.fillStyle = "#444"; g.fillRect(0, h * .8, w, h * .06); g.fillStyle = "#fff"; for (let x = 0; x < w; x += 60) g.fillRect(x, h * .827, 30, 6);   // the runway
    });
    outside.wrapS = THREE.RepeatWrapping; outside.repeat.set(1.5, .5); outside.offset.y = .5;
    const view = mesh(new THREE.PlaneGeometry(40, 12), new THREE.MeshBasicMaterial({map: outside, fog: false}), 0, 1.4, -4); view.castShadow = view.receiveShadow = false;
    // three seats a row, facing the front (-x), with passengers in some
    const seatC = plain(0x2f4a7a, {roughness: .7}), arm = plain(0x9aa3ad, {metalness: .3});
    const rows = [];
    for (let x = -6.3; x <= 6.4; x += .9) {
      for (const z of [-1.55, -1.1, -.65]) { B(.44, .12, .42, seatC, x, .46, z); B(.12, .7, .42, seatC, x + .2, .86, z); B(.06, .2, .42, seatC, x + .2, 1.28, z); }
      for (const z of [-1.78, -1.32, -.87, -.42]) B(.42, .04, .05, arm, x, .66, z);
      rows.push(x);
    }
    const flyers = [];
    rows.forEach((x, r) => [-1.55, -1.1, -.65].forEach((z, k) => {
      if (hash(r, k + 70) < .45) return;
      const p = someone(flyers.length, {shirt: [0xe8456b, 0x3fa34d, 0xf2c12e, 0x8a5cd8, 0xffffff, 0x2bb3c0, 0x8a3f2a][(r + k) % 7],
        pants: [0x2a3140, 0x5b4636][(r + k) % 2], hair: [0x2e2018, 0x8a5a2b, 0x111111, 0xd8c08a][(r * 3 + k) % 4], skin: [0xe0a47c, 0x8d5a3b, 0xf1c6a5][(r + k * 2) % 3]});
      p.root.position.set(...(p.real ? [x + FLY_X, FLY_Y, z] : [x - .02, -.28, z])); p.root.rotation.y = -Math.PI / 2; cabin.add(p.root); flyers.push(p);
    }));
    // oxygen masks over each seat, a seatbelt sign over each row
    const yellow = plain(0xf2c12e, {roughness: .5}), tube = plain(0xf4f4f4);
    const masks = [];
    rows.forEach(x => [-1.55, -1.1, -.65].forEach(z => {
      const g = new THREE.Group(); g.position.set(x - .15, 1.92, z); cabin.add(g);
      const line = box(.01, 1, .01, tube, 0, -.5, 0, {parent: g, shadow: false}); const cup = mesh(new THREE.CylinderGeometry(.06, .08, .1, 16), yellow, 0, -1, 0, g);
      g.scale.y = 1e-3; g.visible = false; masks.push({g, line, cup});
    }));
    const signMat = new THREE.MeshStandardMaterial({color: 0x111111, emissive: 0xffffff, emissiveIntensity: 0, emissiveMap: canvasTex(128, 64, (g) => {
      g.fillStyle = "#000"; g.fillRect(0, 0, 128, 64); g.strokeStyle = "#fff"; g.lineWidth = 6;
      g.beginPath(); g.moveTo(14, 40); g.lineTo(52, 40); g.moveTo(76, 40); g.lineTo(114, 40); g.stroke(); g.strokeRect(50, 28, 28, 24); })});   // a buckle
    rows.forEach(x => { const s = mesh(new THREE.PlaneGeometry(.22, .11), signMat, x - .1, 1.905, -1.1, cabin); s.rotation.x = Math.PI / 2; s.castShadow = false; });
    for (let x = -7.5; x <= 7.5; x += 1.5) B(1.2, .03, .12, glow(0xfff5e6, 1.1), x, 2.37, -.4, {shadow: false});
    const hemi = sky(0xffffff, 0x9aa3ad, .9), day = sun(0xfff4e0, 2, 3, 8, -14, 10);
    lamp(0xfff2e0, 2.5, 0, 2.2, -.4, 9);

    const anchors = {person: V(0, 0, .2), view: [[3.2, 1.7, 4.6], [-.6, 1.3, -1]], props: [V(-1, .9, -1.1)], sticker: V(1.5, 1.2, -1), look: V(0, 1.4, -1), ceiling: 2.35};
    let shake = 0;
    return {anchors, background: new THREE.Color(0x23272e), ...withMoments(anchors, {
      "turbulence": {run(st) { shake = st.on ? smooth(.05, .15, st.u) * (1 - smooth(.85, 1, st.u)) : 0;
          cabin.rotation.set(shake * .03 * Math.sin(st.t * 17), 0, shake * .025 * Math.sin(st.t * 11 + 1)); cabin.position.y = shake * .05 * Math.sin(st.t * 23); }},
      "oxygen masks": {run(st) {
          const k = st.hold(.1, .3);
          masks.forEach(({g, cup}, i) => { g.visible = k > 0; if (k <= 0) return;
            const drop = Math.min(1, k * (1 + hash(i, 80) * .3)), bounce = drop >= 1 ? Math.sin(st.t * 6 + i) * .04 : 0;
            g.scale.y = Math.max(1e-3, .55 * drop + bounce); g.rotation.x = Math.sin(st.t * 2.3 + i) * .08 * drop; cup.scale.y = 1 / Math.max(.05, g.scale.y) * .55; });
        },
        shot: () => [[-.6, 1.6, 1.8], [-1.4, 1.7, -1.1], [-.8, 1.55, 1.4], [-1.5, 1.65, -1.1]], part: () => V(-1.3, 1.55, -.65)},   // beside him, not past his head
      "seatbelt sign": {run(st) { signMat.emissiveIntensity = st.on ? (st.u < .3 ? (Math.sin(st.t * 12) > 0 ? 2 : .3) : 2) : st.past ? 2 : 0; },
        shot: () => [[-2.2, 1.5, .8], [-1.3, 1.95, -1.1], [-2.1, 1.55, .5], [-1.35, 1.95, -1.1]], part: () => V(-1.3, 2.0, -1.1)},
      "clouds": {shot: () => [[2.25, 1.55, .9], [2.4, 1.36, -2.4], [2.25, 1.5, .5], [2.4, 1.36, -2.4]], part: () => V(2.4, 1.7, -1.9)},   // between two rows, at a window
      "landing": {run(st) {
          const k = st.hold(.05, .85);
          cabin.rotation.z = (cabin.rotation.z || 0) + (st.on ? -.06 * Math.sin(Math.PI * k) : 0);   // nose up, then down
          outside.offset.y = .5 - .42 * k;   // the horizon rises past the windows, then the runway
        },
        shot: () => [[2.25, 1.55, .9], [2.4, 1.36, -2.4], [2.25, 1.6, 1.3], [2.4, 1.3, -2.4]]},
    }, sts => {
      outside.offset.x = -sts["clouds"].t * (sts["landing"].past || sts["landing"].on ? .02 : .06);   // flying: the view slides by
      flyers.forEach((p, n) => { if (p.real) p.pose("sit", {t: sts["clouds"].t + n * 2.3}); });
    })};
  },

  arctic({THREE, root, box, mesh, plain, glow, sky, sun, V, mats, canvasTex, hash, sprite, smoke, burst, skyGradient, along, withMoments, createPerson, weather}) {
    // a snowy ice shelf ending at the sea, an igloo, icebergs, a low sun
    const ground = mesh(new THREE.PlaneGeometry(60, 26, 60, 26), mats.get("snow", 14, 6), 0, 0, 6); ground.rotation.x = -Math.PI / 2;
    const gp = ground.geometry.attributes.position;
    for (let i = 0; i < gp.count; i++) gp.setZ(i, Math.sin(gp.getX(i) * .3) * .15 + Math.cos(gp.getY(i) * .4) * .12 * (gp.getY(i) < -5 ? 1 : .3));
    ground.geometry.computeVertexNormals();
    const cliffMat = mats.get("ice", 20, 1); cliffMat.vertexColors = true;
    mesh(iceCliffGeo(THREE, 60, 2.2, 5), cliffMat, 0, -.65, -6.85);                 // the shelf's ice cliff
    const sea = mesh(new THREE.PlaneGeometry(200, 120), mats.get("water", 40, 24), 0, -1.2, -66); sea.rotation.x = -Math.PI / 2;
    sea.material = sea.material.clone(); sea.material.color = new THREE.Color(0x4f97c2); sea.material.roughness = .25; sea.material.transmission = 0; sea.material.envMapIntensity = .15; sea.material.clearcoat = 0; sea.material.color = new THREE.Color(0x9fd0ec);   // see-through and the dark studio reflection showed black
    for (let i = 0; i < 26; i++) {   // small floating ice
      const f = mesh(rockGeo(THREE, .4 + hash(i, 40) * 1.2), plain(0xeef6fb, {roughness: .35}), (hash(i, 41) - .5) * 70, -1.15, -10 - hash(i, 42) * 40);
      f.scale.set(1.4, .18, 1.1); f.rotation.y = hash(i, 43) * 6;
    }
    const ice = mats.get("ice", 2, 2);
    for (const [x, z, s] of [[-14, -30, 4], [12, -40, 6], [30, -60, 8], [-30, -55, 7]]) {
      const b = mesh(rockGeo(THREE, s, 1), ice, x, -1.2 + s * .3, z); b.scale.set(1.3, .8, 1); b.rotation.y = x;
    }
    // the igloo
    const igloo = mats.get("snow", 2, 2);
    mesh(new THREE.SphereGeometry(1.4, 32, 16, 0, Math.PI * 2, 0, Math.PI / 2), igloo, -3.6, 0, -2.6);
    const tun = mesh(new THREE.CylinderGeometry(.55, .55, 1, 20, 1, false, 0, Math.PI), igloo, -3.6, 0, -1.2); tun.rotation.set(Math.PI / 2, 0, Math.PI / 2);
    for (let r = .2; r < 1.4; r += .28) { const ring = mesh(new THREE.TorusGeometry(Math.sqrt(1.96 - r * r) + .002, .01, 6, 48), plain(0xcfdde8), -3.6, r, -2.6); ring.rotation.x = Math.PI / 2; ring.castShadow = false; }
    const hemi = sky(0xdcebff, 0x8aa0b8, .9), day = sun(0xfff0dc, 2.4, 12, 6, -10, 14);
    const bg = skyGradient("#7fb2e5", "#e6f1fa"), fog = new THREE.Fog(0xdde9f4, 30, 140);
    // the aurora: three wavy ribbons of green light high in the sky
    const auroraTex = canvasTex(512, 256, (g, w, h) => { const gr = g.createLinearGradient(0, 0, 0, h);
      gr.addColorStop(0, "rgba(180,90,255,0)"); gr.addColorStop(.35, "rgba(150,110,255,.35)"); gr.addColorStop(.72, "rgba(60,255,160,.75)"); gr.addColorStop(1, "rgba(60,255,160,0)");
      g.fillStyle = gr; g.fillRect(0, 0, w, h);
      g.globalCompositeOperation = "destination-out";   // vertical rays: a curtain, not a band
      for (let x = 0; x < w; x += 2) { g.fillStyle = `rgba(0,0,0,${.15 + .7 * Math.abs(Math.sin(x * .09) * Math.sin(x * .023 + 1))})`; g.fillRect(x, 0, 2, h); } });
    auroraTex.wrapS = THREE.RepeatWrapping;
    const ribbons = [0, 1, 2].map(i => { const geo = new THREE.PlaneGeometry(90, 16, 80, 1);
      const m = mesh(geo, new THREE.MeshBasicMaterial({map: auroraTex, transparent: true, opacity: 0, side: THREE.DoubleSide, blending: THREE.AdditiveBlending, depthWrite: false, fog: false}), i * 12 - 12, 26 + i * 5, -70 - i * 12);
      m.castShadow = m.receiveShadow = false; m.userData.base = geo.attributes.position.array.slice(); return m; });
    const starPos = new Float32Array(900 * 3); for (let i = 0; i < 900; i++) { const a = hash(i, 11) * 6.28, y = .1 + hash(i, 12) * .85, r = Math.sqrt(1 - y * y); starPos.set([Math.cos(a) * r * 140, y * 140, Math.sin(a) * r * 140], i * 3); }
    const starGeo = new THREE.BufferGeometry(); starGeo.setAttribute("position", new THREE.BufferAttribute(starPos, 3));
    const starMat = new THREE.PointsMaterial({size: 2, sizeAttenuation: false, transparent: true, opacity: 0, depthWrite: false, fog: false}); root.add(new THREE.Points(starGeo, starMat));
    // cracks spreading through the ice around the person
    const crackFull = document.createElement("canvas"); crackFull.width = crackFull.height = 512;
    const cf = crackFull.getContext("2d"); cf.strokeStyle = "rgba(20,50,80,.9)"; cf.lineCap = "round";
    for (let i = 0; i < 9; i++) { let x = 256, y = 256, a = i / 9 * 6.28 + hash(i, 90); cf.lineWidth = 5; cf.beginPath(); cf.moveTo(x, y);
      for (let k = 0; k < 14; k++) { a += (hash(i, k + 91) - .5) * .9; x += Math.cos(a) * 17; y += Math.sin(a) * 17; cf.lineTo(x, y); cf.lineWidth = 5 - k * .3; } cf.stroke(); }
    const crackC = document.createElement("canvas"); crackC.width = crackC.height = 512; const cc = crackC.getContext("2d");
    const crackTex = new THREE.CanvasTexture(crackC); let crackShown = -1;
    const crackPlane = mesh(new THREE.PlaneGeometry(6, 6), new THREE.MeshBasicMaterial({map: crackTex, transparent: true, depthWrite: false}), 0, .03, 0);
    crackPlane.rotation.x = -Math.PI / 2; crackPlane.castShadow = false; crackPlane.visible = false;
    // a block of the ice cliff that breaks off into the sea
    const calf = mesh(rockGeo(THREE, 1.7), ice, 4.5, -.3, -8.6); calf.scale.set(1.5, 1.05, .75); calf.castShadow = true;   // a broken chunk, not a box
    const splash = burst(4.5, -1, -10.5, {flash: false, color: 0xffffff, smokeColor: 0xe8f4ff, size: 2.2});
    // a polar bear walking in from the left
    const fur = plain(0xf3efe4, {roughness: .95}), bear = new THREE.Group(); root.add(bear); bear.visible = false;
    mesh(new THREE.SphereGeometry(1, 24, 16), fur, 0, 1, 0, bear).scale.set(1.15, .62, .58);
    const head = mesh(new THREE.SphereGeometry(.34, 20, 14), fur, 1.25, 1.18, 0, bear); head.scale.set(1.2, .9, .9);
    mesh(new THREE.SphereGeometry(.14, 14, 10), fur, 1.62, 1.08, 0, bear).scale.set(1.3, .8, .9);
    mesh(new THREE.SphereGeometry(.05, 10, 8), plain(0x111111), 1.79, 1.1, 0, bear);
    for (const s of [-1, 1]) { mesh(new THREE.SphereGeometry(.08, 10, 8), fur, 1.15, 1.45, s * .2, bear); mesh(new THREE.SphereGeometry(.035, 8, 6), plain(0x111111), 1.5, 1.27, s * .13, bear); }
    const legs = [[.7, .3], [.7, -.3], [-.7, .3], [-.7, -.3]].map(([x, z]) => { const g = new THREE.Group(); g.position.set(x, .95, z); bear.add(g);
      mesh(new THREE.CylinderGeometry(.17, .15, .95, 12), fur, 0, -.47, 0, g); return g; });
    // the person's breath freezing in the air
    const breath = smoke(0, 1.5, .38, {n: 10, rise: .25, spread: .35, color: 0xffffff, size: .2, speed: .5});   // at the mouth
    const W = weather(["snow"], {x: [-14, 14], z: [-8, 9], top: 12});

    const anchors = {person: V(0, 0, 0), view: [[3.6, 2.2, 7], [0, 1.4, -5]], props: [V(-3.6, .7, -2.6)], sticker: V(2.5, 0, -3), look: V(0, 1.4, -2)};
    let night = 0;
    return {anchors, background: bg.tex, fog, ...withMoments(anchors, {
      "aurora": {run(st) {
          night = st.hold(.05, .45); const glowK = st.hold(.3, .8);
          ribbons.forEach((m, i) => { m.material.opacity = .55 * glowK; if (glowK <= 0) return;
            const a = m.geometry.attributes.position, b = m.userData.base;
            for (let v = 0; v < a.count; v++) { const x = b[v * 3]; a.setZ(v, Math.sin(x * .08 + st.t * .5 + i) * 6 + Math.sin(x * .21 - st.t * .3) * 2); a.setY(v, b[v * 3 + 1] + Math.sin(x * .13 + st.t * .7 + i * 2) * 1.5); }
            a.needsUpdate = true; });
        },
        shot: () => [[1.5, 1.2, 4], [4, 14, -60], [1.3, 1.1, 3.5], [6, 17, -60]], part: () => V(4, 30, -70)},
      "ice cracks": {run(st) {
          const k = st.hold(.1, .7), n = Math.round(k * 40); crackPlane.visible = k > 0;
          if (n !== crackShown) { crackShown = n; cc.clearRect(0, 0, 512, 512);
            if (n) { cc.save(); cc.beginPath(); cc.arc(256, 256, n / 40 * 260, 0, 7); cc.clip(); cc.drawImage(crackFull, 0, 0); cc.restore(); } crackTex.needsUpdate = true; }
        },
        shot: () => [[1.4, 2.6, 2.4], [0, 0, 0], [1.1, 2.1, 1.8], [0, .2, 0]], part: () => V(1.2, .3, .8)},
      "iceberg": {run(st) {
          const f = st.on ? clamp((st.u - .15) / .45) : st.past ? 1 : 0;
          calf.rotation.x = -1.4 * f * f; calf.position.set(4.5, -.3 - 2.6 * f * f, -8.6 - 2.2 * f);
          splash.set(st.on ? clamp((st.u - .6) / .38) : 0);
        },
        shot: () => [[-.5, 2.2, 4], [4.5, 0, -9], [-.2, 2, 3.4], [4.5, -.5, -10]], part: () => calf.position.clone().add(V(0, 2.2, 0))},
      "polar bear": {run(st) {
          const k = st.hold(0, 1); bear.visible = st.on || st.past; if (!bear.visible) return;
          const walking = st.on && k < .8, x = mix1(-9, -2.2, Math.min(1, k / .8));
          bear.position.set(x, 0, -1.6); bear.rotation.y = walking ? 0 : -.6 * smooth(.8, 1, k);
          legs.forEach((g, i) => g.rotation.z = walking ? Math.sin(st.t * 6 + (i % 2 ? Math.PI : 0) + (i > 1 ? Math.PI / 2 : 0)) * .45 : 0);
          head.rotation.z = walking ? Math.sin(st.t * 3) * .08 : 0;
        },
        shot: () => [[1.5, 1.6, 4.2], [-3, .9, -1.6], [1.1, 1.5, 3.6], [-2.4, .9, -1.6]], part: () => bear.position.clone().add(V(.6, 2, 0))},
      "breath": {run(st) { breath.set(st.on ? smooth(.05, .2, st.u) : 0, st.t); }, part: () => V(0, 2.1, .3)},
      ...W.defs,
    }, sts => {
      const {storm} = W.sky(), grey = c => c.lerp(new THREE.Color(0x8a96a3), storm * .7);
      bg.set(grey(along([0x7fb2e5, 0x050b1c], night)), grey(along([0xe6f1fa, 0x10203a], night))); fog.color.copy(grey(along([0xdde9f4, 0x0c1626], night)));
      hemi.intensity = .9 * (1 - .8 * night) * (1 - .3 * storm); day.intensity = 2.4 * (1 - .95 * night) * (1 - .6 * storm);
      starMat.opacity = night * (1 - storm); sts["aurora"].dim((1 - .85 * night) * (1 - .3 * storm));
    })};
  },

  desert({THREE, root, box, mesh, plain, glow, sky, sun, V, mats, canvasTex, hash, sprite, skyGradient, along, withMoments}) {
    // dunes to the horizon, rocks and cacti, a hard sun
    const ground = mesh(new THREE.PlaneGeometry(160, 120, 120, 90), mats.get("sand", 50, 40), 0, 0, -40); ground.rotation.x = -Math.PI / 2;
    const gp = ground.geometry.attributes.position;
    for (let i = 0; i < gp.count; i++) { const x = gp.getX(i), y = gp.getY(i), far = Math.max(0, -y - 38) / 60;
      gp.setZ(i, (Math.sin(x * .09 + y * .05) * 2.2 + Math.sin(x * .23 - y * .11) * .8) * Math.min(1, .15 + far * 2)); }
    ground.geometry.computeVertexNormals();
    const rock = mats.get("rock", 2, 2); rock.color = new THREE.Color(0xb07a52);
    const strata = mats.get("rock", 6, 3); strata.vertexColors = true;
    for (const [x, z, s] of [[-30, -70, 9], [25, -80, 12], [55, -60, 7]]) {   // mesas
      const m = mesh(mesaGeo(THREE, s * .9, s * 1.4, x + z), strata, x, s * .7 - 1, z); m.scale.x = 1.35; m.rotation.y = x * .1;
    }
    for (const [x, z, s] of [[-3.2, -2.2, .7], [2.8, -4, 1], [-6, -7, 1.3], [4.5, -1.2, .4]]) { const r = mesh(rockGeo(THREE, s, 1), rock, x, s * .4, z); r.scale.y = .6; }
    const cactusM = plain(0xffffff, {roughness: .65, vertexColors: true}), spineM = plain(0xf3ead0, {roughness: .5});
    const spines = [];
    const part = (r, len, x, y, z, rz = 0) => {
      const m = mesh(cactusGeo(THREE, r, len), cactusM, x, y, z); m.rotation.z = rz;
      for (let k = 0; k < 40; k++) spines.push([m, r, len, k]);   // spines on the ribs, placed below
      return m;
    };
    for (const [x, z, h] of [[-2.2, -3.8, 2.2], [3.6, -6.5, 2.8], [-7, -10, 3]]) {
      part(.22, h, x, h / 2 + .2, z);
      for (const s of [-1, 1]) { part(.13, .5, x + s * .42, h * .55, z, s * Math.PI / 2); part(.13, .6, x + s * .62, h * .55 + .35, z); }
    }
    // little pale spines sticking out along the ribs (one instanced mesh)
    const sp = new THREE.InstancedMesh(new THREE.ConeGeometry(.006, .07, 5), spineM, spines.length), M = new THREE.Matrix4(), q = new THREE.Quaternion();
    spines.forEach(([m, r, len, k], i) => {
      m.updateMatrixWorld(); const a = (k % 12) / 12 * Math.PI * 2, y = (Math.floor(k / 12) / 3 - .45) * len + (k % 2) * .05;
      const local = V(Math.cos(a) * r, y, Math.sin(a) * r), out = V(Math.cos(a), 0, Math.sin(a));
      q.setFromUnitVectors(V(0, 1, 0), out.clone().transformDirection(m.matrixWorld));
      M.compose(local.add(out.multiplyScalar(.03)).applyMatrix4(m.matrixWorld), q, V(1, 1, 1)); sp.setMatrixAt(i, M);
    });
    root.add(sp);
    const hemi = sky(0xfff1d6, 0xc89b6a, .9), day = sun(0xfff0d0, 3.2, 10, 16, 6, 16);
    const bg = skyGradient("#5aa0e0", "#f3dcb0"), fog = new THREE.Fog(0xf0d9b0, 40, 150);
    const sunTex = canvasTex(128, 128, (g) => { const gr = g.createRadialGradient(64, 64, 0, 64, 64, 64); gr.addColorStop(0, "rgba(255,255,240,1)"); gr.addColorStop(.18, "rgba(255,240,190,.95)"); gr.addColorStop(.4, "rgba(255,200,120,.35)"); gr.addColorStop(1, "rgba(255,180,90,0)"); g.fillStyle = gr; g.fillRect(0, 0, 128, 128); });
    const sunDisc = new THREE.Sprite(new THREE.SpriteMaterial({map: sunTex, blending: THREE.AdditiveBlending, depthWrite: false, fog: false})); sunDisc.position.set(30, 38, -90); sunDisc.scale.setScalar(18); root.add(sunDisc);
    // heat haze: wavering bright streaks near the ground
    const haze = Array.from({length: 14}, (_, i) => { const s = sprite(0xfff4d8); s.position.set((hash(i, 100) - .5) * 30, .6, -6 - hash(i, 101) * 20); s.material.opacity = 0; return s; });
    // a sandstorm: grains blowing sideways, the air thick with dust
    const n = 3500, grains = new Float32Array(n * 3), gGeo = new THREE.BufferGeometry(); gGeo.setAttribute("position", new THREE.BufferAttribute(grains, 3));
    const gMat = new THREE.PointsMaterial({color: 0xc89a62, size: .06, transparent: true, opacity: 0, depthWrite: false});
    const dust = new THREE.Points(gGeo, gMat); dust.frustumCulled = false; dust.visible = false; root.add(dust);
    // a mirage: a shimmering 'lake' on the horizon that isn't there
    const mirage = mesh(new THREE.PlaneGeometry(40, 2.2), new THREE.MeshBasicMaterial({color: 0xbfe2ff, transparent: true, opacity: 0, blending: THREE.AdditiveBlending, depthWrite: false, fog: false}), 6, 1.2, -45);
    mirage.castShadow = mirage.receiveShadow = false;
    // vultures circling overhead
    const birdM = plain(0x2a2320, {roughness: .8});
    const birds = [0, 1, 2].map(() => { const b = new THREE.Group(); root.add(b); b.visible = false;
      const l = box(1, .04, .28, birdM, -.5, 0, 0, {parent: b}), r = box(1, .04, .28, birdM, .5, 0, 0, {parent: b}); box(.18, .14, .5, birdM, 0, 0, 0, {parent: b}); return {b, l, r}; });
    // night: stars and a moon
    const starPos = new Float32Array(1200 * 3); for (let i = 0; i < 1200; i++) { const a = hash(i, 11) * 6.28, y = .08 + hash(i, 12) * .9, r = Math.sqrt(1 - y * y); starPos.set([Math.cos(a) * r * 150, y * 150, Math.sin(a) * r * 150], i * 3); }
    const starGeo = new THREE.BufferGeometry(); starGeo.setAttribute("position", new THREE.BufferAttribute(starPos, 3));
    const starMat = new THREE.PointsMaterial({size: 2, sizeAttenuation: false, transparent: true, opacity: 0, depthWrite: false, fog: false}); root.add(new THREE.Points(starGeo, starMat));

    const anchors = {person: V(0, 0, 0), view: [[3.4, 2, 7], [0, 1.4, -5]], props: [V(-3.2, .3, -2.2)], sticker: V(2.5, 0, -3), look: V(0, 1.4, -2)};
    let heat = 0, storm = 0, night = 0;
    return {anchors, background: bg.tex, fog, ...withMoments(anchors, {
      "heat": {run(st) {
          heat = st.hold(.05, .6);
          haze.forEach((s, i) => { s.material.opacity = .12 * heat * (.5 + .5 * Math.sin(st.t * 3 + i)); s.scale.set(6, .5 + .3 * Math.sin(st.t * 2 + i), 1); s.position.y = .5 + .15 * Math.sin(st.t * 4 + i); });
        },
        shot: () => [[1.6, .9, 4], [20, 22, -90], [1.4, .9, 3.6], [24, 28, -90]], part: () => V(30, 38, -90)},
      "sandstorm": {run(st) {
          storm = st.hold(.05, .5); dust.visible = storm > 0; if (storm <= 0) return;
          gMat.opacity = .9 * storm;
          for (let i = 0; i < n; i++) { const span = 30; grains.set([((hash(i, 1) * span + st.t * (9 + hash(i, 4) * 6)) % span) - span / 2, hash(i, 2) * 6 * hash(i, 5), -8 + hash(i, 3) * 16], i * 3); }
          gGeo.attributes.position.needsUpdate = true;
        }},
      "mirage": {run(st) { mirage.material.opacity = st.pulse(.1, .4) * (.35 + .15 * Math.sin(st.t * 3)); mirage.scale.y = 1 + .15 * Math.sin(st.t * 5); },
        shot: () => [[1.2, 1.1, 3.2], [6, 1.3, -45], [1, 1.1, 2.8], [6, 1.25, -45]], part: () => V(6, 3.2, -45)},
      "vultures": {run(st) {
          const on = st.on || st.past;
          birds.forEach(({b, l, r}, i) => { b.visible = on; if (!on) return;
            const a = st.t * .45 + i * 2.1, rad = 3.5 + i * 1.2; b.position.set(Math.cos(a) * rad, 6 + i, -2 + Math.sin(a) * rad); b.scale.setScalar(1.6);
            b.rotation.set(0, -a, .35); const flap = Math.sin(st.t * 2 + i) * .15; l.rotation.z = flap; r.rotation.z = -flap; });
        },
        shot: () => [[1.4, 1.2, 3.6], [0, 6, -2], [1.2, 1.1, 3.2], [0, 8, -2]], part: () => birds[0].b.position.clone().add(V(0, .8, 0))},
      "night": {run(st) { night = st.hold(.05, .6); }},
    }, sts => {
      const glare = heat * (1 - night);
      const NIGHT_TOP = new THREE.Color(0x060a1a), NIGHT_LOW = new THREE.Color(0x1a1a2a);   // dust browns the sky, night darkens it
      bg.set(along([0x5aa0e0, 0x8a5a2a], storm).lerp(NIGHT_TOP, night), along([0xf3dcb0, 0xc08a50], storm).lerp(NIGHT_LOW, night));
      fog.color.copy(along([0xf0d9b0, 0xb88a58], storm).lerp(new THREE.Color(0x0e1020), night)); fog.near = mix1(40, 1, storm); fog.far = mix1(150, 16, storm);
      hemi.intensity = .9 * (1 - .8 * night) * (1 - .35 * storm); day.intensity = (3.2 + 1.5 * glare) * (1 - .95 * night) * (1 - .6 * storm);
      day.color.setRGB(1, .94 - .1 * glare, .8 - .2 * glare); sunDisc.scale.setScalar(18 + 30 * glare); sunDisc.material.opacity = 1 - night;
      starMat.opacity = night * (1 - storm); sts["night"].dim((1 - .85 * night) * (1 - .35 * storm));
    })};
  },

  castle({THREE, root, box, mesh, plain, glow, sky, sun, V, mats, canvasTex, hash, fire, smoke, burst, skyGradient, along, withMoments, createPerson, weather}) {
    // a stone courtyard: the back wall with a gatehouse, towers at the corners, banners and torches
    const stone = mats.get("rock", 1, 1).clone(); stone.color = new THREE.Color(0x9a9690);
    const cob = mats.get("rock", 1, 1).clone(); cob.color = new THREE.Color(0x7d766c);
    box(22, .1, 16, cob, 0, -.05, 0, {tile: 1.2});
    const wall = (w, h, d, x, z) => { box(w, h, d, stone, x, h / 2, z, {tile: 1.5});
      const along_x = w > d, len = along_x ? w : d;
      for (let t = -len / 2 + .4; t < len / 2; t += 1.1) box(along_x ? .6 : d, .7, along_x ? d : .6, stone, along_x ? x + t : x, h + .35, along_x ? z : z + t, {tile: 1.5}); };
    wall(8, 6, 1.2, -6.5, -7); wall(8, 6, 1.2, 6.5, -7); wall(1.2, 6, 14, -10, 0);
    // the gatehouse and its portcullis
    box(5, 2.6, 1.6, stone, 0, 4.7, -7, {tile: 1.5}); for (const s of [-1, 1]) box(1.1, 6, 1.6, stone, s * 2, 3, -7, {tile: 1.5});
    const iron = plain(0x2b2b2e, {metalness: .7, roughness: .5}), gate = new THREE.Group(); gate.position.set(0, 0, -6.6); root.add(gate);
    for (let x = -1.3; x <= 1.31; x += .33) box(.07, 3.4, .07, iron, x, 1.7, 0, {parent: gate});
    for (let y = .3; y < 3.4; y += .45) box(2.9, .06, .07, iron, 0, y, 0, {parent: gate});
    const beyond = mesh(new THREE.PlaneGeometry(3, 3.4), new THREE.MeshBasicMaterial({color: 0x9fb98a}), 0, 1.7, -7.9); beyond.castShadow = false;   // the fields outside
    for (const [x, z] of [[-10, -7], [10.2, -7]]) { mesh(new THREE.CylinderGeometry(1.6, 1.8, 9, 24), stone, x, 4.5, z); mesh(new THREE.ConeGeometry(2, 3, 24), plain(0x6a3a2a, {roughness: .8}), x, 10.5, z); }
    // banners that ripple
    const bannerTex = canvasTex(64, 128, (g) => { g.fillStyle = "#a3262a"; g.fillRect(0, 0, 64, 128); g.fillStyle = "#e8c45a"; g.beginPath(); g.moveTo(32, 30); g.lineTo(46, 64); g.lineTo(32, 98); g.lineTo(18, 64); g.fill(); });
    const banners = [-6, -3.6, 3.6, 6].map(x => { const geo = new THREE.PlaneGeometry(1, 2.2, 6, 10); const m = mesh(geo, new THREE.MeshStandardMaterial({map: bannerTex, side: THREE.DoubleSide, roughness: .8}), x, 3.6, -6.35);
      m.userData.base = geo.attributes.position.array.slice(); return m; });
    // torches on the walls (lit for the night)
    const torches = [[-4.5, 2.6, -6.35], [4.5, 2.6, -6.35], [-9.35, 2.6, -2], [-9.35, 2.6, 2]].map(([x, y, z]) => {
      box(.08, .45, .08, "raw wood", x, y - .2, z); return fire(x, y + .05, z, .28); });
    const hemi = sky(0xdfe8f5, 0x6b5f50, .8), day = sun(0xfff0d8, 2.4, 9, 14, 8, 14);
    const bg = skyGradient("#6a9fd8", "#d8e6f2"), fog = new THREE.Fog(0xd8e2ec, 30, 120);
    // a catapult stone flying over the wall, smashing into the courtyard
    const ball = mesh(rockGeo(THREE, .45, 1), stone, 0, 0, 0); ball.visible = false;
    const HIT = V(-5.5, .3, -2.5), FROM = V(4, 14, -30);
    const crash = burst(HIT.x, HIT.y, HIT.z, {flash: false, smokeColor: 0x8a8378, size: 1.6});
    const rubble = [0, 1, 2, 3, 4].map(i => { const r = mesh(rockGeo(THREE, .15 + hash(i, 110) * .15, 0), stone, HIT.x + (hash(i, 111) - .5) * 1.6, .1, HIT.z + (hash(i, 112) - .5) * 1.6); r.visible = false; return r; });
    // soldiers marching in through the gate
    const soldiers = [0, 1, 2, 3].map(i => { const p = createPerson(THREE, {shirt: 0x8a8f98, pants: 0x3a3530, hair: 0x2e2018, skin: [0xe0a47c, 0x8d5a3b, 0xf1c6a5, 0xc68a62][i]});
      mesh(new THREE.SphereGeometry(.15, 16, 10, 0, Math.PI * 2, 0, Math.PI / 2), plain(0x9aa0a8, {metalness: .8, roughness: .3}), 0, 1.68, 0, p.root);   // a helmet
      p.root.visible = false; root.add(p.root); return p; });
    const W = weather(["rain", "lightning", "snow"], {x: [-10, 10], z: [-6.4, 8], top: 12, cover: [[0, -11, 11, -6.4, 8]], bolt: [-3, -24], boltCam: [2.5, 1.3, 5]});   // from the courtyard, over the wall

    const anchors = {person: V(0, 0, 0), view: [[4, 2.6, 8.5], [0, 2, -5]], props: [V(-5.5, 0, -2.5)], sticker: V(3, 0, -3), look: V(0, 1.6, -3)};
    let dusk = 0, open = 0;
    return {anchors, background: bg.tex, fog, ...withMoments(anchors, {
      "gate": {run(st) { open = st.hold(.1, .7); gate.position.y = 3.2 * open; },
        shot: () => [[1.2, 1.7, 3], [0, 2, -7], [.8, 1.6, 2.2], [0, 2.3, -7]], part: () => V(0, 4, -6.6)},
      "torches": {run(st) { const k = st.hold(.1, .6); dusk = Math.max(dusk, st.hold(.02, .4)); torches.forEach((f, i) => f.set(clamp(k * 1.3 - i * .1), st.t)); },
        shot: () => [[-1.5, 1.8, 3.2], [-4.5, 2.4, -6.3], [-2, 1.9, 2.4], [-4.5, 2.6, -6.3]], part: () => V(-4.5, 3.3, -6.3)},
      "catapult": {run(st) {
          const f = st.on ? clamp((st.u - .05) / .5) : 0; ball.visible = st.on && f > 0 && f < 1;
          if (ball.visible) { ball.position.lerpVectors(FROM, HIT, f); ball.position.y += Math.sin(f * Math.PI) * 8; ball.rotation.set(st.t * 3, st.t * 2, 0); }
          crash.set(st.on ? clamp((st.u - .55) / .4) : 0); rubble.forEach(r => r.visible = (st.on && st.u > .55) || st.past);
        },
        shot: () => [[2.5, 1.6, 5.5], [-2, 4, -6], [2.2, 1.5, 5], [-4.5, 1, -2.5]], part: st => (st.u < .55 ? ball.position.clone() : HIT.clone()).add(V(0, 1.2, 0))},
      "soldiers": {run(st) {
          const on = st.on || st.past;
          soldiers.forEach((p, i) => { p.root.visible = on; if (!on) return;
            const k = st.on ? clamp(st.u * 1.3 - i * .1) : 1, z = mix1(-7.5, -2.6 + (i % 2) * .9, ease(k));
            p.root.position.set(i < 2 ? -1.4 - i * .9 : 1.4 + (i - 2) * .9, 0, z); p.root.rotation.y = 0;
            p.pose(st.on && k < 1 ? "walk" : "stand", {u: k, t: st.t + i * .3, since: st.since, mood: "calm", walk: 0}); });
          if (on && !open) gate.position.y = 3.2;   // they came through: the gate is up
        },
        shot: () => [[2.4, 1.8, 4.2], [0, 1.2, -5], [2, 1.7, 3.6], [0, 1.2, -3.5]], part: () => soldiers[0].root.position.clone().add(V(0, 2.2, 0))},
      ...W.defs,
    }, sts => {
      banners.forEach((m, i) => { const a = m.geometry.attributes.position, b = m.userData.base;
        for (let v = 0; v < a.count; v++) a.setZ(v, Math.sin(b[v * 3 + 1] * 2 + sts["gate"].t * 2.5 + i) * .08 * (1.1 - b[v * 3 + 1] / 2.2)); a.needsUpdate = true; });
      const {storm, flash} = W.sky(), grey = c => c.lerp(new THREE.Color(0x56606c), storm * .7).lerp(new THREE.Color(0xe8eeff), flash * .6);
      bg.set(grey(along([0x6a9fd8, 0x141a33], dusk)), grey(along([0xd8e6f2, 0x3a3048], dusk))); fog.color.copy(grey(along([0xd8e2ec, 0x1e1e2e], dusk)));
      hemi.intensity = .8 * (1 - .75 * dusk) * (1 - .4 * storm); day.intensity = 2.4 * (1 - .93 * dusk) * (1 - .7 * storm);
      sts["gate"].dim((1 - .8 * dusk) * (1 - .45 * storm)); dusk = 0;
    })};
  },

  hospital({THREE, root, box, mesh, plain, glow, sky, sun, lamp, V, mats, canvasTex, gradient, hash, withMoments, someone}) {
    const floor = mats.get("marble tiles", 1, 1).clone(); floor.color = new THREE.Color(0xcfd8d6);
    box(9, .1, 8, floor, 0, -.05, 0, {tile: 1});
    const wall = mats.get("painted wall", 1, 1).clone(); wall.color = new THREE.Color(0xd9ebe4);
    box(9, 3, .15, wall, 0, 1.5, -3.6, {tile: 2});
    box(.15, 3, 2.6, wall, -4.5, 1.5, -2.4, {tile: 2}); box(.15, 3, 3.8, wall, -4.5, 1.5, 2.2, {tile: 2}); box(.15, .9, 1.2, wall, -4.5, 2.55, -.5, {tile: 2});   // a doorway at z -1.1 .. .1
    box(9, .12, .02, plain(0x7fb8a8), 0, 1.0, -3.52);   // a stripe
    // a window with the sky (an ambulance's lights flash through it)
    const pane = new THREE.MeshBasicMaterial({map: gradient("#8cc4ee", "#e4f0fa")});
    box(1.8, 1.3, .04, pane, 2.4, 1.8, -3.56, {shadow: false}); box(1.9, .06, .08, plain(0xffffff), 2.4, 1.13, -3.52); box(.05, 1.3, .06, plain(0xffffff), 2.4, 1.8, -3.53);
    // the bed: frame, mattress, pillow, blanket
    const frame = plain(0xc9ced4, {metalness: .5, roughness: .35});
    box(2.1, .08, .95, frame, -.9, .55, -2.4); for (const [x, z] of [[-1.9, -2.85], [-1.9, -1.95], [.1, -2.85], [.1, -1.95]]) box(.05, .55, .05, frame, x, .28, z);
    box(.05, .6, .95, frame, -1.95, .85, -2.4);
    box(2, .18, .9, plain(0xf4f6f8), -.9, .68, -2.4); box(.45, .12, .6, plain(0xffffff), -1.6, .82, -2.4); box(1.3, .06, .92, plain(0x7fa8d8, {roughness: .9}), -.4, .79, -2.4);
    // the heart monitor: a green trace that sweeps across, a beep light
    const ecgC = document.createElement("canvas"); ecgC.width = 512; ecgC.height = 256; const eg = ecgC.getContext("2d");
    const ecgTex = new THREE.CanvasTexture(ecgC); ecgTex.colorSpace = THREE.SRGBColorSpace;
    const beat = x => { const p = x % 1; return p < .08 ? 0 : p < .1 ? -.15 : p < .12 ? 1 : p < .14 ? -.35 : p < .3 ? .12 * Math.sin((p - .14) / .16 * Math.PI) : 0; };
    let ecgOn = 0;
    const drawECG = (t, k) => {
      eg.fillStyle = "#06140e"; eg.fillRect(0, 0, 512, 256); eg.strokeStyle = "rgba(60,255,140,.12)"; eg.lineWidth = 1;
      for (let x = 0; x < 512; x += 32) { eg.beginPath(); eg.moveTo(x, 0); eg.lineTo(x, 256); eg.stroke(); }
      if (k > 0) { eg.strokeStyle = "#3cff8c"; eg.lineWidth = 4; eg.shadowColor = "#3cff8c"; eg.shadowBlur = 10; eg.beginPath();
        for (let x = 0; x <= 512; x += 2) { const y = 150 - beat(t * 1.2 - (512 - x) / 512 * 2.4) * 110 * k; x ? eg.lineTo(x, y) : eg.moveTo(x, y); } eg.stroke(); eg.shadowBlur = 0;
        eg.fillStyle = "#3cff8c"; eg.font = "bold 40px Arial"; eg.fillText(k > .5 ? "72" : "--", 420, 50); }
      ecgTex.needsUpdate = true;
    };
    drawECG(0, 0);
    box(.06, 1.4, .06, frame, .55, .7, -3.1); box(.6, .42, .12, plain(0x2a2e33), .55, 1.55, -3.1);
    const screen = mesh(new THREE.PlaneGeometry(.52, .34), new THREE.MeshBasicMaterial({map: ecgTex}), .55, 1.55, -3.035); screen.castShadow = false;
    const beepMat = new THREE.MeshStandardMaterial({color: 0x330000, emissive: 0xff3030, emissiveIntensity: 0});
    mesh(new THREE.SphereGeometry(.025, 12, 8), beepMat, .8, 1.72, -3.04);
    // the drip: a stand, a bag, a tube, drops falling in the chamber
    box(.04, 2, .04, frame, -2.4, 1, -1.7); box(.3, .03, .03, frame, -2.4, 1.98, -1.7);
    const bag = mesh(new THREE.CapsuleGeometry(.1, .2, 6, 12), new THREE.MeshPhysicalMaterial({color: 0xe8f6ff, transmission: .6, roughness: .1, thickness: .1}), -2.4, 1.78, -1.62);
    const chamber = mesh(new THREE.CylinderGeometry(.025, .025, .1, 12), new THREE.MeshPhysicalMaterial({color: 0xffffff, transmission: .8, roughness: .05, thickness: .05}), -2.4, 1.5, -1.62);
    const drop = mesh(new THREE.SphereGeometry(.012, 10, 8), plain(0xbfe6ff, {roughness: .1}), -2.4, 1.54, -1.62); drop.visible = false;
    const tubeCurve = new THREE.CatmullRomCurve3([V(-2.4, 1.45, -1.62), V(-2.3, 1.0, -1.7), V(-1.7, .95, -2.0), V(-1.2, .9, -2.1)]);
    mesh(new THREE.TubeGeometry(tubeCurve, 30, .006, 6), plain(0xf0f4f8, {roughness: .3}), 0, 0, 0);
    // an X-ray lightbox on the wall: a chest X-ray when it lights up
    const xray = canvasTex(256, 320, (g, w, h) => { g.fillStyle = "#0a0d12"; g.fillRect(0, 0, w, h); g.strokeStyle = "rgba(220,235,255,.85)"; g.lineCap = "round";
      g.lineWidth = 10; g.beginPath(); g.moveTo(128, 30); g.lineTo(128, 290); g.stroke();   // spine
      for (let i = 0; i < 9; i++) { const y = 70 + i * 24; g.lineWidth = 6; for (const s of [-1, 1]) { g.beginPath(); g.moveTo(128, y); g.bezierCurveTo(128 + s * 50, y - 14, 128 + s * 95, y + 8, 128 + s * 88, y + 34); g.stroke(); } }
      g.lineWidth = 8; for (const s of [-1, 1]) { g.beginPath(); g.moveTo(128, 60); g.lineTo(128 + s * 80, 48); g.stroke(); }   // collarbones
      g.fillStyle = "rgba(200,220,255,.15)"; g.beginPath(); g.ellipse(112, 190, 30, 38, 0, 0, 7); g.fill(); });
    box(.9, 1.1, .06, plain(0xe0e4e8), -3.2, 1.75, -3.52);
    const lightbox = new THREE.MeshStandardMaterial({color: 0x000000, emissive: 0xffffff, emissiveMap: xray, emissiveIntensity: 0});
    mesh(new THREE.PlaneGeometry(.78, .98), lightbox, -3.2, 1.75, -3.485).castShadow = false;
    // ceiling lights, daylight, the ambulance's red and blue
    for (const x of [-2, 1.5]) box(1.2, .04, .6, glow(0xfafcff, 1.3), x, 2.98, -1.2, {shadow: false});
    const hemi = sky(0xf4fbff, 0x9aa8a4, .85); sun(0xfff6ea, 1.6, 4, 7, -10, 8); lamp(0xf8fbff, 3, 0, 2.7, -1, 9);
    const sirenR = new THREE.PointLight(0xff2020, 0, 9, 1.4), sirenB = new THREE.PointLight(0x2050ff, 0, 9, 1.4);
    sirenR.position.set(1.8, 1.8, -3.2); sirenB.position.set(3, 1.8, -3.2); root.add(sirenR, sirenB);
    // the doctor
    const doctor = someone(0, {shirt: 0xf6f8fa, pants: 0x2d8a8a, hair: 0x3a2a1e, skin: 0xc68a62}); doctor.root.visible = false; root.add(doctor.root);
    const DOOR = V(-5.4, 0, -.5), BEDSIDE = V(-1.1, 0, -1.3);

    const anchors = {person: V(.6, 0, -.2), view: [[3.8, 2.2, 5], [-.6, 1.2, -2]], props: [V(-.9, .8, -2.4), V(.55, 1.55, -3.1)], sticker: V(1.8, 1, -2.4), look: V(-.5, 1.2, -2), ceiling: 2.9};
    return {anchors, background: new THREE.Color(0x26302e), ...withMoments(anchors, {
      "heart monitor": {run(st) { ecgOn = Math.max(ecgOn, st.hold(.03, .15)); },
        shot: () => [[1.3, 1.6, -1.6], [.55, 1.55, -3.1], [1.1, 1.58, -2.0], [.55, 1.55, -3.1]], part: () => V(.55, 1.85, -3.08)},
      "doctor": {run(st) {
          const on = st.on || st.past; doctor.root.visible = on; if (!on) return;
          const k = st.on ? smooth(.05, .7, st.u) : 1; doctor.root.position.lerpVectors(DOOR, BEDSIDE, k);
          doctor.root.rotation.y = k < 1 ? Math.atan2(BEDSIDE.x - DOOR.x, BEDSIDE.z - DOOR.z) : .9;
          if (doctor.real && st.on && k < 1) doctor.pose("stroll", {t: k * DOOR.distanceTo(BEDSIDE)});
          else doctor.pose(st.on && k < 1 ? "walk" : st.on ? "point" : "stand", {u: st.u, t: st.t, since: st.since, mood: "calm", walk: 0});
        },
        shot: () => [[2.4, 1.7, 3.2], [-2.6, 1.2, -1], [2.1, 1.7, 2.8], [-1.4, 1.2, -1.4]], part: () => doctor.root.position.clone().add(V(0, 2.1, 0))},
      "x-ray": {run(st) { lightbox.emissiveIntensity = 1.3 * st.hold(.08, .25); },
        shot: () => [[-3.1, 1.75, -1.0], [-3.2, 1.75, -3.5], [-3.15, 1.75, -1.5], [-3.2, 1.75, -3.5]], part: () => V(-3.2, 2.42, -3.48)},   // clear of the drip stand
      "drip": {run(st) {
          const on = st.on || st.past; const fall = (st.t * 1.3) % 1; drop.visible = on && st.on; drop.position.y = 1.54 - fall * .07;
          bag.scale.y = 1 - .25 * (st.on ? st.u : st.past ? 1 : 0);
        },
        shot: () => [[-1.6, 1.6, -.4], [-2.4, 1.6, -1.65], [-1.9, 1.6, -.8], [-2.4, 1.55, -1.65]], part: () => V(-2.4, 2.1, -1.6)},
      "siren": {run(st) { const on = st.on && st.u > .05, ph = Math.floor(st.t * 4) % 2;
          sirenR.intensity = on && ph ? 9 : 0; sirenB.intensity = on && !ph ? 9 : 0; pane.color.setRGB(on ? (ph ? 1 : .55) : 1, on ? .6 : 1, on ? (ph ? .6 : 1) : 1); },
        shot: () => [[.8, 1.6, .8], [2.4, 1.8, -3.5], [.6, 1.6, .4], [2.4, 1.8, -3.5]], part: () => V(2.4, 2.6, -3.5)},
    }, sts => {
      const mon = sts["heart monitor"]; drawECG(mon.t, ecgOn); ecgOn = 0;
      beepMat.emissiveIntensity = (mon.on || mon.past) && (mon.t * 1.2) % 1 < .12 ? 3 : 0;
    })};
  },
};

export const SET_NAMES = Object.keys(SETS);
