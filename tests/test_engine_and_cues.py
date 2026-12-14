"""The two guards that keep a film alive: the engine refresh and the sound cues.

    python -m unittest discover -s tests -v
"""
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from bot import kit  # noqa: E402
from bot import render_once  # noqa: E402

OLD_CORE = "export const W = 1080;\nconst SPAN = 1;\nexport const handheld = t => t;\n"
NEW_CORE = (OLD_CORE + "export const flick = t => 1;\nexport const drift = t => 0;\n"
            "const ALIVE = []; export const alive = f => ALIVE.push(f);\n")
NEW_STORY = ("import {W, handheld, flick, drift, alive} from './core.js';\n"
             "const PLAN = {};\n")
OLD_STORY = "import {W, handheld} from './core.js';\nconst PLAN = {};\n"


def project(tmp, story, core):
    proj = Path(tmp) / "job-0001-x"
    (proj / "web").mkdir(parents=True)
    (proj / "web" / "story.js").write_text(story, encoding="utf-8")
    (proj / "web" / "core.js").write_text(core, encoding="utf-8")
    return proj


def kitdir(tmp, core):
    d = Path(tmp) / "kit"
    (d / "engine").mkdir(parents=True)
    (d / "engine" / "core.js").write_text(core, encoding="utf-8")
    return d


class EngineRefresh(unittest.TestCase):
    def test_keeps_the_projects_core_when_the_kit_cannot_satisfy_its_story(self):
        """The exact failure: a motion project meets a kit without flick/drift/alive."""
        with tempfile.TemporaryDirectory() as tmp:
            proj = project(tmp, NEW_STORY, NEW_CORE)
            kd = kitdir(tmp, OLD_CORE)
            copied = kit.refresh_engine(proj, kd)
            self.assertEqual(copied, [])
            self.assertEqual((proj / "web" / "core.js").read_text(), NEW_CORE,
                             "the project's own engine must survive: its story imports names "
                             "the kit does not export")

    def test_copies_when_the_kit_satisfies_the_story(self):
        with tempfile.TemporaryDirectory() as tmp:
            proj = project(tmp, NEW_STORY, OLD_CORE)
            kd = kitdir(tmp, NEW_CORE)
            copied = kit.refresh_engine(proj, kd)
            self.assertEqual(copied, ["core.js"])
            self.assertEqual((proj / "web" / "core.js").read_text(), NEW_CORE)

    def test_an_old_story_still_gets_the_kits_engine(self):
        """An older project that imports nothing new is still refreshed."""
        with tempfile.TemporaryDirectory() as tmp:
            proj = project(tmp, OLD_STORY, OLD_CORE)
            kd = kitdir(tmp, NEW_CORE)
            self.assertEqual(kit.refresh_engine(proj, kd), ["core.js"])

    def test_exports_read_both_forms(self):
        names = kit.core_exports("export const a = 1;\nexport {b, c as d};\n")
        self.assertEqual(names, {"a", "b", "d"})


class CueResolution(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.proj = Path(self.tmp.name) / "job-0002-x"
        (self.proj / "sfx").mkdir(parents=True)
        self.sfx = Path(self.tmp.name) / "repo-sfx"
        self.sfx.mkdir()
        for name in ("hum.mp3", "wind.mp3"):
            (self.sfx / name).write_bytes(b"x")

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, cues):
        (self.proj / "cues.json").write_text(json.dumps({"cues": cues}), encoding="utf-8")

    def read(self):
        return json.loads((self.proj / "cues.json").read_text())

    def test_an_app_absolute_path_resolves_to_this_machines_bed(self):
        self.write([{"t": 0.0, "file": "/data/app/sfx/hum.mp3", "gain": -26, "note": "hum"}])
        out = render_once.resolve_cues(self.proj, self.sfx)
        self.assertEqual(out["resolved"], 1)
        self.assertEqual(self.read()["cues"][0]["file"], str(self.sfx / "hum.mp3"))

    def test_a_library_cue_resolves_by_name_then_is_dropped_when_absent(self):
        self.write([{"t": 0.0, "file": "LIB:transitions/whoosh_air.wav", "note": "whoosh"},
                    {"t": 1.0, "file": "LIB:wind.mp3", "note": "wind"}])
        out = render_once.resolve_cues(self.proj, self.sfx)
        self.assertEqual(out, {"cues": 2, "kept": 0, "resolved": 1, "dropped": 1})
        self.assertEqual([c["note"] for c in self.read()["cues"]], ["wind"])

    def test_a_cue_already_here_is_left_alone(self):
        (self.proj / "sfx" / "hum.mp3").write_bytes(b"y")
        self.write([{"t": 0.0, "file": "sfx/hum.mp3", "note": "hum"}])
        out = render_once.resolve_cues(self.proj, self.sfx)
        self.assertEqual(out["kept"], 1)
        self.assertEqual(self.read()["cues"][0]["file"], "sfx/hum.mp3")

    def test_no_cues_file_is_not_an_error(self):
        self.assertEqual(render_once.resolve_cues(self.proj, self.sfx),
                         {"cues": 0, "kept": 0, "resolved": 0, "dropped": 0})


if __name__ == "__main__":
    unittest.main()
