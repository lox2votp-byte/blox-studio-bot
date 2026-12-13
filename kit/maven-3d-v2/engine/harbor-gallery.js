import { V, CAM, run, overlay, onReset, mat, box, at, group, scene } from './core.js';
import { pose, POSES } from './kits/characters.js';
import { HARBOR_CAST, harborCast } from './kits/harbor-cast.js';
import {
  breakwater, nightPlatform, glasshouse, tenementStairs, pictureHouse, shutterBazaar,
  cliffCemetery, basaltCistern, cablehouse, serviceTunnel,
} from './kits/harbor-locations.js';
import { veilWidow, choirWall, knuckleWalker, hollowGuest, eaveLeech, splitAntler } from './kits/harbor-monsters.js';
import { lightSet, focusOn } from './kits/lighting.js';

const separation = 4000;
const shots = [];
const displayName = id => id.replace(/^[a-z]|[A-Z]/g, (s, i) => (i ? ' ' : '') + s.toUpperCase());
const stageCameras = [
  [breakwater,       [5.5, 7, 10],    [4.4, 6.5, 6],    [-1.3, 6.8, -36], 34],
  [nightPlatform,   [3.1, 5.2, 13],  [2.4, 4.7, 10],   [-3.8, 3.2, -22], 52],
  [glasshouse,      [-.8, 5.2, 14],  [-.3, 4.9, 12],   [0, 4.1, -8],     52],
  [tenementStairs,  [2.3, 5.4, 13], [1.4, 5.4, 11.5], [0, 5.7, -4.7],   59],
  [pictureHouse,    [.95, 4.8, 11], [.35, 4.6, 9.2],  [0, 4.5, -13],    47],
  [shutterBazaar,   [-1.8, 4.8, 10], [-2.9, 4.1, 8],  [0, 4.0, -15],    59],
  [cliffCemetery,   [7.2, 5.7, 11], [6.4, 5.1, 9.5], [0, 3.6, -13.8],  52],
  [basaltCistern,   [1.8, 3.6, 11], [.6, 3.5, 9.1],   [0, 3.25, -15],   53],
  [cablehouse,      [3.4, 3.8, 9],  [2.5, 3.35, 6.5], [0, 3.3, -16],    47],
  [serviceTunnel,   [.75, 3.3, 15], [.25, 3.5, 12.2], [0, 4.1, -22],    54],
];
stageCameras.forEach(([build, start, end, aim, fov], i) => {
  const x = separation * i;
  const set = build(x, 0);
  const point = ([dx, y, z]) => V(x + dx, y, z);
  const target = point(aim);
  shots.push([set.name, (t, u) => {
    lightSet(set.userData.look, target, { span: 37, fill: [0, 6, 7].includes(i) ? 1.7 : 1 });
    CAM.push(u, point(start), point(end), target, fov);
    focusOn(target, .00055);
  }]);
});

function studio(x, back, floor) {
  scene.add(at(group(
    at(box(48, .3, 48, mat(floor)), 0, -.16, 0),
    at(box(38, 21, .48, mat(back)), 0, 10.49, -8),
  ), x, 0, 0));
}

const castStage = stageCameras.length * separation;
studio(castStage, '#495859', '#434f50');
const cast = Object.keys(HARBOR_CAST).map(name => [name, harborCast(name)]);
onReset(() => cast.forEach(([, actor]) => { actor.visible = false; }));
for (const [i, [name, actor]] of cast.entries()) {
  shots.push([displayName(name), (t, u) => {
    actor.visible = true;
    actor.position.set(castStage, 0, 0);
    actor.rotation.y = -.18 + u * .38;
    const motion = POSES.idle(t);
    if (name === 'paperScout') motion.aL = [-.95, -.02, -.08];
    if (name === 'lightkeeper') motion.aR = [-.43, 0, -.12];
    if (name === 'nightConductor') motion.aL = [-.45, .08, -.02];
    pose(actor, { ...motion, e: actor.userData.o.face });
    const height = actor.scale.y;
    const target = V(castStage, 2.68 * height, 0);
    lightSet('paperDay', target, { fill: 1.15, edge: 1.42, span: 15 });
    CAM.orbit(u, target, height * 12.9 + actor.scale.x * .55, -.34 + i % 2 * .18,
      .21, 3.53 * height, target.y, 39);
    focusOn(target, .0012);
  }]);
}

const monsterStage = castStage + separation;
studio(monsterStage, '#575363', '#3c424e');
const monsters = [
  [veilWidow(),      4.8,  19.0, 39, 'brineMoon',  -.42, .26],
  [choirWall(),      2.9,  22.0, 42, 'glassRain',  -.29, .13],
  [knuckleWalker(),  2.34, 20.2, 39, 'ironBlue',    .41, .72],
  [hollowGuest(),    3.8,  17.0, 39, 'sodium',     -.27, .22],
  [eaveLeech(),      6.8,  17.2, 38, 'brineMoon',  -.22, .18],
  [splitAntler(),    4.35, 20.0, 43, 'brineMoon',  -.55, -.10],
];
onReset(() => monsters.forEach(([creature]) => { creature.visible = false; }));
monsters.forEach(([creature, height, radius, fov, look, angle, end], i) => {
  shots.push([creature.name, (t, u) => {
    creature.visible = true;
    creature.position.set(monsterStage, 0, 0);
    creature.userData.tick(t, .15 + .85 * u);
    const focus = V(monsterStage, height, i === 2 ? -.21 : .55);
    lightSet(look, focus, { fill: 2.6, edge: 1.65, span: 15, bloomGain: .42 });
    CAM.orbit(u, focus, radius, angle, end, height + (i === 2 ? 2.2 : -.5), height, fov);
    focusOn(focus, .00095);
  }]);
});

let label = '';
overlay(ctx => {
  ctx.save();
  const shadow = ctx.createLinearGradient(0, 1430, 0, 1920);
  shadow.addColorStop(0, 'rgba(12,17,21,0)');
  shadow.addColorStop(1, 'rgba(12,17,21,.92)');
  ctx.fillStyle = shadow;
  ctx.fillRect(0, 1430, 1080, 490);
  ctx.fillStyle = '#e1ae83';
  ctx.fillRect(68, 1720, 55, 7);
  ctx.fillStyle = '#f2e8dc';
  ctx.font = '800 68px Pop';
  ctx.textAlign = 'left';
  ctx.fillText(label, 68, 1824);
  ctx.restore();
});
run(shots.map(([name, draw], i) => [i, i + 1, (t, u) => {
  label = name;
  draw(t, u);
}]), { end: shots.length, whip: 0 });
