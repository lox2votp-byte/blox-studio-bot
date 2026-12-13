# Roblox v2

Maven 3D v2 is a Three.js kit for making original vertical blocky-avatar shorts in English and Arabic. It includes reusable 3D sets, posable actors, procedural creatures, lighting, word-timed captions, and a render pipeline. The harbor expansion adds 12 characters, 10 locations, and 6 horror creatures.

| Harbor assets | Preview |
|---|---|
| Four male adults, four female adults, four children | [Character gallery](references/harbor-characters.jpg) |
| Ten locations from the Breakwater to the Basalt Cistern | [Location gallery](references/harbor-locations.jpg) |
| Six creatures with distinct silhouettes and alert behavior | [Monster gallery](references/harbor-monsters.jpg) |

See the [asset API](references/harbor-kit.md) for staging marks, variants, animation controls, and suggested shot pairings. The [district gallery](references/district-gallery.jpg), [TikTok reference study](references/reference-study.md), and [story guide](references/story-lab.md) cover the first v2 pack and its visual approach.

## Render a preview

From the repository root in PowerShell, with Node.js and Python available:

```powershell
npm ci
npx playwright install chromium
python scripts/new.py ../roblox-preview
$env:PAGE = 'index.html?story=harbor-gallery.js'
node scripts/render.mjs ../roblox-preview stills '0.6,10.6,22.6'
Remove-Item Env:PAGE
```

The three stills are written to `../roblox-preview/check/`. Use the [skill instructions](SKILL.md) for the narration and export workflow, including the local tool and sound library settings. The static gallery render needs Node.js, Chromium, and WebGL. The scaffold script uses Python's standard library.

The example cue sheets use `LIB:` for a local sound library. For GitHub clones, place legacy `sfx/mNNN.mp3` sounds in the scaffolded example project's `sfx/` folder using the IDs in its `cues.json`, or substitute sounds from your library. [Mixkit sound effects](https://mixkit.co/free-sound-effects/)

## Install as a Claude skill

`python install.py` copies the kit to `~/.claude/skills/maven-3d-v2`, and `python install.py --zip maven-3d-v2-skill.zip` packs it without `node_modules`. The repo is the source of truth, so edit it here and then reinstall.
