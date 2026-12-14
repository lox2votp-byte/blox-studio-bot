// Story director. The bot writes PLAN (staging + one camera setup per spoken line);
// everything below is fixed logic, so a story only ever changes data, never code.
import {THREE, scene, V, look, lerpV, lerp, clamp, eo, eio, handheld, onReset, run, setTOD, extras, camera, sun, hemi, alive, flick, drift} from './core.js';
import {pose, walk, POSES} from './kits/characters.js';
import {motes} from './kits/fx.js';

const PLAN = __PLAN__;

const LOC = await import('./kits/harbor-locations.js');
const CAST = await import('./kits/harbor-cast.js');
let LIGHT = null;
try { LIGHT = await import('./kits/lighting.js'); } catch (e) { console.warn('lighting.js not loaded:', e && e.message); }
const MON = PLAN.monster ? await import('./kits/harbor-monsters.js') : null;

const builder = LOC[PLAN.location];
if (!builder) throw new Error('the kit has no location builder named ' + PLAN.location);
const set = builder(0, 0);
const LOOK = set.userData.look || 'brineMoon';
const mark = (name, off) => set.userData.mark(name, (off && off[0]) || 0, (off && off[1]) || 0, (off && off[2]) || 0);
const add = (a, b) => [
  ((a && a[0]) || 0) + ((b && b[0]) || 0),
  ((a && a[1]) || 0) + ((b && b[1]) || 0),
  ((a && a[2]) || 0) + ((b && b[2]) || 0),
];

// ---------- cast ----------
const actors = {};
function actor(spec) {
  if (!spec) return null;
  const key = JSON.stringify([spec.cast, spec.overrides || {}]);
  if (!actors[key]) {
    actors[key] = CAST.harborCast(spec.cast, spec.overrides || {});
    actors[key].visible = false;
  }
  return actors[key];
}
function place(a, spec, t, u) {
  if (!a || !spec) return;
  const p = mark(spec.mark, add(spec.off, (spec.move || [0, 0, 0]).map((v) => v * eo(u))));
  a.visible = true;
  a.position.set(p.x, p.y, p.z);
  a.rotation.y = spec.rot || 0;
  const pz = Object.assign({}, spec.pose || {});
  if (spec.walk) Object.assign(pz, walk(t, spec.walk[0], spec.walk[1]));
  pose(a, pz);
}

// ---------- motion: every shot travels, every figure breathes ----------
// A line's place in the story picks its shot size and its camera move. Two neighbouring
// shots never take the same move and no shot is locked off: a film of held frames is a
// picture book, not a film.
const ROLES = {
  establish: { deg: 50, tight: 1.18, moves: ['push+crane', 'crane+pan'], gesture: '' },
  travel: { deg: 46, tight: 1.00, moves: ['track', 'track+pan'], gesture: '' },
  face: { deg: 36, tight: 0.88, moves: ['orbit', 'push+orbit'], gesture: 'think' },
  // detail is the tightest framing in the table, and it used to travel the least: pan and
  // crane both work by changing the distance, and placeCamera re-solves the distance from
  // the figure's box at the end of the shot, so on this role that travel was cancelled and
  // the shot sat still (shot 4 of almanara: motion 1.09 against a 1.20 floor). Orbit is
  // angular, so it survives the framing solve. Both moves keep deg 42 and tight 0.95.
  detail: { deg: 42, tight: 0.95, moves: ['pan+orbit', 'orbit+crane'], gesture: 'point' },
  decision: { deg: 34, tight: 0.90, moves: ['push+handheld', 'orbit+handheld'], gesture: 'point' },
  turn: { deg: 44, tight: 1.08, moves: ['orbit+pull', 'pull'], gesture: 'shrug' },
  final: { deg: 52, tight: 1.14, moves: ['pull+crane', 'crane+pan'], gesture: 'wave' },
};

// How much of the frame height the figure's box should take, and where its top sits from
// the top of the frame. The distance is derived from the first, the aim point from both,
// so a shot cannot crop through the body and cannot land the figure on an edge. Measured
// per shot by scripts/measure_framing.mjs: a sample outside 25-60% or 8-20% is a bad shot.
const SIZE = { establish: .40, travel: .46, face: .32, detail: .34, decision: .36, turn: .42, final: .34 };
const HEADROOM = .15;

// One actor in the cast can carry a degenerate box with non-finite corners, and a single
// NaN corner poisons every decision made from the union, so no box is trusted unexamined.
function finiteBox(obj) {
  const b = new THREE.Box3().setFromObject(obj);
  const ok = !b.isEmpty() && [b.min.x, b.min.y, b.min.z, b.max.x, b.max.y, b.max.z].every(Number.isFinite);
  return ok ? b : null;
}

// Put the camera where the figure's box lands where the role says it should. Called last,
// on the camera the move has just produced, so nothing downstream re-scales the distance.
function placeCamera(from, tgt, subjects, deg, size, headroom) {
  const box = new THREE.Box3();
  let any = false;
  for (const obj of (Array.isArray(subjects) ? subjects : [subjects])) {
    if (!obj) continue;
    const b = finiteBox(obj);
    if (!b) continue;
    any ? box.union(b) : box.copy(b);
    any = true;
  }
  if (!any) return { from, tgt };
  const h = Math.max(1, box.max.y - box.min.y);
  if (!Number.isFinite(h)) return { from, tgt };
  const halfTan = Math.tan(((deg || 48) * Math.PI) / 360);
  const share = clamp((size || .42) * .94, .25, .58);
  const headF = clamp(headroom == null ? HEADROOM : headroom, .08, .20);
  const dir = from.clone().sub(tgt); dir.y = 0;
  if (dir.lengthSq() < 1e-6) dir.set(0, 0, 1);
  dir.normalize();
  const rise = clamp(from.y - tgt.y, -1.5, 2.5);
  const visH = h / share;
  const aim = V((box.min.x + box.max.x) / 2, box.max.y - (.5 - headF) * visH, (box.min.z + box.max.z) / 2);
  const cam = aim.clone().add(dir.multiplyScalar(visH / (2 * halfTan)));
  cam.y = aim.y + rise;
  return { from: cam, tgt: aim };
}

function roleOf(i) {
  const S = PLAN.lines[i].shot || {};
  if (S.role) return S.role;
  const n = PLAN.lines.length;
  if (i === 0) return 'establish';
  if (i === n - 1) return 'final';
  const order = ['travel', 'face', 'detail', 'decision', 'turn'];
  return order[(i - 1) % order.length];
}
const ROLE = PLAN.lines.map((ln, i) => roleOf(i));
const MOVE = [];
PLAN.lines.forEach((ln, i) => {
  const S = ln.shot || {};
  const pool = (ROLES[ROLE[i]] || ROLES.face).moves;
  const head = (m) => String(m || '').split('+')[0];
  MOVE[i] = S.moveName || pool.find((m) => head(m) !== head(MOVE[i - 1])) || pool[0];
});
const sizeDeg = (i, S) => (S.degLock && S.deg ? S.deg : (ROLES[ROLE[i]] || ROLES.face).deg);
// where the camera stands relative to the figure: a film that only ever shows a back is
// one picture. front = on the side the figure faces, side = ninety degrees round.
const VIEW = { establish: '', travel: '', face: 'front', detail: 'side', decision: 'front', turn: 'side', final: '' };
// A tight set has no room for a camera eight metres in front of the figure, so the angle
// is solved: try the wanted side and a few turns away from it, keep the one with the most
// room, and never end up two metres from a shoulder.
function angleView(kind, pos, tgt, H, want = 7.5) {
  if (!kind || !H) return pos;
  const r = Math.min(pos.clone().sub(tgt).length(), want);
  const base = kind === 'front' ? H.fwd.clone() : V(H.fwd.z, 0, -H.fwd.x);
  base.y = 0;
  if (base.lengthSq() < 1e-6) return pos;
  base.normalize();
  const turns = kind === 'front' ? [0, .5, -.5, 1.0, -1.0, 1.6, -1.6] : [0, .6, -.6, 1.2, -1.2];
  let best = null, bestScore = -1e9;
  for (const a of turns) {
    const dir = base.clone().applyAxisAngle(V(0, 1, 0), a).normalize();
    const p = clampToWalls(tgt.clone().addScaledVector(dir, r), tgt);
    const score = p.distanceTo(tgt) - Math.abs(a) * 1.8;
    if (score > bestScore) { bestScore = score; best = p; }
  }
  return best || pos;
}

// a pose is a bag of numbers plus a face name: blend two of them
function mixPose(a, b, k) {
  const o = {};
  for (const key of new Set([...Object.keys(a), ...Object.keys(b)])) {
    const x = a[key], y = b[key];
    o[key] = typeof x === 'number' && typeof y === 'number' ? lerp(x, y, k) : (k > .5 ? (y === undefined ? x : y) : x);
  }
  return o;
}
// the head finds what the shot is about instead of staring past it
function headYaw(spec, tgt) {
  if (!tgt) return 0;
  const p = spec.markAt ? spec.markAt : mark(spec.mark, spec.off);
  const want = Math.atan2(tgt.x - p.x, tgt.z - p.z) - (spec.rot || 0);
  return clamp(Math.atan2(Math.sin(want), Math.cos(want)), -1, 1) * .7;
}
// one gesture, eased in and out inside the shot, on the lines that carry a decision
function gestureAt(role, u, t) {
  const name = (ROLES[role] || {}).gesture;
  if (!name || !POSES[name]) return null;
  const k = clamp((u - .28) / .18) * clamp((.90 - u) / .16);
  if (k <= 0) return null;
  return mixPose({}, POSES[name](t), eo(k));
}
function travelPoint(spec, dist, u) {
  const p = mark(spec.mark, spec.off);
  const f = V(Math.sin(spec.rot || 0), 0, Math.cos(spec.rot || 0));
  const k = eio(u);
  return V(p.x + f.x * dist * k, p.y, p.z + f.z * dist * k);
}
// the figure: walks when the shot travels, breathes, shifts weight and turns its head when it stands
function animateHero(a, spec, t, u, i, tgt, travel) {
  if (!a || !spec) return null;
  const p = travel ? travelPoint(spec, travel, u) : mark(spec.mark, add(spec.off, (spec.move || [0, 0, 0]).map((v) => v * eo(u))));
  a.visible = true;
  a.position.set(p.x, p.y, p.z);
  a.rotation.y = spec.rot || 0;
  const base = Object.assign({}, spec.pose || {});
  let live;
  if (travel) {
    live = Object.assign({}, walk(t, 6.2, .55), { e: base.e || 'neutral', hy: (base.hy || 0) * .5 });
  } else {
    const idle = POSES.idle(t);
    const scan = Math.sin(t * .9 + i * 1.7) * .22;
    const sway = Math.sin(t * 1.1 + i) * .10;
    live = Object.assign(base, {
      hx: (base.hx || 0) + idle.hx,
      hy: (base.hy || 0) + headYaw(spec, tgt) + scan,
      bob: idle.bob + Math.sin(t * 1.7) * .04,
      lean: sway + (base.lean || 0),
      aL: [(base.aL ? base.aL[0] : 0) + Math.sin(t * 1.3) * .10, 0, (base.aL ? base.aL[2] : 0) + .04 + Math.sin(t * .9) * .05],
      aR: [(base.aR ? base.aR[0] : 0) + Math.sin(t * 1.3 + 2) * .10, 0, (base.aR ? base.aR[2] : 0) - .04 - Math.sin(t * .9 + 1) * .05],
    });
  }
  const g = gestureAt(ROLE[i], u, t);
  pose(a, g ? mixPose(live, g, .8) : live);
  return p;
}
// the camera move: the framing comes from cameraFor, the travel comes from here
function applyMove(name, pos, tgt, u, t) {
  const d = pos.clone().sub(tgt);
  const dist = d.length() || 1;
  const dir = d.clone().normalize();
  const right = new THREE.Vector3().crossVectors(V(0, 1, 0), dir).normalize();
  const k = eio(u);
  for (const part of String(name).split('+')) {
    if (part === 'push') pos.copy(tgt).addScaledVector(dir, dist * lerp(1, .58, k));
    else if (part === 'pull') pos.copy(tgt).addScaledVector(dir, dist * lerp(1, 1.32, k));
    else if (part === 'orbit') pos.sub(tgt).applyAxisAngle(V(0, 1, 0), lerp(-.42, .42, k)).add(tgt);
    else if (part === 'pan') { const s = dist * lerp(-.32, .32, k); pos.addScaledVector(right, s); tgt.addScaledVector(right, s * .55); }
    else if (part === 'crane') pos.y += lerp(-1.2, 3.0, k) * Math.min(1, dist / 7);
    else if (part === 'track') pos.addScaledVector(right, Math.sin(u * Math.PI) * .9);
    else if (part === 'handheld') pos.add(handheld(t * 1.6, 1.4));
  }
  return clampToWalls(pos, tgt);
}

// ---- framing instrument: the figure's box in frame space, 0..1, origin top left ----
// scripts/measure_framing.mjs seeks a shot and reads this, so "the figure fills the
// frame" becomes a number per shot instead of a judgement made from a contact sheet.
window.BBOX = () => {
  camera.updateMatrixWorld();
  const box = new THREE.Box3(); let any = false;
  for (const k in actors) { const a = actors[k]; if (a && a.visible) { box.expandByObject(a); any = true; } }
  if (!any || box.isEmpty()) return null;
  const v = new THREE.Vector3(); let x0 = 1e9, y0 = 1e9, x1 = -1e9, y1 = -1e9;
  for (let i = 0; i < 8; i++) {
    v.set(i & 1 ? box.max.x : box.min.x, i & 2 ? box.max.y : box.min.y, i & 4 ? box.max.z : box.min.z).project(camera);
    const x = (v.x + 1) / 2, y = (1 - v.y) / 2;
    x0 = Math.min(x0, x); y0 = Math.min(y0, y); x1 = Math.max(x1, x); y1 = Math.max(y1, y);
  }
  return { x0: +x0.toFixed(3), y0: +y0.toFixed(3), x1: +x1.toFixed(3), y1: +y1.toFixed(3) };
};

const monster = PLAN.monster && MON && MON[PLAN.monster.id]
  ? MON[PLAN.monster.id]({ scale: PLAN.monster.scale || 1 })
  : null;
if (PLAN.monster && !monster) console.warn('monster not built:', PLAN.monster && PLAN.monster.id);

// ---------- the object the story is about ----------
let propGroup = null;
// Some ideas turn on one object (a window, a lamp). PLAN.prop puts it in the
// set so the premise is visible instead of only spoken.
if (PLAN.prop && PLAN.prop.kind === 'window') {
  const P = PLAN.prop;
  const w = P.w || 2.2, h = P.h || 2.6, bar = 0.13;
  const frameMat = new THREE.MeshStandardMaterial({ color: P.frame || '#3f5b57', roughness: .7 });
  const paneMat = new THREE.MeshStandardMaterial({
    color: P.pane || '#d6ece1', roughness: .06, metalness: 0,
    transparent: true, opacity: .5, emissive: new THREE.Color(P.glow || '#9dc4b4'),
    emissiveIntensity: P.glowI == null ? .35 : P.glowI, side: THREE.DoubleSide,
  });
  const g = new THREE.Group();
  propGroup = g;
  const box = (mat, x, y, z, sx, sy, sz) => {
    const m = new THREE.Mesh(new THREE.BoxGeometry(sx, sy, sz), mat);
    m.position.set(x, y, z); g.add(m); return m;
  };
  box(frameMat, 0, 0, 0, w, bar, bar);
  box(frameMat, 0, h, 0, w + bar, bar, bar);
  box(frameMat, -w / 2, h / 2, 0, bar, h, bar);
  box(frameMat, w / 2, h / 2, 0, bar, h, bar);
  box(frameMat, 0, h / 2, 0, bar * .8, h, bar * .7);
  const pane = new THREE.Mesh(new THREE.PlaneGeometry(w, h), paneMat);
  pane.position.set(0, h / 2, 0); g.add(pane);
  g.position.set(P.at[0], P.at[1], P.at[2]);
  g.rotation.y = P.rot || 0;
  scene.add(g);
}


if (PLAN.prop && PLAN.prop.kind === 'lamp') {
  const P = PLAN.prop;
  const g = new THREE.Group();
  propGroup = g;
  const bulbMat = new THREE.MeshStandardMaterial({
    color: '#ffe9bd', emissive: new THREE.Color('#ffd9a0'), emissiveIntensity: 0.02, roughness: .4,
  });
  const shade = new THREE.Mesh(new THREE.ConeGeometry(P.r || .55, .5, 12, 1, true),
    new THREE.MeshStandardMaterial({ color: '#2f3a36', roughness: .8, side: THREE.DoubleSide }));
  shade.position.y = .22;
  const bulb = new THREE.Mesh(new THREE.SphereGeometry((P.r || .55) * .42, 12, 10), bulbMat);
  const light = new THREE.PointLight(0xffd6a0, 0, P.range || 14, 2);
  g.add(shade); g.add(bulb); g.add(light);
  g.position.set(P.at[0], P.at[1], P.at[2]);
  scene.add(g);
  const events = (P.events || []).map(([at, on]) => [Number(at), Number(on)]);
  g.userData.update = (t) => {
    let on = events.length ? events[0][1] : 1;
    for (const [at, v] of events) if (t >= at) on = v;
    bulbMat.emissiveIntensity = on ? 2.2 : 0.02;
    light.intensity = on ? (P.power || 26) : 0;
  };
}

// A shot places the camera one of three ways:
//   behind - on the hero's back, looking at him, so the whole set sits in front
//   face   - in front of him, close, at his face
//   abs    - world points (camAbs / tgtAbs), for inserts and two-shots
const pointOf = (abs, m, off) => (abs ? V(abs[0], abs[1], abs[2]) : mark(m, off));

const bbox = new THREE.Box3();
function subjectHeight(a) {
  if (!a) return 5.3;
  if (a.userData.__h) return a.userData.__h;
  bbox.setFromObject(a);
  const h = Math.max(3, bbox.max.y - bbox.min.y);
  a.userData.__h = h;
  return h;
}

function heroRig(spec) {
  if (!spec) return null;
  const p = spec.markAt ? spec.markAt.clone() : mark(spec.mark, spec.off);
  const rot = spec.rot || 0;
  return {
    p,
    rot,
    fwd: V(Math.sin(rot), 0, Math.cos(rot)),
    right: V(Math.cos(rot), 0, -Math.sin(rot)),
    face: V(p.x, p.y + (spec.faceY || 4.3), p.z),
  };
}

// Push the camera back along its own view line until the whole figure fits.
function framed(from, tgt, subject, deg, margin = 1.18) {
  if (!subject) return { from, tgt };
  const h = subjectHeight(subject);
  const y0 = subject.position.y;
  const half = Math.tan(((deg || 48) * Math.PI) / 360);
  const reach = Math.max(Math.abs(y0 + h - tgt.y), Math.abs(tgt.y - y0));
  const need = (reach * margin) / half;
  const d = from.distanceTo(tgt);
  if (!(d > 0.01) || d >= need) return { from, tgt };
  return { from: tgt.clone().add(from.clone().sub(tgt).multiplyScalar(need / d)), tgt };
}


// A camera behind a hero in a tight set can end up inside a wall. Pull it in front of
// the first thing between it and the hero, so a shot is never a flat surface.
const _ray = new THREE.Raycaster();
function clampToWalls(from, tgt) {
  const dir = from.clone().sub(tgt);
  const dist = dir.length();
  if (!(dist > 0.2)) return from;
  dir.normalize();
  // probe at the camera's own height: the framing aims below the figure's feet, and a ray
  // from there would hit the floor and pull the camera into the hero
  const origin = tgt.clone(); origin.y = from.y;
  _ray.set(origin, dir);
  _ray.far = dist;
  const hits = _ray.intersectObjects(scene.children, true);
  for (const hit of hits) {
    if (hit.distance > 0.6) {
      const safe = Math.max(1.1, hit.distance - 0.4);
      return tgt.clone().add(dir.clone().multiplyScalar(safe));
    }
  }
  return from;
}

function cameraFor(S) {
  const subject = actor(S.hero) || actor(S.other);
  const H = heroRig(S.hero || S.other);
  const mv = (a) => V((a && a[0]) || 0, (a && a[1]) || 0, (a && a[2]) || 0);
  const h = subjectHeight(subject);
  const deg = S.deg || 48;
  // how far back a figure of this height has to stand to fit the frame with margin
  const fit = (tall, fov) => (tall * 1.28) / (2 * Math.tan((fov || deg) * Math.PI / 360));

  // The frame must hold the hero AND the object the story is about, with margin.
  // Fit a sphere around the union of their boxes, so no head or pane gets cropped.
  const fitUnion = (from, tgt) => {
    const box = new THREE.Box3();
    let any = false;
    for (const obj of [subject, propGroup]) {
      if (!obj) continue;
      const b = new THREE.Box3().setFromObject(obj);
      if (b.isEmpty()) continue;
      any = any ? box.union(b) : b.clone();
    }
    if (!any) return { from, tgt };
    const c = box.getCenter(new THREE.Vector3());
    const radius = box.getSize(new THREE.Vector3()).length() / 2;
    // Portrait frames are narrow sideways, so the horizontal half-angle is the
    // tight one: fit the sphere to that, or the hero gets cut at the side.
    const aspect = (camera && camera.aspect) || 0.5625;
    const halfTan = Math.tan(((deg || 42) * Math.PI) / 360) * Math.min(1, aspect);
    const need = (radius * 1.35) / halfTan;
    console.log('[fit]', JSON.stringify({ radius: +radius.toFixed(2), need: +need.toFixed(2),
      d: +from.distanceTo(c).toFixed(2), aspect: +aspect.toFixed(3), deg }));
    const d = from.distanceTo(c);
    // keep aiming at the hero: re-centring on the object would slide him out of frame.
    // The pullback alone is what brings the object inside the picture.
    if (!(d > 0.01) || d >= need) return { from, tgt };
    return { from: c.clone().add(from.clone().sub(c).multiplyScalar(need / d)), tgt };
  };
  const done = (r) => {
    const wall = clampToWalls(r.from, r.tgtA);
    const u = fitUnion(wall, r.tgtA);
    // the role's tightness sets the margin, so a close shot really is closer instead of
    // being pushed back to the same safe distance as every other shot
    return { from: u.from, to: u.from.clone().add(r.to.clone().sub(r.from)), tgtA: u.tgt, tgtB: u.tgt.clone().add(r.tgtB.clone().sub(r.tgtA)) };
  };
  const tight = S.tight || 1;
  if (S.mode === 'behind' && H) {
    const back = Math.max(S.back || 0, fit(h)) * tight;
    const up = S.up == null ? h * 0.62 : S.up;
    const base = H.p.clone().sub(H.fwd.clone().multiplyScalar(back)).add(V(0, up, 0));
    const chest = V(H.p.x, H.p.y + h * 0.5, H.p.z);
    return done({ from: base, to: base.clone().add(mv(S.move || [0, 0, -2])), tgtA: chest, tgtB: chest.clone().add(mv(S.tgtMove)) });
  }
  if (S.mode === 'face' && H) {
    const face = V(H.p.x, H.p.y + h * 0.88, H.p.z);
    const dist = Math.max(S.dist || 0, fit(h * 0.62, S.deg || 34)) * tight;
    const base = face.clone()
      .add(H.fwd.clone().multiplyScalar(dist))
      .add(H.right.clone().multiplyScalar(S.side || 0))
      .add(V(0, S.up || 0, 0));
    return done({ from: base, to: base.clone().add(mv(S.move || [0, 0, -0.5])), tgtA: face, tgtB: face.clone().add(mv(S.tgtMove)) });
  }
  if (S.mode === 'pair') {
    const a = actor(S.hero), b = actor(S.other);
    const ha = heroRig(S.hero), hb = heroRig(S.other);
    const mid = V(
      ((ha ? ha.p.x : 0) + (hb ? hb.p.x : 0)) / (ha && hb ? 2 : 1),
      ((ha ? ha.p.y : 0) + (hb ? hb.p.y : 0)) / (ha && hb ? 2 : 1) + subjectHeight(a || b) * 0.5,
      ((ha ? ha.p.z : 0) + (hb ? hb.p.z : 0)) / (ha && hb ? 2 : 1),
    );
    const tall = Math.max(subjectHeight(a), subjectHeight(b)) * 1.15;
    const dir = V((S.dir && S.dir[0]) || 1, 0, (S.dir && S.dir[1]) || 1).normalize();
    const base = mid.clone().add(dir.multiplyScalar(fit(tall))).add(V(0, S.up || 0, 0));
    return done({ from: base, to: base.clone().add(mv(S.move || [0, 0, -0.8])), tgtA: mid, tgtB: mid.clone().add(mv(S.tgtMove)) });
  }
  const from = pointOf(S.camAbs, S.mark, S.off);
  const to = pointOf(S.camAbs && add(S.camAbs, S.move), S.mark, add(S.off, S.move));
  const tgtA = (S.tgt === 'hero' && H) ? V(H.p.x, H.p.y + h * 0.88, H.p.z) : pointOf(S.tgtAbs, S.tgtMark || S.mark, S.tgtOff);
  const tgtB = S.tgtMove
    ? (S.tgtAbs ? V(...add(S.tgtAbs, S.tgtMove)) : mark(S.tgtMark || S.mark, add(S.tgtOff, S.tgtMove)))
    : tgtA;
  return done({ from, to, tgtA, tgtB });
}

function stage(i, t, u) {
  if (propGroup && propGroup.userData.update) propGroup.userData.update(t);
  const raw = PLAN.lines[i].shot;
  const role = ROLE[i], move = MOVE[i];
  const S = Object.assign({}, raw, {
    deg: sizeDeg(i, raw),
    tight: (ROLES[role] || ROLES.face).tight,
    size: raw.size || SIZE[role] || .40,
    headroom: raw.headroom == null ? HEADROOM : raw.headroom,
  });
  const travel = role === 'travel' ? 3.2 : 0;
  // a travelling shot hands the camera a live position to frame, not a fixed mark
  const HERO = travel && S.hero ? Object.assign({}, S.hero, { markAt: travelPoint(S.hero, travel, u) }) : S.hero;
  place(actor(S.other), S.other, t, u);

  if (monster) {
    if (S.monster === false) monster.visible = false;
    else {
      const mp = mark(PLAN.monster.mark, add(PLAN.monster.off, (S.monsterMove || [0, 0, 0]).map((v) => v * eo(u))));
      monster.visible = true;
      monster.position.set(mp.x, mp.y, mp.z);
      monster.rotation.y = PLAN.monster.rot || 0;
      const a = S.alert || PLAN.monster.alert || [0, 1];
      monster.userData.tick(t, lerp(a[0], a[1], eo(u)));
    }
  }

  for (const k of ['lantern', 'screen', 'carriage']) {
    if (set.userData[k] && S[k] != null) set.userData[k](S[k]);
  }

  // camera: the framing, then the move that carries it through the shot
  const cam = cameraFor(Object.assign({}, S, { hero: HERO }));
  const centre = (heroRig(HERO || S.other) || {}).face || cam.tgtA;
  const name = S.look || LOOK;
  if (LIGHT) LIGHT.lightSet(name, centre, { span: S.span || 44, fill: S.fill || 1, edge: S.edge || 1, bloomGain: S.bloomGain || 0.72 });
  else { try { setTOD(name); } catch (e) { /* the look list comes from lighting.js */ } }

  const tgt = lerpV(cam.tgtA, cam.tgtB, eo(u));
  const view = VIEW[role] || '';
  let pos = lerpV(cam.from, cam.to, eo(u)).add(handheld(t, S.shake == null ? 0.32 : S.shake));
  if (view) pos = angleView(view, pos, tgt, heroRig(HERO));
  const room = pos.distanceTo(tgt);
  let moved = applyMove(move, pos, tgt, u, t);
  // the move must not end up inside the figure: if a wall squeezed it in, keep the framing
  if (moved.distanceTo(tgt) < Math.min(4.5, room * .75)) moved = pos;
  // on a front or side view the figure turns its head to the lens; otherwise it scans the set
  animateHero(actor(S.hero), S.hero, t, u, i, view ? moved : tgt, travel);
  // The framing is solved last, after the move and after the pose, because both change
  // where the figure is: a push grows it a little and a pull shrinks it, and everything
  // else keeps the size the role asked for.
  const subjectNow = [actor(HERO), actor(S.other)].filter((a, idx, all) => a && all.indexOf(a) === idx);
  // the fit re-places the camera at the size the role asked for, so a push reads as a push
  // only through the figure growing: 15% was too little to be seen, and a shot with no
  // crane or orbit in it then sat near the motion floor
  const grow = /push/.test(move) ? 1 + .30 * eo(u) : /pull/.test(move) ? 1 - .24 * eo(u) : 1;
  const fit = placeCamera(moved, tgt, subjectNow, S.deg || 40, (S.size || .40) * grow, S.headroom);
  look(fit.from, fit.tgt, S.deg || 40);
  if (LIGHT) LIGHT.focusOn(tgt, S.ap == null ? 0.0015 : S.ap);
}

// ---------- the air is never still ----------
// Dust in the beam, a lamp that is never quite steady, fog that breathes. Runs after the
// shot has set its look, so the flicker lands on top of the light the shot chose.
const air = motes({ n: 400, size: .48, col: 0xffe3a8, radius: 13, height: 11, rise: .9 });
alive((t) => {
  air.at(t, camera.position, 14, 12);
  const k = flick(t, .17, 2.1, 5);
  sun.intensity *= k;
  hemi.intensity *= 1 - (1 - k) * .55;
  scene.fog.near *= 1 + .05 * drift(t, .22);
  scene.fog.far *= 1 + .06 * drift(t, .17, 2.1);
  if (set.userData.alive) set.userData.alive(t);
});

onReset(() => {
  for (const a of Object.values(actors)) a.visible = false;
  if (monster) monster.visible = false;
  if (set.userData.lantern) set.userData.lantern(1);
  if (set.userData.screen) set.userData.screen(1);
});

const SHOTS = PLAN.lines.map((ln, i) => [ln.start, ln.end, (t, u) => stage(i, t, u)]);
extras(Object.values(actors).concat(monster ? [monster] : []));
run(SHOTS, { end: PLAN.end, whip: 0 });
