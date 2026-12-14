"""Everything that talks to the maven-3d-v2 kit."""
import json
import logging
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

from . import config

log = logging.getLogger(__name__)

RENDER_ARGS_WIN = "['--use-angle=d3d11', '--enable-gpu', '--ignore-gpu-blocklist']"


def patch_render(kit_dir):
    """The kit launches Chromium with Direct3D flags; on Linux that must be SwiftShader."""
    path = Path(kit_dir) / "scripts" / "render.mjs"
    src = path.read_text(encoding="utf-8")
    if "GL_ARGS" in src:
        return False
    old = "const br = await chromium.launch({ args: %s });" % RENDER_ARGS_WIN
    if old not in src:
        return False
    new = (
        "const GL_ARGS = process.platform === 'win32'\n"
        "  ? ['--use-angle=d3d11', '--enable-gpu', '--ignore-gpu-blocklist']\n"
        "  : ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--disable-gpu-sandbox'];\n"
        "const br = await chromium.launch({ args: GL_ARGS });"
    )
    shutil.copy(path, path.with_suffix(".mjs.orig"))
    path.write_text(src.replace(old, new), encoding="utf-8")
    return True


def patch_core(kit_dir):
    """Give core.js a smaller 3D drawing buffer, without touching the 1080x1920 frame.

    The 2D canvas still writes 1080x1920, so captions and overlays stay sharp; only the
    3D is drawn smaller and scaled up. Scale 1 leaves every line behaving exactly as before.
    """
    path = Path(kit_dir) / "engine" / "core.js"
    if not path.exists() or "export const RW" in path.read_text(encoding="utf-8"):
        return False
    src = path.read_text(encoding="utf-8")
    src = src.replace("export const W = 1080, H = 1920;",
        "export const W = 1080, H = 1920;\n"
        "// a smaller 3D buffer: the frame is still 1080x1920, only the 3D softens\n"
        "export const RS = Math.min(1, Math.max(.25, +(globalThis.RES_SCALE || 1)));\n"
        "export const RW = Math.round(W * RS), RH = Math.round(H * RS);\n"
        "export const LIGHT = RS < 0.5;")
    src = src.replace("renderer.setSize(W, H, false); renderer.setPixelRatio(1);",
                      "renderer.setSize(RW, RH, false); renderer.setPixelRatio(1);")
    src = src.replace("renderer.shadowMap.enabled = true;", "renderer.shadowMap.enabled = !LIGHT;")
    src = src.replace("const rt = new THREE.WebGLRenderTarget(W, H, { samples: 4, type: THREE.HalfFloatType });",
                      "const rt = new THREE.WebGLRenderTarget(RW, RH, { samples: RS < 1 ? 0 : 4, "
                      "type: LIGHT ? THREE.UnsignedByteType : THREE.HalfFloatType });")
    src = src.replace("const bloom = new UnrealBloomPass(new THREE.Vector2(W, H), .45, .55, .86);",
                      "const bloom = new UnrealBloomPass(new THREE.Vector2(RW, RH), .45, .55, .86);")
    src = src.replace("composer.addPass(bloom);", "if (!LIGHT) composer.addPass(bloom);")
    src = src.replace("cx.clearRect(0, 0, W, H); cx.drawImage(renderer.domElement, 0, 0);",
                      "cx.clearRect(0, 0, W, H); cx.drawImage(renderer.domElement, 0, 0, W, H);")
    shutil.copy(path, path.with_suffix(".js.orig"))
    path.write_text(src, encoding="utf-8")
    return True


def patch_build(kit_dir):
    """Let the encoder read its preset, quality, height and threads from the environment."""
    path = Path(kit_dir) / "scripts" / "build.py"
    if not path.exists() or "ENCODE_PRESET" in path.read_text(encoding="utf-8"):
        return False
    src = path.read_text(encoding="utf-8")
    src = src.replace(
        "vf += 'fps=60,scale=in_range=pc:out_range=tv:in_color_matrix=bt601:out_color_matrix=bt709,format=yuv420p'",
        "vf += 'fps=60,scale=in_range=pc:out_range=tv:in_color_matrix=bt601:out_color_matrix=bt709'\n"
        "    if os.environ.get('ENCODE_HEIGHT'):\n"
        "        vf += ',scale=-2:' + os.environ['ENCODE_HEIGHT'] + ':flags=lanczos'\n"
        "    vf += ',format=yuv420p'")
    src = src.replace("'-c:v', 'libx264', '-crf', '18', '-preset', 'slow',",
                      "'-c:v', 'libx264', '-crf', os.environ.get('ENCODE_CRF', '18'), "
                      "'-preset', os.environ.get('ENCODE_PRESET', 'slow'), "
                      "'-threads', os.environ.get('ENCODE_THREADS', '0'),")
    shutil.copy(path, path.with_suffix(".py.orig"))
    path.write_text(src, encoding="utf-8")
    return True


def render_env():
    """The environment every render call carries: the scale and the Chromium flags."""
    env = {"RENDER_SCALE": str(config.RENDER_SCALE)}
    if config.CHROME_FLAGS:
        env["CHROME_FLAGS"] = config.CHROME_FLAGS
    return env


def encode_env():
    env = {"ENCODE_PRESET": config.ENCODE_PRESET, "ENCODE_CRF": str(config.ENCODE_CRF),
           "ENCODE_THREADS": str(config.ENCODE_THREADS)}
    if config.ENCODE_HEIGHT:
        env["ENCODE_HEIGHT"] = str(config.ENCODE_HEIGHT)
    return env


def marks_for(kit_dir, location):
    """Read a harbor location builder's staging marks straight out of the kit."""
    path = Path(kit_dir) / "engine" / "kits" / "harbor-locations.js"
    if not path.exists():
        return set(), None
    src = path.read_text(encoding="utf-8")
    m = re.search(
        r"export function %s\(x, z\) \{\s*const set = location\('[^']*', x, z, '([^']+)', \{(.*?)\}\);"
        % re.escape(location),
        src,
        re.S,
    )
    if not m:
        return set(), None
    look = m.group(1)
    marks = set(re.findall(r"(\w+):\s*\[", m.group(2)))
    return marks, look


def monsters_available(kit_dir):
    path = Path(kit_dir) / "engine" / "kits" / "harbor-monsters.js"
    if not path.exists():
        return set()
    return set(re.findall(r"export function (\w+)\(", path.read_text(encoding="utf-8")))


def cast_available(kit_dir):
    path = Path(kit_dir) / "engine" / "kits" / "harbor-cast.js"
    if not path.exists():
        return set()
    src = path.read_text(encoding="utf-8")
    return set(re.findall(r"^\s*(\w+):\s*\{", src, re.M))


def _run(cmd, cwd=None, env=None, timeout=None, on_line=None):
    full_env = dict(os.environ)
    full_env.setdefault("PYTHONUNBUFFERED", "1")
    if env:
        full_env.update(env)
    proc = subprocess.Popen(
        cmd,
        cwd=str(cwd) if cwd else None,
        env=full_env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        bufsize=1,
    )
    tail = []
    started = time.time()
    for line in proc.stdout:
        line = line.rstrip()
        tail.append(line)
        tail = tail[-40:]
        if on_line:
            on_line(line)
        if timeout and time.time() - started > timeout:
            proc.kill()
            raise RuntimeError("timeout after %ss: %s" % (timeout, " ".join(map(str, cmd))))
    code = proc.wait()
    if code:
        raise RuntimeError(
            "command failed (%s): %s\n%s" % (code, " ".join(map(str, cmd)), "\n".join(tail))
        )
    return "\n".join(tail)


_CORE_DECL = re.compile(r"export\s+(?:const|let|var|function|class)\s+([A-Za-z_$][\w$]*)")
_CORE_LIST = re.compile(r"export\s*\{([^}]*)\}", re.S)
_STORY_IMPORT = re.compile(r"import\s*\{([^}]*)\}\s*from\s*['\"]\./core\.js['\"]", re.S)


def core_exports(src):
    """Every name a core.js offers: export const/function/class, and export { a, b }."""
    names = set(_CORE_DECL.findall(src))
    for block in _CORE_LIST.findall(src):
        for part in block.split(","):
            part = part.strip()
            if part:
                names.add(part.split(" as ")[-1].strip())
    return names


def story_imports(proj):
    """The names this project's story.js takes from ./core.js."""
    story = Path(proj) / "web" / "story.js"
    if not story.exists():
        return set()
    try:
        src = story.read_text(encoding="utf-8", errors="replace")
    except Exception:
        return set()
    names = set()
    for block in _STORY_IMPORT.findall(src):
        for part in block.split(","):
            part = part.strip()
            if part:
                names.add(part.split(" as ")[0].strip())
    return names


def refresh_engine(proj, kit_dir=None):
    """The kit's engine/core.js, copied into a project before it is packed.

    new.py copies engine/ when it scaffolds a project, so a project prepared before the
    kit was updated keeps its own older copy - and the tarball ships that copy, which is
    how a fixed shot window never reached an older film. Only the files the project
    already carries are touched.
    """
    proj = Path(proj)
    web = proj / "web"
    if not web.is_dir():
        return []
    engine = Path(kit_dir or config.KIT_DIR) / "engine"
    try:
        head = (engine / "core.js").read_text(encoding="utf-8", errors="replace")
        if "const SPAN" not in head:
            # the app is newer than the kit on this box: copying it would undo the fix, so
            # leave the project's own copy alone and say why
            log.warning("the kit at %s is older than this build: its engine/core.js has no "
                        "shot-span fix, so re-extract maven-3d-v2.zip over it",
                        Path(kit_dir or config.KIT_DIR))
            return []
    except Exception:
        pass
    # The kit and the app are two trees and either can be the newer one. A core.js that
    # cannot satisfy the project's own story.js is not an upgrade: copying it in leaves a
    # module that fails to load, and a film that never draws a frame. Keep the project's
    # own copy in that case and say which names were missing.
    try:
        wanted = story_imports(proj)
        have = core_exports((engine / "core.js").read_text(encoding="utf-8", errors="replace"))
        missing = sorted(wanted - have)
        if missing:
            log.warning(
                "the kit at %s cannot replace the engine in %s: its core.js has no %s, and "
                "the project's story.js imports %s from it. Keeping the project's own core.js",
                Path(kit_dir or config.KIT_DIR), proj.name, ", ".join(missing),
                ", ".join(missing))
            return []
    except Exception:
        log.warning("could not compare the kit's core.js with %s", proj, exc_info=True)

    copied = []
    for name in ("core.js",):
        src = engine / name
        dst = web / name
        if not src.exists() or not dst.exists():
            continue
        try:
            if dst.read_bytes() == src.read_bytes():
                continue
            shutil.copy2(src, dst)
            copied.append(name)
        except Exception:
            log.warning("could not refresh %s in %s", name, proj, exc_info=True)
    if copied:
        log.info("refreshed %s from the kit in %s", ", ".join(copied), proj.name)
    return copied


def new_project(proj, lang="ar"):
    proj = Path(proj)
    if proj.exists():
        shutil.rmtree(proj)
    proj.parent.mkdir(parents=True, exist_ok=True)
    _run([sys.executable, str(config.KIT_DIR / "scripts" / "new.py"), str(proj), "--lang", lang])
    return proj


def write_config(proj, name, fps, lang="ar"):
    import json

    cfg = {
        "name": name,
        "lang": lang,
        "engine": "file",
        "fps": int(fps),
        "lufs": -14,
        "true_peak": -1.8,
        "maxGap": 0.18,
        "lead": 0.12,
        "page": page_name(),
    }
    (proj / "config.json").write_text(json.dumps(cfg, indent=1, ensure_ascii=False), encoding="utf-8")
    (proj / "web" / "config.json").write_text(json.dumps(cfg, indent=1, ensure_ascii=False), encoding="utf-8")


def page_name():
    res = config.RENDER_RES
    return "index.html" if res >= 0.999 else "index.html?res=%s" % res


def render_stills(proj, times, outdir=None, page=None):
    """node scripts/render.mjs <proj> stills t1,t2 [outdir]"""
    args = [str(config.KIT_DIR / "scripts" / "render.mjs"), str(proj), "stills", ",".join("%.2f" % t for t in times)]
    if outdir:
        args.append(str(outdir))
    return _run(["node", *args], env=dict(render_env(), PAGE=page or page_name()), timeout=1800)


def rate_ms(log):
    """The kit prints "done N frames ..., X ms/frame"; use it to promise a real wait."""
    import re as _re

    hits = _re.findall(r"([\d.]+) ms/frame", log or "")
    return float(hits[-1]) if hits else None


def stills_times(proj, times, limit=5):
    """Which moments to draw when nobody said which ones.

    The site's preview asks for five stills with no times at all. Handing that straight to
    build.py used to reach `sys.argv[3]` with nothing there and raise IndexError before a
    frame was drawn, which is how three site films died. The order is: the times we were
    given; else the middle of every shot in shots.json; else five spread evenly over the
    film; else stop with one line that says what is missing.
    """
    proj = Path(proj)
    given = [round(float(t), 2) for t in (times or []) if str(t).strip()]
    if given:
        return given[:limit]
    try:
        shots = json.loads((proj / "shots.json").read_text(encoding="utf-8")).get("shots") or []
    except (OSError, ValueError):
        shots = []
    middle = [round((float(a) + float(b)) / 2, 2) for a, b in shots if float(b) > float(a)]
    if middle:
        if len(middle) <= limit:
            return middle
        step = (len(middle) - 1) / (limit - 1)
        return [middle[int(round(i * step))] for i in range(limit)]
    end = 0.0
    for name in ("render.json", "web/timing.json"):
        try:
            data = json.loads((proj / name).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        end = float(data.get("end") or data.get("total") or data.get("dur") or 0)
        if end > 0:
            break
    if end <= 0:
        raise RuntimeError("this project has no shots.json and no length: there is nothing to draw a still from")
    return [round(end * (i + 1) / (limit + 1), 2) for i in range(limit)]


def stills(proj, times, timeout=1800):
    picked = stills_times(proj, times)
    log.info("stills at %s", ", ".join("%.2f" % t for t in picked))
    return build(proj, "stills", times=",".join("%.2f" % t for t in picked), timeout=timeout)


def build(proj, step, fps=None, on_line=None, timeout=None, times=None):
    cmd = [sys.executable, str(config.KIT_DIR / "scripts" / "build.py"), str(proj), step]
    if times:
        cmd.append(times)
    elif step == "stills":
        # build.py reads this argument as sys.argv[3]: a stills run must always carry one
        cmd.append(",".join("%.2f" % t for t in stills_times(proj, [])))
    if fps:
        cmd.append(str(int(fps)))
    # build.py reads PAGE from the config it writes; the profile env carries the rest
    return _run(cmd, on_line=on_line, timeout=timeout,
                env=dict(render_env(), PAGE=page_name(), **encode_env()))


def missing_ranges(proj, fps, end):
    """Which frame indices still need rendering, as contiguous (from, to) pairs."""
    expected = int(round(end * fps))
    have = set()
    frames = Path(proj) / "frames"
    if frames.exists():
        for p in frames.glob("f*.jpg"):
            try:
                have.add(int(p.stem[1:]))
            except ValueError:
                pass
    out, start = [], None
    for i in range(expected):
        if i in have:
            if start is not None:
                out.append((start, i - 1)); start = None
        elif start is None:
            start = i
    if start is not None:
        out.append((start, expected - 1))
    return out


def resume(proj, fps, end, on_line=None, timeout=None):
    """Render only the frames that are missing, then mix and master."""
    for f0, f1 in missing_ranges(proj, fps, end):
        _run(["node", str(config.KIT_DIR / "scripts" / "render.mjs"), str(proj), "frames",
              str(int(fps)), str(f0), str(f1)], env=dict(render_env(), PAGE=page_name()), on_line=on_line, timeout=timeout)
    return _run([sys.executable, str(config.KIT_DIR / "scripts" / "build.py"), str(proj), "final"],
                env=dict(render_env(), PAGE=page_name(), **encode_env()),
                on_line=on_line, timeout=timeout)


def frame_count(proj):
    frames = Path(proj) / "frames"
    if not frames.exists():
        return 0
    return sum(1 for _ in frames.glob("f*.jpg"))
