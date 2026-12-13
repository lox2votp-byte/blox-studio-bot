# Harbor expansion

Use the [characters](harbor-characters.jpg), [locations](harbor-locations.jpg), and [monsters](harbor-monsters.jpg) sheets to pick assets. The new harbor builders use the same units and timing conventions as the [canal district](district-kit.md).

## Characters

Import `harborCast(id, options)` from `engine/kits/harbor-cast.js`. Its results work with `pose`, `walk`, `runCycle`, and `faceOf`. Every preset has its own body proportions, costume, default expression, and accessories. The optional `scale` multiplies its preset proportions and `add: false` leaves the model unparented. `HARBOR_CAST` maps IDs to their variant. Override `shirt`, `face`, or the `acc` array to customize a preset.

| Variant | ID | Readable cue |
|---|---|---|
| Adult male | `lightkeeper` | Broad navy coat, silver beard, hand lantern |
| Adult male | `cableTech` | Teal workwear, orange helmet and shoulder radio |
| Adult male | `nightVendor` | Clay-colored apron, curled hair, notebook |
| Adult male | `watchman` | Tall frame, olive coat and dark peaked cap |
| Adult female | `harborMedic` | Red rescue jacket with reflective strips, medicine bag |
| Adult female | `nightConductor` | Indigo coat, side braid and record book |
| Adult female | `glasshouseKeeper` | Sage cardigan, twin braids and gold scarf |
| Adult female | `projectionist` | Plum cardigan, auburn hair, glasses and headphones |
| Child | `redScarf` | Bright long scarf, blue puffer and side-swept hair |
| Child | `littleRaincoat` | Yellow vinyl hood and small build |
| Child | `paperScout` | Green vest, curls, notebook and orange backpack |
| Child | `twinBraids` | Rose cardigan, paired braids and satchel |

## Locations

Import from `engine/kits/harbor-locations.js`. Builders take world `(x, z)`, add the set to the scene, and return a Group with `userData.look` and `userData.mark(name, dx, dy, dz)`. Offset the camera and actors from the same staging mark for repeatable framing.

| Builder | Staging marks | What to frame |
|---|---|---|
| `breakwater` | `jetty`, `lantern`, `stair` | Rock armor, water, light tower. `userData.lantern(k)` controls brightness. |
| `nightPlatform` | `platform`, `bench`, `tunnel` | Tracks, platform edge, canopy lights and the signal at the far end. |
| `glasshouse` | `aisle`, `beds`, `glass` | Translucent panes, ridge beams, low planter beds and glimpses beyond glass. |
| `tenementStairs` | `entry`, `landing`, `upper` | Two switchback flights, dark rail and lit windows across levels. |
| `pictureHouse` | `aisle`, `screen`, `frontRow` | Rows of velvet seats, floor lights, closed wall and blank screen. `userData.screen(k)` dims or brightens it. |
| `shutterBazaar` | `lane`, `shutter`, `passage` | Ribbed shop shutters, crates, striped awnings and a narrow open lane. |
| `cliffCemetery` | `path`, `stones`, `arch` | Leaning gravestones and a stone arch on an exposed coastal plateau. |
| `basaltCistern` | `ledge`, `well`, `columns` | Low water, faceted columns and a raised central walkway. |
| `cablehouse` | `lift`, `terrace`, `drop` | Industrial overhead lines and a gondola with illuminated windows. `userData.carriage(k)` moves it toward the drop. |
| `serviceTunnel` | `entrance`, `elbow`, `warning` | Repeating ribs, practical bars, shallow floor lines and a red warning over the hatch. Call `userData.hatch.userData.open(k)` to swing it. |

The three extra looks in `lighting.js` are `brineMoon` for desaturated coastal silhouettes, `sodium` for amber industrial pools, and `glassRain` for green-gray overcast light. Keep the subject on a different value from the backdrop and set light and focus in every shot. The look names are compatible with `lightSet` and `setTOD`.

## Monsters

Import from `engine/kits/harbor-monsters.js`. Each builder accepts `{ scale, add }` and exposes `userData.tick(t, alert)`. Alert is clamped to 0–1. Creatures face +Z. The Eave Leech is built to hang overhead, with its attachment about 9 units above the root at unit scale.

| Builder | Silhouette and reveal | Place to try it |
|---|---|---|
| `veilWidow` | Four elongated arms and an animated, torn drape over an empty face. The arms close toward the drape as the figure leans. | Backlight the veil on Tenement Stairs. Hold on an empty upper landing before it moves. |
| `choirWall` | An irregular stone mass with five independently opening mouths. The wall expands and the mouths appear to answer one another. | Put it between two Cistern columns. Match-cut from a plain wall to the first moving jaw. |
| `knuckleWalker` | A five-digit creature walks on bent knuckles. The ends trail after each joint as the gait quickens. | Use a low view down Night Platform. Reveal the wrist after the audience sees the separate limbs. |
| `hollowGuest` | A headless coat with an uneven reach and two eyes deep in the chest opening. The eyes appear after alert passes 0.47. | Place it between Picture House seats, using the screen as a rim. Keep its chest in frame as it bows. |
| `eaveLeech` | A ridged hanging neck with a four-part ring of teeth. The neck extends as the maw unfolds. | Hang it above an awning or tunnel rib. Tilt from an ordinary shadow to the open mouth. |
| `splitAntler` | Long crooked legs, uneven antlers and a jaw beneath a pale stag skull. It lowers its neck as the jaw opens. | Hold the cemetery arch in a long shot, then cut to antler tips descending into frame. |

```js
const tunnel = serviceTunnel(4000, 0);
const leech = eaveLeech({ scale: .78 });
leech.position.copy(tunnel.userData.mark('elbow', 1.2, 0, -3.6));

// Inside a shot where t is time and u is normalized progress.
const face = leech.position.clone().add(V(0, 3.6, 1.0));
lightSet(tunnel.userData.look, face);
CAM.push(u, face.clone().add(V(-2, -1.15, 9)), face.clone().add(V(-.25, -.5, 6)), face, 44);
leech.userData.tick(t, u);
focusOn(face, .0013);
```

The live gallery has 28 one-second slots. Locations occupy 0–10 s, characters 10–22 s, and creatures 22–28 s. Sample each creature late in its slot to see the alert pose, or sample early to compare.
