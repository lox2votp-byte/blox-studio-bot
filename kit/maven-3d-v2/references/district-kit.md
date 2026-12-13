# Maven 3D v2 asset kit

Open the [rendered asset gallery](district-gallery.jpg) for a visual index. The v1 sets, cast, creature, prop and FX exports still work. The district modules load only when the story imports them.

## Locations

Each builder takes a world-space `(x, z)`, adds a Group to the scene, and returns it. Use `set.userData.mark(name, dx = 0, dy = 0, dz = 0)` for world-space staging points, including camera positions offset from the same mark. Use `set.userData.look` for the suggested light. Separate simultaneously loaded sets by 4,000 units and explicitly light the active set.

| Builder in `locations.js` | Marks | Scene use |
|---|---|---|
| `canalRow` | `street`, `stoop`, `window`, `skyline` | Repeated homes, weathered roofs, curb, utilities and canal. Stage rule demonstrations from the street, then cut to a face or threshold. |
| `keeperKitchen` | `table`, `window`, `corner` | Warm domestic room with an exposed table, long wall and hanging practical. A place to establish a relationship or inspect evidence. |
| `pumpHall` | `aisle`, `valve`, `bulkhead` | Deep utility room with floor track marks, red valve, overhead bars and an operable rear hatch. Foreground pipes can obscure a low creature. |
| `recordsDepot` | `aisle`, `shelves`, `drawer` | File shelves, sparse cartons and a closed back wall. Rear-beam practicals establish a deep axis and facilitate an absence shot. |
| `reedCauseway` | `crossing`, `marker`, `vanishing` | Road through thin reeds with numbered positions implied by marker posts. Use low fog or long shadows to change the apparent depth of the same route. |
| `relayStation` | `yard`, `platform`, `signal` | Building with warm windows, operable entry hatch and mast. `userData.signal(k)` sets beacon intensity from 0 to 1. |

`hatch({ metal: true })` returns a local, unparented door with a brass slot. Add it to a set or scene. Call `gate.userData.open(k)` with a normalized amount and reset it per shot. `gate.userData.slot` is a local-space Vector3 for an insert. After placing the gate and calling `gate.updateWorldMatrix(true, false)`, convert a copy with `gate.localToWorld(gate.userData.slot.clone())` for a closed-slot close-up.

## Characters

Import `districtCast(name, overrides)` from `district-cast.js` and pose the returned v1 avatar using `pose`, `POSES`, or `walk`. An `acc` override replaces that preset's accessories. `add: false` returns an unparented actor. The import registers the `listen` and `relief` expression decals, `sideBraid` hair, and additional outfit and accessory options. Avatars face +Z before root rotation.

| Preset | Silhouette or key prop | Recurring role |
|---|---|---|
| `courier` | Rust raincoat, side braid, crossbody bag | Lead, route runner, observer |
| `apprentice` | Small build, moss puffer, teal beanie | Learner, sibling, first test |
| `keeper` | Silver bun, round glasses, apron | Familiar authority, keeper of the rule |
| `mechanic` | Blue utility vest, red cap, wrist light | Technical witness, repair lead |
| `archivist` | Beige tailoring, glasses, shoulder satchel | Evidence holder, skeptic |
| `ferryman` | Dark coat, moustache, hand lantern | Guide, threshold keeper |
| `operator` | Ochre vest, earphones, braid | Signal witness, dispatcher |
| `neighbor` | Muted purple stripes, straight gray hair | Community member, private stake |

## Monsters

Import from `monsters.js`. All accept optional `scale` and `add: false`. They face +Z. `monster.userData.tick(t, alert)` sets a reproducible pose and clamps `alert` to 0–1. Set world position and heading in the shot. They can stand still while the camera moves past, or change behavior when a visible condition is triggered.

| Builder | Shape | Movement to stage |
|---|---|---|
| `bellStilt` | Tall tripod holding an industrial bell | Clapper swings faster, legs flex, body tilts toward the event |
| `siltCrawler` | Low slate plates with eight feet, paired eye slits | Shell rocks, jaw opens, feet cycle beneath a pipe or floor-level reveal |
| `paperHound` | Folded angular quadruped with long ears | Head searches, crouch and stride amplify with alert |
| `windowMoth` | Floating dark wings with two eye rings | Opens and closes across a lit rectangle. Faster wing motion changes the silhouette |
| `relayHusk` | Narrow upright relay body with an antenna crown | Turns the antennae and ripples its display in reply |

## Light and camera

`lightSet(name, center, { span, fill, edge, bloomGain })` from `lighting.js` aims the shadows, bounce and rim, and applies fog, grade and bloom. `focusOn(worldPoint, aperture, blur)` computes depth along the camera axis. Call it after setting the camera. For a face behind an open gate, focus on the eyes. For a closed gate insert, focus on the slot. Use a shallower aperture on wide geography so the far action stays legible.

| Look | Start with |
|---|---|
| `paperDay` | Pale sky and warm key with gentle cool edge |
| `windowWarm` | Honey key and warm bounce for interiors |
| `ironBlue` | Blue-gray surroundings with practical warmth on the subject |
| `dustDusk` | Low amber side light and a short fog range for emptied landscapes |
| `signalNight` | Cool sky, cyan silhouette and controlled warm pools |

```js
const location = pumpHall(4000, 0);
const crawler = siltCrawler({ scale: 1.15 });
const mark = location.userData.mark('aisle', -1, 0, -6);
crawler.position.copy(mark);
const focus = mark.clone().add(V(0, 1.5, .7));

// Inside the shot.
lightSet(location.userData.look, mark);
crawler.userData.tick(t, u);
CAM.push(u, mark.clone().add(V(4, 3, 11)), mark.clone().add(V(2, 2, 8)), focus, 42);
focusOn(focus, .001);
```
