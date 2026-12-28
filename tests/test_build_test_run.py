import os
import subprocess
import sys
from pathlib import Path

import pytest

from repro_agent import runspec
from repro_agent.runspec import EXIT_CODES, PATCH_EXIT_CODES, build_test_run

REPO = "marshmallow-code/marshmallow"
MARKER = "marker-1a2b3c"
SOURCE = "def area(w, h):\n    return w * w\n"
OLD_TEST = "from pkg import area\n\ndef test_square():\n    assert area(2, 2) == 4\n"

GOLD = b"""\
diff --git a/pkg.py b/pkg.py
--- a/pkg.py
+++ b/pkg.py
@@ -1,2 +1,2 @@
 def area(w, h):
-    return w * w
+    return w * h
"""

# The "é" makes the length in bytes differ from the length in characters.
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
def run_script(tmp_path, monkeypatch):
    """Run the built script on a small repo, with the image's setup replaced by a cd."""
    repo = tmp_path / "repo"
    (repo / "tests").mkdir(parents=True)
    (repo / "pkg.py").write_text(SOURCE)
    (repo / "tests" / "test_old.py").write_text(OLD_TEST)
    os.utime(repo / "pkg.py", (1, 1))
    monkeypatch.setattr(runspec, "_setup_lines", lambda name: [f"cd {repo} || exit 11"])
    monkeypatch.setattr(runspec, "XML_PATH", str(tmp_path / "r.xml"))
    # HOME points at tmp_path, so git config --global can't touch the real config.
    env = {**os.environ, "HOME": str(tmp_path), "PYTHONPATH": str(repo),
           "PATH": f"{Path(sys.executable).parent}{os.pathsep}{os.environ['PATH']}"}

    def _run(targets, gold=None, test=None):
        script = build_test_run(REPO, targets, len(gold) if gold else None, len(test) if test else None, MARKER)
        result = subprocess.run(["bash", "-c", script], input=(gold or b"") + (test or b""),
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env)
        return result.returncode, result.stdout.decode()

    return _run


@pytest.mark.parametrize("targets, gold, test, exit_code", [
    pytest.param(NEW, None, TEST, 1, id="agent run, before the fix"),
    pytest.param(NEW, GOLD, TEST, 0, id="agent run, after the fix"),
    pytest.param(NEW, None, None, 4, id="base run, the file doesn't exist"),
    pytest.param(OLD, GOLD, None, 0, id="base run, after the fix"),
])
def test_exit_code_survives_and_xml_follows_the_marker(run_script, targets, gold, test, exit_code):
    code, output = run_script(targets, gold, test)
    text, marker, xml = output.partition(f"\n{MARKER}\n")
    assert code == exit_code
    assert marker
    assert "<testsuite" not in text
    assert xml.startswith("<?xml")


@pytest.mark.parametrize("gold, test, exit_code", [
    pytest.param(b"not a patch\n", TEST, 14, id="gold patch"),
    pytest.param(GOLD, b"not a patch\n", 15, id="test patch"),
])
def test_patch_that_does_not_apply_stops_before_pytest(run_script, gold, test, exit_code):
    code, output = run_script(NEW, gold, test)
    assert code == exit_code
    assert exit_code in PATCH_EXIT_CODES
    assert MARKER not in output


def test_crash_without_a_report_keeps_the_exit_code(run_script):
    crash = TEST.replace(b"assert area(2, 3) == 6", b"__import__('os')._exit(7)")
    code, output = run_script(NEW, None, crash)
    assert code == 7
    assert output.endswith(f"\n{MARKER}\n")


def test_import_guard_runs_before_the_patches():
    script = build_test_run(REPO, NEW, 10, 20, MARKER)
    assert script.index("import guard") < script.index("git apply")


def test_exit_codes_do_not_overlap():
    assert not set(EXIT_CODES) & set(PATCH_EXIT_CODES)


@pytest.mark.parametrize("change", [
    pytest.param({"repo": "a/b"}, id="unknown repo"),
    pytest.param({"targets": []}, id="no targets"),
    pytest.param({"targets": ["-x"]}, id="target read as an option"),
    pytest.param({"gold_size": 0}, id="empty gold patch"),
    pytest.param({"test_size": -1}, id="negative size"),
    pytest.param({"marker": ""}, id="empty marker"),
    pytest.param({"marker": "a\nb"}, id="marker on two lines"),
])
def test_invalid_inputs_raise(change):
    args = {"repo": REPO, "targets": NEW, "gold_size": 10, "test_size": 20, "marker": MARKER, **change}
    with pytest.raises(ValueError):
        build_test_run(**args)
