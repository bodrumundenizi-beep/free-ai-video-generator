// The explainer's realistic person (5.8): a Microsoft Rocketbox body (MIT) with real recorded motions, behind the
// same {root, pose, hands} as person.js, so stories, sets and cameras don't change. Crowds keep the light person.js.
// pose() starts from the body's rest stance every frame and reads the clips at a time worked out from its arguments
// (no mixer), so a frame never depends on the one before it: the recorder seeks to any time.
//
//   const p = await loadPerson(THREE, "people/male_adult_01.glb", "people/motions_m.glb");
import {GLTFLoader} from "../lib/GLTFLoader.js";
import {clone} from "../lib/SkeletonUtils.js";

const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
const ease = x => { x = clamp(x); return x < .5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2; };
const smooth = (a, b, x) => ease((x - a) / (b - a));
const PACE = 1.15;   // metres a second, a relaxed walk
// standing is calm, with one recorded gesture at a time and a pause after it, as people really talk: hands that
// never rest look like sign language
const SAY = ["say 1", "say 2", "say 3", "say 4", "say 5"], PAUSE = 2.2, FADE = .4;

const files = {};   // each file is read once, however many people share it
const read = url => files[url] ??= new GLTFLoader().loadAsync(url);
export async function loadBody({body, motions}) {
  const [b, m] = await Promise.all([read(body), read(motions)]);
  return {body: b, motions: m, stride: motions.includes("motions_f") ? 1.457 : 1.214};   // metres per walk clip, as recorded
}
export const loadPerson = async (THREE, body, motions) => personFrom(THREE, await loadBody({body, motions}));

// a person from a loaded body; the same body can be in a crowd more than once
export function personFrom(THREE, loaded) {
  const motions = loaded.motions, body = {scene: clone(loaded.body.scene)};
  const root = new THREE.Group(); root.name = "person";
  const man = new THREE.Group(); root.add(man);        // turns, leans and walks; root keeps the place and facing
  body.scene.scale.setScalar(.01); man.add(body.scene);   // the files are in centimetres
  const bones = {}, rest = [];
  body.scene.traverse(o => {
    if (/^Bip0[12]/.test(o.name)) { bones[o.name.replace("Bip02", "Bip01").replace("Bip01_", "")] = o;   // the children's are Bip02
      rest.push([o, o.position.clone(), o.quaternion.clone()]); }
    if (o.isMesh) {
      o.castShadow = o.receiveShadow = true; o.frustumCulled = false;
      o.material.roughness = .95;   // no plastic shine under a near lamp
      if (o.material.alphaTest) { o.material.envMapIntensity = .4; o.material.color.setScalar(.6); }   // hair: the lamp above must not bleach it
    }
  });
  const clips = {};
  for (const c of motions.animations) {
    clips[c.name] = {seconds: c.duration, tracks: c.tracks.map(t => {
      const [bone, kind] = t.name.split(".");
      return {bone: bones[bone.replace("Bip01_", "")], kind, at: t.createInterpolant()};
    }).filter(t => t.bone)};
  }
  // the clips were recorded on a grown-up: a child's hips stay at a child's height
  const tall = bones.Bip01.position.y / motions.scene.getObjectByName("Bip01").position.y, stride = loaded.stride * tall;
  const q = new THREE.Quaternion(), q2 = new THREE.Quaternion(), v = new THREE.Vector3(), v2 = new THREE.Vector3(), X = new THREE.Vector3(1, 0, 0), Z = new THREE.Vector3(0, 0, 1);

  function play(name, t, k = 1) {   // k < 1 mixes the clip over the pose so far
    for (const {bone, kind, at} of clips[name].tracks) {
      const r = at.evaluate(clamp(t, 0, clips[name].seconds));
      if (kind === "quaternion") bone.quaternion.slerp(q.fromArray(r), k);
      else bone.position.lerp(v.fromArray(r).multiplyScalar(tall), k);
    }
  }
  // round and round, always forwards (backwards looks wrong); the end melts into the start
  function loop(name, t) {
    const melt = .8, d = clips[name].seconds - melt, x = t % d;
    if (x < melt) { play(name, d + x); play(name, x, smooth(0, melt, x)); } else play(name, x);
  }
  // a clip once over the pose so far, eased in and out
  function once(name, t, most = 1) {
    const d = clips[name].seconds; if (t > 0 && t < d) play(name, t, most * smooth(0, FADE, t) * (1 - smooth(d - FADE, d, t)));
  }
  // gestures in turn while there is time for them; every scene (n) starts with another one. Only the presenter: crowds give no n
  function talk(since, n, long) {
    let from = .25;
    for (let k = 0; k < 9; k++) {
      const name = SAY[(n + k) % SAY.length], d = clips[name].seconds;
      if (k && long && from + d > long + .3) return;   // not one the scene's end would cut
      if (since < from + d) return once(name, since - from);
      from += d + PAUSE;
    }
  }

  // turn a bone by an angle around one of the person's own axes (x to their left, y up, z ahead)
  function turn(name, axis, angle) {
    const b = bones[name]; root.updateWorldMatrix(true, true);
    b.parent.getWorldQuaternion(q); root.getWorldQuaternion(q2); q2.invert().multiply(q);   // the parent, seen from the person
    v.copy(axis).applyQuaternion(q.copy(q2).invert());
    b.quaternion.premultiply(q.setFromAxisAngle(v, angle));
  }
  // swing a bone so the limb runs along a direction (the person's axes), by k of the way
  function aim(name, child, dir, k) {
    const b = bones[name]; root.updateWorldMatrix(true, true);
    const now = bones[child].getWorldPosition(v).sub(b.getWorldPosition(v2)).normalize();
    v2.set(...dir).normalize().applyQuaternion(root.getWorldQuaternion(q));
    const swing = new THREE.Quaternion().setFromUnitVectors(now, v2); q.identity().slerp(swing, k);
    const world = b.getWorldQuaternion(q2).premultiply(q), parent = b.parent.getWorldQuaternion(new THREE.Quaternion());
    b.quaternion.copy(parent.invert().multiply(world));
  }
  // both arms at once: directions for the left arm, mirrored for the right
  function arms(upper, fore, k, sides = "LR") {
    for (const s of sides) {
      const flip = ([x, y, z]) => s === "L" ? [x, y, z] : [-x, y, z];
      aim(`${s}_UpperArm`, `${s}_Forearm`, flip(upper), k); aim(`${s}_Forearm`, `${s}_Hand`, flip(fore), k);
    }
  }
  const twist = (name, a) => bones[name].quaternion.multiply(q.setFromAxisAngle(X, a));   // around the limb itself
  const curl = (name, a) => bones[name]?.quaternion.multiply(q.setFromAxisAngle(Z, a));
  const LEFT = new THREE.Vector3(1, 0, 0), UP = new THREE.Vector3(0, 1, 0), AHEAD = new THREE.Vector3(0, 0, 1);
  const nod = a => { turn("Neck", LEFT, a * .4); turn("Head", LEFT, a * .6); };
  const side = a => { turn("Neck", UP, a * .4); turn("Head", UP, a * .6); };

  const POSES = {
    "stand": ({t, u, since, mood, n}) => { if (mood === "scared") return loop("nervous", t); loop("idle", t); if (n >= 0) talk(since, n, u > 1e-4 ? since / u : 0); },
    "look up": ({t, u}) => { loop("idle", t); nod(-.6 * smooth(0, .25, u)); turn("Spine2", LEFT, -.1 * smooth(0, .25, u)); },
    "look down": ({t, u}) => { loop("idle", t); nod(.45 * smooth(0, .3, u)); },
    "look around": ({t, since}) => { loop("idle", t); once("look around", since - .1, .5); },   // half of it: the whole turn shows the viewer his back
    "breathe": ({t}) => loop("idle", t),
    "point": ({t, since}) => { loop("idle", t); once("point", since - .2); },
    "cheer": ({t, since}) => { loop("idle", t); once("cheer", since); },
    "jolt": ({since, t, u}) => {   // the floor jumps: stumble, catch balance, look around
      loop("nervous", t);
      const k = Math.exp(-since * 3) * clamp(since * 12);
      man.rotation.z = -.2 * k * Math.cos(since * 7);
      for (const s of "LR") { turn(`${s}_Thigh`, LEFT, -.5 * k); turn(`${s}_Calf`, LEFT, .95 * k); turn(`${s}_Foot`, LEFT, -.45 * k); }
      man.position.y = -.07 * k;
      arms([1, -.15, .25], [.8, .25, .6], .85 * k); nod(.2 * k);
    },
    "press": ({t, u}) => {   // reaches out to the side, presses, comes back (the elevator's timing: sets.js pressK)
      loop("idle", t);
      const k = smooth(.05, .28, u) * (1 - smooth(.62, .78, u));
      man.rotation.y = -1.2 * k;
      arms([-.05, -.25, 1], [-.05, .1, 1], k, "R"); side(.3 * k);
      twist("R_Forearm", -2.8 * k);
      for (const f of ["2", "3", "4"]) for (const j of ["", "1", "2"]) curl(`R_Finger${f}${j}`, k);
    },
    "walk": ({t, u, since, walk, mood}) => {   // at a natural pace, the feet following the ground covered
      const metres = walk ?? 1.3, scene = u > 1e-4 ? since / u : 0, time = Math.min(metres / PACE, scene * .83 || 1);
      // strolls off at once; a set that gives the distance (out of a door) has him arrive at 85%, the door open by then
      const from = walk == null ? scene * .02 : scene * .85 - time;
      const x = clamp((since - from) / time), gone = x < .2 ? x * x / .32 : x > .8 ? 1 - (1 - x) ** 2 / .32 : .125 + (x - .2) * 1.25;
      man.position.z = gone * metres;
      loop(mood === "scared" ? "nervous" : "idle", t);
      play("walk", gone * metres / stride % 1 * clips.walk.seconds, smooth(0, .12, x) * (1 - smooth(.9, 1, x)));
    },
    "shrug": ({t, since}) => { loop("idle", t); once("shrug", since - .3); },   // "nobody knows"
    "cover": ({t, u}) => {   // shields the face from danger
      loop("nervous", t);
      const k = smooth(0, .15, u);
      turn("Spine1", LEFT, .2 * k); nod(.3 * k);
      arms([.2, -.5, 1], [-.42, .9, .12], k);
    },
  };

  // what the crowds do (kit/sets.js): not for stories, so not in ACTIONS
  const CROWD = {
    "stroll": ({t}) => play("walk", t / stride % 1 * clips.walk.seconds),   // t: metres walked so far
    "sit": ({t}) => loop("sit", t),
    "hand up": ({t, u}) => { loop("sit", t); arms([-.3, 1, .15], [.05, 1, .1], smooth(.1, .3, u), "R"); },
  };

  // the face: lids blink, brows and mouth corners follow the mood (bones on the head: x up, y ahead, z to the left)
  const lift = (name, up) => { if (bones[name]) bones[name].position.x += up; };
  function face(mood, t) {
    const worry = mood === "worried" ? .8 : mood === "scared" ? 1 : 0;
    const raise = mood === "scared" ? .35 : mood === "happy" ? .25 : 0, corner = mood === "happy" ? .7 : -.3 * worry;
    const blink = t % 3.7 < .12 ? 1 : 0;
    for (const s of "LR") {
      lift(`${s}InnerEyebrow`, .45 * worry + raise); lift(`${s}OuterEyebrow`, -.2 * worry + raise);
      lift(`${s}MouthCorner`, corner); lift(`${s}Cheek`, mood === "happy" ? .2 : 0);
      const top = bones[`${s}EyeBlinkTop`], low = bones[`${s}EyeBlinkBottom`];
      if (blink && top && low) { top.position.lerp(low.position, .95); top.position.y += .25; }   // over the eyeball, not through it
    }
  }

  function pose(action, {u = 0, t = 0, since = 0, mood = "calm", walk, n = -1} = {}) {
    man.position.set(0, 0, 0); man.rotation.set(0, 0, 0);
    for (const [b, p, r] of rest) { b.position.copy(p); b.quaternion.copy(r); }
    (POSES[action] || CROWD[action] || POSES.stand)({u: clamp(u), t, since, mood, walk, n});
    face(mood, t);
  }
  pose("stand");
  return {root, pose, real: true, head: bones.Head, hands: [bones.R_Hand, bones.L_Hand]};
}
