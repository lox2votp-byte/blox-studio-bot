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


class StillsTimes(unittest.TestCase):
    """A stills run must never reach build.py without a times argument."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.proj = Path(self.tmp.name) / "job-0003-x"
        self.proj.mkdir(parents=True)

    def tearDown(self):
        self.tmp.cleanup()

    def test_given_times_are_used_as_they_are(self):
        self.assertEqual(kit.stills_times(self.proj, [1.0, 5.25]), [1.0, 5.25])

    def test_no_times_takes_the_middle_of_every_shot(self):
        (self.proj / "shots.json").write_text(
            json.dumps({"end": 10.0, "shots": [[0.0, 2.0], [2.0, 6.0], [6.0, 10.0]]}))
        self.assertEqual(kit.stills_times(self.proj, []), [1.0, 4.0, 8.0])

    def test_more_shots_than_stills_are_spread_across_them(self):
        shots = [[i, i + 1] for i in range(11)]
        (self.proj / "shots.json").write_text(json.dumps({"end": 11.0, "shots": shots}))
        picked = kit.stills_times(self.proj, [])
        self.assertEqual(len(picked), 5)
        self.assertEqual(picked[0], 0.5)
        self.assertEqual(picked[-1], 10.5)

    def test_no_shots_file_spreads_five_over_the_film(self):
        (self.proj / "render.json").write_text(json.dumps({"fps": 20, "end": 12.0}))
        self.assertEqual(kit.stills_times(self.proj, []), [2.0, 4.0, 6.0, 8.0, 10.0])

    def test_an_empty_project_says_what_is_missing(self):
        with self.assertRaises(RuntimeError) as ctx:
            kit.stills_times(self.proj, [])
        self.assertIn("nothing to draw", str(ctx.exception))

    def test_a_stills_build_always_carries_a_times_argument(self):
        """build.py reads this as sys.argv[3]: an empty one is the IndexError that killed
        three site films, so the argument is present even when nobody gave times."""
        (self.proj / "shots.json").write_text(json.dumps({"end": 10.0, "shots": [[0.0, 10.0]]}))
        seen = {}

        def fake_run(cmd, **kw):
            seen["cmd"] = [str(c) for c in cmd]
            return "done"

        real = kit._run
        kit._run = fake_run
        try:
            kit.stills(self.proj, [])
        finally:
            kit._run = real
        self.assertEqual(len(seen["cmd"]), 5, seen["cmd"])
        self.assertTrue(seen["cmd"][4].strip(), "the times argument must not be empty")


if __name__ == "__main__":
    unittest.main()


class NarrationFromProse(unittest.TestCase):
    """A model that answers with a paragraph has still written the narration."""

    def test_one_paragraph_becomes_the_lines_the_shots_need(self):
        from bot import llm
        para = ("في الميناء منارة لا تنطفئ أبدا. حارسها لم ير قط أبدا. "
                "وجدت رجلا في الغرفة العليا. لا وجه له، ضوء فقط. قال كنت انتظرك لتشعلها مجددا.")
        lines = llm._sentences([para], 5)
        self.assertEqual(len(lines), 5, lines)
        self.assertTrue(lines[0].startswith("في الميناء"))
        self.assertTrue(lines[-1].startswith("قال"))

    def test_lines_that_are_already_lines_are_left_alone(self):
        from bot import llm
        rows = ["سطر اول كامل هنا", "سطر ثان كامل هنا", "سطر ثالث كامل هنا"]
        self.assertEqual(llm._sentences(rows, 3), rows)

    def test_a_comma_split_when_there_are_too_few_sentences(self):
        from bot import llm
        lines = llm._sentences(["اول، ثاني، ثالث، رابع"], 4)
        self.assertEqual(len(lines), 4, lines)


class StillsAreCollected(unittest.TestCase):
    """The frames land on disk named after the times the kit drew, so the caller has to
    resolve the same list before it looks for them. That mismatch reported "0 images"
    with five frames sitting in the folder."""

    def test_every_stills_caller_resolves_the_times_it_collects(self):
        for name in ("render_once.py", "pipeline.py"):
            src = (ROOT / "bot" / name).read_text(encoding="utf-8")
            self.assertIn("kit.stills_times(", src, "%s must resolve the times before it collects" % name)

    def test_the_names_the_kit_writes_are_the_names_the_caller_looks_for(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            proj = Path(tmp) / "job-0004-x"
            proj.mkdir()
            (proj / "shots.json").write_text(json.dumps(
                {"end": 18.5, "shots": [[0.12, 3.53], [3.83, 6.84], [7.14, 9.99], [10.29, 13.14], [13.44, 17.55]]}))
            times = kit.stills_times(proj, [])
            names = ["t_%.2f.jpg" % t for t in times]
            self.assertEqual(names, ["t_1.82.jpg", "t_5.33.jpg", "t_8.56.jpg", "t_11.71.jpg", "t_15.50.jpg"])
