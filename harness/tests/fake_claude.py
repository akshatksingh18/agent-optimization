"""Stand-in for `claude -p ... --output-format stream-json` used by the harness tests.

FAKE_MODE selects behaviour:
  ok     commit a file and succeed
  ask    succeed without committing on the first call; commit when resumed
  never  never commit
  limit  report a usage limit
  crash  exit 1 with no output
"""
import json
import os
import subprocess
import sys
from pathlib import Path

mode = os.environ.get("FAKE_MODE", "ok")
resumed = "--resume" in sys.argv
with open(os.environ["FAKE_CALLS"], "a", encoding="utf-8") as f:
    f.write(json.dumps(sys.argv[1:]) + "\n")

if mode == "crash":
    sys.exit(1)


def emit(obj):
    print(json.dumps(obj))


emit({"type": "system", "subtype": "init"})
emit({"type": "assistant", "message": {"content": [
    {"type": "tool_use", "name": "Read", "input": {}},
    {"type": "tool_use", "name": "Skill", "input": {"skill": "demo:plan"}},
    {"type": "text", "text": "working"}]}})
if mode == "limit":
    emit({"type": "result", "subtype": "success", "is_error": True, "total_cost_usd": 0, "num_turns": 1,
          "result": "You've hit your session limit - resets 1pm"})
    sys.exit(1)
if mode == "ok" or (mode == "ask" and resumed):
    Path("out.txt").write_text("done\n", encoding="utf-8")
    subprocess.run(["git", "add", "out.txt"], check=True)
    subprocess.run(["git", "commit", "-q", "-m", "work"], check=True)
    text = "Done."
else:
    text = "Shall I proceed?"
emit({"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "Bash", "input": {"command": "x"}}]}})
emit({"type": "result", "subtype": "success", "is_error": False, "total_cost_usd": 0.25, "num_turns": 3, "result": text})
