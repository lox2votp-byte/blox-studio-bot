import { THREE, at, box, cyl, rbox, group, glow, mat } from '../core.js';
import { ACC, HAIR, OUTFIT, FACE_DRAW, avatar } from './characters.js';

OUTFIT.raincoat = (g, o) => {
  g.fillStyle = o.dark;
  g.fillRect(119, 0, 18, 256);
  g.fillRect(0, 138, 256, 15);
  g.fillStyle = '#ecd592';
  g.fillRect(147, 56, 50, 15);
  for (const y of [34, 90, 163, 218]) g.fillRect(123, y, 10, 8);
};
OUTFIT.utilityVest = (g, o) => {
  g.fillStyle = o.dark;
  g.fillRect(36, 0, 184, 256);
  g.fillStyle = o.shirt;
  for (const x of [45, 151]) {
    g.fillRect(x, 124, 60, 56);
    g.fillRect(x + 4, 49, 50, 12);
  }
  g.fillStyle = '#cfdbcf';
  g.fillRect(121, 0, 12, 256);
};
OUTFIT.apron = (g, o) => {
  g.fillStyle = o.dark;
  g.fillRect(92, 0, 72, 109);
  g.fillRect(30, 90, 196, 166);
  g.strokeStyle = '#b5a884';
  g.lineWidth = 5;
  g.strokeRect(103, 134, 68, 69);
};

HAIR.sideBraid = (g, m) => {
  g.add(at(rbox(1.53, .85, .38, .13, m), 0, 4.96, -.51));
  const fringe = at(rbox(.82, .30, .47, .12, m), -.3, 5.04, .59);
  fringe.rotation.z = -.24;
  g.add(fringe);
  for (let i = 0; i < 5; i++) {
    const knot = at(rbox(.36 - i * .027, .35, .34, .12, m), -.73 - i * .036, 4.93 - i * .24, .18 + i * .09);
    knot.rotation.z = i % 2 ? .35 : -.25;
    g.add(knot);
  }
};

FACE_DRAW.listen = g => {
  FACE_DRAW.worried(g);
  g.clearRect(185, 350, 143, 80);
  g.strokeStyle = '#141018';
  g.lineWidth = 15;
  g.beginPath();
  g.moveTo(225, 377);
  g.quadraticCurveTo(258, 367, 286, 374);
  g.stroke();
};
FACE_DRAW.relief = g => {
  FACE_DRAW.wish(g);
  g.fillStyle = '#c06a56';
  g.fillRect(116, 297, 56, 13);
  g.fillRect(340, 297, 56, 13);
};

ACC.beanie = ({ col = '#a35e43' } = {}) => {
  const knit = mat(col, { roughness: .96 });
  const g = group(at(rbox(1.51, .62, 1.45, .22, knit), 0, 5.43, -.025),
    at(rbox(1.56, .17, 1.48, .07, knit), 0, 5.23, -.02));
  g.userData.head = true;
  return g;
};
ACC.earphones = ({ col = '#31424a' } = {}) => {
  const shell = mat(col, { roughness: .55 });
  const g = group(at(rbox(1.59, .14, .23, .06, shell), 0, 5.47, -.07));
  for (const sign of [-1, 1]) g.add(at(rbox(.24, .54, .58, .09, shell), sign * .78, 4.88, -.04));
  g.userData.head = true;
  return g;
};
ACC.satchel = ({ col = '#815143' } = {}) => {
  const leather = mat(col, { roughness: .9 });
  const strap = at(box(.15, 2.12, .085, leather), .02, 3, .54);
  strap.rotation.z = -.46;
  return group(strap, at(rbox(.94, 1.04, .55, .12, leather), -.86, 2.55, -.32),
    at(box(.32, .17, .055, mat('#b69d70')), -.86, 2.68, -.02));
};
ACC.signalLamp = ({ col = '#ffc079' } = {}) => {
  const brass = mat('#584634', { roughness: .45, metalness: .48 });
  const handle = new THREE.Mesh(new THREE.TorusGeometry(.24, .035, 6, 14), brass);
  const g = group(at(cyl(.17, .25, .21, brass, 10), 0, -.18, 0),
    at(cyl(.18, .18, .28, glow(col, 1.9), 12), 0, .05, 0),
    at(cyl(.23, .20, .13, brass, 10), 0, .25, 0), at(handle, 0, .43, 0));
  g.position.set(0, -2.24, .27);
  g.userData.arm = 'R';
  return g;
};

export const DISTRICT_CAST = {
  courier: { shirt: '#bb542f', dark: '#6c382e', kind: 'raincoat', pants: '#2b3c4a', skin: '#bf835e', hair: 'sideBraid', hairCol: '#362d31', acc: [['satchel', { col: '#503c35' }]] },
  apprentice: { scale: .72, shirt: '#b1ab59', dark: '#6f713f', kind: 'puffer', pants: '#485956', skin: '#dfa57f', hair: 'curly', hairCol: '#522f29', acc: [['beanie', { col: '#526b6c' }]] },
  keeper: { shirt: '#527672', dark: '#664e3d', kind: 'apron', pants: '#374248', skin: '#e0af88', hair: 'bun', hairCol: '#a0a6a0', acc: ['glasses'] },
  mechanic: { shirt: '#62878e', dark: '#37494d', kind: 'utilityVest', pants: '#363e48', skin: '#8e5a44', hair: 'buzz', hairCol: '#322b26', acc: [['cap', { col: '#8b5848' }], 'watch'] },
  archivist: { shirt: '#b39b7d', dark: '#544651', kind: 'suit', tie: '#9e5640', pants: '#4f4348', skin: '#d0a07a', hair: 'swoop', hairCol: '#6f6155', acc: [['glasses', { col: '#513d35' }], ['satchel', { col: '#6a4f3b' }]] },
  ferryman: { shirt: '#374751', dark: '#282d34', kind: 'raincoat', pants: '#353746', skin: '#b98060', hair: 'buzz', hairCol: '#565a54', acc: [['beanie', { col: '#5a414c' }], ['mustache', { col: '#464944' }], 'signalLamp'] },
  operator: { shirt: '#ae874b', dark: '#504f44', kind: 'utilityVest', pants: '#45484f', skin: '#987055', hair: 'sideBraid', hairCol: '#252d32', acc: ['earphones'] },
  neighbor: { shirt: '#847082', dark: '#524457', kind: 'stripe', pants: '#444e53', skin: '#ebc5a3', hair: 'long', hairCol: '#757069', acc: [] },
};

export function districtCast(name, options = {}) {
  const preset = DISTRICT_CAST[name];
  if (!preset) throw new Error('Unknown district character: ' + name);
  return avatar({ ...preset, ...options, acc: options.acc ?? preset.acc });
}
