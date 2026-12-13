import { THREE, V, at, box, rbox, cyl, canvasTex, group, glow, hash, mat, scene, clamp } from '../core.js';

export function grain(color, fleck, repeat) {
  const map = canvasTex(256, 256, g => {
    g.fillStyle = color;
    g.fillRect(0, 0, 256, 256);
    g.fillStyle = fleck;
    for (let i = 0; i < 3600; i++) {
      g.globalAlpha = .08 + hash(i + 32) * .26;
      g.fillRect(hash(i + 980) * 256, hash(i + 42) * 256, 1 + hash(i + 9) * 3, 1);
    }
  }, repeat);
  return mat('#fff', { map, roughness: .89 });
}

const paint = {
  dark: mat('#202d31'), zinc: mat('#52737a', { metalness: .3, roughness: .56 }),
  rust: mat('#a55239'), cream: mat('#c5bea1'), chalk: mat('#e2cfab'),
  lamp: glow('#ffbc61', 1.55), signal: glow('#81d9d7', 1.45),
  road: grain('#4c5552', '#b5b7a2', 12), earth: grain('#787562', '#22271b', 11),
  wall: grain('#b9b294', '#4b4c3b', 2), wood: grain('#755648', '#352c2b', 3),
  water: mat('#40696c', { roughness: .32, metalness: .23 }),
};

export const block = (g, m, x, y, z, w, h, d) => {
  const part = at(box(w, h, d, m), x, y, z);
  g.add(part);
  return part;
};
export function location(name, x, z, look, anchors) {
  const g = at(group(), x, 0, z);
  g.name = name;
  g.userData.look = look;
  g.userData.mark = (name, xOffset = 0, yOffset = 0, zOffset = 0) => {
    const [dx, y, dz] = anchors[name];
    return V(x + dx + xOffset, y + yOffset, z + dz + zOffset);
  };
  scene.add(g);
  return g;
}

function windowPanel(g, x, y, z, lit = true) {
  block(g, paint.cream, x, y, z, 3.45, 2.45, .24);
  block(g, lit ? paint.lamp : paint.dark, x, y, z + .15, 3.1, 2.12, .1);
  block(g, paint.dark, x, y, z + .22, .07, 2.12, .1);
  block(g, paint.cream, x, y - 1.18, z + .24, 3.7, .13, .48);
}

export function hatch({ metal = false } = {}) {
  const frame = group();
  const hinge = at(group(), -1.45, 0, 0);
  frame.add(hinge);
  block(hinge, metal ? paint.zinc : paint.wood, 1.45, 2.7, 0, 2.9, 5.4, .26);
  for (const y of [.5, 2.9, 4.9]) block(hinge, paint.dark, 1.45, y, .16, 2.84, .12, .08);
  block(hinge, paint.rust, 1.83, 3.7, .18, 1.48, .62, .08);
  block(hinge, paint.dark, 1.83, 3.7, .24, 1.23, .28, .10);
  block(hinge, paint.chalk, 2.51, 2.65, .23, .34, .16, .19);
  for (const sx of [-1, 1]) block(frame, paint.cream, sx * 1.61, 2.72, 0, .32, 5.62, .45);
  block(frame, paint.cream, 0, 5.52, 0, 3.55, .32, .45);
  frame.userData.open = k => { hinge.rotation.y = -clamp(k) * 1.43; };
  frame.userData.slot = V(.38, 3.7, .31);
  return frame;
}

function house(tint, lit) {
  const g = group();
  block(g, paint.wall, -4.68, 3.15, -4, 1.64, 6.3, 8);
  block(g, paint.wall, 2.28, 3.15, -4, 6.44, 6.3, 8);
  block(g, paint.wall, -2.4, 5.94, -4, 2.94, .72, 8);
  const roof = mat(tint);
  block(g, roof, 0, 6.48, -3.9, 11.8, .5, 8.9);
  for (let i = -9; i <= 9; i++) block(g, roof, i * .59, 6.70, -3.9, .10, .14, 8.95);
  block(g, paint.dark, 0, .33, -3.9, 11.3, .65, 8.2);
  windowPanel(g, 2.6, 3.54, .1, lit);
  g.add(at(hatch(), -2.4, 0, .23));
  block(g, paint.cream, -2.4, .12, .96, 3.45, .24, 1.4);
  block(g, paint.rust, -4.8, 4.8, .11, .48, .39, .30);
  return g;
}

export function canalRow(x, z) {
  const g = location('Canal Row', x, z, 'paperDay', {
    street: [0, 0, 1], stoop: [-5.4, 0, -6.3], window: [-.4, 3.54, -7.8], skyline: [0, 2, -27],
  });
  block(g, paint.earth, 0, -.65, -27, 80, 1, 125);
  block(g, paint.road, 0, -.12, 2, 94, .22, 12);
  block(g, paint.water, 0, -.37, 13, 96, .12, 9);
  block(g, paint.cream, 0, .08, 8.4, 96, .23, .62);
  for (let i = -4; i <= 4; i++) {
    const dx = -3 + i * 12;
    g.add(at(house(['#7b5145', '#486267', '#886c54'][(i + 6) % 3], i % 2 === 0), dx, 0, -8));
    block(g, paint.cream, dx - 2.4, .02, -5.5, 3.5, .13, 5);
    block(g, paint.zinc, dx + 4.5, .75, 8.4, .17, 1.5, .17);
    block(g, paint.rust, dx + 4.5, .08, 4.4, 2.1, .025, .12);
    for (let j = 0; j < 4; j++) block(g, paint.zinc, dx + 4 + j * .62, -.34, 13 + hash(i * 23 + j) * 3, 1.7, .015, .04);
  }
  for (const dx of [-36, -12, 12, 36]) {
    block(g, paint.wood, dx, 5.1, 7.6, .25, 10.2, .26);
    block(g, paint.dark, dx, 9.2, 7.6, .26, .14, 2.8);
    if (dx !== 36) {
      for (const dz of [6.45, 8.7]) {
        for (let i = 0; i < 4; i++) {
          const cable = block(g, paint.dark, dx + 3 + i * 6, 8.91 + .23 * Math.abs(i - 1.5), dz, 6.04, .035, .035);
          cable.rotation.z = (i - 1.5) * .04;
        }
      }
    }
  }
  return g;
}

export function pumpHall(x, z) {
  const g = location('Pump Hall', x, z, 'ironBlue', {
    aisle: [0, 0, 1], valve: [-3.2, 3.4, -9], bulkhead: [0, 0, -17],
  });
  block(g, paint.road, 0, -.25, -5, 25, .5, 44);
  for (const side of [-1, 1]) block(g, paint.wall, side * 6.98, 5.5, -17.8, 11.03, 11, .6);
  block(g, paint.wall, 0, 8.2, -17.8, 2.94, 5.59, .6);
  g.add(at(hatch({ metal: true }), 0, 0, -17.4));
  for (const side of [-1, 1]) {
    block(g, paint.zinc, side * 10.5, 5.5, -6, 1, 11, 24);
    for (let i = 0; i < 4; i++) {
      const dz = 3 - i * 6;
      block(g, paint.dark, side * 8.6, 5, dz, .6, 10, .8);
      block(g, paint.dark, 0, 9.7, dz, 18, .5, .55);
      block(g, paint.signal, 0, 9.4, dz, 5.4, .11, .27);
      block(g, paint.cream, side * 4.1, .02, dz, .12, .045, 5);
    }
    const pipe = cyl(.35, .35, 18, paint.rust, 12);
    pipe.rotation.x = Math.PI / 2;
    g.add(at(pipe, side * 6, 3.4, -7));
  }
  const valve = new THREE.Mesh(new THREE.TorusGeometry(.83, .105, 10, 24), paint.rust);
  g.add(at(valve, -3.2, 3.4, -9));
  block(g, paint.rust, -3.2, 3.4, -9, .16, 1.67, .16);
  block(g, paint.rust, -3.2, 3.4, -9, 1.67, .16, .16);
  for (const dx of [-6.4, 6.4]) {
    block(g, paint.zinc, dx, 1.42, -11, 4, 2.84, 4.8);
    block(g, paint.lamp, dx, 2.0, -8.56, 1.7, .2, .06);
  }
  for (let i = 0; i < 9; i++) block(g, paint.dark, (i - 4) * .31, .028, -3.5, .11, .05, 4.4);
  block(g, paint.dark, 0, .025, -3.5, 2.9, .044, .13);
  return g;
}

export function keeperKitchen(x, z) {
  const g = location('Keeper Kitchen', x, z, 'windowWarm', {
    table: [0, 2.45, 0], window: [-3.8, 4.65, -7.9], corner: [3.4, 0, -4.2],
  });
  block(g, paint.wood, 0, -.24, -2, 19, .48, 24);
  block(g, paint.wall, 0, 4, -8.4, 15, 8, .6);
  block(g, paint.cream, 7.35, 4, -3.3, .35, 8, 10);
  block(g, paint.zinc, 0, .58, -8.05, 15, 1.17, .09);
  windowPanel(g, -3.8, 4.65, -8.02);
  for (const dx of [-5.05, -2.55]) block(g, paint.rust, dx, 4.75, -7.65, .48, 2.77, .13);
  block(g, paint.wood, 0, 2.23, 0, 6.5, .44, 3.1);
  for (const dx of [-2.75, 2.75]) {
    for (const dz of [-1.15, 1.15]) block(g, paint.dark, dx, 1, dz, .3, 2, .3);
  }
  block(g, paint.zinc, 4.7, 1.25, -6.7, 4, 2.5, 1.8);
  block(g, paint.chalk, 4.7, 2.55, -6.7, 4.25, .22, 2.1);
  block(g, paint.dark, 1.4, 6.78, -.2, .1, 2.4, .1);
  g.add(at(cyl(.46, .97, .6, paint.rust, 14), 1.4, 5.82, -.2));
  g.add(at(cyl(.45, .77, .09, paint.lamp, 20), 1.4, 5.50, -.2));
  return g;
}

export function recordsDepot(x, z) {
  const g = location('Records Depot', x, z, 'windowWarm', {
    aisle: [0, 0, 0], shelves: [0, 0, -8], drawer: [5, 3.2, -7.1],
  });
  block(g, paint.road, 0, -.2, -8, 25, .4, 39);
  block(g, paint.wall, 0, 5.6, -21, 24, 11.2, .5);
  block(g, paint.dark, 0, 4.1, -20.68, 6.1, 8.2, .18);
  block(g, paint.zinc, 0, 3.15, -20.51, 5.0, 6.3, .28);
  block(g, paint.lamp, 0, 7.1, -20.35, 1.6, .24, .12);
  for (let i = 0; i < 4; i++) {
    block(g, paint.dark, 0, 8.9, -1 - i * 5, 13.6, .36, .45);
    block(g, paint.lamp, 0, 8.67, -1 - i * 5, 3.6, .10, .35);
  }
  for (const sign of [-1, 1]) {
    const dx = sign * 6;
    for (let i = 0; i < 4; i++) {
      const dz = -1 - i * 5;
      block(g, paint.dark, dx, 4.25, dz, .16, 8.5, .18);
      block(g, paint.dark, dx + sign * 2.2, 4.25, dz, .16, 8.5, .18);
      for (const y of [.35, 2.1, 4.15, 6.25, 8.4]) {
        block(g, paint.zinc, dx + sign * 1.1, y, dz - 2.45, 2.4, .18, 4.85);
        if (y === 8.4) continue;
        for (let j = 0; j < 5; j++) {
          if (hash(i * 43 + j + y + sign * 10) > (i < 2 ? .78 : .3)) continue;
          const zBox = dz - .52 - j * .79;
          block(g, (j + i) % 2 ? paint.wood : paint.cream, dx + sign * .46, y + .48, zBox, .77, .77, .62);
          block(g, paint.chalk, dx - sign * .005, y + .56, zBox, .03, .17, .29);
        }
      }
    }
  }
  return g;
}

export function reedCauseway(x, z) {
  const g = location('Reed Causeway', x, z, 'dustDusk', {
    crossing: [0, 0, 2], marker: [4.9, 0, -9], vanishing: [0, 0, -52],
  });
  block(g, paint.earth, 0, -.5, -35, 220, .9, 220);
  block(g, paint.road, 0, -.12, -30, 8.8, .23, 206);
  const reed = mat('#b7a466');
  const tufts = new THREE.InstancedMesh(new THREE.BoxGeometry(.08, 1, .08), reed, 840);
  const instance = new THREE.Object3D();
  for (let i = 0; i < tufts.count; i++) {
    const height = .32 + hash(i + 429) * 1.53;
    const band = i % 2 ? -1 : 1;
    instance.position.set(band * (5 + hash(i + 31) * 37), height * .43, 12 - hash(i) * 106);
    instance.rotation.set(hash(i + 81) * .23, 0, band * (.1 + hash(i + 71) * .35));
    instance.scale.set(1, height, 1);
    instance.updateMatrix();
    tufts.setMatrixAt(i, instance.matrix);
  }
  tufts.receiveShadow = true;
  g.add(tufts);
  for (let i = 0; i < 15; i++) {
    const side = i % 2 ? -1 : 1;
    block(g, paint.cream, side * 4.7, .62, -9 - i * 6, .3, 1.24, .3);
    block(g, paint.rust, side * 4.7, 1, -9 - i * 6, .33, .25, .33);
  }
  return g;
}

export function relayStation(x, z) {
  const g = location('Relay Station', x, z, 'signalNight', {
    yard: [0, 0, 2], platform: [0, .65, -7.2], signal: [0, 13, -16.5],
  });
  block(g, paint.earth, 0, -.6, -15, 110, 1.1, 110);
  block(g, paint.cream, 0, .28, -8, 19, .62, 19);
  for (const s of [-1, 1]) block(g, paint.zinc, s * 4.49, 3.98, -15, 6.02, 6.78, 10.7);
  block(g, paint.zinc, 0, 6.84, -15, 2.96, 1.08, 10.7);
  block(g, paint.dark, 0, 7.51, -15, 16.5, .44, 11.6);
  g.add(at(hatch({ metal: true }), 0, .64, -9.49));
  windowPanel(g, -4.4, 4.35, -9.48);
  windowPanel(g, 4.4, 4.35, -9.48);
  for (const side of [-1, 1]) {
    for (let i = 0; i < 4; i++) block(g, paint.cream, side * (1.9 - i * .39), 10.3, -16.5, .21, 7.3, .23);
    block(g, paint.rust, side * 2.1, 10.2, -16.5, .34, 7.2, .33).rotation.z = side * .13;
    block(g, paint.dark, side * 9, 3.4, -5, .34, 5.6, .34);
    g.add(at(rbox(.71, .43, .64, .08, paint.signal), side * 9, 6.16, -5));
  }
  block(g, paint.rust, 0, 12.98, -16.5, 7.2, .18, .19);
  const beacon = glow('#ffbc61', 1.55);
  g.add(at(cyl(.46, .44, .65, beacon, 12), 0, 13.36, -16.5));
  g.userData.signal = k => { beacon.emissiveIntensity = lerpSignal(k); };
  return g;
}

const lerpSignal = k => .2 + 2.8 * clamp(k);
