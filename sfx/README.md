# Sound effects

`hum.mp3`, `wind.mp3`, `waves.mp3` and `click.mp3` are generated, not downloaded:
`python scripts/gen_sfx.py` writes all four from fixed noise seeds, so they carry no
licence and always come out the same. `steps.mp3` is deliberately absent: a footstep is
a specific transient plus a scuff, noise can only make a generic thump, and a cue with no
file is dropped with a log line, which is better than a wrong footstep. `whoosh.mp3` is
absent for the same reason.

The kit's own cues point at a shared library that is not shipped with it, so this
folder starts empty. With nothing here the films are voice only, which is what the
bot tells you at the end of a job.

To get the sea and wind bed the reels use, drop real recordings in this folder with
these exact names (mp3 or wav):

| file         | what it should be              | used for              |
|--------------|--------------------------------|-----------------------|
| `waves.mp3`  | sea waves on rocks, 30 s+      | harbour and cistern   |
| `wind.mp3`   | windy sea, no music, 30 s+     | coast and cemetery    |
| `hum.mp3`    | low room tone, 30 s+           | interiors             |
| `steps.mp3`  | footsteps on stone or metal    | a climb or an approach|
| `click.mp3`  | one metal click                | the lever / the latch |

Free recordings that allow this use: mixkit.co/free-sound-effects (download the
preview mp3 from the page, rename it, drop it here). Anything you have the right to
use works too. The bot only writes a cue for a file that exists, so adding one file
starts using it on the next film.
