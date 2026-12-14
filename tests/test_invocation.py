"""The runner is invoked by the workflow, and every flag it passes must be declared.

This is the check that was missing when --queue, --idea and --seconds were added to
render.yml: the workflow was generated from the bot's payload, the runner's parser was
not, and argparse exited 2 before a single film rendered. The test reads the real run
block out of the workflow, substitutes the inputs, and parses it.
"""
import re
import shlex
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from bot import render_once  # noqa: E402

SAMPLE = {
    "mode": "film", "job_id": "26", "project_url": "https://example.invalid/p.tar",
    "file_id": "", "chat_id": "9013124132", "note_id": "0", "times": "", "fps": "60",
    "queue": "bot", "run_name": "job-26-bot", "preview": "false", "site": "true",
    "shots": "0", "idea": "almiftah", "seconds": "20",
}


def workflow_argv():
    text = (ROOT / ".github" / "workflows" / "render.yml").read_text(encoding="utf-8")
    block = text[text.index("python -m bot.render_once"):]
    tail = '--fps "${{ inputs.fps }}"'
    block = block[:block.index(tail) + len(tail)]
    block = re.sub(r"\$\{\{\s*inputs\.site == 'true' && '--site' \|\| ''\s*\}\}", "--site", block)

    def sub(m):
        for kind in ("inputs", "secrets", "vars"):
            hit = re.search(r"%s\.(\w+)" % kind, m.group(1))
            if hit:
                return SAMPLE.get(hit.group(1), "x")
        return ""

    block = re.sub(r"\$\{\{\s*(.*?)\s*\}\}", sub, block)
    return shlex.split(block.replace("\\\n", " "))[3:]


class WorkflowInvocation(unittest.TestCase):
    def test_the_real_workflow_command_parses(self):
        args = render_once.build_parser().parse_args(workflow_argv())
        self.assertEqual(args.mode, "film")
        self.assertTrue(args.site, "--site arrives bare and must read as on")
        self.assertFalse(args.preview, '--preview "false" must read as off, not as a stray word')

    def test_a_workflow_that_passes_the_optional_flags_parses_too(self):
        """Either side may pass --queue/--idea/--seconds: declared, both work."""
        argv = workflow_argv() + ["--queue", "web", "--idea", "almiftah", "--seconds", "20"]
        args = render_once.build_parser().parse_args(argv)
        self.assertEqual(args.queue, "web")
        self.assertEqual(args.idea, "almiftah")
        self.assertEqual(args.seconds, 20)

    def test_every_flag_the_workflow_passes_is_declared(self):
        declared = {o for a in render_once.build_parser()._actions for o in a.option_strings}
        missing = sorted({f for f in re.findall(r"--[a-z][a-z-]*", " ".join(workflow_argv()))
                          if f not in declared})
        self.assertEqual(missing, [], "render.yml passes flags the runner does not declare")


if __name__ == "__main__":
    unittest.main()
