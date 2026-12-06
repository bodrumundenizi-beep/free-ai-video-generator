// The explainer's person (5.7): the elevator test's man, built from shapes (lathe torso, tapered
// limbs, hands with thumbs, a face that frowns or smiles), now with actions any scene can use.
// Feet at the group's origin, facing +z. pose() starts from the neutral stance every frame, so a
// frame never depends on the one before it (the recorder seeks to any time).
//
//   const p = createPerson(THREE);  scene.add(p.root);  p.root.rotation.y = facing;
//   p.pose("look up", {u, t, since, mood: "worried"});   // u: 0..1 through the scene

export const ACTIONS = ["stand", "look up", "look down", "look around", "jolt", "breathe", "press",
                        "point", "walk", "shrug", "cheer", "cover"];
export const MOODS = ["calm", "worried", "happy", "scared"];

const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
const ease = x => { x = clamp(x); return x < .5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2; };
const smooth = (a, b, x) => ease((x - a) / (b - a));
const lerp = (a, b, k) => a + (b - a) * k;

export function createPerson(THREE, {shirt: shirtC = 0x2f78d8, pants: pantsC = 0x2a3140,
                                     skin: skinC = 0xe0a47c, hair: hairC = 0x2e2018,
                                     hat = null, hatColor = 0x2b3a55, glasses = false, bag = null} = {}) {
  const std = (color, o = {}) => new THREE.MeshStandardMaterial({color, roughness: .6, metalness: 0, ...o});
  const skin = new THREE.MeshPhysicalMaterial({color: skinC, roughness: .5, sheen: .5, sheenColor: new THREE.Color(0xffc7a6), sheenRoughness: .5});
  const shirt = new THREE.MeshPhysicalMaterial({color: shirtC, roughness: .85, sheen: 1, sheenColor: new THREE.Color(0x9cc2ff), sheenRoughness: .6});
  const pants = new THREE.MeshPhysicalMaterial({color: pantsC, roughness: .85, sheen: .8, sheenColor: new THREE.Color(0x6f7e98), sheenRoughness: .6});
  const shoe = std(0x1b1d22, {roughness: .4}), sole = std(0xf1f1f1, {roughness: .6}), belt = std(0x3b2516, {roughness: .5});
  const hairM = std(hairC, {roughness: .65}), eyeM = std(0x0a0a0a, {roughness: .1});
  const white = std(0xffffff, {roughness: .15}), irisM = std(0x5a3a22, {roughness: .2}), lip = std(0xa8584c, {roughness: .5});
  const shine = new THREE.MeshBasicMaterial({color: 0xffffff});

  const pivot = (parent, x = 0, y = 0, z = 0) => { const g = new THREE.Group(); g.position.set(x, y, z); parent.add(g); return g; };
  function mesh(geo, mat, parent, x = 0, y = 0, z = 0) { const m = new THREE.Mesh(geo, mat); m.position.set(x, y, z);
    m.castShadow = m.receiveShadow = true; parent.add(m); return m; }
  const box = (w, h, d, mat, x, y, z, parent) => mesh(new THREE.BoxGeometry(w, h, d), mat, parent, x, y, z);
  const limb = (r1, r2, len, mat, parent, y0 = 0) => mesh(new THREE.CylinderGeometry(r1, r2, len, 24), mat, parent, 0, y0 - len / 2, 0);
  const lathe = (pts, mat, parent) => mesh(new THREE.LatheGeometry(pts.map(([r, y]) => new THREE.Vector2(r, y)), 48), mat, parent);

  const root = new THREE.Group(); root.name = "person";
  const man = pivot(root);            // turns and leans; root keeps the place and facing
  const hips = pivot(man, 0, 0.92, 0);
  const torso = lathe([[.001, -.02], [.15, -.02], [.163, .04], [.157, .16], [.149, .24], [.166, .34], [.186, .44], [.19, .5],
                       [.168, .56], [.11, .6], [.06, .625], [.001, .63]], shirt, hips);
  torso.scale.set(1, 1, 0.68);
  const pelvis = lathe([[.001, -.15], [.13, -.15], [.158, -.08], [.16, 0], [.152, .04], [.001, .04]], pants, hips); pelvis.scale.z = 0.7;
  const beltM = mesh(new THREE.CylinderGeometry(.161, .161, .03, 48), belt, hips, 0, -0.005, 0); beltM.scale.z = 0.71;
  const collar = mesh(new THREE.TorusGeometry(.056, .013, 10, 32), shirt, hips, 0, .612, 0); collar.rotation.x = Math.PI / 2; collar.scale.y = .8;
  limb(.048, .05, .09, skin, hips, .68);   // neck
  const head = pivot(hips, 0, 0.665, 0);
  const cran = mesh(new THREE.SphereGeometry(.112, 40, 28), skin, head, 0, .12, 0); cran.scale.set(.95, 1.08, 1.05);
  const jaw = mesh(new THREE.SphereGeometry(.095, 40, 28), skin, head, 0, .065, .018); jaw.scale.set(.92, .85, .95);
  for (const x of [-.106, .106]) { const e = mesh(new THREE.SphereGeometry(.028, 20, 14), skin, head, x, .11, -.005); e.scale.set(.45, 1, .75); }
  cran.receiveShadow = jaw.receiveShadow = false;   // no self-shadow 'stubble' on the chin
  const nose = mesh(new THREE.SphereGeometry(.02, 20, 14), skin, head, 0, .098, .112); nose.scale.set(.8, 1.25, 1.15);
  const eyes = [];
  for (const x of [-.042, .042]) {
    const e = mesh(new THREE.SphereGeometry(.021, 24, 16), white, head, x, .128, .088);
    const ir = mesh(new THREE.SphereGeometry(.0125, 20, 12), irisM, e, 0, 0, .015); ir.scale.z = .5;
    mesh(new THREE.SphereGeometry(.0065, 12, 8), eyeM, ir, 0, 0, .006);
    mesh(new THREE.SphereGeometry(.0028, 8, 6), shine, ir, .004, .004, .011);
    eyes.push(e);
  }
  const brows = [box(.036, .009, .01, hairM, -.044, .162, .104, head), box(.036, .009, .01, hairM, .044, .162, .104, head)];
  const mouth = mesh(new THREE.TorusGeometry(.02, .005, 8, 24, Math.PI), lip, head, 0, .06, .108);
  const hairTop = mesh(new THREE.SphereGeometry(.12, 40, 20, 0, Math.PI * 2, 0, Math.PI * .5), hairM, head, 0, .128, -.008);
  hairTop.scale.set(1, 1.05, 1.1); hairTop.rotation.x = -.28;
  const hairBack = mesh(new THREE.SphereGeometry(.113, 32, 20), hairM, head, 0, .15, -.035); hairBack.scale.set(.97, .78, .93);
  for (const [x, r] of [[-.05, .2], [0, 0], [.05, -.2]]) { const f = mesh(new THREE.SphereGeometry(.045, 20, 12), hairM, head, x, .205, .06); f.scale.set(1, .45, .8); f.rotation.z = r; }
  function arm(x) {
    const sh = pivot(hips, x, 0.49, 0);
    const el = pivot(sh, 0, -0.30, 0);
    limb(.045, .035, .25, skin, el);                   // forearm
    const hand = pivot(el, 0, -0.29, 0);
    const palm = mesh(new THREE.SphereGeometry(.042, 20, 14), skin, hand); palm.scale.set(.55, 1.15, .95);
    const thumb = mesh(new THREE.CapsuleGeometry(.012, .03, 6, 10), skin, hand, 0, .01, .032); thumb.rotation.x = -.6;
    mesh(new THREE.SphereGeometry(.045, 20, 14), skin, el);   // elbow
    mesh(new THREE.SphereGeometry(.06, 24, 16), shirt, sh);
    limb(.06, .058, .17, shirt, sh);                  // short sleeve
    limb(.05, .045, .16, skin, sh, -.15);
    return {sh, el, hand};
  }
  function leg(x) {
    const hp = pivot(hips, x, 0, 0);
    limb(.09, .07, .44, pants, hp);
    const kn = pivot(hp, 0, -0.44, 0);
    mesh(new THREE.SphereGeometry(.07, 20, 14), pants, kn);
    limb(.068, .054, .40, pants, kn);
    const foot = pivot(kn, 0, -0.43, 0.04);
    const body = mesh(new THREE.CapsuleGeometry(.055, .12, 8, 16), shoe, foot); body.rotation.x = Math.PI / 2; body.scale.set(1, 1, .75);
    box(.11, .025, .24, sole, 0, -.035, 0, foot);
    return {hp, kn};
  }
  const armR = arm(-0.225), armL = arm(0.225);   // facing +z, the right side is -x
  const legR = leg(-0.1), legL = leg(0.1);

  function neutral(t) {
    man.position.set(0, 0, 0); man.rotation.set(0, 0, 0);
    hips.position.y = 0.92; torso.scale.y = 1 + Math.sin(t * 2.4) * 0.012;
    armL.sh.rotation.set(0.05, 0, 0.12); armL.el.rotation.set(-0.15, 0, 0);
    armR.sh.rotation.set(0.05, 0, -0.12); armR.el.rotation.set(-0.15, 0, 0);
    for (const l of [legL, legR]) { l.hp.rotation.set(0, 0, 0); l.kn.rotation.set(0, 0, 0); }
    head.rotation.set(0, Math.sin(t * 0.7) * 0.08, 0);
  }

  function face(mood, t) {
    const worry = {worried: 1, scared: 1, calm: 0, happy: 0}[mood] ?? 0;
    const lift = mood === "scared" ? 0.012 : mood === "happy" ? 0.006 : 0;
    brows[0].rotation.z = -0.35 * worry; brows[1].rotation.z = 0.35 * worry;
    brows[0].position.y = brows[1].position.y = .162 + lift;
    const frown = worry > 0;
    mouth.rotation.z = frown ? 0 : Math.PI; mouth.position.y = frown ? .052 : .07;
    mouth.scale.set(mood === "happy" ? 1.25 : 1 - 0.25 * worry, mood === "scared" ? 1.6 : 1, 1);
    const blink = (t % 3.7) < 0.12 ? 0.1 : 1;
    eyes.forEach(e => e.scale.y = blink);
  }

  // every action: what the body does at u (0..1 through the scene), t (seconds, for breathing
  // and blinks) and since (seconds since the scene began, for the jolt)
  const POSES = {
    "stand": () => {},
    "look up": ({u}) => { head.rotation.x = -0.55 * smooth(0, .25, u); },
    "look down": ({u}) => { head.rotation.x = 0.35 * smooth(0, .3, u); },
    "look around": ({t, u}) => { head.rotation.y = Math.sin(t * 2.6) * 0.5 * smooth(0, .15, u); },
    "jolt": ({since, t, u}) => {   // the floor jumps: stumble, catch balance, look around
      const k = Math.exp(-since * 3) * clamp(since * 12);
      man.rotation.z = -0.22 * k * Math.cos(since * 7);
      hips.position.y = 0.92 - 0.12 * k;
      legL.hp.rotation.x = -0.4 * k; legL.kn.rotation.x = 0.7 * k;
      legR.hp.rotation.x = -0.3 * k; legR.kn.rotation.x = 0.6 * k;
      armL.sh.rotation.z = 0.12 + 1.1 * k; armR.sh.rotation.z = -0.12 - 1.1 * k;
      head.rotation.y = Math.sin(t * 4) * 0.4 * smooth(.3, .6, u);
    },
    "breathe": ({t}) => { head.rotation.x = -0.1; torso.scale.y = 1 + Math.sin(t * 1.6) * 0.03; },
    "press": ({u}) => {   // reaches out to the side, presses, comes back
      const k = smooth(0.05, 0.28, u) * (1 - smooth(0.62, 0.78, u));
      man.rotation.y = -1.2 * k;
      armR.sh.rotation.set(-1.35 * k, 0, 0.1 * k); armR.el.rotation.set(-0.2 * k, 0, 0);
      head.rotation.y = 0.35 * k;
    },
    "point": ({u}) => {   // points up and ahead at the thing being explained
      const k = smooth(0.05, 0.25, u) * (1 - smooth(0.8, 0.95, u));
      armR.sh.rotation.set(-2.1 * k, 0, -0.25 * k); armR.el.rotation.set(-0.1 * k, 0, 0);
      head.rotation.x = -0.25 * k;
    },
    "walk": ({t, u, walk = 1.3}) => {   // walks ahead (+z), 1.3 m unless the set says (still in frame at the end)
      const w = smooth(0.02, 0.85, u);
      man.position.z = w * walk;
      const cyc = w > 0 && w < 1 ? Math.sin(t * 9) : 0;
      legL.hp.rotation.x = 0.5 * cyc; legR.hp.rotation.x = -0.5 * cyc;
      legL.kn.rotation.x = 0.4 * Math.max(0, -cyc); legR.kn.rotation.x = 0.4 * Math.max(0, cyc);
      armL.sh.rotation.x = -0.4 * cyc; armR.sh.rotation.x = 0.4 * cyc;
      hips.position.y = 0.92 + Math.abs(cyc) * 0.03;
    },
    "shrug": ({u}) => {   // "nobody knows": shoulders up, palms out
      const k = smooth(0.1, 0.3, u) * (1 - smooth(0.75, 0.9, u));
      for (const [a, s] of [[armL, 1], [armR, -1]]) { a.sh.rotation.set(-0.35 * k, 0, s * (0.12 + 0.55 * k)); a.el.rotation.set(-1.3 * k, 0, 0); }
      hips.position.y = 0.92 + 0.02 * k; head.rotation.z = 0.15 * k;
    },
    "cheer": ({t, u}) => {   // arms up, a small bounce
      const k = smooth(0.05, 0.25, u);
      for (const [a, s] of [[armL, 1], [armR, -1]]) { a.sh.rotation.set(0, 0, s * (0.12 + 2.5 * k)); a.el.rotation.set(0, 0, s * 0.3 * k); }
      hips.position.y = 0.92 + Math.abs(Math.sin(t * 6)) * 0.04 * k;
    },
    "cover": ({u}) => {   // shields the face from danger
      const k = smooth(0.0, 0.15, u);
      for (const [a, s] of [[armL, 1], [armR, -1]]) { a.sh.rotation.set(-1.6 * k, 0, s * -0.35 * k); a.el.rotation.set(-1.4 * k, s * 0.4 * k, 0); }
      hips.position.y = 0.92 - 0.08 * k; man.rotation.x = 0.12 * k; head.rotation.x = 0.3 * k;
    },
  };

  function pose(action, {u = 0, t = 0, since = 0, mood = "calm", walk} = {}) {
    neutral(t);
    (POSES[action] || POSES.stand)({u: clamp(u), t, since, walk});
    face(mood, t);
  }

  // what a passer-by may wear: a cap, a beanie or a sun hat, glasses, a backpack
  const hatM = std(hatColor, {roughness: .85});
  if (hat === "cap") {
    const c = mesh(new THREE.SphereGeometry(.118, 32, 16, 0, Math.PI * 2, 0, Math.PI / 2), hatM, head, 0, .17, -.005); c.scale.set(1, .78, 1.08);
    box(.17, .012, .11, hatM, 0, .172, .135, head);
  } else if (hat === "beanie") {
    const c = mesh(new THREE.SphereGeometry(.122, 32, 16, 0, Math.PI * 2, 0, Math.PI / 2), hatM, head, 0, .155, -.005); c.scale.set(1, 1.05, 1.06);
    const band = mesh(new THREE.TorusGeometry(.119, .016, 12, 40), hatM, head, 0, .16, -.005); band.rotation.x = Math.PI / 2; band.scale.y = 1.06;
  } else if (hat === "sunhat") {
    mesh(new THREE.CylinderGeometry(.095, .112, .11, 32), hatM, head, 0, .245, -.005);
    mesh(new THREE.CylinderGeometry(.21, .21, .012, 40), hatM, head, 0, .19, -.005);
  }
  if (glasses) {
    const frame = std(0x161616, {roughness: .3});
    for (const x of [-.042, .042]) mesh(new THREE.TorusGeometry(.024, .0045, 8, 28), frame, head, x, .128, .116);
    box(.03, .005, .006, frame, 0, .132, .116, head);
  }
  if (bag !== null) box(.24, .3, .1, std(bag, {roughness: .8}), 0, .36, -.165, hips);
  pose("stand");
  return {root, pose, head, hands: [armR.hand, armL.hand]};
}
