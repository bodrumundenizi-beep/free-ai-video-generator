// Photo places (5.8): a 360 photo as the world behind the person (Poly Haven, CC0), its own light on
// everything, 3D models standing in it, and people passing by. A place is data (place.json beside its
// files, made by the library builder), so a new one needs no code:
//   {back, light, half, height, room, back_by: metres the photo stands further away, sun: {dir, colour, strength}, up, outdoor,
//    props: [{file | made, x, z, turn, size, y}], walkers: [[z, speed], ...], sitters, standers: [[x, z, turn], ...],
//    cars: [{file, turn, length}], lanes: [[z, way, speed], [..]], passers: [[z, way, speed], ...], events: [moments it can show]}
// The photo stands around the camera's usual spot, not around the person: from there it looks as it was
// taken, and the camera only moves a little from it.
import {GLTFLoader} from "../lib/GLTFLoader.js";
import {RGBELoader} from "../lib/RGBELoader.js";

export const EYE = 3.4;   // metres from the person to where the photo was taken

// Older models keep their colours in an extension GLTFLoader dropped (specular-glossiness): read as plain
// ones, else a car comes out white all over
const oldColours = THREE => parser => ({name: "KHR_materials_pbrSpecularGlossiness", extendMaterialParams(n, params) {
  const old = parser.json.materials[n].extensions?.KHR_materials_pbrSpecularGlossiness;
  if (!old) return Promise.resolve();
  const [r, g, b, a] = old.diffuseFactor || [1, 1, 1, 1];
  params.color = new THREE.Color().setRGB(r, g, b, THREE.LinearSRGBColorSpace); params.opacity = a;
  params.metalness = 0; params.roughness = old.specularGlossinessTexture ? .35 : 1 - (old.glossinessFactor ?? 1);
  return old.diffuseTexture ? parser.assignTexture(params, "map", old.diffuseTexture, THREE.SRGBColorSpace) : Promise.resolve();
}});

// everything a place needs from disk, before the (synchronous) set is built
export async function loadPlace(THREE, renderer, spec) {
  const all = [...spec.props, ...(spec.cars || [])];
  const [back, light, ...models] = await Promise.all([
    new THREE.TextureLoader().loadAsync(spec.back), new RGBELoader().loadAsync(spec.light),
    ...all.map(p => p.file ? new GLTFLoader().register(oldColours(THREE)).loadAsync(p.file) : null)]);
  back.colorSpace = THREE.SRGBColorSpace; back.anisotropy = renderer.capabilities.getMaxAnisotropy();
  light.mapping = THREE.EquirectangularReflectionMapping;
  const pmrem = new THREE.PMREMGenerator(renderer), environment = pmrem.fromEquirectangular(light).texture;
  light.dispose(); pmrem.dispose();
  return {...spec, back, environment, models, carModels: models.slice(spec.props.length), build: photoPlace};
}

// the photo as a half dome whose lower part lies flat: the ground up to `room` metres, then it stands up
function domeGeo(THREE, half, height, room) {
  const cols = 160, rows = 160, pos = [], uv = [], idx = [], far = Math.max(60, room * 1.5), wide = half * Math.PI / 180;
  for (let r = 0; r <= rows; r++) for (let c = 0; c <= cols; c++) {
    const phi = (r / rows - .5) * Math.PI, a = (c / cols * 2 - 1) * wide;
    const down = -Math.sin(phi), flat = Math.cos(phi);
    // along this ray: to the ground when it is near enough, else to a wall `room` metres away, then the sky
    let d = far;
    if (down > 1e-4 && height * flat / down <= room) d = height / down;
    else if (down > -.2) d = room / flat;
    else d = Math.min(far, room / flat);
    pos.push(Math.sin(a) * flat * d, -down * d, -Math.cos(a) * flat * d); uv.push(c / cols, r / rows);
  }
  for (let r = 0; r < rows; r++) for (let c = 0; c < cols; c++) { const k = r * (cols + 1) + c; idx.push(k, k + 1, k + cols + 1, k + 1, k + cols + 2, k + cols + 1); }
  const g = new THREE.BufferGeometry();
  g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3)); g.setAttribute("uv", new THREE.Float32BufferAttribute(uv, 2)); g.setIndex(idx);
  return g;
}

// where nobody can be: slow looks around instead of a person ([from pos, from target, to pos, to target])
const TOUR = h => [
  [[-1.2, h, 4.2], [-3, h + .6, -14], [.6, h + .3, 2.6], [3, h + 1.4, -14]],
  [[1.2, h * .6, 3], [7, h + 2, -14], [.4, h * .7, 2.2], [4, h + 3, -14]],
  [[0, h + 1.6, 4.4], [0, h * .3, -8], [0, h + .4, 2.4], [1.5, h + 2.2, -14]],
  [[-.6, h * .5, 2.8], [-8, h + .4, -12], [-.2, h * .8, 2.6], [-2, h + 1.8, -14]]];

// things no free library has, drawn here; each stands on the ground at 0, 0
const MADE = {
  "parasol"({THREE, mesh, plain, canvasTex, V}, g) {
    const stripes = canvasTex(512, 16, (c, w, h) => { for (let i = 0; i < 16; i++) { c.fillStyle = i % 2 ? "#f4efe4" : "#c8402f"; c.fillRect(i * w / 16, 0, w / 16 + 1, h); } });
    const pole = mesh(new THREE.CylinderGeometry(.022, .022, 2.1, 20), plain(0xd9d4c8, {roughness: .5}), 0, 1, 0, g);
    const top = new THREE.Group(); top.position.y = 2.02; top.rotation.z = .18; g.add(top); pole.rotation.z = .04;
    const pts = []; for (let k = 0; k <= 12; k++) { const t = k / 12; pts.push(new THREE.Vector2(.02 + 1.15 * t, -.46 * t * t)); }
    mesh(new THREE.LatheGeometry(pts, 48), plain(0xffffff, {map: stripes, side: THREE.DoubleSide, roughness: .9}), 0, .05, 0, top);
    mesh(new THREE.SphereGeometry(.035, 20, 14), plain(0xf4efe4), 0, .07, 0, top);
  },
  "towel"({THREE, mesh, plain, canvasTex}, g) {
    const cloth = canvasTex(256, 128, (c, w, h) => { c.fillStyle = "#2f7fa8"; c.fillRect(0, 0, w, h); c.fillStyle = "#f2ead8"; for (let i = 0; i < 5; i++) c.fillRect(18 + i * 50, 0, 18, h); });
    const geo = new THREE.PlaneGeometry(1.75, .85, 50, 24), p = geo.attributes.position;
    for (let i = 0; i < p.count; i++) p.setZ(i, .02 + .012 * Math.sin(p.getX(i) * 9 + p.getY(i) * 4) + .008 * Math.sin(p.getY(i) * 17));
    geo.computeVertexNormals();
    mesh(geo, plain(0xffffff, {map: cloth, roughness: 1, side: THREE.DoubleSide}), 0, 0, 0, g).rotation.x = -Math.PI / 2;
  },
  // stone blocks in steps, worn and sandy (a real one has about 200 rows; 60 read the same from here)
  "pyramid"({THREE, mesh, plain, canvasTex, hash}, g, {size = 40}) {
    const stone = canvasTex(512, 64, (c, w, h) => { for (let i = 0; i < 24; i++) { const k = 150 + hash(i, 5) * 60; c.fillStyle = `rgb(${k + 32},${k + 8},${k - 34})`; c.fillRect(i * w / 24, 0, w / 24 - 2, h - 4); } });
    stone.wrapS = THREE.RepeatWrapping;
    const rows = 60, half = size * .79;
    for (let i = 0; i < rows; i++) {
      const t = stone.clone(); t.needsUpdate = true; t.repeat.x = Math.max(1, Math.round((rows - i) / 8)); t.offset.x = hash(i, 7);
      const w = 2 * half * (1 - i / rows) + (hash(i, 9) - .5) * .5;
      mesh(new THREE.BoxGeometry(w, size / rows, w), plain(0xffffff, {map: t, roughness: 1}), 0, size * (i + .5) / rows, 0, g);
    }
  },
  // a mountain with a glowing crater, rivers of lava and a tall column of smoke
  "volcano"({THREE, mesh, mats, smoke}, g) {
    const H0 = 24, R0 = 60, geo = new THREE.CylinderGeometry(7, R0, H0, 640, 110, true), p = geo.attributes.position, c = [], lava = [];
    // gullies running down the slope: many round the mountain, only a little wavy on the way down
    const ridge = (a, y) => Math.sin(a * 11 + Math.sin(y * .25) * .9) * .5 + Math.sin(a * 29 + Math.sin(y * .4 + 2) * 1.2) * .3 + Math.sin(a * 67 + Math.sin(y * .7) * 1.4) * .2;
    for (let i = 0; i < p.count; i++) {
      const y = (p.getY(i) + H0 / 2) / H0, a = Math.atan2(p.getX(i), p.getZ(i)), r = 7 + (R0 - 7) * Math.pow(1 - y, 1.35);
      const lump = Math.sin(a * 5 + y * 6) * Math.sin(y * 11 + a * 2) * .07 + Math.sin(a * 13 - y * 17) * Math.sin(y * 23) * .035;
      const b = r * (1 + (.11 * ridge(a, y * 20) + lump) * (1 - y * .6)); p.setXYZ(i, Math.sin(a) * b, y * H0 + (y > .9 ? (y - .9) * 14 * ridge(a * .7, 3) : 0), Math.cos(a) * b);
      const k = .06 + .035 * ridge(a, y * 20) + .2 * lump; c.push(k * 1.1, k * .9, k * .84);
      const run = Math.min(...[-.55, .1, .75].map((m, n) => Math.abs(a - m - .12 * Math.sin(y * 7 + n * 2)) * r / (.35 + .5 * y)));
      lava.push(run < 1 && y > .12 + .1 * Math.sin(a * 5) ? 1 - run : 0);
    }
    geo.setAttribute("color", new THREE.Float32BufferAttribute(c, 3)); geo.setAttribute("lava", new THREE.Float32BufferAttribute(lava, 1)); geo.computeVertexNormals();
    const hot = {value: 0}, rock = mats.get("rock", 40, 9).clone(); rock.vertexColors = true; rock.color.setScalar(2.2);
    rock.onBeforeCompile = s => {
      s.uniforms.hot = hot;
      s.vertexShader = "attribute float lava; varying float vLava; varying float vH;\n" + s.vertexShader.replace("#include <begin_vertex>", "#include <begin_vertex>\nvLava = lava; vH = position.y;");
      s.fragmentShader = "uniform float hot; varying float vLava; varying float vH;\n" + s.fragmentShader.replace("#include <emissivemap_fragment>",
        "float f = smoothstep(.15, .8, vLava) * (.8 + .2 * sin(vH * 2. + hot * 2.5)); totalEmissiveRadiance += vec3(3.2, .55, .06) * f + vec3(1.2, .2, .02) * smoothstep(.0, .5, vLava) * .4;");
    };
    mesh(geo, rock, 0, -.5, 0, g);
    const mouth = mesh(new THREE.CircleGeometry(7, 60), new THREE.MeshBasicMaterial({color: 0xff7a20}), 0, H0 - 1.4, 0, g); mouth.rotation.x = -Math.PI / 2; mouth.castShadow = false;
    const glow = new THREE.PointLight(0xff5a1a, 60, 60, 1.6); glow.position.set(0, H0 + 4, 4); g.add(glow);
    const ash = smoke(0, H0 - 1, 0, {n: 46, rise: 34, spread: 9, size: 13, speed: .045, color: 0x2a2422, parent: g});
    const sparks = smoke(0, H0 - 2, 0, {n: 60, rise: 13, spread: 7, size: .55, speed: .3, color: 0xff8a2a, add: true, parent: g});
    return t => { hot.value = t; glow.intensity = 60 * (.85 + .15 * Math.sin(t * 5)); ash.set(1, t + 40); sparks.set(1, t + 40); };
  },
  "beach ball"({THREE, mesh, plain, canvasTex}, g) {
    const skin = canvasTex(384, 16, (c, w, h) => ["#e8402f", "#f7f4ee", "#f2b632", "#f7f4ee", "#2f7fc8", "#f7f4ee"].forEach((k, i) => { c.fillStyle = k; c.fillRect(i * w / 6, 0, w / 6 + 1, h); }));
    const b = mesh(new THREE.SphereGeometry(.19, 48, 32), plain(0xffffff, {map: skin, roughness: .35}), 0, .18, 0, g); b.rotation.set(.5, .3, .4);
  },
};

// a photo is brighter, darker or another colour than it was taken (a storm, Mars): less colour, then tinted.
// A whiteboard in it (board: its corners in the photo) can be wiped clean and written on: each pixel's direction
// from where the photo was taken is followed to the board's flat surface, so the writing lies on the board itself.
function photoMaterial(THREE, map, board, half) {
  const mat = new THREE.MeshBasicMaterial({map, toneMapped: false, fog: false, side: THREE.DoubleSide, depthWrite: false}), gray = {value: 0};
  const U = {boardOn: {value: 0}, boardMap: {value: null}, boardA: {value: new THREE.Vector4()}, boardY: {value: new THREE.Vector2()}, boardPen: {value: new THREE.Vector3(0, 0, 2)}};
  if (board) {   // the board's left and right edges (yaw), how much nearer its right edge is, its top and bottom
    const W = map.image.width, H = map.image.height, wide = half * Math.PI / 180, yaw = x => (x / W * 2 - 1) * wide, up = y => Math.tan((.5 - y / H) * Math.PI);
    const [tl, tr, br, bl] = board, k = (up(tl[1]) / up(tr[1]) + up(bl[1]) / up(br[1])) / 2;
    U.boardA.value.set((yaw(tl[0]) + yaw(bl[0])) / 2, (yaw(tr[0]) + yaw(br[0])) / 2, k, wide);
    U.boardY.value.set((up(tl[1]) + k * up(tr[1])) / 2, (up(bl[1]) + k * up(br[1])) / 2);
  }
  mat.onBeforeCompile = s => {
    Object.assign(s.uniforms, {gray}, U);
    s.fragmentShader = "uniform float gray, boardOn; uniform sampler2D boardMap; uniform vec4 boardA; uniform vec2 boardY; uniform vec3 boardPen;\n" + s.fragmentShader.replace("#include <map_fragment>", `
      vec4 px = texture2D(map, vMapUv);
      if (boardOn > 0.) {
        float a = (vMapUv.x * 2. - 1.) * boardA.w, e = (vMapUv.y - .5) * 3.14159265;
        vec2 h = vec2(sin(a), -cos(a)), L = vec2(sin(boardA.x), -cos(boardA.x)), D = boardA.z * vec2(sin(boardA.y), -cos(boardA.y)) - L;
        float det = D.x * h.y - h.x * D.y, t = (D.x * L.y - L.x * D.y) / det, s = (h.x * L.y - h.y * L.x) / det;
        float bv = (t * tan(e) - boardY.y) / (boardY.x - boardY.y);
        float inside = step(0., t) * step(.006, s) * step(s, .994) * step(.01, bv) * step(bv, .99);
        px.rgb = mix(px.rgb, texture2D(map, vMapUv, 5.).rgb * 1.02, inside * boardOn);   // wiped: the board's own light, no old writing
        vec4 ink = texture2D(boardMap, vec2(s, bv));
        float hidden = step(boardPen.y, bv) * step(bv, boardPen.x) * smoothstep(boardPen.z - .006, boardPen.z, s);   // right of the pen, in its row
        px.rgb = mix(px.rgb, ink.rgb, ink.a * inside * (1. - hidden));
      }
      px.rgb = mix(px.rgb, vec3(dot(px.rgb, vec3(.2126, .7152, .0722))), gray); diffuseColor *= px;`);
  };
  return {mat, gray, U};
}

// an explainer's board lines, written by hand on the photo's whiteboard: up to ROWS, then a clean board.
// The newest one is written left to right while its line is said, and the camera turns to the board.
const ROWS = 3, CW = 2048, CH = 1000, EDGE = 60, ROW = (CH - 2 * EDGE) / ROWS;
function whiteboard(THREE, U, place) {
  const canvas = document.createElement("canvas"); canvas.width = CW; canvas.height = CH;
  const c = canvas.getContext("2d"), tex = new THREE.CanvasTexture(canvas); tex.colorSpace = THREE.SRGBColorSpace; tex.anisotropy = 8;
  U.boardMap.value = tex;
  let drawn = null, widths = [];
  const draw = rows => {
    c.clearRect(0, 0, CW, CH); c.fillStyle = "#1c2f78"; c.textBaseline = "middle"; widths = [];
    rows.forEach((text, r) => {
      let size = 220; do { c.font = `${size}px "Segoe Print", "Ink Free", "Comic Sans MS", cursive`; size -= 6; } while (c.measureText(text).width > CW - 2 * EDGE && size > 50);
      c.fillText(text, EDGE, EDGE + (r + .55) * ROW); widths.push(c.measureText(text).width);
    });
    tex.needsUpdate = true; drawn = rows.join("\n");
  };
  // from just behind the photo's own spot to the board while the line is written, then back round to the person
  const [tl, tr] = place.board, mid = ((tl[0] + .45 * (tr[0] - tl[0])) / place.backWidth * 2 - 1) * place.half * Math.PI / 180;
  const at = [Math.sin(mid) * 6, 1.65, EYE - (place.back_by || 0) - Math.cos(mid) * 6], mix = (a, b, k) => a.map((v, n) => v + (b[n] - v) * k);
  const shot = st => {
    const k = smooth(.62, .9, st.u), pos = mix(mix([.2, 1.75, EYE + 1.5], [.3, 1.72, EYE + 1.1], smooth(0, .62, st.u)), [.4, 1.55, EYE], k);
    const target = mix(at, [0, 1.2, 0], k); return [pos, target, pos, target];
  };
  return {"board": {shot, run(st) {
    const {scenes: S, i, u} = st;
    U.boardOn.value = S.some(x => x.board) ? 1 : 0;
    const mine = S.slice(0, i + 1).filter(x => x.board).map(x => x.board);
    const page = Math.floor(Math.max(0, mine.length - 1) / ROWS), rows = mine.slice(page * ROWS);
    if (rows.join("\n") !== drawn) draw(rows);
    const r = rows.length - 1, pen = U.boardPen.value;
    if (!S[i].board || r < 0) { pen.set(0, 0, 2); return; }
    pen.set(1 - (EDGE + r * ROW) / CH, 1 - (EDGE + (r + 1) * ROW) / CH, (EDGE + widths[r] * smooth(.08, .55, u) + (u > .55 ? 60 : 0)) / CW);
  }}};
}

// a road with real cars: {defs: its moments, sky(): how dark the night made it}. Moments as in the hand-made street,
// but behind the person, where the photo's road is. Events happen in the far lane, which fits a tall picture whole.
function road(H, place) {
  const {THREE, root, sprite, smoke, someone, light} = H, [near, far] = place.lanes, SPAN = 84, clamp = v => Math.max(0, Math.min(1, v));
  const ready = place.cars.map((c, n) => {   // front to +x, real length, wheels on the ground
    const turned = new THREE.Group(), g = new THREE.Group(), m = place.carModels[n].scene; turned.rotation.y = c.turn * Math.PI / 180; turned.add(m); g.add(turned);
    m.traverse(o => { if (o.isMesh) o.castShadow = o.receiveShadow = true; });
    const b = new THREE.Box3().setFromObject(g, true), k = c.length / (b.max.x - b.min.x);
    g.scale.setScalar(k); g.position.set(-(b.min.x + b.max.x) / 2 * k, -b.min.y * k, -(b.min.z + b.max.z) / 2 * k);
    return {g, long: c.length, wide: (b.max.z - b.min.z) * k};
  });
  const lamps = [];
  const car = (n, [z, way]) => {
    const {g, long, wide} = ready[n % ready.length], outer = new THREE.Group(); outer.add(g.clone(true)); outer.rotation.y = way > 0 ? 0 : Math.PI; outer.position.z = z; outer.visible = false; root.add(outer);
    for (const s of [-1, 1]) for (const [x, c, size] of [[long / 2 + .03, 0xfff0cc, .8], [-long / 2 - .03, 0xff2a1a, .45]]) { const l = sprite(c, {add: true, parent: outer}); l.position.set(x, .68, s * wide * .36); l.scale.setScalar(size); lamps.push([l, x < 0]); }
    return {outer, long, way};
  };
  const each = light ? 5 : 9, flow = [near, far].flatMap((lane, a) => Array.from({length: each}, (_, n) => ({...car(n * 2 + a, lane), lane, n})));
  const first = car(0, far), second = car(1, far), hit = -(first.long - 1.4), steam = smoke(0, .8, far[0] + .3, {n: 26, rise: 2.6, spread: 1.6, color: 0x9a9a9a, size: .9});
  const skid = [-.6, .6].map(s => { const m = new THREE.Mesh(new THREE.PlaneGeometry(1, .2), new THREE.MeshBasicMaterial({color: 0x111111, transparent: true, opacity: .5, depthWrite: false})); m.rotation.x = -Math.PI / 2; m.position.set(0, .012, far[0] + s); m.visible = false; root.add(m); return m; });
  // Clear of the presenter (who stands at z = 0), and all on one side walk the same way, equally fast and spaced: nobody
  // walks through anybody (on the HP's street they did, 2026-12-24).
  const passers = (place.passers || []).slice(0, light ? 3 : 9).map(([z], n) => ({p: someone(n), z: z < 0 ? Math.min(z, -.62) : Math.max(z, .62), way: z < 0 ? 1 : -1, speed: z < 0 ? 1.15 : 1.25}));
  for (const way of [1, -1]) passers.filter(p => p.way === way).forEach((p, k, side) => { p.from = k * 12 / side.length; });
  for (const {p} of passers) { p.root.visible = false; root.add(p.root); }
  let night = 0, stopped = false;
  // braking steadily from 26 m away to `end`, there at u = till; the nose dips and rocks back
  const brake = (c, u, till, end) => {
    const p = clamp(u / till), x = end + 26 * (1 - p) * (1 - p), from = end + 26 * .75 * .75 + c.long * .3;
    c.outer.visible = true; c.outer.position.x = x; c.outer.rotation.z = p < 1 ? -.022 : -.022 * Math.exp(-(u - till) * 9) * Math.cos((u - till) * 40);
    skid.forEach(m => { m.visible = p > .25; const to = x + c.long * .3; m.scale.x = Math.max(.01, from - to); m.position.x = (from + to) / 2; });
  };
  const shot = () => [[-.9, 2.1, 5.6], [.1, .9, far[0]], [-.5, 2, 5], [0, .9, far[0]]];
  const defs = {
    "night": {run(st) { night = st.hold(.05, .6); }},
    "car brakes": {shot, run(st) {
      first.outer.visible = second.outer.visible = false; skid.forEach(m => { m.visible = false; }); steam.set(0, 0); stopped = st.on;
      if (st.on) brake(first, st.u, .5, .4);
    }},
    "car crash": {shot, run(st) {   // the first one brakes, the one behind doesn't in time
      if (!st.on) return;
      stopped = true; const at = .42, push = st.u > at ? 1.1 * (1 - Math.exp(-(st.u - at) * 16)) : 0, gap = (first.long + second.long) / 2 - .22;
      brake(first, st.u, .34, hit / 2); first.outer.position.x -= push;
      second.outer.visible = true; second.outer.position.x = hit / 2 + gap - push + (st.u < at ? 34 * (at - st.u) / at : 0);
      const jolt = st.u > at ? Math.exp(-(st.u - at) * 12) : 0; second.outer.rotation.z = -.07 * jolt; first.outer.rotation.z += .045 * jolt; second.outer.rotation.y = Math.PI + .09 * (st.u > at ? 1 - jolt : 0);
      steam.group.position.x = hit / 2 + gap - push - second.long / 2 + .3; steam.set(clamp((st.u - at) * 6), st.t + 20);
    }},
    "traffic": {shot: () => [[.8, 2.2, 5.4], [-.6, 1, -6], [.2, 2.1, 4.8], [-.2, 1, -6]], run(st) {   // once it has come, a few cars keep driving
      for (const {outer, lane: [z, way, speed], n} of flow) {
        outer.visible = !stopped && (st.on || st.past && n % 3 === 0); if (!outer.visible) continue;
        outer.position.set(way * ((st.t * speed + n * SPAN / each + (z === near[0] ? 0 : 6)) % SPAN - SPAN / 2), 0, z);
      }
    }},
    "crowd": {shot: () => [[1.5, 1.9, 3.9], [-3.4, 1, -2.2], [1.2, 1.9, 3.6], [-3.2, 1, -2.2]], run(st) {
      passers.forEach(({p, z, way, speed, from}, n) => {
        p.root.visible = st.on; if (!st.on) return;
        const d = (st.t * speed + from) % 12; p.root.position.set(way * (d - 6) - 3.4, 0, z); p.root.rotation.y = way * Math.PI / 2;
        if (p.real) p.pose("stroll", {t: st.t * speed + n * 1.7}); else p.pose("walk", {u: .5, t: st.t, walk: 0});
      });
    }},
  };
  return {defs, dark() { for (const [l, rear] of lamps) l.material.opacity = (rear ? .5 : .25) + .5 * night; return night; }};
}

// moments every place of a kind shares (places.shared in Python says which): the sky's light changes, the lights
// go out, a smoke alarm, a crowd walking by, an earthquake. {defs, look: how far each has gone, shake(t): ground offset}
function common(H, place, firstPerson) {
  const {THREE, root, V, someone, smoke, light} = H, names = place.shared || [], defs = {};
  const look = {sunset: 0, night: 0, out: 0, smoke: 0, quake: 0};
  if (names.includes("sunset")) defs["sunset"] = {run(st) { look.sunset = st.hold(.05, .7); }};
  if (names.includes("night")) defs["night"] = {run(st) { look.night = st.hold(.05, .6); }};
  // the lights blink hard a few times, then go out for good; the camera steps back so the whole room is seen going dark
  if (names.includes("lights out")) defs["lights out"] = {shot: () => [[.5, 1.9, 4.2], [0, 1.75, -4], [.3, 1.8, 3.9], [0, 1.7, -4]], run(st) {
    const blink = st.on && st.u > .12 && st.u < .34 ? [0, 1, 0, 0, 1, 0, 1, 1][Math.floor((st.u - .12) / .22 * 8)] : 0;
    look.out = st.past || st.on && st.u >= .34 ? 1 : blink;
  }};
  if (names.includes("smoke alarm")) {
    const fumes = smoke(-1.6, 1.9, -1.6, {n: 30, rise: 1.2, spread: 4.5, size: 2.2, speed: .06, color: 0x8a8a8a});
    const red = new THREE.PointLight(0xff2a1a, 0, 7, 2); red.position.set(-1.4, 2.5, -1.4);   // high up behind, not on the face
    root.add(red);
    defs["smoke alarm"] = {part: () => V(-1.2, 2.3, -1.6), run(st) {
      look.smoke = st.hold(.1, .6); fumes.set(look.smoke, st.t + 30);
      red.intensity = st.on && st.u > .1 && (st.t * 2.5) % 1 < .5 ? 2.5 : 0;
    }};
  }
  if (names.includes("crowd")) {   // people walking by both ways, behind the person
    const rows = [[-4.2, 1], [-5.4, -1], [-6.6, 1]], each = light ? 1 : 2;
    const walkers = rows.flatMap(([z, way], r) => Array.from({length: each}, (_, k) => ({p: someone(firstPerson + r * each + k), z, way, speed: 1.1 + .15 * ((r + k) % 3), off: k * 6.5 + r * 2.3})));
    for (const {p} of walkers) { p.root.visible = false; root.add(p.root); }
    defs["crowd"] = {shot: () => [[1.5, 1.9, 3.9], [-2.6, 1, -3], [1.2, 1.9, 3.6], [-2.4, 1, -3]], run(st) {
      for (const {p, z, way, speed, off} of walkers) {
        p.root.visible = st.on; if (!st.on) continue;
        const d = (st.t * speed + off) % 14; p.root.position.set(way * (d - 7) - 1.5, 0, z); p.root.rotation.y = way * Math.PI / 2;
        if (p.real) p.pose("stroll", {t: st.t * speed + off}); else p.pose("walk", {u: .5, t: st.t, walk: 0});
      }
    }};
  }
  // the ground shakes for most of the scene, strongest at first (the person stumbles: Python makes it a jolt)
  if (names.includes("earthquake")) defs["earthquake"] = {run(st) { look.quake = st.on ? smooth(0, .03, st.u) * (1 - smooth(.6, .9, st.u)) * (1 - .5 * st.u) : 0; }};
  const shake = t => look.quake ? [Math.sin(t * 37) * .035, Math.sin(t * 53 + 1) * .02, Math.sin(t * 29 + 2) * .03].map(v => v * look.quake) : [0, 0, 0];
  return {defs, look, shake};
}
// a classroom's own moments (place.events): the bell (its sound comes from Python) and a paper plane thrown
// from the desks on the left, gliding past the person
function school(H, place) {
  const {THREE, root, mesh, plain} = H, defs = {}, events = place.events || [];
  if (events.includes("bell")) defs["bell"] = {};
  if (events.includes("paper plane")) {
    const geo = new THREE.BufferGeometry(), paper = plain(0xf6f4ee, {roughness: .8, side: THREE.DoubleSide});
    // two wings and a keel, nose to +x (about 28 cm long)
    geo.setAttribute("position", new THREE.Float32BufferAttribute([.14, 0, 0, -.14, .01, .1, -.14, 0, 0,   .14, 0, 0, -.14, 0, 0, -.14, .01, -.1,
                                                                    .14, 0, 0, -.14, 0, 0, -.14, -.05, 0], 3));
    geo.computeVertexNormals();
    const plane = mesh(geo, paper, 0, 0, 0); plane.visible = false; plane.scale.setScalar(1.4);   // a big sheet: seen from the camera
    defs["paper plane"] = {part: () => plane.position.clone(), run(st) {
      plane.visible = st.on && st.u > .12 && st.u < .9; if (!plane.visible) return;
      const k = (st.u - .12) / .78, x = -2.4 + 4.4 * k;   // between the camera and the person, where it can be seen
      plane.position.set(x, 1.85 - .45 * k * k + .06 * Math.sin(k * 9), 1.7 - .5 * k);
      plane.rotation.set(.25 * Math.sin(k * 7), .12, -.12 - .25 * k);
    }};
  }
  return {defs};
}
const smooth = (a, b, x) => { const k = Math.max(0, Math.min(1, (x - a) / (b - a))); return k * k * (3 - 2 * k); };

// the set (kit/sets.js buildSet calls it with its helpers when the page loaded a place)
function photoPlace(H, place) {
  const {THREE, root, V, mesh, someone, withMoments, weather, light} = H, {height, room, sun, up, outdoor} = place;
  const {mat: photo, gray, U} = photoMaterial(THREE, place.back, place.board, place.half), tint = new THREE.Color(...(place.tint || [1, 1, 1])), dull = place.gray || 0;
  const dome = new THREE.Mesh(domeGeo(THREE, place.half, height, room), photo); dome.position.set(0, height, EYE - (place.back_by || 0)); dome.renderOrder = -1; root.add(dome);

  // the sun where the photo has it; without one a soft light from above, so feet still touch the ground
  const s = sun || {dir: [.25, 1, .35], colour: [1, 1, 1], strength: up * .45}, key = H.sun(new THREE.Color(...s.colour), s.strength, ...s.dir.map(v => v * 25), 9);
  const direct = s.strength * Math.max(.1, s.dir[1] / Math.hypot(...s.dir));
  key.shadow.radius = sun ? 2.5 : 9; key.shadow.normalBias = .02;
  // a soft light from the camera's side, so a face with the sun behind it can still be read
  const fill = new THREE.DirectionalLight(0xffffff, .4 * (up + direct)); fill.position.set(1.5, 3, 8); root.add(fill, fill.target);
  // only shadows fall on the photo's ground: as dark as what is left there without the sun
  const shade = new THREE.ShadowMaterial({opacity: Math.min(.8, direct / (direct + up)), transparent: true});
  const floor = new THREE.Mesh(new THREE.PlaneGeometry(40, 40), shade); floor.rotation.x = -Math.PI / 2; floor.position.y = .004; floor.receiveShadow = true; root.add(floor);

  const moving = [], groups = [];
  place.props.forEach((p, n) => {
    const g = new THREE.Group(); g.position.set(p.x, p.y || 0, p.z); g.rotation.y = p.turn * Math.PI / 180; root.add(g); groups.push(g);
    if (p.made) { const move = MADE[p.made](H, g, p); if (move) moving.push(move); return; }
    const m = place.models[n].scene; g.add(m);
    m.traverse(o => { if (o.isMesh) { o.castShadow = o.receiveShadow = true; } });
    const size = new THREE.Box3().setFromObject(m), tall = size.max.y - size.min.y, k = p.size ? p.size / tall : 1;
    m.scale.multiplyScalar(k); m.position.set(-(size.min.x + size.max.x) / 2 * k, -size.min.y * k, -(size.min.z + size.max.z) / 2 * k);
  });

  // people around: walking past behind the person, standing about, sitting
  let n = 0;
  const walkers = (place.walkers || []).slice(0, light ? 2 : 9).map(([z, speed], k) => ({p: someone(n++), z, speed, off: k * 7.3}));
  const standers = (place.standers || []).map(([x, z, turn]) => ({p: someone(n++), x, z, turn})), sitters = (place.sitters || []).map(([x, z, turn, y = 0]) => ({p: someone(n++), x, z, turn, y}));
  for (const {p} of [...walkers, ...standers, ...sitters]) root.add(p.root);
  const people = t => {
    for (const {p, z, speed, off} of walkers) {
      const way = Math.sign(speed), d = (t * Math.abs(speed) + off) % 24; p.root.position.set(way * (d - 12), 0, z); p.root.rotation.y = way * Math.PI / 2;
      if (p.real) p.pose("stroll", {t: t * Math.abs(speed) + off}); else p.pose("walk", {u: .5, t, walk: 0});
    }
    standers.forEach(({p, x, z, turn}, k) => { p.root.position.set(x, 0, z); p.root.rotation.y = turn * Math.PI / 180; p.pose("stand", {u: .5, t: t + k * 4.1, since: 9, mood: "calm"}); });
    sitters.forEach(({p, x, z, turn, y}, k) => { p.root.position.set(x, y, z); p.root.rotation.y = turn * Math.PI / 180; if (p.real) p.pose("sit", {t: t + k * 2.7}); });
  };

  const anchors = {person: V(0, 0, 0), view: [[.5, height + .2, 5], [0, 1.25, -1.2]], props: [], sticker: V(1.2, 1.7, -.8), look: V(0, 1.5, -2), ceiling: outdoor ? Infinity : 2.6, waist: place.waist, ...place.anchors};
  const W = outdoor ? weather(place.weather || ["rain", "snow", "lightning"], {x: [-12, 12], z: [-14, 6], top: 12, bolt: [5, -26]}) : {defs: {}, sky: () => ({storm: 0, flash: 0})};
  const R = place.lanes ? road(H, place) : {defs: {}, dark: () => 0}, blue = new THREE.Color(.17, .2, .34);
  const white = new THREE.Color(0xffffff), grey = new THREE.Color(0x5d6670), base = s.strength;
  const C = common(H, place, n), {look} = C, warm = new THREE.Color(1, .5, .3), black = new THREE.Color(.05, .05, .07);
  const keyColour = key.color.clone(), dusk = new THREE.Color(1, .55, .3);
  return {anchors, environment: place.environment, exposure: 1.25, views: place.nobody ? TOUR(height) : null, ...withMoments(anchors, {...school(H, place).defs, ...C.defs, ...(place.board ? whiteboard(THREE, U, {...place, backWidth: place.back.image.width}) : {}), ...R.defs, ...W.defs}, (sts, ctx) => {
    const {storm, flash} = W.sky(), night = Math.max(R.dark(), look.night), sunset = look.sunset * (1 - night), out = look.out;
    photo.color.copy(white).lerp(warm, sunset * .75).lerp(blue, night).lerp(grey, Math.max(storm * .8 * (1 - night), look.smoke * .45))
      .lerp(white, flash * .7).lerp(black, out * .94).multiply(tint);
    gray.value = Math.max(dull, storm * .6, look.smoke * .5, out * .4);
    const lit = (1 - .96 * out) * (1 - .35 * sunset);
    fill.intensity = .4 * (up + direct) * (1 - .6 * night) * (1 - .92 * out);
    key.color.copy(keyColour).lerp(dusk, sunset * .8);
    key.intensity = base * (1 - .85 * storm) * (1 - .75 * night) * lit * (ctx.flick ?? 1); shade.opacity = Math.min(.8, direct / (direct + up)) * (1 - .7 * storm) * (1 - .8 * out);
    for (const st of Object.values(sts)) st.dim((1 - .5 * storm) * (1 - .7 * night) * (1 - .93 * out) * (1 - .25 * sunset));
    // an earthquake moves the whole place and the person with it (a shaking camera); things on it rock too
    const [dx, dy, dz] = C.shake(ctx.t); root.position.set(dx, dy, dz); anchors.person.x += dx; anchors.person.y += dy; anchors.person.z += dz;
    groups.forEach((g, k) => { g.rotation.z = look.quake * .05 * Math.sin(ctx.t * 19 + k * 1.7); });
    people(ctx.t); for (const move of moving) move(ctx.t);
  })};
}
