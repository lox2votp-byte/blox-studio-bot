import { V, CAM, run, overlay, onReset, mat, box, at, scene } from './core.js';
import { pose, POSES } from './kits/characters.js';
import { districtCast, DISTRICT_CAST } from './kits/district-cast.js';
import { canalRow, pumpHall, keeperKitchen, recordsDepot, reedCauseway, relayStation } from './kits/locations.js';
import { bellStilt, siltCrawler, paperHound, windowMoth, relayHusk } from './kits/monsters.js';
import { lightSet, focusOn } from './kits/lighting.js';

const spacing = 4000;
let locationIndex = 0;
const scenes = [];
function stage(builder, label, mark, from, to, target, fov, placeActors) {
  const x = locationIndex++ * spacing;
  const set = builder(x, 0);
  const pos = a => set.userData.mark(mark, ...a);
  const actors = placeActors?.(pos);
  scenes.push([label, (t, u) => {
    const focus = pos(target);
    lightSet(set.userData.look, pos([0, 0, 0]));
    actors?.(t, u);
    CAM.push(u, pos(from), pos(to), focus, fov);
    focusOn(focus, .0005);
  }]);
}

stage(canalRow, 'Canal Row', 'street', [14, 12, 19], [12, 10, 15], [-4, 3.5, -5], 62, p => {
  const courier = districtCast('courier');
  courier.position.copy(p([-4.9, 0, -4.8]));
  return t => pose(courier, { ...POSES.idle(t), e: 'listen' });
});
stage(keeperKitchen, 'Keeper Kitchen', 'table', [-.3, 3.4, 13], [.5, 3, 11.8], [0, 1.3, -3.7], 52, p => {
  const keeper = districtCast('keeper');
  keeper.position.copy(p([-1.35, -2.45, -2.35]));
  return t => pose(keeper, { ...POSES.idle(t), e: 'relief' });
});
stage(pumpHall, 'Pump Hall', 'aisle', [2.2, 5.7, 13], [1.1, 5.4, 11], [0, 4.3, -11], 53);
stage(recordsDepot, 'Records Depot', 'aisle', [3.7, 6.1, 10], [3.1, 4.8, 8.6], [-1.8, 4.0, -8], 58);
stage(reedCauseway, 'Reed Causeway', 'crossing', [9, 8, 20], [7, 6.7, 17], [0, 2.2, -15], 50, p => {
  const stilt = bellStilt({ scale: 1.26 });
  stilt.position.copy(p([1.1, 0, -14]));
  return t => stilt.userData.tick(t, .18);
});
stage(relayStation, 'Relay Station', 'yard', [7, 6.8, 24], [4.5, 5.8, 21], [0, 6.8, -16], 48);

function podium(x, backdrop = '#405257') {
  const floor = at(box(22, .25, 22, mat('#414c4e')), x, -.14, 0);
  const wall = at(box(16, 11, .2, mat(backdrop)), x, 5.5, -4.8);
  scene.add(floor, wall);
}
const portraitBase = locationIndex++ * spacing;
podium(portraitBase);
const cast = Object.keys(DISTRICT_CAST).map(name => districtCast(name));
const actorNames = Object.keys(DISTRICT_CAST);
onReset(() => cast.forEach(a => { a.visible = false; }));
cast.forEach((a, i) => scenes.push([actorNames[i], (t, u) => {
  a.visible = true;
  a.position.set(portraitBase, 0, 0);
  a.rotation.y = -.23 + .28 * u;
  pose(a, { ...POSES.idle(t), e: ['listen', 'joy', 'relief', 'neutral'][i % 4] });
  const focus = V(portraitBase, 2.78 * a.scale.y, 0);
  lightSet('paperDay', focus, { span: 12, edge: 1.45 });
  CAM.orbit(u, focus, 12.9 * a.scale.y, -.36, .26, 3.72 * a.scale.y, focus.y, 38);
  focusOn(focus);
}]));

const creatureBase = locationIndex++ * spacing;
podium(creatureBase, '#353c42');
const monsters = [bellStilt(), siltCrawler(), paperHound(), windowMoth(), relayHusk()];
const framing = [[4.7, 19, 40], [1.25, 18.6, 32], [2.3, 15, 34], [4.05, 18, 35], [4.2, 16, 42]];
onReset(() => monsters.forEach(m => { m.visible = false; }));
monsters.forEach((m, i) => scenes.push([m.name, (t, u) => {
  const [height, radius, fov] = framing[i];
  const focus = V(creatureBase, height, .5);
  m.visible = true;
  m.position.set(creatureBase, 0, 0);
  m.rotation.y = .12;
  m.userData.tick(t, u);
  lightSet('ironBlue', focus, { span: 15, fill: 1.55, edge: 1.4 });
  CAM.orbit(u, focus, radius, -.55, .62, height + .22, height, fov);
  focusOn(focus, .0008);
}]));

let title;
overlay(ctx => {
  ctx.save();
  const bar = ctx.createLinearGradient(0, 1460, 0, 1920);
  bar.addColorStop(0, 'rgba(14,21,22,0)');
  bar.addColorStop(1, 'rgba(14,21,22,.95)');
  ctx.fillStyle = bar;
  ctx.fillRect(0, 1460, 1080, 460);
  ctx.fillStyle = '#f4c587';
  ctx.fillRect(82, 1700, 65, 7);
  ctx.fillStyle = '#fff0db';
  ctx.font = '800 76px Pop';
  ctx.textAlign = 'left';
  ctx.fillText(title, 82, 1815);
  ctx.restore();
});
run(scenes.map(([label, render], i) => [i, i + 1, (t, u) => {
  title = label[0].toUpperCase() + label.slice(1);
  render(t, u);
}]), { end: scenes.length, whip: 0 });
