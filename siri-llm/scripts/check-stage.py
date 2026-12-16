"""Run from the clean publication job. Never execute content from the artifact."""
import re
import subprocess


def git(*args):
    return subprocess.check_output(["git", *args])


allowed = re.compile(rb"siri-llm/(dist/siri-astra\.js|upstream/(REVISION|LICENSE|NOTICE|package\.json|src/[\w.-]+\.mjs|licenses/[\w.-]+\.txt))")
for name in git("diff", "--cached", "--no-renames", "--name-only", "-z").split(b"\0")[:-1]:
    if not allowed.fullmatch(name):
        raise SystemExit("Unexpected path")
    item = git("ls-files", "-s", "--", name)
    if item and not item.startswith(b"100644 "):
        raise SystemExit("Unexpected file type")
if not re.fullmatch(rb"[0-9a-f]{40}\n", git("show", ":siri-llm/upstream/REVISION")):
    raise SystemExit("Invalid revision")
