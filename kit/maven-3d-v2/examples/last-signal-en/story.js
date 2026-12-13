import { V, CAM, C, wi, run, lerp, onReset, at, box, cyl, mat } from './core.js';
import { pose, walk, POSES } from './kits/characters.js';
import { districtCast } from './kits/district-cast.js';
import { canalRow, pumpHall, relayStation, hatch } from './kits/locations.js';
import { siltCrawler } from './kits/monsters.js';
import { lightSet, focusOn } from './kits/lighting.js';

const row = canalRow(0, 0);
const pump = pumpHall(4000, 0);
const relay = relayStation(8000, 0);
const storyGate = hatch({ metal: true });
pump.add(storyGate);
storyGate.position.set(0, 0, -12.35);
const courier = districtCast('courier');
const creature = siltCrawler({ scale: 1.23 });
const crawlerMark = pump.userData.mark('bulkhead', -2.6, 0, 1.8);
const pipeMetal = mat('#985c3c', { metalness: .34, roughness: .75 });
const pipe = at(cyl(.31, .31, 4.8, pipeMetal, 16), -2.5, 1.86, -10.95);
pipe.rotation.z = Math.PI / 2;
const collar = at(cyl(.44, .44, .45, mat('#674e46'), 16), -2.5, 1.86, -10.95);
collar.rotation.z = Math.PI / 2;
pump.add(pipe, collar, at(box(.25, 1.6, .26, pipeMetal), -4.2, .8, -10.95));
onReset(() => {
  courier.visible = creature.visible = false;
  storyGate.visible = true;
  storyGate.userData.open(0);
  relay.userData.signal(.4);
});

function actor(mark, expression, action = {}, direction = 0) {
  courier.visible = true;
  courier.position.copy(mark);
  courier.rotation.y = direction;
  pose(courier, { ...action, e: expression });
}
function film(u, look, target, from, to, fov, aperture = .001) {
  lightSet(look, target);
  CAM.push(u, from, to, target, fov);
  focusOn(target, aperture);
}
const start = word => Math.max(0, C(wi(word)));
const bellAt = start('three') + .14;
const pulse = (t, at, width) => Math.max(0, 1 - Math.abs(t - at) / width);
const beats = [
  [0, (t, u) => {
    const point = row.userData.mark('stoop');
    actor(point, 'listen', POSES.idle(t));
    film(u, 'signalNight', point.clone().add(V(1.4, 2.7, -.8)), V(4, 10, 16), V(1.5, 7, 13), 51);
  }],
  [start('shut'), (t, u) => {
    const point = pump.userData.mark('aisle', 0, 0, -10);
    storyGate.userData.open(1 - u);
    actor(point, 'determined', POSES.point(), Math.PI);
    film(u, 'ironBlue', point.clone().add(V(0, 3.3, -2)), point.clone().add(V(5, 5, 8)),
      point.clone().add(V(3.7, 4.8, 7.5)), 57);
  }],
  [start('Tonight'), (t, u) => {
    const signal = relay.userData.mark('signal');
    relay.userData.signal(.1 + .9 * Math.max(...[.54, .27, 0].map(delay => pulse(t, bellAt - delay, .12))));
    film(u, 'signalNight', signal, relay.userData.mark('yard', 3, 3.45, 5), relay.userData.mark('yard', 2.5, 4.1, 3), 32);
  }],
  [start('creature'), (t, u) => {
    storyGate.visible = false;
    creature.visible = true;
    creature.position.copy(crawlerMark);
    creature.userData.tick(t, .48);
    const point = crawlerMark;
    film(u, 'ironBlue', point.clone().add(V(0, 1.5, .3)), point.clone().add(V(2.1, 4.8, 10)),
      point.clone().add(V(1.6, 4.1, 8.1)), 52, .0018);
  }],
  [start('striking'), (t, u) => {
    storyGate.visible = false;
    creature.visible = true;
    const hit = pulse(t, start('striking') + .10, .23);
    creature.position.copy(crawlerMark).add(V(0, 0, .52 * hit));
    creature.userData.tick(t, hit);
    const contact = crawlerMark.clone().add(V(0, 1.74, 4.2));
    film(u, 'ironBlue', contact, contact.clone().add(V(3.3, 1.95, 3.65)),
      contact.clone().add(V(2.8, 1.55, 3.25)), 51, .0018);
  }],
  [start('opened'), (t, u) => {
    storyGate.userData.open(u);
    const point = pump.userData.mark('bulkhead', 2.4, 0, 6.4);
    actor(point, 'determined', POSES.point(), -1.3);
    film(u, 'ironBlue', point.clone().add(V(-2, 2.9, -.55)), point.clone().add(V(2, 5, 8)),
      point.clone().add(V(1.4, 4.1, 6.8)), 52);
  }],
  [start('dry'), (t, u) => {
    const point = row.userData.mark('stoop', 0, 0, lerp(4.4, 5.6, u));
    actor(point, 'listen', { ...walk(t, 5, .3), hy: -.3 }, .2);
    film(u, 'signalNight', point.clone().add(V(0, 3.5, 0)), point.clone().add(V(2.5, 4, 8)),
      point.clone().add(V(2, 3.7, 6.8)), 49, .002);
  }],
  [start('missing'), (t, u) => {
    const point = row.userData.mark('stoop', 0, 0, 5.6);
    actor(point, u < .3 ? 'listen' : 'worried', { hy: -.27 + .18 * u }, .2);
    film(u, 'signalNight', point.clone().add(V(0, 4.57, .48)), point.clone().add(V(.75, 4.2, 5.7)),
      point.clone().add(V(.5, 4.45, 4.4)), 35, .003);
  }],
];
run(beats.map(([a, fn], i) => [a, beats[i + 1]?.[0] ?? Infinity, fn]), { whip: .048, whipAmount: .08, tail: .55 });
