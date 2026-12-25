// Camera moves for the explainer (5.7), worked out from a set's anchors so they fit any set: the
// camera stays on the set's open side (anchors.view) and frames the person for 9:16 (42° lens).
// In a wide frame (16:9) the person sits about a third from the left and the wide shots come in closer,
// so the set's edges stay out of the picture.
// Each move is a start and an end shot; the page eases between them through the scene.
//
//   const {pos, target} = shot("push in", set.anchors, u);   // u: 0..1 through the scene

export const MOVES = ["wide", "push in", "pull back", "medium", "close", "orbit", "low", "high", "crane up"];

const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
const ease = x => { x = clamp(x); return x < .5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2; };
const lerp3 = (a, b, k) => a.map((v, i) => v + (b[i] - v) * k);
const add = (a, b) => a.map((v, i) => v + b[i]);
const scale = (a, k) => a.map(v => v * k);
const xyz = v => Array.isArray(v) ? v : [v.x, v.y, v.z];

// metres from the subject: whole body in frame, head and shoulders
const FULL = 3.6, FACE = 1.25;
// wide frames: aim this share of the camera's distance to the right (the person lands about a third
// from the left), and bring the set's wide view this much closer
export const WIDE_SHIFT = 0.2, WIDE_IN = 0.2;

export function frame(anchors, aspect = 9 / 16) {
  const person = xyz(anchors.person), [vfar, vtarget] = anchors.view;
  // closer toward the person, not the set's aim point (that can be far and low, like the inside-body tube)
  const vpos = aspect > 1 ? lerp3(vfar, add(person, [0, 1.0, 0]), WIDE_IN) : vfar;
  let dx = vpos[0] - vtarget[0], dz = vpos[2] - vtarget[2];
  const len = Math.hypot(dx, dz) || 1; dx /= len; dz /= len;   // flat direction toward the open side
  const body = add(person, [0, 1.0, 0]);
  return {person, body, face: add(person, [0, 1.58, 0]), dir: [dx, 0, dz], vpos,
          // the wide shot aims between the set's centre and the person, so the person stays in frame
          vtarget: lerp3(vtarget, body, aspect > 1 ? .8 : .6), sticker: xyz(anchors.sticker || add(person, [0, 2.5, -1])),
          ceiling: anchors.ceiling ?? Infinity};
}

// indoor sets with a roof (anchors.ceiling, metres): the camera stays under it
const under = (f, p) => [p[0], Math.min(p[1], f.ceiling - .15), p[2]];

// where the person faces: toward the camera side, turned a little (three-quarters reads better)
export function facing(anchors) {
  const {dir} = frame(anchors);
  return Math.atan2(dir[0], dir[2]) - 0.35;
}

const at = (p, dir, dist, rise) => add(add(p, scale(dir, dist)), [0, rise, 0]);
const turn = (dir, a) => [dir[0] * Math.cos(a) - dir[2] * Math.sin(a), 0, dir[0] * Math.sin(a) + dir[2] * Math.cos(a)];

const SHOTS = {
  "wide": f => [[f.vpos, f.vtarget], [lerp3(f.vpos, f.vtarget, .06), f.vtarget]],
  "push in": f => [[f.vpos, f.vtarget], [at(f.body, f.dir, FULL, .35), f.body]],
  "pull back": f => [[at(f.body, f.dir, FULL, .35), f.body], [f.vpos, f.vtarget]],
  "medium": f => [[at(f.body, f.dir, FULL, .4), f.body], [at(f.body, f.dir, FULL * .9, .35), f.body]],
  "close": f => [[at(f.face, f.dir, FACE * 1.15, .05), f.face], [at(f.face, f.dir, FACE, .03), f.face]],
  // a closed room (it has a ceiling) only allows a small arc: a wide one passes behind its walls
  "orbit": f => { const a = f.ceiling < Infinity ? .18 : .45;
    return [[at(f.body, turn(f.dir, -a), FULL, .5), f.body], [at(f.body, turn(f.dir, a), FULL, .5), f.body]]; },
  "low": f => [[at(f.body, f.dir, FULL * .8, -.75), add(f.body, [0, .45, 0])], [at(f.body, f.dir, FULL * .7, -.7), add(f.body, [0, .5, 0])]],
  "high": f => [[at(f.body, f.dir, FULL * .55, 3.0), f.body], [at(f.body, f.dir, FULL * .5, 2.6), f.body]],
  "crane up": f => [[at(f.body, f.dir, FULL, .3), f.body], [at(f.body, f.dir, FULL * 1.4, 2.4), lerp3(f.body, f.sticker, .6)]],
};

// a place whose floor is full (cinema seats, a pool): only from the waist up, or the person would stand on them
const WAIST = [
  f => [[at(f.body, f.dir, 2.35, .45), add(f.body, [0, .33, 0])], [at(f.body, f.dir, 2, .45), add(f.body, [0, .36, 0])]],
  f => [[at(f.body, turn(f.dir, -.14), 2.1, .5), add(f.body, [0, .36, 0])], [at(f.body, turn(f.dir, .14), 2.1, .5), add(f.body, [0, .36, 0])]]];

export function shot(move, anchors, u, aspect = 9 / 16) {
  // a set lists the moves that would put the camera inside its furniture (anchors.avoid)
  if ((anchors.avoid || []).includes(move)) move = "medium";
  const f = frame(anchors, aspect), [[p0, t0], [p1, t1]] = (anchors.waist && move !== "close" ? WAIST[MOVES.indexOf(move) % 2] || WAIST[0] : SHOTS[move] || SHOTS.medium)(f), k = ease(u);
  const pos = under(f, lerp3(p0, p1, k));
  let target = lerp3(t0, t1, k);
  if (aspect > 1) {   // turn the camera to the right (its right is (-z, 0, x) of where it looks)
    const fx = target[0] - pos[0], fz = target[2] - pos[2], flat = Math.hypot(fx, fz) || 1;
    const d = Math.hypot(fx, target[1] - pos[1], fz) * WIDE_SHIFT;
    target = add(target, [-fz / flat * d, 0, fx / flat * d]);
  }
  return {pos, target};
}
