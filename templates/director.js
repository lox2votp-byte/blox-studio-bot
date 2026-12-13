// Story director. The bot writes PLAN (staging + one camera setup per spoken line);
// everything below is fixed logic, so a story only ever changes data, never code.
import {THREE, scene, V, look, lerpV, lerp, clamp, eo, handheld, onReset, run, setTOD, extras, camera} from './core.js';
import {pose, walk} from './kits/characters.js';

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
  const p = mark(spec.mark, spec.off);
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
  _ray.set(tgt, dir);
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
    const f = framed(u.from, u.tgt, subject, deg);
    return { from: f.from, to: f.from.clone().add(r.to.clone().sub(r.from)), tgtA: f.tgt, tgtB: f.tgt.clone().add(r.tgtB.clone().sub(r.tgtA)) };
  };
  if (S.mode === 'behind' && H) {
    const back = Math.max(S.back || 0, fit(h));
    const up = S.up == null ? h * 0.62 : S.up;
    const base = H.p.clone().sub(H.fwd.clone().multiplyScalar(back)).add(V(0, up, 0));
    const chest = V(H.p.x, H.p.y + h * 0.5, H.p.z);
    return done({ from: base, to: base.clone().add(mv(S.move || [0, 0, -2])), tgtA: chest, tgtB: chest.clone().add(mv(S.tgtMove)) });
  }
  if (S.mode === 'face' && H) {
    const face = V(H.p.x, H.p.y + h * 0.88, H.p.z);
    const dist = Math.max(S.dist || 0, fit(h * 0.62, S.deg || 34));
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
  const S = PLAN.lines[i].shot;
  place(actor(S.hero), S.hero, t, u);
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

  // camera: a slow drift from one point to another, never a whip
  const cam = cameraFor(S);
  const centre = (heroRig(S.hero || S.other) || {}).face || cam.tgtA;
  const name = S.look || LOOK;
  if (LIGHT) LIGHT.lightSet(name, centre, { span: S.span || 44, fill: S.fill || 1, edge: S.edge || 1, bloomGain: S.bloomGain || 0.72 });
  else { try { setTOD(name); } catch (e) { /* the look list comes from lighting.js */ } }

  look(lerpV(cam.from, cam.to, eo(u)).add(handheld(t, S.shake == null ? 0.35 : S.shake)), lerpV(cam.tgtA, cam.tgtB, eo(u)), S.deg || 40);
  if (LIGHT) LIGHT.focusOn(cam.tgtA, S.ap == null ? 0.0015 : S.ap);
}

onReset(() => {
  for (const a of Object.values(actors)) a.visible = false;
  if (monster) monster.visible = false;
  if (set.userData.lantern) set.userData.lantern(1);
  if (set.userData.screen) set.userData.screen(1);
});

const SHOTS = PLAN.lines.map((ln, i) => [ln.start, ln.end, (t, u) => stage(i, t, u)]);
extras(Object.values(actors).concat(monster ? [monster] : []));
run(SHOTS, { end: PLAN.end, whip: 0 });
