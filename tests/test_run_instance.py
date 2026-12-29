import os
import subprocess
import sys
from pathlib import Path

import pytest

from repro_agent import run_instance, runspec
from repro_agent.run_instance import run_once
from repro_agent.sandbox import Limits, RunResult

REPO = "marshmallow-code/marshmallow"
IMAGE = "img"
LIMITS = Limits(memory_bytes=2**30, pids=64, cpus=1.0, timeout_s=60.0, output_cap_bytes=2**20)
SOURCE = "def area(w, h):\n    return w * w\n"
OLD_TEST = "from pkg import area\n\ndef test_square():\n    assert area(2, 2) == 4\n"

# The "é" in both patches makes the length in bytes differ from the length in characters.
GOLD = """\
diff --git a/pkg.py b/pkg.py
--- a/pkg.py
+++ b/pkg.py
@@ -1,2 +1,2 @@
 def area(w, h):
-    return w * w
+    return w * h  # é
""".encode()

TEST = """\
diff --git a/tests/test_new.py b/tests/test_new.py
new file mode 100644
--- /dev/null
+++ b/tests/test_new.py
@@ -0,0 +1,4 @@
+from pkg import area
+
+def test_bug():  # é
+    assert area(2, 3) == 6
""".encode()

NEW = ["tests/test_new.py"]
OLD = ["tests/test_old.py"]


@pytest.fixture
def sandbox_calls(tmp_path, monkeypatch):
    """Replace the sandbox with plain bash on a small repo, and return the list of calls made to it."""
    repo = tmp_path / "repo"
    (repo / "tests").mkdir(parents=True)
    (repo / "pkg.py").write_text(SOURCE)
    (repo / "tests" / "test_old.py").write_text(OLD_TEST)
    monkeypatch.setattr(runspec, "_setup_lines", lambda name: [f"cd {repo} || exit 11"])
    monkeypatch.setattr(runspec, "XML_PATH", str(tmp_path / "r.xml"))
    # HOME points at tmp_path, so git config --global can't touch the real config.
    env = {**os.environ, "HOME": str(tmp_path), "PYTHONPATH": str(repo),
           "PATH": f"{Path(sys.executable).parent}{os.pathsep}{os.environ['PATH']}"}
    calls = []

    def _run(image, argv, limits, stdin_bytes=None):
        calls.append({"image": image, "argv": argv, "limits": limits, "stdin_bytes": stdin_bytes})
        result = subprocess.run(argv, input=stdin_bytes or b"",
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env)
        return RunResult(image=image, limits=limits, container_name="c", exit_code=result.returncode,
                         timed_out=False, oom_killed=False, duration_s=0.1, output=result.stdout,
                         output_bytes_total=len(result.stdout), truncated=False)

    monkeypatch.setattr(run_instance, "run", _run)
    return calls


@pytest.mark.parametrize("targets, gold, test, exit_code, graded, counts", [
    pytest.param(NEW, None, TEST, 1, True, {"failed": 1}, id="agent run, before the fix"),
    pytest.param(NEW, GOLD, TEST, 0, True, {"passed": 1}, id="agent run, after the fix"),
    pytest.param(NEW, None, None, 4, True, {}, id="base run, before the fix"),
    pytest.param(NEW, GOLD, None, 4, True, {}, id="base run, after the fix"),
    pytest.param(OLD, None, None, 0, True, {"passed": 1}, id="second base run, before the fix"),
    pytest.param(["tests/nope.py"], None, TEST, 4, False, None, id="agent's file missing"),
    pytest.param(NEW, None, b"not a patch\n", 15, False, None, id="broken test patch"),
])
def test_run_gives_expected_record(sandbox_calls, targets, gold, test, exit_code, graded, counts):
    single_run = run_once(REPO, IMAGE, targets, gold, test, LIMITS)
    assert single_run.result.exit_code == exit_code
    assert single_run.record.graded is graded
    if counts is None:
        assert single_run.record.report is None
    else:
        assert single_run.record.report.counts == counts

    [call] = sandbox_calls
    assert call["image"] == IMAGE
    assert call["limits"] == LIMITS
    assert single_run.marker in call["argv"][2]


def test_run_without_patches_passes_no_stdin(sandbox_calls):
    run_once(REPO, IMAGE, OLD, None, None, LIMITS)
    [call] = sandbox_calls
    assert call["stdin_bytes"] is None


def test_every_run_gets_a_new_marker(sandbox_calls):
    first = run_once(REPO, IMAGE, OLD, None, None, LIMITS)
    second = run_once(REPO, IMAGE, OLD, None, None, LIMITS)
    assert first.marker != second.marker
