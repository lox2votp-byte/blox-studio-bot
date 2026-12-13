import { THREE, at, box, rbox, cyl, ball, group, glow, mat } from '../core.js';
import { avatar, ACC, HAIR, OUTFIT } from './characters.js';
import './district-cast.js';

OUTFIT.deckCoat = (ctx, look) => {
  ctx.fillStyle = look.dark;
  ctx.fillRect(80, 0, 16, 256);
  ctx.fillRect(160, 0, 16, 256);
  ctx.fillStyle = '#c9a664';
  for (const x of [88, 168]) for (const y of [87, 144, 201]) {
    ctx.beginPath();
    ctx.arc(x, y, 7, 0, Math.PI * 2);
    ctx.fill();
  }
};
OUTFIT.rescue = (ctx, look) => {
  ctx.fillStyle = look.dark;
  ctx.fillRect(109, 0, 39, 256);
  ctx.fillStyle = '#dddcc3';
  for (const y of [93, 164]) ctx.fillRect(12, y, 232, 23);
  ctx.fillStyle = '#ece6d3';
  ctx.fillRect(174, 38, 39, 12);
  ctx.fillRect(188, 23, 12, 42);
};
OUTFIT.cardigan = (ctx, look) => {
  ctx.fillStyle = look.dark;
  ctx.fillRect(118, 0, 20, 256);
  for (const x of [25, 190]) ctx.fillRect(x, 137, 41, 44);
  ctx.fillStyle = '#c6ad83';
  for (const y of [52, 105, 158, 211]) ctx.fillRect(123, y, 10, 10);
};
HAIR.twinBraids = (holder, hair) => {
  holder.add(at(rbox(1.5, .84, .36, .14, hair), 0, 4.98, -.53));
  for (const sign of [-1, 1]) {
    const fringe = at(rbox(.75, .25, .41, .11, hair), sign * .32, 5.13, .60);
    fringe.rotation.z = sign * .19;
    holder.add(fringe);
    for (let i = 0; i < 5; i++) {
      const knot = at(rbox(.35 - i * .019, .32, .30, .1, hair), sign * (.72 + i * .048), 4.90 - i * .19, .01 - .033 * i);
      knot.rotation.z = sign * (i % 2 ? .28 : -.30);
      holder.add(knot);
    }
  }
};

ACC.scarf = ({ col = '#b5423d' } = {}) => {
  const wool = mat(col, { roughness: 1 });
  const tail = at(rbox(.45, 1.27, .17, .05, wool), -.49, 3.56, .61);
  tail.rotation.z = -.17;
  return group(at(rbox(1.42, .29, 1.23, .12, wool), 0, 4.03, .02), tail);
};
ACC.rainHood = ({ col = '#ba9a43' } = {}) => {
  const vinyl = mat(col, { roughness: .32 });
  const hood = group(at(rbox(1.69, .39, 1.52, .18, vinyl), 0, 5.27, .015),
    at(rbox(1.64, 1.12, .44, .16, vinyl), 0, 4.80, -.49),
    at(rbox(1.55, .10, .39, .04, vinyl), 0, 5.16, .78));
  for (const s of [-1, 1]) hood.add(at(rbox(.26, .86, .92, .11, vinyl), s * .74, 4.81, .13));
  hood.userData.head = true;
  return hood;
};
ACC.hardHat = ({ col = '#c5783c' } = {}) => {
  const polymer = mat(col, { roughness: .5 });
  const lamp = group(at(rbox(1.62, .54, 1.45, .22, polymer), 0, 5.38, -.05),
    at(rbox(1.76, .12, 1.65, .05, polymer), 0, 5.15, .065),
    at(rbox(.40, .27, .31, .065, mat('#30343a')), 0, 5.28, .78),
    at(box(.25, .16, .07, glow('#ffe1a9', 1.65)), 0, 5.28, .96));
  lamp.userData.head = true;
  return lamp;
};
ACC.radio = ({ col = '#323836' } = {}) => {
  const device = mat(col);
  return group(at(rbox(.54, .79, .31, .07, device), .52, 3.48, .51),
    at(cyl(.025, .04, .57, device, 10), .68, 4.02, .54),
    at(box(.22, .06, .05, glow('#9ad9b5', .9)), .50, 3.67, .69));
};
ACC.notebook = ({ col = '#68483d' } = {}) => {
  const notes = group(at(rbox(.57, .81, .16, .04, mat(col)), 0, -.08, 0),
    at(box(.46, .71, .08, mat('#d9c8a7')), 0, -.08, .065));
  notes.position.set(0, -1.9, .44);
  notes.rotation.x = -.24;
  notes.userData.arm = 'L';
  return notes;
};

const wardrobe = {
  lightkeeper: { variant: 'male', build: [1.13, 1.04, 1.16], shirt: '#304658', dark: '#162b3b', kind: 'deckCoat', pants: '#28303b', skin: '#af7655', hair: 'buzz', hairCol: '#d2bbb0', acc: [['beanie', { col: '#344451' }], ['beard', { col: '#aba39d' }], 'signalLamp'], e: 'determined' },
  cableTech: { variant: 'male', build: [1.07, 1.04, 1.02], shirt: '#235d5b', dark: '#264046', kind: 'utilityVest', pants: '#343e47', skin: '#c69267', hair: 'buzz', hairCol: '#25292c', acc: [['hardHat', { col: '#cb703d' }], 'radio'], e: 'neutral' },
  nightVendor: { variant: 'male', build: [1.14, .99, 1.09], shirt: '#af7653', dark: '#75463c', kind: 'apron', pants: '#4e4340', skin: '#86533f', hair: 'curly', hairCol: '#292423', acc: [['mustache', { col: '#342922' }], 'notebook'], e: 'smirk' },
  watchman: { variant: 'male', build: [.99, 1.12, 1.03], shirt: '#666848', dark: '#3d4736', kind: 'deckCoat', pants: '#373738', skin: '#e2b092', hair: 'buzz', hairCol: '#877976', acc: [['cap', { col: '#363d31' }], 'radio'], e: 'worried' },
  harborMedic: { variant: 'female', build: [.94, 1.03, .98], shirt: '#bd6b64', dark: '#7b3c48', kind: 'rescue', pants: '#3e464f', skin: '#9d6348', hair: 'bun', hairCol: '#2c2527', acc: [['satchel', { col: '#683743' }]], e: 'listen' },
  nightConductor: { variant: 'female', build: [1.02, 1.09, 1], shirt: '#414564', dark: '#272d45', kind: 'deckCoat', pants: '#303247', skin: '#dbad86', hair: 'sideBraid', hairCol: '#412d2d', acc: [['cap', { col: '#262945' }], 'notebook'], e: 'neutral' },
  glasshouseKeeper: { variant: 'female', build: [1.02, .97, .96], shirt: '#8e9674', dark: '#536b52', kind: 'cardigan', pants: '#57634f', skin: '#aa7658', hair: 'twinBraids', hairCol: '#4f3a2e', acc: [['scarf', { col: '#d4aa62' }]], e: 'relief' },
  projectionist: { variant: 'female', build: [.93, 1.06, .95], shirt: '#785367', dark: '#473047', kind: 'cardigan', pants: '#4a3f55', skin: '#e9b69b', hair: 'long', hairCol: '#7c3e38', acc: [['glasses', { col: '#54414c' }], 'earphones'], e: 'worried' },
  redScarf: { variant: 'child', build: [.70, .73, .72], shirt: '#455979', dark: '#263c5b', kind: 'puffer', pants: '#3c4354', skin: '#ba7c59', hair: 'swoop', hairCol: '#3e2a25', acc: [['scarf', { col: '#c64337' }]], e: 'listen' },
  littleRaincoat: { variant: 'child', build: [.64, .67, .70], shirt: '#c7a941', dark: '#8c7133', kind: 'raincoat', pants: '#514a4c', skin: '#e2af88', hair: 'buzz', hairCol: '#8e562f', acc: ['rainHood'], e: 'worried' },
  paperScout: { variant: 'child', build: [.72, .75, .69], shirt: '#6b866c', dark: '#3e6359', kind: 'utilityVest', pants: '#444c4b', skin: '#8d5844', hair: 'curly', hairCol: '#2c2325', acc: [['backpack', { col: '#b96f44' }], 'notebook'], e: 'grin' },
  twinBraids: { variant: 'child', build: [.66, .69, .68], shirt: '#a96c92', dark: '#784d78', kind: 'cardigan', pants: '#514b62', skin: '#d69d75', hair: 'twinBraids', hairCol: '#33272b', acc: [['satchel', { col: '#805a45' }]], e: 'smile' },
};

export const HARBOR_CAST = Object.fromEntries(Object.entries(wardrobe).map(([id, { variant }]) => [id, variant]));

export function harborCast(name, overrides = {}) {
  const preset = wardrobe[name];
  if (!preset) throw new Error('Unknown harbor character: ' + name);
  const { variant, build, e, ...clothes } = preset;
  const actor = avatar({ ...clothes, face: e, ...overrides });
  actor.scale.set(...build).multiplyScalar(overrides.scale ?? 1);
  actor.userData.variant = variant;
  return actor;
}
