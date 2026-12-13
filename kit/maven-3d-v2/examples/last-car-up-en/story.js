// The Last Car Up: hook (0–15 s). Maven 3D v2, harbor kit.
import { THREE, scene, camera, V, CAM, C, wi, run, lerp, lerpV, clamp, eio, eo, onReset, at, box, rbox, cyl, ball, mat, glow, group, canvasTex, hash, TOD, gradeSet, look, handheld, faceOf } from './core.js';
import { pose, walk, POSES } from './kits/characters.js';
import './kits/district-cast.js';
import { harborCast } from './kits/harbor-cast.js';
import { cablehouse, cliffCemetery, glasshouse } from './kits/harbor-locations.js';
import { veilWidow } from './kits/harbor-monsters.js';
import { clock } from './kits/props.js';
import { lightSet, focusOn } from './kits/lighting.js';

await document.fonts.load('800 84px Pop');
TOD.brineMoon = { ...TOD.brineMoon, stars: .55, exp: 1.35 };
TOD.sodium = { ...TOD.sodium, stars: .3, exp: 1.2 };

// ---------- geography: clifftop station -> long cable -> sea cemetery ----------
const station = cablehouse(0, 0);
for (const c of [...station.children]) {
  if (c.isGroup && Math.abs(c.position.z + 10.45) < .01) c.visible = false;                 // stock cabin
  if (c.isMesh && c.geometry.parameters?.height > 40) c.visible = false;                     // stock side cables
}
const CEM_Y = -50;
const cem = cliffCemetery(0, -300);
cem.position.y = CEM_Y;
const cm = (n, dx = 0, dy = 0, dz = 0) => cem.userData.mark(n, dx, dy + CEM_Y, dz);
const garden = glasshouse(4000, 0);

const rock = mat('#262d35', { roughness: 1 });
const sea = new THREE.Mesh(new THREE.PlaneGeometry(4000, 4000), mat('#1d3140', { roughness: .22, metalness: .25 }));
sea.rotation.x = -Math.PI / 2; sea.position.set(0, CEM_Y - 3.2, -600); scene.add(sea);
scene.add(at(box(600, 52.6, 214, rock), 0, -26.6, 93));                                       // the town cliff
scene.add(at(box(90, 6, 80, rock), 0, CEM_Y - 3.3, -310));                                    // cemetery shelf
for (let i = 0; i < 9; i++) {                                                                  // broken cliff face
  const r = at(ball(9 + hash(i) * 8, rock, 0), (hash(i + 3) - .5) * 160, -10 - hash(i + 9) * 40, -16 - hash(i + 5) * 6);
  r.scale.set(1.6, 1, .6); scene.add(r);
}

// a clifftop town: blocky houses with lit windows facing the sea
const lit = glow('#ffc275', 1.6), dim = mat('#1b2128'), walls = ['#5b6166', '#754b42', '#777c73', '#6b5a4c', '#4f5a5e'].map(c => mat(c, { roughness: .9 }));
// the town climbs a hill behind the station, row above row, so one frame shows all of it
const SLOPE = .55, hillY = z => Math.max(0, z - 12) * SLOPE;
const roofMat = mat('#2a2f36');
for (let row = 0; row < 8; row++) for (let col = 0; col < 9; col++) {
  const i = row * 9 + col, z = 14 + row * 12 + (hash(i * 3) - .5) * 4;
  const x = (col - 4) * 15 + (hash(i * 7) - .5) * 6 + (row % 2) * 7;
  if (row < 1 && Math.abs(x) < 12) continue;
  if (z < 22 && Math.abs(x - 22) < 16) continue;                              // open view from the hero mark                                  // keep the station clear
  if (hash(i + 77) > .86) continue;
  const w = 8 + hash(i + 1) * 5, h = 6 + hash(i + 2) * 8, d = 8, y0 = hillY(z);
  const hs = group(at(box(w, h, d, walls[i % 5]), 0, h / 2, 0), at(box(w + .6, .5, d + .6, roofMat), 0, h + .25, 0),
    at(box(w + 1, y0 + 1.5, d + 1, rock), 0, -y0 / 2 - .75, 0));
  if (hash(i + 5) > .5) { const r = at(box(w * .72, w * .72, d + .4, roofMat), 0, h, 0); r.rotation.z = Math.PI / 4; r.scale.y = .55; hs.add(r); }
  for (const sz of [-1, 1]) for (let fy = 2.4; fy < h - 1; fy += 3.0) for (let fx = -w / 2 + 1.5; fx < w / 2 - 1; fx += 2.5)
    hs.add(at(box(1.2, 1.5, .12, hash(i * 31 + fx * 7 + fy + sz) > .42 ? lit : dim), fx, fy, sz * (d / 2 + .05)));
  scene.add(at(hs, x, y0, z));
}
{ const hill = at(box(600, 40, 120, rock), 0, -20, 76); hill.rotation.x = -Math.atan(SLOPE); hill.position.y = hillY(76) - 20 * Math.cos(Math.atan(SLOPE)) - 1; scene.add(hill); }
// station practicals + lamps on the cemetery shelf
for (const z of [-8, -2, 3]) station.add(at(box(3.4, .12, .4, glow('#ffc275', 1.5)), 0, 9.45, z));
const lantern = p => { scene.add(at(cyl(.1, .1, 3, mat('#30363d')), p.x, p.y + 1.5, p.z), at(ball(.32, glow('#ffd59a', 2.4), 1), p.x, p.y + 3.1, p.z)); };
[cm('path', -3, 0, 2), cm('path', 3.2, 0, -6), cm('arch', -4.6, 0, 1)].forEach(lantern);
lantern(V(18.6, 0, -8.2)); { const l = new THREE.PointLight(0xffc27a, 22, 14, 1.5); l.position.set(18.9, 3.4, -9.6); scene.add(l); }
for (let i = 0; i < 14; i++) scene.add(at(box(.18, 1.1, .18, mat('#30363d')), 12 + i * 2.4, .55, -13.2));
scene.add(at(box(34, .14, .14, mat('#30363d')), 27.6, 1.05, -13.2));

// ---------- the cable and the gondola ----------
const A = V(0, 8.6, -6), B = V(0, CEM_Y + 8.6, -292);
const track = s => lerpV(A, B, s);
{
  const a = V(0, 9.3, -2), b = B.clone().add(B.clone().sub(A).normalize().multiplyScalar(4));
  const d = b.clone().sub(a), cable = cyl(.07, .07, d.length(), mat('#15191e', { metalness: .6 }), 6);
  cable.position.copy(a).lerp(b, .5); cable.quaternion.setFromUnitVectors(V(0, 1, 0), d.normalize()); scene.add(cable);
  station.add(at(cyl(1.2, 1.2, .5, mat('#3e4b54', { metalness: .5 }), 20), 0, 9.3, -1.6));
  for (const sx of [-3.8, 3.8]) scene.add(at(box(.35, 10.5, .35, mat('#3e4b54', { metalness: .5 })), sx, CEM_Y + 5.2, -295));
  scene.add(at(box(8, .4, .5, mat('#3e4b54', { metalness: .5 })), 0, CEM_Y + 10.3, -295));
}
const body = mat('#7d2f2a', { roughness: .55, metalness: .25 }), trim = mat('#c9a15a', { roughness: .5, metalness: .3 });
const iron = mat('#2b3138', { metalness: .55, roughness: .5 });
const gondola = group(); scene.add(gondola);
const G = (o, x, y, z) => { gondola.add(at(o, x, y, z)); return o; };
G(cyl(.09, .09, 1.3, iron, 8), 0, -.65, 0); G(cyl(.45, .45, .3, iron, 16), 0, -.05, 0).rotation.z = Math.PI / 2;
G(rbox(6.8, .45, 5.6, .15, iron), 0, -1.15, 0);                      // roof
G(box(6.4, .3, 5.2, mat('#1e2226', { roughness: .95 })), 0, -7.85, 0);                             // floor
for (const sx of [-1, 1]) { G(box(.06, .22, 5.3, trim), sx * 3.23, -5.45, 0); G(box(6.5, .22, .06, trim), 0, -5.45, sx * 2.72); }   // waist stripe
const yLo = -7.8, yWin0 = -5.3, yWin1 = -2.6, yHi = -1.25;
for (const sx of [-1, 1]) {                                          // side walls with three windows
  G(box(.2, yWin0 - yLo, 5.2, body), sx * 3.1, (yLo + yWin0) / 2, 0);
  G(box(.2, yHi - yWin1, 5.2, body), sx * 3.1, (yWin1 + yHi) / 2, 0);
  for (const z of [-2.45, -.82, .82, 2.45]) G(box(.24, yWin1 - yWin0, .3, body), sx * 3.1, (yWin0 + yWin1) / 2, z);
}
G(box(6.4, yHi - yLo, .2, body), 0, (yLo + yHi) / 2, -2.6);          // back wall
// front wall: door left, window right
G(box(.4, yHi - yLo, .2, body), -2.9, (yLo + yHi) / 2, 2.6);
G(box(.6, yHi - yLo, .2, body), 0, (yLo + yHi) / 2, 2.6);
G(box(.4, yHi - yLo, .2, body), 2.9, (yLo + yHi) / 2, 2.6);
G(box(2.4, yWin0 - yLo, .2, body), 1.5, (yLo + yWin0) / 2, 2.6);
G(box(5.4, yHi - yWin1, .2, body), 0, (yWin1 + yHi) / 2, 2.6);
const door = G(box(2.45, yWin1 - yLo, .14, mat('#6a2824', { roughness: .55, metalness: .25 })), -1.5, (yLo + yWin1) / 2, 2.72);
door.add(at(box(1.6, 1.4, .05, glow('#ffb766', .5)), 0, 1.0, .07));
const glass = new THREE.MeshStandardMaterial({ color: '#ffd9a0', emissive: '#ffb766', emissiveIntensity: .95, transparent: true, opacity: .3, roughness: .1, depthWrite: false, side: THREE.DoubleSide });
for (const sx of [-1, 1]) { const p = new THREE.Mesh(new THREE.PlaneGeometry(5.0, yWin1 - yWin0), glass); p.rotation.y = Math.PI / 2; G(p, sx * 3.0, (yWin0 + yWin1) / 2, 0); }
const front = new THREE.Mesh(new THREE.PlaneGeometry(2.4, yWin1 - yWin0), glass); G(front, 1.5, (yWin0 + yWin1) / 2, 2.55);
// interior: benches, a hanging lamp
const seat = mat('#2f5d5a', { roughness: .8 });
for (const sx of [-1, 1]) { G(box(.9, .3, 4.6, seat), sx * 2.4, -6.3, 0); G(box(.25, 1.2, 4.6, seat), sx * 2.85, -5.6, 0); for (const z of [-1.8, 0, 1.8]) G(box(.6, .7, .2, iron), sx * 2.4, -6.95, z); }
for (const sx of [-3.2, 3.2]) for (const sz of [-2.7, 2.7]) G(ball(.12, glow('#ffe2b0', 3), 1), sx, -1.0, sz);
const lampBulb = G(ball(.26, glow('#ffd08a', 3), 1), 0, -2.0, 0);
const lamp = new THREE.PointLight(0xffb15c, 14, 11, 1.6); G(lamp, 0, -2.3, 0);
const porch = new THREE.PointLight(0xffb36a, 0, 16, 1.4); G(porch, 0, -3.5, 5.5);
// fogged glass: plain on the side window, the warning on the front window
const fogTex = (text, a = .8) => canvasTex(1024, 1150, g => {
  g.fillStyle = `rgba(214,214,208,${a})`; g.fillRect(0, 0, 1024, 1150);
  for (let i = 0; i < 260; i++) { g.fillStyle = `rgba(255,255,255,${.05 + hash(i) * .12})`; g.beginPath(); g.arc(hash(i + 1) * 1024, hash(i + 2) * 1150, 8 + hash(i + 3) * 60, 0, 7); g.fill(); }
  g.globalCompositeOperation = 'destination-out'; g.fillStyle = '#000'; g.strokeStyle = '#000'; g.lineCap = 'round';
  if (!text) { for (let i = 0; i < 5; i++) { g.lineWidth = 20; g.beginPath(); g.moveTo(560 + i * 70, 300 + i * 12); g.lineTo(540 + i * 82, 860 + hash(i) * 120); g.stroke(); } return; }
  g.font = '800 150px Pop'; g.textAlign = 'center';
  text.forEach((line, li) => {
    const y = 420 + li * 300; let x = 512 - g.measureText(line).width / 2;
    [...line].forEach((ch, k) => {
      const w = g.measureText(ch).width; g.save(); g.translate(x + w / 2, y + (hash(k + li * 9) - .5) * 26); g.rotate((hash(k * 3 + li) - .5) * .22); g.fillText(ch, 0, 0); g.restore();
      if (ch !== ' ' && hash(k + li * 17) > .55) { g.lineWidth = 7; g.beginPath(); g.moveTo(x + w * .5, y + 8); g.lineTo(x + w * .5 + 2, y + 70 + hash(k) * 150); g.stroke(); }
      x += w;
    });
  });
});
const fogMat = (t, a) => new THREE.MeshBasicMaterial({ map: fogTex(t, a), transparent: true, color: '#efe3d0', depthWrite: false, side: THREE.DoubleSide, fog: true });
const warning = new THREE.Mesh(new THREE.PlaneGeometry(2.4, yWin1 - yWin0), fogMat(["DON'T LET", 'HER GET ON']));
G(warning, 1.5, (yWin0 + yWin1) / 2, 2.62);
const smear = new THREE.Mesh(new THREE.PlaneGeometry(4.9, yWin1 - yWin0), fogMat(null, .22)); smear.rotation.y = Math.PI / 2; G(smear, 3.12, (yWin0 + yWin1) / 2, -.0);
// the thing riding it
const widow = veilWidow({ scale: .62, add: false }); G(widow, 1.35, yLo - 1.2, .1); widow.rotation.y = Math.PI / 2;

// ---------- props and cast ----------
const wallClock = clock({ r: 1.2 }); wallClock.position.set(-6.55, 6.3, 2.0); wallClock.rotation.y = Math.PI / 2;
station.add(at(box(.5, .5, .5, glow('#ffd59a', 2)), -6.5, 8.0, 2.0));
// Mom's grave with her gold scarf
const grave = group(at(rbox(1.35, 2.3, .45, .18, mat('#6a7076', { roughness: .95 })), 0, 1.15, 0));
const scarfMat = mat('#d4aa62', { roughness: .8 });
grave.add(at(box(1.5, .3, .62, scarfMat), 0, 2.0, 0));
const tails = [-.28, .2].map((x, i) => { const p = group(at(box(.3, 1.25, .06, scarfMat), 0, -.62, 0)); p.position.set(x, 1.95, .33); grave.add(p); return p; });
grave.position.copy(cm('stones', 2.2, 0, 6)); grave.rotation.y = .15; scene.add(grave);
scene.add(at(box(1.0, .12, .5, mat('#6d4b3c')), grave.position.x + .9, CEM_Y + .06, grave.position.z + .5));

const kid = harborCast('redScarf');
const sis = harborCast('littleRaincoat');
const mom = harborCast('glasshouseKeeper');

onReset(() => {
  kid.visible = sis.visible = mom.visible = false;
  widow.visible = false; warning.visible = false; smear.visible = false;
  door.position.x = -1.5; lamp.intensity = 14; glass.emissiveIntensity = .95; lampBulb.visible = true; porch.intensity = 0;
  gondola.position.copy(A); gondola.rotation.set(0, 0, 0);
  wallClock.userData.set(11, 58);
});

// ---------- helpers ----------
const T = (w, n = 1) => Math.max(0, C(wi(w, n)));
const moon = new THREE.Mesh(new THREE.SphereGeometry(30, 24, 16), new THREE.MeshBasicMaterial({ color: '#e7ecf7', fog: false }));
scene.add(moon);
onReset(() => { moon.visible = false; });
function sky(near, far, showMoon = true) {
  scene.fog.near = near; scene.fog.far = far;
  if (showMoon) { moon.visible = true; moon.position.copy(camera.position).add(V(-.55, .42, -1).normalize().multiplyScalar(1500)); }
}
const ride = (s, t) => { gondola.position.copy(track(s)); gondola.rotation.z = Math.sin(t * 1.4) * .025; gondola.rotation.x = Math.sin(t * 1.1 + 1) * .015; };
const world = (lx, ly, lz) => gondola.position.clone().add(V(lx, ly, lz));
const place = (a, p, ry, fields) => { a.visible = true; a.position.copy(p); a.rotation.y = ry; pose(a, fields); };
const fov = (u, a, b) => lerp(a, b, eo(u));

// ---------- shots ----------
// smooth: constant-speed drifts (u, no ease-out jolt), short travel, no whip pans
const drift = (a, b, u) => lerpV(a, b, u);
const S = [
  // In my town, the cable car makes one: the narrator on the cliff edge, the whole town on the hill behind
  [0, (t, u) => {
    ride(0, t);
    place(kid, V(22, 0, -10.5), Math.PI + .3, { ...POSES.idle(t), e: 'listen', hy: -.15 });
    lightSet('brineMoon', V(22, 0, 10), { span: 80 });
    look(drift(V(24.8, 4.3, -19.4), V(24.4, 4.4, -18.3), u), drift(V(9, 2.5, 40), V(9.3, 2.5, 40), u), 64);
    sky(90, 700); focusOn(faceOf(kid, 4.7), .0009);
  }],
  // extra trip every night.
  [T('extra'), (t, u) => {
    ride(lerp(.33, .39, u), t);
    lightSet('brineMoon', V(0, -20, -140), { span: 160 });
    const g = track(.36);
    look(drift(V(30, -28, -186), V(27.5, -27.5, -181), u), drift(g.clone().add(V(0, 2, 2)), g.clone().add(V(0, 2, -1)), u), 34);
    sky(70, 640); focusOn(g, .0003);
  }],
  // At midnight, it rides down to the
  [T('midnight'), (t, u) => {
    const k = clamp(u * 2.4);
    wallClock.userData.set(11, 59 + k, (k % 1) * 60);
    if (k >= 1) wallClock.userData.set(12, 0, (u - .42) * 12);
    lightSet('sodium', V(-6, 0, 2), { span: 20 });
    const c = wallClock.position.clone().add(station.position);
    look(drift(c.clone().add(V(6.6, -1.2, 2.4)), c.clone().add(V(5.6, -.9, 1.8)), u), c, 36);
    sky(30, 200, false); focusOn(c, .006);
  }],
  // cemetery by the sea.
  [T('cemetery'), (t, u) => {
    ride(lerp(.87, .92, u), t);
    lightSet('brineMoon', cm('arch'), { span: 40 });
    look(drift(cm('arch', 2.4, 1.3, -5.6), cm('arch', 2.0, 1.45, -4.7), u), world(0, -3, 0), 46);
    sky(40, 420); focusOn(cm('arch', 0, 4, 0), .0007);
  }],
  // Empty.
  [T('Empty'), (t, u) => {
    ride(1, t);
    lightSet('sodium', gondola.position, { span: 20 });
    lamp.intensity = 9 + 4 * Math.sin(t * 40) * (u > .6 ? 1 : 0);
    look(world(-2.0, -3.9, 2.0 - .25 * u), world(2.4, -6.0, -1.9), 64);
    sky(30, 260, false); focusOn(world(2.2, -5, -1), .0015);
  }],
  // And it comes back up with
  [T('comes'), (t, u) => {
    ride(lerp(.95, .88, u), t); widow.visible = true; widow.userData.tick(t, .1);
    lightSet('brineMoon', cm('path'), { span: 60 });
    look(cm('arch', .4, 1.3, -4 + .8 * u), world(0, -4, 0), 46);
    sky(40, 520); focusOn(world(0, -4, 0), .0006);
  }],
  // someone inside.
  [T('someone'), (t, u) => {
    ride(lerp(.62, .61, u), t); widow.visible = true; smear.visible = true; widow.userData.tick(t, .25 + .4 * u);
    lamp.intensity = 45; glass.emissiveIntensity = 0;
    lightSet('brineMoon', gondola.position, { span: 30, fill: .4 });
    look(drift(world(9.6, -4.5, 1.0), world(8.6, -4.35, .7), u), world(2.6, -4.2, 0), 40);
    sky(40, 420, false); focusOn(world(3.1, -4, .2), .004);
  }],
  // Someone we buried that year.
  [T('buried'), (t, u) => {
    ride(.5, t);
    tails.forEach((p, i) => { p.rotation.z = Math.sin(t * 3 + i * 2) * .14 + .1; p.rotation.x = -.25 + Math.sin(t * 2.4 + i) * .08; });
    lightSet('brineMoon', grave.position, { span: 25 });
    const g = grave.position.clone().add(V(0, 1.8, 0));
    look(drift(g.clone().add(V(4.0, .2, 9.4)), g.clone().add(V(3.3, .1, 8.2)), u), g.clone().add(V(0, -.3, 0)), 42);
    sky(30, 380); focusOn(g, .005);
  }],
  // Mom died in October.
  [T('Mom'), (t, u) => {
    const p = garden.userData.mark('aisle', 0, 0, -3);
    place(mom, p, -.15, { ...POSES.idle(t), e: 'relief', hy: .1 });
    lightSet('glassRain', p, { span: 25 });
    gradeSet(.72, 1.06, [1.07, 1.0, .9], .34);
    const f = p.clone().add(V(0, 4.6 * mom.scale.y, 0));
    look(drift(f.clone().add(V(1.3, -1.0, 7.0)), f.clone().add(V(1.0, -.85, 6.0)), u), f.clone().add(V(0, -.4, 0)), 36);
    sky(28, 118, false); focusOn(f, .005);
  }],
  // Tonight, the car came up, and
  [T('Tonight'), (t, u) => {
    ride(lerp(.03, 0, eio(clamp(u * 1.2))), t); warning.visible = true;
    porch.intensity = 10 * clamp(u * 2);
    place(kid, V(-1.7, 0, 4.4), Math.PI, { ...POSES.idle(t), e: 'listen', hx: -.25 });
    place(sis, V(1.5, 0, 4.0), Math.PI - .1, { ...POSES.idle(t + 1), e: 'worried', hx: -.3 });
    lightSet('sodium', V(0, 0, 0), { span: 28 });
    look(drift(V(3.0, 6.3, 15.4), V(2.7, 6.1, 14.2), u), drift(V(0, 4.4, -5), V(0, 4.2, -4), u), 50);
    sky(30, 260); focusOn(world(0, -4, 2.6), .001);
  }],
  // someone had written on the
  [T('someone', 3), (t, u) => {
    ride(0, t); warning.visible = true; porch.intensity = 12;
    place(kid, V(-1.7, 0, 4.4), Math.PI, { e: 'shock', hx: -.2, hy: .05 });
    place(sis, V(1.5, 0, 4.0), Math.PI - .1, { e: 'worried', hx: -.3 });
    lightSet('sodium', V(0, 0, 3), { span: 18, fill: .6 });
    const f = kid.position.clone().add(V(0, 4.7 * kid.scale.y, 0));
    look(drift(f.clone().add(V(-.6, -.8, -7.0)), f.clone().add(V(-.5, -.7, -6.2)), u), f.clone().add(V(0, -.5, 0)), 34);
    sky(30, 200, false); focusOn(f, .007);
  }],
  // glass. "Don't let her
  [T('glass'), (t, u) => {
    ride(0, t); warning.visible = true; porch.intensity = 12;
    widow.visible = true; widow.position.set(1.4, yLo + .15, 1.2); widow.rotation.y = 0; widow.userData.tick(t, .2 + .5 * u);
    lamp.intensity = 14;
    lightSet('sodium', world(1.5, -4, 2.6), { span: 15, fill: .5 });
    const w = world(1.5, -3.9, 2.62);
    look(drift(w.clone().add(V(.5, -.55, 8.6)), w.clone().add(V(.35, -.45, 7.6)), u), w.clone().add(V(0, -.5, 0)), 42);
    sky(30, 200, false); focusOn(w, .006);
  }],
  // get on."
  [T('get'), (t, u) => {
    ride(0, t); porch.intensity = 5;
    door.position.x = -1.5 - 2.3 * eio(clamp(u * 1.4));
    lamp.intensity = 0; lampBulb.visible = false;
    const sp = lerpV(V(.4, 0, 6.0), V(-1.4, 0, 3.9), eio(u));
    place(sis, sp, Math.PI + .2, { ...walk(t, 4, .35 * (1 - u)), e: 'smile', hx: -.22 });
    place(kid, V(-4.2, 0, 8.6), Math.PI + .4, { ...POSES.scared(t), e: 'scared' });
    lightSet('sodium', V(-1, 0, 5), { span: 18 });
    const f = sis.position.clone().add(V(0, 4.7 * sis.scale.y, 0));
    look(drift(world(-1.2, -3.5, -1.9), world(-1.35, -3.55, -1.0), u), drift(f.clone().add(V(.2, -.4, 0)), f.clone().add(V(0, -.15, 0)), u), 66);
    sky(30, 200, false); focusOn(f, .004);
  }],
];
onReset(() => { widow.position.set(1.35, yLo - 1.2, .1); widow.rotation.y = Math.PI / 2; });
run(S.map(([a, fn], i) => [a, S[i + 1]?.[0] ?? Infinity, fn]), { whip: 0, whipAmount: 0, tail: 1.86 });
