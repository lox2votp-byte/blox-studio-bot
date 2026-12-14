#!/usr/bin/env python3
"""Generate the render workflow's inputs block from the bot's own dispatch payload.

The bot sends a dict of inputs to workflow_dispatch (bot/remote.py, `start`). The
workflow declares which inputs it accepts. GitHub rejects a dispatch with 422
"Unexpected inputs provided: [...]" when the bot sends a key the workflow does not
declare, and a run then never happens.

So the declared inputs are derived, not remembered:
  * every key in the bot's payload dict, and
  * every `inputs.<name>` the workflow itself references (run-name, steps),
are declared. Nothing else is.

Usage:
  python scripts/gen_render_workflow.py            # rewrite the inputs block
  python scripts/gen_render_workflow.py --check    # exit 1 if it is out of date
"""
import argparse
import ast
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
REMOTE = ROOT / "bot" / "remote.py"
WORKFLOW = ROOT / ".github" / "workflows" / "render.yml"

# description, default, required. A key with no entry still gets declared; its
# description is generated from where it came from, so a new key can never be
# silently dropped.
SPEC = {
    "mode": ("stills (review shots) or film (the whole film)", "film", True),
    "job_id": ("job id in the bot's queue", None, True),
    "project_url": ("HTTPS url of the project tarball, served by the app", "", False),
    "file_id": ("Telegram file_id of the project tarball (fallback)", None, False),
    "chat_id": ("chat to send the result to", None, True),
    "note_id": ("message to keep updated with progress (0 = none)", "0", False),
    "times": ("stills only: comma separated times in seconds", "", False),
    "fps": ("frames per second to render", "60", False),
    "queue": ("whose job this is: bot or web (also the run name)", "bot", False),
    "run_name": ("the run's name: job-<id>-<queue>, so a dispatch finds its own run", "", False),
    "preview": ("stills only: show the shots, no approval, no job state", "false", False),
    "site": ("a film started on the site: deliver by PUT to the app, never to a chat", "false", False),
    "shots": ("preview: how many shots to show", "0", False),
    "idea": ("only when the project carries no job.json: the idea slug", "", False),
    "seconds": ("only when the project carries no job.json: the duration", "0", False),
}


def payload_keys():
    """The keys of the dict bot/remote.py hands to dispatch(), in order."""
    tree = ast.parse(REMOTE.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == "start":
            for stmt in ast.walk(node):
                if isinstance(stmt, ast.Assign) and any(
                    isinstance(t, ast.Name) and t.id == "inputs" for t in stmt.targets
                ):
                    if isinstance(stmt.value, ast.Dict):
                        keys = []
                        for k in stmt.value.keys:
                            if isinstance(k, ast.Constant) and isinstance(k.value, str):
                                keys.append(k.value)
                        if keys:
                            return keys
    raise SystemExit("could not find the dispatch payload dict in %s" % REMOTE)


def referenced_keys(text):
    """Every inputs.<name> the workflow references, in first-appearance order."""
    seen = []
    for name in re.findall(r"inputs\.([A-Za-z_][A-Za-z0-9_]*)", text):
        if name not in seen:
            seen.append(name)
    return seen


def wanted_keys(text):
    keys = list(payload_keys())
    for name in referenced_keys(text):
        if name not in keys:
            keys.append(name)
    return keys


def block_for(keys, payload):
    lines = ["    inputs:"]
    for name in keys:
        desc, default, required = SPEC.get(name, (None, "", False))
        if desc is None:
            desc = ("sent by the bot" if name in payload
                    else "referenced by this workflow")
        lines.append("      %s:" % name)
        lines.append('        description: "%s"' % desc.replace('"', '\\"'))
        lines.append("        required: %s" % ("true" if required else "false"))
        if default is not None:
            lines.append('        default: "%s"' % default)
    return "\n".join(lines) + "\n"


def splice(text, block):
    """Replace the existing inputs block, keep every other line as it was."""
    lines = text.splitlines(keepends=True)
    try:
        start = next(i for i, ln in enumerate(lines) if ln.strip() == "inputs:")
    except StopIteration:
        raise SystemExit("no `inputs:` block in %s" % WORKFLOW)
    end = start + 1
    while end < len(lines):
        ln = lines[end]
        if ln.strip() and not ln.startswith("      "):
            break
        end += 1
    while end > start + 1 and not lines[end - 1].strip():
        end -= 1
    rest = "".join(lines[end:]).lstrip("\n")
    return "".join(lines[:start]) + block + "\n" + rest


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true",
                    help="only report whether the workflow matches the payload")
    args = ap.parse_args()

    text = WORKFLOW.read_text(encoding="utf-8")
    payload = payload_keys()
    keys = wanted_keys(text)
    new = splice(text, block_for(keys, payload))

    declared = re.findall(r"^      ([A-Za-z_][A-Za-z0-9_]*):$", text, re.M)
    missing = [k for k in payload if k not in declared]
    extra = [k for k in declared if k not in keys]

    if args.check:
        ok = new == text and not missing and not extra
        print("payload keys: %s" % ", ".join(payload))
        print("declared:     %s" % ", ".join(declared))
        if missing:
            print("MISSING from the workflow (a dispatch would 422): %s" % ", ".join(missing))
        if extra:
            print("declared but unused: %s" % ", ".join(extra))
        print("in sync" if ok else "OUT OF DATE - run without --check")
        return 0 if ok else 1

    if new != text:
        WORKFLOW.write_text(new, encoding="utf-8")
        print("rewrote %s" % WORKFLOW.relative_to(ROOT))
    else:
        print("%s already matches the payload" % WORKFLOW.relative_to(ROOT))
    print("declared inputs (%d): %s" % (len(keys), ", ".join(keys)))
    if missing:
        print("note: these payload keys were missing before: %s" % ", ".join(missing))
    return 0


if __name__ == "__main__":
    sys.exit(main())
