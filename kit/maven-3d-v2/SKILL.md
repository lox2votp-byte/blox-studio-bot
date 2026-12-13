---
name: maven-3d-v2
description: Build original blocky-avatar 3D story Shorts with Maven 3D v2 (the "Roblox v2" kit) in English or Arabic. Use whenever the user says roblox v2, maven 3d v2 or the v2 kit, or asks for a harbor / canal-district horror story, a cable-car or sea-cemetery story, Maven 3D stories, rule-based town mysteries, creature shorts, or a reusable cast, location, lighting, or monster kit for those shorts. Includes a Three.js engine, word-timed captions, story development, and a voice-to-render pipeline.
---

# Maven 3D v2

A 9:16 blocky-avatar story kit. Start with the user's medium, duration, language, and premise. Build a visible rule, a person who needs it to work, and a physical cue that changes meaning at the payoff.

- Read [story development](references/story-lab.md) for new ideas, short or extended pacing, and an Iraqi Arabic draft. Use [v1 script guidance](references/scripts.md) for its faster comedy and fantasy formats.
- Read the [TikTok reference study](references/reference-study.md) when matching the supplied longer-form suspense reference. It links to a frame index and shot annotations.
- Read [the district kit](references/district-kit.md) for the new locations, cast, monsters, light rigs and camera anchors. Open the [gallery](references/district-gallery.jpg) to pick the assets visually.
- Read [the harbor expansion](references/harbor-kit.md) for the adult and child variants, coastal and underground sets, and the six horror creatures. It includes rendered previews and each creature's idle and alert behavior.
- Read [production](references/production.md) for voice, captions, sound cues and render checks. Use [v1 style](references/style.md) and [v1 APIs](references/kits.md) for existing Maven projects.

The v2 kits add 16 locations, 20 characters, 11 animated monsters, and eight light rigs to the v1 engine. Start from `examples/last-car-up-en` (the user's approved look: a 15 s hook with the cablehouse, cliff cemetery, a custom gondola, sea and town, and the Veil Widow reveal). Use `examples/last-signal-en` for a v2 story with a late reveal. The original `dragons-en` and `door-ar` examples remain available.

## Commands (this PC)
```
PY = D:/reels/earshot/.venv/Scripts/python.exe -P      # has numpy, scipy, soundfile, PIL
S  = C:/Users/Orbit/.claude/skills/maven-3d-v2/scripts   # installed copy; source repo D:/reels/maven-3d-v2
$PY $S/new.py D:/reels/<slug> [--lang ar] [--from last-car-up-en|last-signal-en|dragons-en|door-ar]
$PY $S/voice.py D:/reels/<slug>                  # voice + web/timing.json (--timing-only to re-align)
$PY $S/build.py D:/reels/<slug> shots            # one still per shot -> check/shots.jpg
$PY $S/build.py D:/reels/<slug> stills 1.2,3.4   # chosen moments -> check/sheet.jpg
$PY $S/build.py D:/reels/<slug> all              # 240 fps frames -> mix -> master -> <slug>.mp4 + check/final.jpg
$PY $S/build.py D:/reels/<slug> resume 3.0 4.2   # re-render 3.0-4.2 s after a small fix, then final
```
Tools it relies on:
- Kokoro: `D:/reels/tools/kokoro`, for English.
- Edge TTS: `py -3.12 -m edge_tts`, for Arabic and English (free, needs internet).
- whisper-cli: `D:/reels/tools/whisper-cpp`.
- ffmpeg and node, with Playwright installed in the skill folder.
- The shared SFX library `D:/reels/assets-shared/sfx` (`LIB:` in cues).

Override any path with the env vars `MAVEN_*` (see the top of voice.py and mix.py).
Run `npm ci` and `npx playwright install chromium` from the skill folder if the browser dependencies are missing. On a different machine, install `edge-tts numpy scipy soundfile pillow` for the Python used by the scripts and set the documented `MAVEN_*` tool paths. For an existing recorded voice, select the file voice engine and supply `vo/raw.wav`.

## Workflow
1. **Script.** Use the story development guide to pick a length and make the rule concrete. For the reference's suspense pacing, let geography and reaction shots hold across a phrase. Use roughly 4 English or 2.4 Arabic words per second as a starting estimate, then measure the scratch take.
2. **Project.** Run `new.py`. Put the script in `script.txt` (lines starting with `#` are notes) and set the voice in `config.json`.
3. **Voice.** Run `voice.py`.
   - The v2 English voice is Kokoro **`am_adam`** at speed **1.2–1.22**, `maxGap` 0.3, which the user picked for The Last Car Up. `am_liam` 1.18 was rejected there as "slow and robotic"; the fallback is Edge `en-US-AndrewNeural` at rate `+20%` (`maxGap` 0.2).
   - For Arabic, use Edge `ar-SA-HamedNeural` (or `ar-IQ-BasselNeural` for Iraqi), rate `+6%`.
   - For ElevenLabs or a real recording, set `"engine": "file"` and drop the file at `vo/raw.wav`. **Ask before spending ElevenLabs credits.**
   - Check the match count, inspect the anchors that change shots, and correct any badly aligned words in `web/timing.json`. Supply `whisper_prompt` in config for names or uncommon terms if needed.
4. **Shots.** Edit `web/story.js`.
   - Build the world once (sets, cast, creatures, props, fx), then write a SHOTS list keyed to words with `C(wi('word'))`.
   - Cut on new visual information. Pair a wide that establishes geography with a close shot that proves the rule. Use a motivated color shift, a changed silhouette or a matched composition on the reversal. Set light and focus inside each shot.
   - **Camera (the user's v2 taste).** Show the hero and the whole setting in frame from the first second. Move with smooth, slow drifts and push-ins. Do not use whip pans or fly-ins in v2 stories.
   - Custom set pieces (the gondola, cliff, sea and town) live in the example's story.js. Copy them from there, and hide a stock set's parts in the story rather than editing the kit.
   - Run `build.py shots` and look at `check/shots.jpg` for blocked subjects, blow-outs, the caption over the eyes, or the camera inside props. Fix and repeat.
5. **Sound.** Edit `cues.json`, keying cues to words and cuts (`word:dragon+0.4`, `cut:5`).
   - Use real recordings from the shared library or another source the project can use. Repeating an identifiable cue can establish a story rule. Keep music optional for narrated stories.
   - mix.py prints voice-vs-effects. Keep the worst 100 ms window at 9 dB or more.
6. **Build.** Run `build.py all`. Look at `check/final.jpg`, then run earshot `timeline` on the mp4. Report the measured loudness, true peak and sync, and say that the mix still needs a human listen.
7. **Deliver** `<slug>.mp4` (1080x1920, 60 fps, -14 LUFS / -1.8 dBTP). Mention the size of `frames/` (about 500 MB per 10 s), which can be deleted.

## Rules
- **Every frame is a pure function of time.** Anything a shot hides or moves must be reset in `onReset`, because frames render out of order during resumes and stills.
- **Original look.** Blocky avatars are fine, but never use Roblox names, logos or UI, and never recreate a specific creator's characters (Ryan, Mr Tick and so on) or their exact scenes. The kits are generic on purpose.
- **Arabic.**
  - Captions are right-to-left in Lalezar, and a short word joins the next one.
  - `wi()` ignores diacritics and أ/إ/آ differences.
  - Signs use `textPanel()`, which detects the direction automatically.
  - Write numbers as words in the script.
- **GPU.** render.mjs warns if Chromium falls back to SwiftShader. A 10 s film is 2400 frames at about 40–60 ms each.
- **Long films** (60 s or more): split the story into chapters of about 20 shots in one story.js. The same pipeline works; frames run about 3 GB a minute at 240 fps, so use `"fps": 120` in config.json to halve that.

## Preview and extensions
- New expression: `FACE_DRAW.name = g => {...}` (a 512 canvas).
- New outfit: `OUTFIT.name = (g, o) => {...}`.
- New hair: `HAIR.name = (g, m) => {...}`.
- New preset: `CAST.name = {...}`.
- New set: write a function like those in sets.js that returns a Group at (x, z), and give it its own `TOD` preset if it needs special light.

To render fresh stills, scaffold a project and set `PAGE` to `index.html?story=harbor-gallery.js`. Run `node scripts/render.mjs <project> stills 0.5,10.5,22.5` from the kit folder to see a location, an actor, and a creature. Harbor slots run from 0 to 28 seconds. Use `district-gallery.js` for the 19 canal district slots and `gallery.js` for the original assets.
