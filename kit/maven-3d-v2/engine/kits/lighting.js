import { THREE, scene, V, TOD, setTOD, shadowAt, gradeSet, bloom, onReset, camera, dof } from '../core.js';

const looks = {
  paperDay: {
    sky: ['#527789', '#b6c3b3'], key: ['#fff0cf', 2.7, [-.66, .72, .33]],
    fill: ['#b8d7df', '#727763', 1.25], fog: ['#b8c8bf', 45, 155],
    bounce: ['#ffe3aa', .38], rim: ['#d2ecff', .42], grade: [.87, 1.06, [1.02, 1, .98], .18],
  },
  windowWarm: {
    sky: ['#495e70', '#a4a895'], key: ['#ffd39b', 2.1, [-.6, .75, .48]],
    fill: ['#afc9da', '#675049', 1.1], fog: ['#766b64', 45, 130],
    bounce: ['#ffae63', .53], rim: ['#b5d9ff', .43], grade: [.91, 1.08, [1.04, 1, .94], .26],
  },
  ironBlue: {
    sky: ['#1a344a', '#4e7681'], key: ['#b8ddf4', 2.35, [-.5, .72, .22]],
    fill: ['#91b5d0', '#485c67', 1.00], fog: ['#577682', 24, 120],
    bounce: ['#f6bd76', .58], rim: ['#a0e6ff', .66], grade: [.89, 1.1, [.98, 1.01, 1.05], .25],
  },
  dustDusk: {
    sky: ['#52253c', '#e19456'], key: ['#ffd278', 3.2, [.92, .26, -.35]],
    fill: ['#eca86c', '#695c60', 1.2], fog: ['#c58156', 16, 83],
    bounce: ['#ffe1b5', .53], rim: ['#ff9a4f', 1.1], grade: [.95, 1.1, [1.07, 1, .93], .24],
  },
  signalNight: {
    sky: ['#10192d', '#345161'], key: ['#a4d8e7', 1.55, [-.55, .64, -.28]],
    fill: ['#a0c6d4', '#435369', 1.05], fog: ['#375863', 13, 90],
    bounce: ['#f8c176', .67], rim: ['#96fff3', .88], grade: [.87, 1.11, [.97, 1.02, 1.05], .28],
  },
  brineMoon: {
    sky: ['#121b38', '#415569'], key: ['#c8dbff', 1.75, [-.72, .68, -.38]],
    fill: ['#a1b4d0', '#41475f', .95], fog: ['#47586c', 15, 75],
    bounce: ['#d2d9e8', .58], rim: ['#afccf5', .92], grade: [.68, 1.12, [.96, 1.01, 1.05], .26],
  },
  sodium: {
    sky: ['#292331', '#76543b'], key: ['#ffc48a', 2.17, [-.62, .82, .27]],
    fill: ['#c2a289', '#595154', 1.06], fog: ['#77604f', 20, 78],
    bounce: ['#ffc181', .53], rim: ['#b5cbd4', .55], grade: [.84, 1.10, [1.06, 1, .92], .24],
  },
  glassRain: {
    sky: ['#334a57', '#8da4a4'], key: ['#e1f4e8', 2.02, [-.51, .76, .39]],
    fill: ['#bdd6cf', '#4a625c', 1.25], fog: ['#95afa7', 28, 118],
    bounce: ['#dbefcc', .57], rim: ['#c4ece2', .83], grade: [.77, 1.075, [.97, 1.03, 1], .16],
  },
};

for (const [name, look] of Object.entries(looks)) {
  const { sky, key, fill, fog } = look;
  TOD[name] = {
    ...TOD.day, top: sky[0], hor: sky[1], sun: key[0], si: key[1], sd: key[2],
    hs: fill[0], hg: fill[1], hi: fill[2], fog: fog[0], fn: fog[1], ff: fog[2],
  };
}

const bounce = new THREE.DirectionalLight();
const rim = new THREE.DirectionalLight();
scene.add(bounce, rim, bounce.target, rim.target);
const defaultBloom = bloom.strength;
onReset(() => {
  bounce.intensity = rim.intensity = 0;
  bloom.strength = defaultBloom;
});

function aim(light, [color, intensity], center, offset, gain) {
  light.color.set(color);
  light.intensity = intensity * gain;
  light.position.copy(center).add(offset);
  light.target.position.copy(center);
}

// Center the shadows on the action and tune bounce/rim independently for inserts.
export function lightSet(name, center, { span = 44, fill = 1, edge = 1, bloomGain = .72 } = {}) {
  const look = looks[name];
  if (!look) throw new Error('Unknown Maven look: ' + name);
  setTOD(name);
  shadowAt(center.x, center.z, span);
  aim(bounce, look.bounce, center, V(2, 5, 12), fill);
  aim(rim, look.rim, center, V(8, 7, -11), edge);
  gradeSet(...look.grade);
  bloom.strength = defaultBloom * bloomGain;
}

export function focusOn(point, aperture = .0015, blur = .010) {
  const depth = point.clone().sub(camera.position).dot(camera.getWorldDirection(V(0, 0, 0)));
  dof(Math.max(.1, depth), aperture, blur);
}
