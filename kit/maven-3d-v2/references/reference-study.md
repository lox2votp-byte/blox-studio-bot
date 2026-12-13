# TikTok reference study

The TikTok stream is 720 × 1280 at 30 fps, with 5,089 picture frames and 169.74 seconds of container duration. The picture ends at 169.633 seconds. The study uses zero-based frame numbers. The soundtrack wording was checked against the source captions. Lamp placement, focal length, and animation methods below are visual inferences where applicable. [@concet5612 on TikTok](https://www.tiktok.com/@concet5612/video/7705923908448439583)

- [Shot index](reference-shots.csv) maps 135 detected edit segments to zero-based frames, with an annotated visual beat and lighting family for each. Detection can split a fast movement or miss a low-contrast change.
- [Frame measurements](reference-frames.csv) cover every decoded frame. Luma, RGB averages, shadow and highlight percentages use the upper picture crop between 4% and 66% of the frame height. The crop reduces the caption's influence. Difference measures the mean absolute grayscale change between successive frames over the upper 66%. These are image measurements from resized SDR frames.
- The contact sheets used a frame approximately every 1.27 seconds and a midpoint from each detected segment. Selected cuts were rechecked at adjacent frames. The source clip and its stills are excluded from the kit distribution.

## Story, staging, and light

| Picture time | Story event | Visual decisions |
|---|---|---|
| 0:00–0:12 | Establish the exceptional child and the lawn monsters. | In the first cluster, the street defines scale, a front-on monster introduces the threat, and a side view proves the two can occupy the same lawn. The blue sky, pale stucco and green-brown turf keep the dark monster legible. A fast night insert repeats the design under a blue-black sky. Fur and ivory teeth get separate inserts. |
| 0:12–0:24 | Demonstrate the threshold rule, then show the first exception in childhood. | Over-shoulder from inside places the doorframe between the creature and its target. The next angle leaves a hat where a person stood, with action omitted across a cut. Sepia daylight and thicker shadows mark the flashback. The adult fills the doorway when she reacts. The monster enters the child's eyeline by lowering its head. |
| 0:24–0:42 | Turn the rule into a job and a local economy. | Street tracking, warm warehouse depth, and a mail-slot insert establish a repeated route. One orange backpack anchors the touch mechanic through angle changes. The waiting list, wedding and date use whole-frame sight gags, with daylight staying ordinary. |
| 0:42–0:52 | Show what happens when a customer breaks contact. | A street wide establishes distance, then window/crossing shot–reverse-shot makes the wave legible. The wide returns with a hat in the customer's place. Similar lawn and façade values make the before/after comparison easy to parse. |
| 0:52–1:09 | Make the sister's first trip outside matter. | A warmer home interior gives way to the stoop. Two hands at the backpack and a bare-foot insert turn the rule into a tactile experience. Cream clouds and longer shadows warm the lawn while the same massive creature bends into frame. Her laughter holds longer than an exposition insert. |
| 1:09–1:28 | Seed doubt through the holdout, then revisit the behavior. | A brass eye-height mail slot becomes the holdout's face. The child's ordinary daylight reverse keeps the warning grounded. Repetition of doors and idle monsters becomes suspicious once the narrator questions why they never try to enter. |
| 1:28–1:44 | Remove supplies and propose a larger test. | A near-empty warehouse is an absence shot. A domestic table and radio motivate the next move before the cut to distant terrain. A waist-level rope setup and the rope across a closed door link the new object to the old rule. |
| 1:44–2:06 | Scale individual trust up to a town procession. | Begin with doors and neighbors at eye level. The aerial converts the rope to a single line and makes the earlier lawn arrangement readable at town scale. Descend to the leader, sister and singing neighbors before returning overhead. Restrain atmosphere and keep the lane clear down the center. |
| 2:06–2:22 | Enter the fields and discover that the rope cannot protect the group. | A hard cut replaces the blue-gray street with an amber field and low-contrast horizon. Reeds are sparse and every building disappears. The rope enters close frames as a diagonal. Alternating face and rear views reveal a change in monster motion while hands still hold. |
| 2:22–2:36 | Reinterpret the earlier exceptions. | The palette returns to cooler, lower-saturation versions of familiar daylight scenes. The final memory places the child in the doorway and the monsters directly behind, turning the rule into a picture. |
| 2:36–2:49.63 | Narrow a town-scale loss to one relationship and one touch. | Rust light leaves the orange bag and pink clothing readable as the black silhouettes close in. Shoes and slack rope carry disappearance through absence. A high view closes the ring, then the picture returns to the child's face as a hand enters. |

## Adjacent-frame observations

| Frames | Time | What changes |
|---|---|---|
| 429 → 430 → 433 | 14.300 → 14.333 → 14.433 | The person vanishes across the cut. The monster moves to the left edge, the door remains recognizable, and the caption changes three frames after the picture cut. |
| 3799 → 3800 → 3802 | 126.633 → 126.667 → 126.733 | Diagonal daylight procession becomes amber field wide in one frame. The old caption carries across the cut before the next phrase appears. |
| 4652 → 4653 → 4660 | 155.067 → 155.100 → 155.333 | The amber walking close-up cuts to a cool, framed doorway. The previous word stays briefly, so the viewer sees the physical threshold ahead of the line that reinterprets it. |
| 5061 → 5062 → 5065 | 168.700 → 168.733 → 168.833 | A tighter framing grows the dark mass behind the child and retains the face. The caption advances while the threat occupies more of the upper frame. |

## Character and camera breakdown

- The lead reads from street-wide scale through the same bright hair, striped shirt, dark legs and rectangular orange pack. The backpack is both the story's handhold and a continuity cue in reverse angles. The sister's pale pink blocks and bare feet carry the second half without additional labels. The older skeptic is memorable as two eyes in an aperture.
- The monster is built around a dark, shaggy upper mass, low hands, and a high-contrast horizontal band of humanlike teeth. Fur and facial details become legible at closer distance. Lawn repetitions make one design feel like a population, and synchronized stillness makes the eventual follow feel like a behavioral shift.
- Establish geography with a wide before holding on the relevant prop. Reuse the same door or route with one changed action. Use overhead views for count, ground-level shots for weight, and an insert only when a prop proves a rule.
- White captions with a dark outline sit roughly in the lower-middle picture. Dialogue has occasional color accents. The captions sometimes cross the lead's torso while keeping eyes and brows visible. Follow the speech when it adds information, then hold on the consequence.

## Transfer into Maven v2

- Canal Row and Reed Causeway provide building-rich and building-free versions of a route. Keeper Kitchen, Pump Hall, Records Depot, and Relay Station let the writer leave evidence in the scene instead of adding exposition. The hatch, satchel, beacon and valve are repeatable props or landmarks.
- Combine a readable day exterior with a distinct threshold interior. Reserve `dustDusk` for a change in what the viewer can see or trust. Use `signalNight` for glows that can be counted without washing out the character's face. See [the asset API](district-kit.md).
- Give a creature one motion it repeats until the event breaks the pattern. The Bell Stilt rocks a clapper, the Silt Crawler opens a segmented jaw, the Paper Hound searches with a folded head, the Window Moth reveals wing markings, and the Relay Husk changes its signal.
- Phrase the rule as a conditional with consequences the camera can prove. Give the audience two reasons to believe the rule, then withhold one reason they should doubt it. Use the same object to connect the last image to the opening. See [story development](story-lab.md).
