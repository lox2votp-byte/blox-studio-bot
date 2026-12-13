import { THREE, V, at, box, rbox, cyl, ball, group, mat, glow, hash, lerp } from '../core.js';
import { grain } from './locations.js';
import { segment, ring, finish } from './monsters.js';

const ink = mat('#100e19', { roughness: .98 });
const hide = grain('#625458', '#251e2a', 3);
const violet = mat('#4d3e52', { roughness: .88 });
const ivory = grain('#aa9e8d', '#5a5356', 2);
const gum = mat('#663c4a', { roughness: .69 });
const cloth = grain('#343444', '#777083', 4);
const stone = grain('#6f6664', '#373239', 2);
const ember = glow('#e8a5a0', 1.7);
const pin = glow('#f6d3bf', .95);

function elliptic(part, x, y, z) {
  part.scale.set(x, y, z);
  return part;
}
function eye(x, y, z, size = .12) {
  return at(elliptic(ball(size, pin, 1), 1, .87, .76), x, y, z);
}
function splinter(base, point, size, material = ivory) {
  return segment(base, point, size, material, .009);
}
function curvedTube(points, width, material, resolution = 17) {
  const curve = new THREE.CatmullRomCurve3(points.map(p => V(...p)));
  const part = new THREE.Mesh(new THREE.TubeGeometry(curve, resolution, width, 7, false), material);
  part.castShadow = part.receiveShadow = true;
  return part;
}

export function veilWidow({ scale = 1, add = true } = {}) {
  const monster = group(), upper = at(group(), 0, 6.7, 0);
  const veilMat = grain('#6e687b', '#352c43', 2);
  veilMat.side = THREE.DoubleSide;
  const drape = new THREE.PlaneGeometry(1, 1, 16, 14);
  const veil = new THREE.Mesh(drape, veilMat);
  veil.castShadow = veil.receiveShadow = true;
  upper.add(at(elliptic(ball(1, cloth, 1), 1.06, 1.87, .69), 0, -.9, 0),
    at(elliptic(ball(1, ink, 1), .53, .89, .47), 0, 1.15, .46),
    at(elliptic(ball(1, cloth, 1), .70, 1.09, .72), 0, 1.38, -.07), veil);
  // Four bent forearms flank the drape and close across the face on alert.
  const arms = [];
  for (const s of [-1, 1]) {
    for (const upperArm of [false, true]) {
      const hand = at(group(), s * .52, upperArm ? .16 : -.64, upperArm ? .06 : -.26);
      const reach = upperArm ? 1 : 1.28;
      hand.add(segment([0, 0, 0], [s * (1.23 * reach), -.79, .12], .22, violet, .14),
        segment([s * (1.23 * reach), -.79, .12], [s * (1.66 * reach), -2.21, .62], .14, hide, .11));
      for (let k = 0; k < 3; k++) hand.add(splinter([s * (1.57 * reach + .09 * k), -2.15, .62],
        [s * (1.75 * reach + .14 * k), -2.68 + k * .08, .81], .071));
      upper.add(hand);
      arms.push([hand, s, upperArm]);
    }
    monster.add(segment([s * .51, 5.78, -.03], [s * 1.27, 2.76, -.36], .38, cloth, .24),
      segment([s * 1.27, 2.76, -.36], [s * .93, .18, .12], .22, violet, .13),
      at(elliptic(ball(.36, ink), 1, .55, 1.65), s * .93, .2, .41));
  }
  monster.add(upper);
  const positions = drape.attributes.position;
  return finish(monster, 'Veil Widow', scale, (t, a) => {
    upper.rotation.set(.12 * a, .22 * Math.sin(t * .72) + a * .20, .04 * Math.sin(t * .9));
    for (let i = 0; i < positions.count; i++) {
      const x = (i % 17) / 16 - .5, y = Math.floor(i / 17) / 14;
      const hem = .6 + .52 * Math.abs(x) + .47 * hash(i % 17 + 38);
      positions.setXYZ(i, x * (1.33 + y * 1.44), 2.39 - x * x * 1.12 - y * (3.9 + y * hem),
        .52 + (1 - Math.abs(x) * 2) * .42 + (.075 + y * .22) * Math.sin(x * 24 + t * 2.6) - 1.71 * a * y);
    }
    positions.needsUpdate = true;
    drape.computeVertexNormals();
    drape.computeBoundingSphere();
    arms.forEach(([arm, s, high]) => {
      arm.rotation.set(-.18 * a, s * (.17 + (high ? .58 : .22) * a),
        -s * (.09 + (high ? .62 : .34) * a + .07 * Math.sin(t + (high ? 1 : 0))));
    });
  }, add);
}

function mouth(x, y, z, size, yaw) {
  const pivot = at(group(), x, y, z);
  pivot.rotation.y = yaw;
  pivot.scale.setScalar(size);
  const hole = at(elliptic(ball(1, ink, 2), 1, .76, .28), 0, 0, -.11);
  const lip = elliptic(ring(.80, .15, gum), 1.18, .83, 1.11);
  const top = group(), bottom = group();
  for (let i = -3; i <= 3; i++) {
    const x = i * .20, offset = .47 - .40 * x * x;
    top.add(splinter([x, offset, .12], [x * .92, offset - .20 - hash(i + 21) * .12, .16], .087));
    bottom.add(splinter([x, -offset, .13], [x * 1.02, -offset + .18 + hash(i + 25) * .12, .17], .074));
  }
  pivot.add(hole, lip, top, bottom);
  return { pivot, open: k => {
    hole.scale.y = .54 + .43 * k;
    lip.scale.y = .63 + .32 * k;
    top.position.y = .19 * k - .12;
    bottom.position.y = -.21 * k + .12;
  } };
}

export function choirWall({ scale = 1, add = true } = {}) {
  const wall = group();
  const surface = at(group(), 0, .24, 0);
  wall.add(surface);
  for (let i = 0; i < 18; i++) {
    const x = (i % 6 - 2.5) * 1.25 + (hash(i + 23) - .5) * .55;
    const y = 1 + Math.floor(i / 6) * 1.58 + hash(i + 27) * .55;
    const plate = at(elliptic(ball(1, i % 4 ? stone : hide, 0),
      1.57, .80 + hash(i + 11) * .65, 1.06), x, y, -.31 + hash(i) * .45);
    plate.rotation.set(hash(i + 11), hash(i + 100) * 3, hash(i + 16));
    surface.add(plate);
  }
  for (const s of [-1, 1]) {
    surface.add(curvedTube([[s * 2.1, .65, .31], [s * 3.78, 1.38, .07], [s * 3.12, 3.95, -.09], [s * 1.95, 4.92, .49]], .23, hide));
  }
  const openings = [[-2.44, 3.30, .95, .78, -.19], [.03, 3.7, 1.01, 1.1, .06], [2.47, 3.02, .94, .87, .22],
    [-1.4, 1.55, 1.04, .71, -.11], [1.26, 1.60, 1.08, .65, .15]].map(spec => mouth(...spec));
  openings.forEach(o => surface.add(o.pivot));
  return finish(wall, 'Choir Wall', scale, (t, a) => {
    surface.scale.set(1, 1 + (.018 + .05 * a) * Math.sin(t * 2.1), 1 + .03 * Math.sin(t * 3.2));
    openings.forEach((m, i) => m.open(.10 + (.24 + .66 * a) * (.5 + .5 * Math.sin(t * 5.1 - i * .86))));
  }, add);
}

export function knuckleWalker({ scale = 1, add = true } = {}) {
  const walker = group(), palm = at(group(), 0, 2.72, -.25);
  palm.add(at(elliptic(ball(1.65, hide, 1), 1.28, .51, 1.02), 0, .17, .12),
    at(elliptic(ball(1.3, violet, 1), .79, .56, 1.2), 0, .43, -1.01),
    at(elliptic(ball(.43, ink, 2), 1.21, .74, .20), 0, .16, 1.61));
  for (const dx of [-.23, 0, .23]) palm.add(eye(dx, .17 + Math.abs(dx) * .32, 1.71, .081));
  const fingers = [];
  for (let i = 0; i < 5; i++) {
    const x = (i - 2) * .86, length = [1.61, 1.83, 2.10, 1.87, 1.58][i];
    const finger = at(group(), x, .24, .81 + .39 * Math.cos((i - 2) * .68));
    const joint = at(group(), 0, -.73, length * .68);
    finger.add(segment([0, 0, 0], [0, -.73, length * .68], .37, hide, .27),
      at(ball(.39, violet), 0, -.70, length * .68), joint);
    joint.add(segment([0, 0, 0], [0, -1.56, length * .35], .28, hide, .17),
      splinter([0, -1.50, length * .34], [.027, -2.21, length * .64], .16));
    finger.rotation.y = (i - 2) * .23;
    fingers.push([finger, joint]);
    palm.add(finger);
  }
  const wrist = at(group(), 0, .39, -1.92);
  wrist.add(segment([0, 0, 0], [.15, 1.54, -1.13], .65, hide, .44));
  for (let s = -1; s <= 1; s++) wrist.add(splinter([s * .29, 1.43, -1.11], [s * .39, 1.88, -1.43], .13));
  palm.add(wrist); walker.add(palm);
  return finish(walker, 'Knuckle Walker', scale, (t, a) => {
    palm.position.y = 2.55 + .15 * Math.sin(t * 4.1);
    palm.rotation.set(-.05 + a * .18, .13 * Math.sin(t * 2.2), .09 * Math.sin(t * 4));
    fingers.forEach(([digit, joint], i) => {
      const step = Math.sin(t * lerp(3.8, 7.5, a) - i * 1.3);
      digit.rotation.x = -.05 - Math.max(0, step) * (.17 + a * .62);
      joint.rotation.x = .11 + Math.abs(step) * (.12 + a * .46);
    });
    wrist.rotation.x = -.10 + .2 * Math.sin(t * 3);
  }, add);
}

export function hollowGuest({ scale = 1, add = true } = {}) {
  const monster = group(), posture = at(group(), 0, 5.1, 0);
  const coat = mat('#333740', { roughness: .98 });
  const neck = at(cyl(.59, .72, .36, violet, 10), 0, 1.84, .05);
  const chest = at(elliptic(ring(.72, .135, hide), .87, 1.36, 1), 0, .75, .67);
  const cavity = at(elliptic(ball(.79, ink, 2), .82, 1.36, .24), 0, .75, .64);
  const smallEyes = group();
  for (const dx of [-.15, .15]) smallEyes.add(eye(dx, .70, .84, .070));
  posture.add(at(rbox(2.19, 3.28, 1.27, .23, coat), 0, .06, -.02), neck, cavity, chest, smallEyes);
  for (const s of [-1, 1]) {
    const lapel = at(box(.22, 2.08, .15, violet), s * .69, 1.02, .66);
    lapel.rotation.z = s * .21;
    posture.add(lapel);
    monster.add(segment([s * .53, 3.55, -.03], [s * .53, .27, -.14], .37, coat, .25),
      at(rbox(.75, .35, 1.1, .14, ink), s * .53, .15, .21));
  }
  const arms = [];
  for (const s of [-1, 1]) {
    const arm = at(group(), s * 1.01, 1.32, -.03);
    const drop = s < 0 ? 3.08 : 4.96;
    arm.add(segment([0, 0, 0], [s * .53, -1.62, -.24], .35, coat, .29),
      segment([s * .53, -1.62, -.24], [s * .47, -drop, .31], .27, coat, .23),
      at(elliptic(ball(.33, ivory, 1), .81, 1.35, 1), s * .47, -drop - .11, .37));
    arms.push(arm);
    posture.add(arm);
  }
  monster.add(posture);
  return finish(monster, 'Hollow Guest', scale, (t, a) => {
    posture.rotation.set(.09 + a * .27, .06 * Math.sin(t * 2.7), .10 - a * .13);
    arms[0].rotation.set(-.07 - .23 * a, 0, -.12);
    arms[1].rotation.set(-.19 * a, .12 * Math.sin(t), .13 + .14 * a);
    smallEyes.visible = a > .47;
  }, add);
}

export function eaveLeech({ scale = 1, add = true } = {}) {
  const monster = group(), neck = at(group(), 0, 8.15, -.38);
  const trunk = curvedTube([[0, .48, -.6], [.38, -.51, -.49], [.24, -1.61, -.13], [-.08, -2.56, .34], [0, -3.8, 1.28]], .57, hide);
  neck.add(trunk);
  for (let i = 0; i < 6; i++) {
    const band = at(elliptic(ring(.56 - i * .025, .085, i % 2 ? violet : hide), 1.12, .98, 1),
      .20 * Math.sin(i * .73), -.31 - i * .52, -.17 + i * .18);
    band.rotation.x = Math.PI / 2 - .22;
    neck.add(band);
  }
  const maw = at(group(), 0, -3.81, 1.37);
  maw.add(at(elliptic(ball(.91, ink, 2), 1.03, .79, .37), 0, 0, .11));
  const jaw = [];
  for (let blade = 0; blade < 4; blade++) {
    const theta = blade * Math.PI / 2 + .24;
    const panel = group();
    panel.rotation.z = theta;
    panel.add(at(elliptic(ball(.68, hide, 1), .65, .68, .48), 0, .66, .10),
      splinter([-.27, .50, .19], [-.13, .22, .43], .114),
      splinter([0, .44, .29], [.05, .13, .49], .105),
      splinter([.28, .48, .20], [.16, .20, .41], .116));
    maw.add(panel); jaw.push([panel, theta]);
  }
  maw.add(at(elliptic(ball(.22, gum, 2), .75, 1, .52), 0, -.03, .38));
  neck.add(maw);
  for (const s of [-1, 1]) {
    monster.add(curvedTube([[s * .26, 7.55, -.38], [s * 1.46, 8.69, -.62], [s * 1.89, 9.42, .21], [s * 2.35, 9.25, 1.04]], .13, violet),
      splinter([s * 2.12, 9.39, .61], [s * 2.73, 9.42, 1.16], .087));
  }
  monster.add(neck);
  return finish(monster, 'Eave Leech', scale, (t, a) => {
    neck.rotation.set(-.09 - .44 * a, .18 * Math.sin(t * 1.68), .09 * Math.sin(t * 2.4));
    neck.scale.y = .87 + .24 * a + .04 * Math.sin(t * 3.1);
    jaw.forEach(([flap, theta], i) => {
      flap.rotation.set((.09 + .47 * a) * (.83 + .17 * Math.sin(t * 6 - i)), 0, theta);
      flap.position.set(-Math.sin(theta) * .28 * a, Math.cos(theta) * .28 * a, .04 * a);
    });
  }, add);
}

export function splitAntler({ scale = 1, add = true } = {}) {
  const monster = group(), body = at(group(), 0, 3.55, -.39);
  body.add(at(elliptic(ball(1.42, ink, 1), .74, .86, 1.54), 0, .23, -.66),
    at(elliptic(ball(1.19, hide, 0), .99, .81, .96), 0, 1.02, .71));
  const neck = at(group(), 0, 1.13, 1.15);
  neck.add(curvedTube([[0, -.22, -.49], [0, .54, -.06], [.08, 1.02, .28], [0, 1.22, .68]], .36, hide));
  const skull = at(group(), 0, 1.21, .83);
  skull.add(at(elliptic(ball(.91, ivory, 1), .85, .74, 1.06), 0, .36, -.16),
    at(elliptic(ball(.71, ivory, 0), .70, .44, 1.34), 0, -.06, .64),
    at(elliptic(ball(.49, ink, 1), .67, .42, .40), 0, -.14, 1.30));
  for (const s of [-1, 1]) {
    skull.add(at(elliptic(ball(.36, ink, 2), 1.03, .89, .46), s * .51, .42, .38),
      at(ball(.075, ember, 1), s * .54, .44, .56));
    const bend = s < 0 ? .14 : -.04;
    skull.add(curvedTube([[s * .43, .7, -.30], [s * .98, 1.37, -.64], [s * 1.54, 1.89, -.68], [s * 1.71, 2.78 + bend, -.36]], .13, ivory),
      splinter([s * .92, 1.31, -.61], [s * 1.03, 2.44, -.20], .11),
      splinter([s * 1.48, 1.84, -.67], [s * 2.20, 2.40 + bend, -.45], .09),
      splinter([s * 1.54, 2.02, -.63], [s * 1.30, 2.84, -.34], .08));
  }
  const mandible = at(group(), 0, -.22, .1);
  mandible.add(at(elliptic(ball(.62, ivory, 0), .62, .29, 1.16), 0, -.07, .55));
  for (let i = -2; i <= 2; i++) mandible.add(splinter([i * .14, .005, .92], [i * .148, .22, 1.0], .055));
  skull.add(mandible);
  neck.add(skull); body.add(neck);
  const limbs = [];
  for (const s of [-1, 1]) for (const z of [-1.79, .80]) {
    const leg = at(group(), s * .74, -.12, z);
    leg.add(segment([0, 0, 0], [s * .52, -1.25, -.41], .28, hide, .19),
      segment([s * .52, -1.25, -.41], [s * .44, -2.23, .17], .20, violet, .14),
      segment([s * .44, -2.23, .17], [s * .55, -3.18, .04], .14, hide, .12),
      at(rbox(.42, .26, .61, .10, ink), s * .55, -3.17, .17));
    body.add(leg); limbs.push(leg);
  }
  monster.add(body);
  return finish(monster, 'Split Antler', scale, (t, a) => {
    body.position.y = 3.57 + .08 * Math.sin(t * 3.7);
    neck.rotation.set(.05 + .48 * a, -.20 * Math.sin(t * 1.4) - .28 * a, -.2 * a);
    skull.rotation.z = .06 * Math.sin(t * 3.4);
    mandible.rotation.x = .08 + (.11 + .57 * a) * (.6 + .4 * Math.sin(t * 4));
    limbs.forEach((leg, i) => { leg.rotation.x = (.055 + .24 * a) * Math.sin(t * 6 + (i % 3 ? Math.PI : 0)); });
  }, add);
}
