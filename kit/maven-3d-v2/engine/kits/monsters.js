import { THREE, V, at, box, rbox, ball, cyl, group, glow, hash, mat, scene, clamp, lerp } from '../core.js';

const shell = mat('#263238', { roughness: .93 });
const slate = mat('#435459', { roughness: .86 });
const brass = mat('#826b52', { roughness: .56, metalness: .45 });
const bone = mat('#acb9ab', { roughness: .82 });
const amber = glow('#ffc16a', 2.1);
const blue = glow('#88e8dd', 1.8);
const dusk = glow('#ef8663', 1.85);

export function segment(from, to, radius, material, width = radius) {
  const a = V(...from), b = V(...to), d = b.clone().sub(a);
  const mesh = cyl(width, radius, d.length(), material, 6);
  mesh.position.copy(a).lerp(b, .5);
  mesh.quaternion.setFromUnitVectors(V(0, 1, 0), d.normalize());
  return mesh;
}
export function ring(radius, thickness, material) {
  return new THREE.Mesh(new THREE.TorusGeometry(radius, thickness, 8, 24), material);
}
export function finish(g, name, scale, tick, add) {
  g.name = name;
  g.scale.setScalar(scale);
  g.userData.tick = (t, alert = 0) => tick(t, clamp(alert));
  g.userData.tick(0);
  if (add) scene.add(g);
  return g;
}

// These silhouettes have distinct movement rules and a readable activation pose.
export function bellStilt({ scale = 1, add = true } = {}) {
  const root = group(), body = at(group(), 0, 7.7, 0);
  const bell = cyl(.72, 2.05, 2.7, shell, 10);
  body.add(bell, at(cyl(2.12, 2.12, .19, brass, 10), 0, -1.35, 0),
    at(cyl(.48, .80, .31, brass, 10), 0, 1.46, 0),
    at(rbox(1.68, .32, .16, .06, amber), 0, -.29, 1.60));
  const clapper = at(group(at(ball(.52, amber), 0, -1.48, 0),
    segment([0, 0, 0], [0, -1.4, 0], .13, brass)), 0, -.49, 0);
  body.add(clapper);
  const legs = [0, 1, 2].map(i => {
    const leg = at(group(), 0, 6.55, 0);
    const angle = i * Math.PI * 2 / 3 + .2;
    leg.add(segment([.6, 0, 0], [2.84, -2.3, 0], .24, slate, .31),
      segment([2.84, -2.3, 0], [2.52, -6.42, 0], .25, shell, .35),
      at(box(.9, .3, .7, shell), 2.52, -6.39, 0), at(ball(.37, brass), 2.84, -2.3, 0));
    leg.rotation.y = angle;
    root.add(leg);
    return leg;
  });
  root.add(body);
  return finish(root, 'Bell Stilt', scale, (t, a) => {
    body.rotation.set(.045 * Math.sin(t * 1.7), .07 * Math.sin(t), -.17 * a + .045 * Math.cos(t * 1.4));
    clapper.rotation.z = Math.sin(t * lerp(2, 9, a)) * lerp(.11, .53, a);
    legs.forEach((leg, i) => { leg.rotation.z = Math.sin(t * 3.8 + i * 2) * .07 * a; });
  }, add);
}

export function siltCrawler({ scale = 1, add = true } = {}) {
  const root = group(), body = at(group(), 0, 1.35, 0), jaw = at(group(), 0, -.06, 2.9);
  root.add(body);
  for (let i = 0; i < 6; i++) {
    const plate = at(ball(1, i % 2 ? shell : slate, 0), 0, .09 + .1 * Math.sin(i), 2.32 - i * .92);
    plate.scale.set(1.15 + .60 * Math.sin((i + 1) / 7 * Math.PI), .89, 1.10);
    plate.rotation.y = i * .47;
    body.add(plate);
  }
  const feet = [];
  for (const side of [-1, 1]) {
    for (let i = 0; i < 4; i++) {
      const foot = at(group(segment([0, 0, 0], [side * 1.07, -.39, .3], .22, slate),
        segment([side * 1.07, -.39, .3], [side * 1.48, -1.12, .7], .16, shell)), side * .8, .04, 1.85 - i * 1.12);
      body.add(foot); feet.push(foot);
    }
    body.add(at(box(.41, .13, .15, blue), side * .6, .39, 3.04));
  }
  jaw.add(at(rbox(1.97, .32, .81, .12, shell), 0, -.23, .14));
  for (let i = -2; i <= 2; i++) jaw.add(at(box(.15, .29, .16, bone), i * .34, .02, .43));
  body.add(jaw);
  return finish(root, 'Silt Crawler', scale, (t, a) => {
    body.position.y = 1.35 + .11 * Math.sin(t * 3.1);
    body.rotation.z = .064 * Math.sin(t * 2);
    jaw.rotation.x = lerp(.05, .49, a);
    feet.forEach((foot, i) => { foot.rotation.y = Math.sin(t * 7 + i * 1.1) * lerp(.05, .26, a); });
  }, add);
}

export function paperHound({ scale = 1, add = true } = {}) {
  const root = group(), core = at(group(), 0, 2.6, 0);
  const bent = at(ball(1, bone, 0), 0, .04, 0);
  bent.scale.set(.99, .93, 2.25);
  core.add(bent);
  for (let i = 0; i < 5; i++) {
    const fold = at(box(1.17 - i * .11, .075, .73, mat(i % 2 ? '#899d94' : '#dcd6b9')), 0, .66 - i * .075, .85 - i * .51);
    fold.rotation.x = .24;
    core.add(fold);
  }
  const head = at(group(), 0, .42, 1.98);
  const mask = at(ball(.98, bone, 0), 0, 0, .38);
  mask.scale.set(.77, .76, 1.18);
  head.add(mask, at(box(.62, .15, .12, dusk), 0, .08, 1.23));
  for (const s of [-1, 1]) head.add(segment([s * .35, .4, 0], [s * .62, 1.48, -.12], .22, bone, .025));
  core.add(head);
  const legs = [];
  for (const s of [-1, 1]) {
    for (const z of [-.98, .98]) {
      const leg = at(group(segment([0, 0, 0], [s * .26, -1.11, -.33], .16, bone),
        segment([s * .26, -1.11, -.33], [s * .17, -2.55, .25], .13, slate)), s * .58, -.03, z);
      core.add(leg); legs.push(leg);
    }
  }
  root.add(core);
  return finish(root, 'Paper Hound', scale, (t, a) => {
    core.position.y = 2.60 + .05 * Math.sin(t * 4) - a * .21;
    head.rotation.set(.07 + .37 * a, .29 * Math.sin(t * 1.7), .09 * Math.sin(t * 3 + .4));
    legs.forEach((leg, i) => { leg.rotation.x = Math.sin(t * 9 + (i % 3 ? Math.PI : 0)) * .29 * a; });
  }, add);
}

export function windowMoth({ scale = 1, add = true } = {}) {
  const root = group(), float = at(group(), 0, 4.7, 0);
  const wings = [-1, 1].map(s => {
    const wing = at(group(), s * .29, 0, 0);
    const outline = new THREE.Shape();
    outline.moveTo(0, .45);
    outline.lineTo(s * 1.89, 1.81);
    outline.lineTo(s * 3, 1.13);
    outline.lineTo(s * 2.1, -.84);
    outline.lineTo(s * 1.1, -1.28);
    outline.lineTo(0, -.34);
    const panel = new THREE.Mesh(new THREE.ExtrudeGeometry(outline, { depth: .08, bevelEnabled: false }), shell);
    panel.castShadow = true;
    const eye = at(ring(.38, .082, blue), s * 1.66, .46, .10);
    eye.scale.set(.88, 1.3, 1);
    wing.add(panel, eye, segment([0, -.08, .13], [s * 2.75, 1.1, .13], .052, bone));
    float.add(wing);
    return wing;
  });
  float.add(at(rbox(.56, 1.68, .62, .23, slate), 0, -.12, .05), at(ball(.26, amber), 0, .62, .36));
  root.add(float);
  return finish(root, 'Window Moth', scale, (t, a) => {
    float.position.y = 4.7 + .3 * Math.sin(t * 2);
    float.rotation.y = .24 * Math.sin(t * 1.6);
    const wing = .12 + .65 * Math.sin(t * lerp(3, 9, a));
    wings.forEach((part, i) => { part.rotation.y = i === 0 ? wing : -wing; });
  }, add);
}

export function relayHusk({ scale = 1, add = true } = {}) {
  const root = group(), crown = at(group(), 0, 7.1, 0);
  root.add(at(rbox(2.17, 4.90, 1.42, .25, slate), 0, 3.97, 0));
  const socket = at(ring(.76, .13, brass), 0, 5.18, .76);
  root.add(socket, at(ball(.58, shell), 0, 5.18, .78), at(ring(.37, .075, dusk), 0, 5.20, 1.15));
  for (const s of [-1, 1]) {
    root.add(segment([s * .63, 1.97, 0], [s * .94, .27, .32], .44, shell),
      at(box(.89, .34, 1.28, shell), s * .94, .19, .43),
      segment([s, 5.8, 0], [s * 1.76, 3.55, -.37], .23, brass),
      segment([s * 1.76, 3.55, -.37], [s * 1.32, 2.36, .68], .24, shell));
    crown.add(segment([0, -.52, 0], [s * 1.30, 1.11, -.12], .14, shell, .09),
      at(ball(.19, blue, 0), s * 1.3, 1.11, -.12));
  }
  const plates = [];
  for (let i = 0; i < 7; i++) {
    const p = at(box(.25 + hash(i + 9) * .28, .13, .12, i % 3 === 0 ? blue : brass), (i - 3) * .23, 3.4, .76);
    root.add(p); plates.push(p);
  }
  root.add(crown);
  return finish(root, 'Relay Husk', scale, (t, a) => {
    socket.rotation.z = -.5 * t;
    crown.rotation.set(.05, Math.sin(t * 1.4) * .2 + a * .44, -.12 + .10 * Math.sin(t * 2.1));
    plates.forEach((p, i) => {
      p.position.y = 3.4 + (a * .31 + .06) * Math.sin(t * 6 - i * .58);
    });
  }, add);
}
