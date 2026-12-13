import { THREE, at, box, cyl, rbox, ball, group, glow, hash, mat, clamp } from '../core.js';
import { block, location, grain, hatch } from './locations.js';

const palette = {
  dark: mat('#252b33', { roughness: .92 }),
  sand: grain('#77746d', '#303845', 10),
  ash: grain('#5b6166', '#202e39', 3),
  cement: grain('#777c73', '#3c4546', 4),
  lime: grain('#b6ac94', '#555742', 3),
  brick: grain('#754b42', '#32272c', 3),
  shale: mat('#394149', { roughness: 1 }),
  iron: mat('#3e4b54', { metalness: .5, roughness: .6 }),
  oxidized: mat('#84604f', { roughness: .88 }),
  safety: mat('#b78f54', { roughness: .72 }),
  teal: mat('#406b68', { roughness: .72 }),
  moss: mat('#59684f', { roughness: 1 }),
  soil: grain('#565042', '#171d19', 5),
  water: mat('#3c606c', { roughness: .29, metalness: .12 }),
  wood: grain('#685347', '#372d30', 3),
  amber: glow('#ffc275', 1.55),
  cold: glow('#addedd', 1.4),
  ruby: glow('#e9735a', 1.2),
};

function slabWalk(set, width, length, z, material = palette.ash) {
  block(set, material, 0, -.24, z, width, .46, length);
}
function beam(set, start, end, width, material, depth = width) {
  const a = new THREE.Vector3(...start), b = new THREE.Vector3(...end);
  const delta = b.clone().sub(a);
  const mesh = box(width, delta.length(), depth, material);
  mesh.position.copy(a).lerp(b, .5);
  mesh.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), delta.normalize());
  set.add(mesh);
  return mesh;
}
function practical(set, x, y, z, width, color = palette.amber) {
  block(set, palette.dark, x, y, z, width + .22, .24, .51);
  block(set, color, x, y - .14, z, width, .11, .38);
}
function rubble(set, i, x, y, z, size, material = palette.shale) {
  const rock = at(ball(size, material, 0), x, y, z);
  rock.scale.set(.8 + hash(i * 3) * .8, .58 + hash(i * 5) * .5, 1.14);
  rock.rotation.set(hash(i + 5), hash(i + 15) * Math.PI, hash(i + 30));
  set.add(rock);
}

export function breakwater(x, z) {
  const set = location('Breakwater', x, z, 'brineMoon', {
    jetty: [0, 0, 4], lantern: [0, 13.59, -45], stair: [0, 0, -40],
  });
  block(set, palette.water, 0, -.78, -30, 174, .3, 155);
  slabWalk(set, 8, 84, -17, palette.cement);
  block(set, palette.ash, 0, -.4, -45, 16, .79, 15);
  for (const side of [-1, 1]) for (let i = 0; i < 27; i++) {
    const dx = side * (4.5 + 6 * hash(i + side * 32));
    rubble(set, i + side * 32, dx, -.38 + hash(i + 99) * .55, 17 - i * 2.62, 1.06 + hash(i + 8) * 1.23);
    if (i % 4 === 0) {
      block(set, palette.iron, side * 3.93, .54, 16 - i * 2.62, .22, 1.08, .25);
      block(set, palette.safety, side * 3.93, .53, 16 - i * 2.62, .26, .16, .3);
    }
  }
  set.add(at(cyl(2.58, 3.89, 12.3, palette.lime, 12), 0, 6.11, -45),
    at(cyl(2.71, 2.93, 1.22, palette.brick, 12), 0, 10.42, -45),
    at(cyl(3.14, 2.78, .37, palette.iron, 12), 0, 12.32, -45),
    at(cyl(.28, 2.91, 2.2, palette.iron, 12), 0, 15.8, -45));
  const light = glow('#ffe0a2', 2.3);
  set.add(at(cyl(1.98, 1.98, 1.87, light, 12), 0, 13.59, -45));
  for (let i = 0; i < 12; i++) {
    const angle = i * Math.PI / 6;
    block(set, palette.iron, 2.08 * Math.sin(angle), 13.59, -45 + 2.08 * Math.cos(angle), .19, 1.91, .21);
  }
  set.userData.lantern = k => { light.emissiveIntensity = .10 + 2.25 * clamp(k); };
  return set;
}

export function nightPlatform(x, z) {
  const set = location('Night Platform', x, z, 'sodium', {
    platform: [1, 0, 0], bench: [4.7, 0, -9], tunnel: [-5.2, -.65, -35],
  });
  slabWalk(set, 9, 68, -14, palette.ash);
  block(set, palette.ash, -5.9, -.81, -15, 5.1, .28, 66);
  block(set, palette.safety, -4.39, .015, -14, .18, .038, 68);
  for (const rail of [-6.75, -4.99]) block(set, palette.iron, rail, -.53, -14, .16, .19, 65);
  for (let n = 0; n < 29; n++) block(set, palette.wood, -5.88, -.66, 13 - n * 1.85, 2.62, .16, .38);
  for (const dz of [6, -4, -14, -24]) {
    block(set, palette.iron, 4.31, 4.15, dz, .26, 8.3, .29);
    block(set, palette.dark, .9, 8.28, dz, 7.1, .30, 5.8);
    practical(set, .6, 8.03, dz, 4.1);
  }
  for (const sx of [-8, -3]) block(set, palette.brick, sx, 3.4, -35, 2.2, 6.8, 1.0);
  block(set, palette.brick, -5.5, 6.55, -35, 5.4, 1.35, 1.0);
  block(set, palette.dark, -5.5, 3.2, -37.5, 5.4, 6.4, .30);
  block(set, palette.iron, 4.67, 1.12, -9, .58, .16, 4.4);
  block(set, palette.wood, 4.92, 1.87, -9, .12, 1.36, 4.4);
  for (const dz of [-10.48, -7.55]) block(set, palette.iron, 4.68, .5, dz, .24, 1, .18);
  block(set, palette.ruby, -5.5, 4.8, -37.29, .35, .33, .09);
  return set;
}

export function glasshouse(x, z) {
  const set = location('Glasshouse', x, z, 'glassRain', {
    aisle: [0, 0, 1], beds: [-3.2, 1.02, -7], glass: [0, 5, -16],
  });
  slabWalk(set, 14, 34, -5, palette.cement);
  const panes = new THREE.MeshStandardMaterial({
    color: '#a1c8b4', side: THREE.DoubleSide, roughness: .29, transparent: true, opacity: .22, depthWrite: false,
  });
  for (const dz of [8, 2, -4, -10, -16]) {
    for (const side of [-1, 1]) {
      const edge = side * 6.4;
      beam(set, [edge, 0, dz], [edge, 5.9, dz], .16, palette.teal);
      beam(set, [edge, 5.9, dz], [0, 9.7, dz], .17, palette.teal);
    }
  }
  for (const side of [-1, 1]) {
    beam(set, [side * 6.4, 3.1, 8], [side * 6.4, 3.1, -16], .16, palette.iron);
    beam(set, [side * 6.4, 5.88, 8], [side * 6.4, 5.88, -16], .15, palette.iron);
    const sidePane = new THREE.Mesh(new THREE.PlaneGeometry(24, 5.7), panes);
    sidePane.rotation.y = Math.PI / 2;
    set.add(at(sidePane, side * 6.41, 3.05, -4));
    for (let i = 0; i < 4; i++) {
      const zz = 4 - i * 5.98;
      const xx = side * 3.8;
      block(set, palette.wood, xx, .56, zz, 2.72, 1.15, 4.55);
      block(set, palette.soil, xx, 1.15, zz, 2.5, .12, 4.3);
      for (let j = 0; j < 12; j++) {
        const leaf = at(ball(.31, j % 2 ? palette.moss : palette.teal, 0),
          xx + (hash(i * 23 + j) - .5) * 2, 1.35 + hash(j + i * 14) * .48, zz + (hash(j + 84) - .5) * 3.75);
        leaf.scale.set(.58, 1.25 + hash(j) * 1.2, .55);
        leaf.rotation.z = (hash(j + 357) - .5) * 1.4;
        set.add(leaf);
      }
    }
  }
  beam(set, [0, 9.66, 8], [0, 9.66, -16], .19, palette.iron);
  for (const yy of [2.2, 4.5, 5.9]) block(set, palette.teal, 0, yy, -16, 12.8, .12, .14);
  for (const dx of [-4.2, 0, 4.2]) block(set, palette.teal, dx, 3, -16, .16, 6, .17);
  const back = new THREE.Mesh(new THREE.PlaneGeometry(12.76, 5.75), panes);
  set.add(at(back, 0, 3.04, -16.03));
  return set;
}

export function tenementStairs(x, z) {
  const set = location('Tenement Stairs', x, z, 'sodium', {
    entry: [0, 0, 5], landing: [-2.7, 3.21, -4.2], upper: [2.7, 6.42, 3.1],
  });
  slabWalk(set, 12, 25, -1, palette.ash);
  block(set, palette.lime, 0, 6.9, -7.15, 11, 13.8, .44);
  for (const side of [-1, 1]) block(set, palette.cement, side * 5.4, 6, -1.3, .35, 12, 12.2);
  const width = 3.8;
  for (let flight = 0; flight < 2; flight++) {
    const direction = flight === 0 ? -1 : 1;
    const baseX = direction * 2.73;
    const y = flight * 3.2;
    for (let step = 0; step < 10; step++) {
      const rise = (step + 1) * .32;
      const zz = -direction * 3.72 + direction * step * .67;
      block(set, palette.cement, baseX, y + rise - .24, zz, width, .48, .70);
      block(set, palette.wood, baseX, y + rise + .035, zz, width, .065, .68);
      if (step % 2 === 0) block(set, palette.iron, baseX - direction * 1.58, y + rise + .55, zz, .09, 1.13, .1);
    }
    beam(set, [baseX - direction * 1.58, y + 1.43, -direction * 3.72],
      [baseX - direction * 1.58, y + 4.30, direction * 2.32], .12, palette.iron);
  }
  block(set, palette.cement, 0, 3.06, -4.9, 10.4, .34, 3.3);
  block(set, palette.cement, 2.6, 6.26, 4.34, 4.8, .34, 2.73);
  for (const y of [4.9, 9.4]) {
    practical(set, -3.1, y + 1.15, -6.49, 1.2);
    block(set, palette.teal, 2.3, y, -6.89, 2.55, 2.25, .12);
    block(set, palette.cold, 2.3, y, -6.79, 2.28, 2.0, .06);
    block(set, palette.teal, 2.3, y, -6.70, .09, 2.1, .12);
  }
  return set;
}

export function pictureHouse(x, z) {
  const set = location('Picture House', x, z, 'signalNight', {
    aisle: [0, 0, 0], screen: [0, 5.4, -16], frontRow: [0, 0, -9],
  });
  const velvet = mat('#583640', { roughness: 1 });
  const screen = glow('#c6d4cd', .85);
  slabWalk(set, 19, 39, -5, palette.dark);
  block(set, velvet, 0, 5.8, -17.3, 19, 11.6, .7);
  block(set, palette.iron, 0, 5.4, -16.66, 13.9, 7.6, .16);
  block(set, screen, 0, 5.4, -16.53, 13.5, 7.2, .07);
  for (const side of [-1, 1]) {
    for (let i = 0; i < 10; i++) {
      block(set, velvet, side * (7.21 + i * .23), 5.6, -16.28 + hash(i + 40) * .23, .27, 11.2, .46);
    }
    block(set, velvet, side * 9.35, 5, -5, .3, 10, 25);
    for (let row = 0; row < 5; row++) for (let seat = 0; seat < 4; seat++) {
      const xx = side * (2.23 + seat * 1.85), zz = 2.35 - row * 2.6;
      const back = block(set, velvet, xx, 1.65, zz + .38, 1.60, 1.97, .24);
      back.rotation.x = -.10;
      block(set, velvet, xx, .81, zz - .2, 1.60, .22, 1.15);
      block(set, palette.iron, xx, .40, zz + .04, .22, .80, .41);
      block(set, palette.iron, xx + side * .83, 1.14, zz - .1, .13, .11, 1.19);
    }
    for (let i = 0; i < 6; i++) block(set, palette.ruby, side * 1.12, .055, 4 - i * 2.7, .17, .048, .45);
  }
  set.userData.screen = k => { screen.emissiveIntensity = .045 + .97 * clamp(k); };
  return set;
}

export function shutterBazaar(x, z) {
  const set = location('Shutter Bazaar', x, z, 'sodium', {
    lane: [0, 0, 2], shutter: [-5.7, 2.8, -5], passage: [0, 0, -18],
  });
  slabWalk(set, 22, 52, -10, palette.ash);
  const awnings = [palette.teal, palette.brick, palette.safety];
  for (const side of [-1, 1]) for (let i = 0; i < 4; i++) {
    const zz = 3 - i * 7.1;
    block(set, palette.lime, side * 8, 3.7, zz, 4.25, 7.4, 6.75);
    block(set, palette.iron, side * 5.81, 2.55, zz, .15, 5.1, 4.8);
    for (let j = 0; j < 11; j++) block(set, palette.ash, side * 5.70, .35 + j * .42, zz, .13, .13, 4.72);
    for (let f = 0; f < 7; f++) {
      const strip = block(set, awnings[(i + f % 2) % 3], side * 4.64, 5.0, zz - 2.66 + f * .88, 2.68, .12, .89);
      strip.rotation.z = side * .18;
    }
    block(set, palette.oxidized, side * 4.18, .48, zz + 1.8, 1.36, .96, 1.22);
    block(set, palette.brick, side * 4.08, 1.16, zz + 1.82, 1.13, .41, 1.04);
  }
  for (const zz of [2, -7, -16]) {
    beam(set, [-6, 7.6, zz], [6, 7.43, zz], .06, palette.dark);
    practical(set, 0, 7.18, zz, 1.0);
  }
  return set;
}

export function cliffCemetery(x, z) {
  const set = location('Cliff Cemetery', x, z, 'brineMoon', {
    path: [0, 0, 3], stones: [-4.5, 0, -8], arch: [0, 0, -16],
  });
  slabWalk(set, 35, 49, -10, palette.sand);
  block(set, palette.water, 0, -3.05, -59, 103, .20, 72);
  block(set, palette.ash, 0, -.04, -6, 3.95, .088, 39);
  for (const [dx, zz, angle] of [[-2.7, 2.4, .17], [3.2, 5.1, -.14], [3.5, -1.8, .19], [-3.1, -5.8, -.22]]) {
    const stone = at(rbox(1.08, 2.16, .48, .19, palette.ash), dx, .99, zz);
    stone.rotation.z = angle;
    set.add(stone);
    rubble(set, dx + zz, dx + .44, .01, zz + .6, .48);
  }
  for (const side of [-1, 1]) {
    block(set, palette.ash, side * 3.4, 3.1, -16, 1.42, 6.2, 1.32);
    for (let i = 0; i < 5; i++) {
      const angle = i * Math.PI / 8;
      const stone = block(set, palette.ash, side * 3.38 * Math.cos(angle), 6.0 + 2.35 * Math.sin(angle),
        -16, 1.25, .91, 1.32);
      stone.rotation.z = side * angle;
    }
    for (let i = 0; i < 12; i++) {
      const dx = side * (4.1 + hash(i * 13 + side) * 9.8), zz = 7 - i * 2.83;
      const gravestone = group();
      const h = 1.1 + hash(i * 32 + side) * .85;
      gravestone.add(at(rbox(.94, h, .33, .16, palette.ash), 0, h * .5, 0),
        at(box(.15, .38, .035, palette.iron), 0, h * .65, .187),
        at(box(.39, .12, .035, palette.iron), 0, h * .68, .187));
      gravestone.rotation.set(hash(i + 9) * .12, (hash(i + 5) - .5) * .5, (hash(i + 134) - .5) * .19);
      set.add(at(gravestone, dx, 0, zz));
      rubble(set, i, dx + side * 1.2, .02, zz + .9, .38 + hash(i + 47) * .38);
    }
  }
  return set;
}

export function basaltCistern(x, z) {
  const set = location('Basalt Cistern', x, z, 'ironBlue', {
    ledge: [0, 0, 4], well: [0, -.75, -12], columns: [0, 0, -7],
  });
  block(set, palette.water, 0, -.82, -11, 28, .13, 48);
  slabWalk(set, 4.7, 39, -8, palette.ash);
  block(set, palette.shale, 0, 5.6, -27.45, 26, 11.3, .81);
  for (const side of [-1, 1]) for (let i = 0; i < 8; i++) {
    const zz = 7 - i * 4.65;
    const xx = side * (4.75 + (i % 2 ? 2.3 : 0));
    const segments = [2.85, 3.54, 3.05];
    let y = -.83;
    for (let j = 0; j < segments.length; j++) {
      const h = segments[j];
      const column = at(cyl(1.02 - j * .08, 1.2 - j * .09, h - .08, j % 2 ? palette.ash : palette.shale, 6), xx, y + h / 2, zz);
      column.rotation.y = i * .50;
      set.add(column);
      y += h;
    }
    block(set, palette.iron, side * 2.31, .52, zz, .14, 1.06, .18);
    if (i % 2 === 0) block(set, palette.cold, xx, 3.32, zz + 1.17, .58, 1.1, .10);
    for (let j = 0; j < 3; j++) {
      const ripple = block(set, palette.teal, side * (3.08 + hash(j + i * 3) * 7.1), -.749, zz + hash(i + j + 42), 1.8, .012, .05);
      ripple.castShadow = false;
    }
  }
  block(set, palette.ash, 0, 9.1, -16, 21, .72, 25);
  return set;
}

export function cablehouse(x, z) {
  const set = location('Cablehouse', x, z, 'dustDusk', {
    lift: [0, 0, -7], terrace: [0, 0, 4], drop: [0, -1.4, -18],
  });
  slabWalk(set, 17, 27, 1, palette.ash);
  block(set, palette.ash, -6.9, 4.8, -3, .49, 9.6, 15);
  block(set, palette.ash, 6.9, 4.8, -3, .49, 9.6, 15);
  block(set, palette.iron, 0, 9.74, -3, 15, .45, 15.5);
  for (const side of [-1, 1]) {
    beam(set, [side * 4.9, 8.45, 6], [side * 4.9, 4.9, -46], .09, palette.iron);
    for (const zz of [5, -1, -7]) {
      block(set, palette.safety, side * 5.9, 4.69, zz, .29, 9.38, .31);
    }
    block(set, palette.dark, side * 7.13, 4.86, -13.2, .30, 10.1, .49);
    block(set, palette.dark, side * 8.46, 2.5, -23.3, .33, 17.2, .65);
  }
  const cabin = group();
  block(cabin, palette.brick, 0, 1.6, 0, 4.8, 3.3, 3.35);
  block(cabin, palette.amber, 0, 2.2, 1.7, 4.0, 1.41, .12);
  for (let i = -1; i <= 1; i++) block(cabin, palette.iron, i * 1.15, 2.21, 1.8, .086, 1.6, .10);
  block(cabin, palette.iron, 0, 4.53, 0, .29, 2.6, .29);
  set.add(at(cabin, 0, .08, -10.45));
  set.userData.carriage = k => { cabin.position.set(0, .08 - 1.95 * clamp(k), -10.45 - 16 * clamp(k)); };
  for (let i = 0; i < 16; i++) {
    const side = i % 2 ? -1 : 1;
    rubble(set, i, side * (11 + hash(i + 15) * 20), -4.2 - hash(i) * 3.4, -25 - hash(i + 71) * 51, 5.6 + hash(i * 3) * 4);
  }
  return set;
}

export function serviceTunnel(x, z) {
  const set = location('Service Tunnel', x, z, 'glassRain', {
    entrance: [0, 0, 8], elbow: [0, 0, -10], warning: [0, 4.4, -25],
  });
  slabWalk(set, 17, 45, -6.5, palette.ash);
  const sides = 9;
  for (let j = 0; j < 10; j++) {
    const zz = 12 - j * 4.55;
    for (let i = 0; i < sides; i++) {
      const from = i * Math.PI / sides, to = (i + 1) * Math.PI / sides;
      const center = (from + to) / 2;
      const panel = block(set, j % 2 ? palette.ash : palette.cement, 7.65 * Math.cos(center),
        7.65 * Math.sin(center), zz, 2.8, .41, 4.57);
      panel.rotation.z = center + Math.PI / 2;
      const rib = block(set, palette.iron, 7.42 * Math.cos(center), 7.42 * Math.sin(center), zz + 2.24,
        2.63, .32, .25);
      rib.rotation.z = center + Math.PI / 2;
    }
    if (j % 2 === 0) practical(set, 0, 7.22, zz, 2.77, palette.cold);
    block(set, palette.safety, -2.65, .028, zz, .12, .044, 4.46);
  }
  for (const side of [-1, 1]) block(set, palette.ash, side * 4.59, 4.02, -29.6, 6.18, 8.04, 1.05);
  block(set, palette.ash, 0, 6.74, -29.6, 3, 2.6, 1.05);
  const hatchway = at(hatch({ metal: true }), 0, 0, -28.97);
  set.add(hatchway);
  set.userData.hatch = hatchway;
  block(set, palette.ruby, 0, 6.48, -28.99, 1.22, .16, .12);
  for (const side of [-1, 1]) {
    const pipe = at(cyl(.19, .19, 40, palette.oxidized, 10), side * 6.22, 2.40, -7.2);
    pipe.rotation.x = Math.PI / 2;
    set.add(pipe);
  }
  return set;
}
