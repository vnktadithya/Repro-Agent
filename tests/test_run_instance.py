import os
import shlex
import subprocess
import sys
from dataclasses import replace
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


# ---- run_instance: all the runs of one agent patch

WIDE_TEST = "from pkg import area\n\ndef test_w():\n    assert area(3, 2) == 6\n"   # fails until GOLD is applied
NEW_FILE, OLD_FILE, WIDE_FILE, WIDER_FILE = "tests/test_new.py", "tests/test_old.py", "tests/test_wide.py", "tests/test_wider.py"


def new_file(path, content):
    lines = content.splitlines()
    return "\n".join([f"diff --git a/{path} b/{path}", "new file mode 100644", "--- /dev/null", f"+++ b/{path}",
                      f"@@ -0,0 +1,{len(lines)} @@", *[f"+{line}" for line in lines], ""]).encode()


def append_to(path, content, added):
    old, new = content.splitlines(), added.splitlines()
    return "\n".join([f"diff --git a/{path} b/{path}", f"--- a/{path}", f"+++ b/{path}",
                      f"@@ -1,{len(old)} +1,{len(old) + len(new)} @@",
                      *[f" {line}" for line in old], *[f"+{line}" for line in new], ""]).encode()


def delete(path, content):
    lines = content.splitlines()
    return "\n".join([f"diff --git a/{path} b/{path}", "deleted file mode 100644", f"--- a/{path}", "+++ /dev/null",
                      f"@@ -1,{len(lines)} +0,0 @@", *[f"-{line}" for line in lines], ""]).encode()


def rename(old_path, new_path):
    return "\n".join([f"diff --git a/{old_path} b/{new_path}", "similarity index 100%",
                      f"rename from {old_path}", f"rename to {new_path}", ""]).encode()


# TEST adds test_bug in a new file. test_tall also fails until GOLD is applied.
TALL = "\ndef test_tall():\n    assert area(2, 5) == 10\n"
OLD_WITH_TALL = append_to(OLD_FILE, OLD_TEST, TALL)
WIDE_WITH_TALL = append_to(WIDE_FILE, WIDE_TEST, TALL)
WIDE_WITH_COMMENT = append_to(WIDE_FILE, WIDE_TEST, "# a comment\n")
OLD_WITH_ALWAYS_FAILING = append_to(OLD_FILE, OLD_TEST, "\ndef test_never():\n    assert False\n")
NOTES = new_file("notes.md", "some notes\n")
# pytest kills itself before the fix, and the test passes after it
KILLS_PYTEST = new_file(NEW_FILE, "import os\nfrom pkg import area\n\ndef test_bug():\n"
                                  "    if area(2, 3) != 6:\n        os.kill(os.getpid(), 9)\n")
WRONG_CONTEXT = append_to(OLD_FILE, "def test_not_in_the_file():\n    pass\n", TALL)
GOLD_WRONG_CONTEXT = GOLD.replace(b"-    return w * w", b"-    return w + w")

BUG_ID = f"{NEW_FILE}::test_bug"


class FakeSandbox:
    """Plain bash in place of the sandbox. Like a container, every run starts from a fresh copy of the repo."""

    def __init__(self, folder):
        self.folder = folder
        self.calls = []
        self.changes = []

    def change_result(self, stdin_bytes, files, **fields):
        """Change these RunResult fields in the run that gets this stdin and these test files."""
        self.changes.append((stdin_bytes, files, fields))

    def run(self, image, argv, limits, stdin_bytes=None):
        home = self.folder / f"run_{len(self.calls)}"
        repo = home / "repo"
        (repo / "tests").mkdir(parents=True)
        (repo / "pkg.py").write_text(SOURCE)
        (repo / OLD_FILE).write_text(OLD_TEST)
        (repo / WIDE_FILE).write_text(WIDE_TEST)

        pytest_line = next(line for line in argv[2].splitlines() if line.startswith("python -m pytest"))
        words = shlex.split(pytest_line)
        files = [word for word in words[words.index("no:cacheprovider") + 1:] if not word.startswith("--junitxml=")]
        self.calls.append({"image": image, "script": argv[2], "limits": limits, "stdin_bytes": stdin_bytes, "files": files})

        # HOME points at the run's own folder, so git config --global can't touch the real config.
        env = {**os.environ, "HOME": str(home), "PYTHONPATH": str(repo),
               "PATH": f"{Path(sys.executable).parent}{os.pathsep}{os.environ['PATH']}"}
        done = subprocess.run(argv, input=stdin_bytes or b"", stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                              env=env, cwd=repo)
        result = RunResult(image=image, limits=limits, container_name="c", exit_code=done.returncode,
                           timed_out=False, oom_killed=False, duration_s=0.1, output=done.stdout,
                           output_bytes_total=len(done.stdout), truncated=False)
        for changed_stdin, changed_files, fields in self.changes:
            if (stdin_bytes, files) == (changed_stdin, changed_files):
                result = replace(result, **fields)
        return result

    def calls_by_name(self, runs):
        """Find each stored run's call by its marker, so a run stored under the wrong name shows up."""
        by_name = {}
        for name, single_run in runs.items():
            [by_name[name]] = [call for call in self.calls if single_run.marker in call["script"]]
        return by_name


@pytest.fixture
def sandbox(tmp_path, monkeypatch):
    fake = FakeSandbox(tmp_path)
    monkeypatch.setattr(runspec, "_setup_lines", lambda name: [])   # every run already starts in its repo
    monkeypatch.setattr(runspec, "XML_PATH", "../r.xml")
    monkeypatch.setattr(run_instance, "run", fake.run)
    return fake


def run_patch(agent_patch, gold=GOLD):
    return run_instance.run_instance(REPO, IMAGE, agent_patch, gold, LIMITS)


def expected_stdin(agent_patch):
    return {"base_pre": None, "base_post": GOLD, "agent_pre": agent_patch, "agent_post": GOLD + agent_patch}


def labelled_reasons(instance):
    return {name: run.record.reason for name, run in instance.runs.items() if run.record.reason is not None}


@pytest.mark.parametrize("agent_patch, run_count, resolved, added_f2p", [
    pytest.param(TEST, 4, True, (BUG_ID,), id="new file that reproduces the bug"),
    pytest.param(WIDE_WITH_COMMENT, 4, False, (), id="only a comment in a file with a repaired test"),
    pytest.param(OLD_WITH_TALL + TEST, 6, True, (BUG_ID, f"{OLD_FILE}::test_tall"), id="old file and new file"),
    pytest.param(WIDE_WITH_TALL + TEST, 6, True, (BUG_ID, f"{WIDE_FILE}::test_tall", f"{WIDE_FILE}::test_w"),
                 id="file with a repaired test and new file"),
])
def test_graded_instance_gives_expected_verdict(sandbox, agent_patch, run_count, resolved, added_f2p):
    instance = run_patch(agent_patch)
    assert len(instance.runs) == len(sandbox.calls) == run_count
    assert instance.reason is None
    assert instance.verdict.resolved is resolved
    assert instance.verdict.added_f2p == added_f2p


def test_always_failing_test_is_counted_against_the_agent(sandbox):
    instance = run_patch(OLD_WITH_ALWAYS_FAILING)
    assert len(instance.runs) == len(sandbox.calls) == 4
    assert instance.reason is None
    assert instance.verdict.resolved is False
    assert f"{OLD_FILE}::test_never" in instance.verdict.added_f2f


@pytest.mark.parametrize("agent_patch, gold, run_count, reason, run_reasons", [
    pytest.param(new_file("t/my test.py", "x = 1\n"), GOLD, 0, "unreadable patch", {}, id="header can't be read"),
    pytest.param(NOTES, GOLD, 0, "no test files", {}, id="only markdown"),
    pytest.param(b"", GOLD, 0, "no test files", {}, id="empty patch"),
    pytest.param(WRONG_CONTEXT, GOLD, 4, "labelled run",
                 {"agent_pre": "test patch did not apply", "agent_post": "test patch did not apply"}, id="agent patch does not apply"),
    pytest.param(TEST, GOLD_WRONG_CONTEXT, 4, "labelled run",
                 {"base_post": "gold patch did not apply", "agent_post": "gold patch did not apply"}, id="gold patch does not apply"),
    pytest.param(delete(OLD_FILE, OLD_TEST) + TEST, GOLD, 6, "labelled run",
                 {"agent_pre": "target file not usable", "agent_post": "target file not usable"}, id="deleted file and new file"),
    pytest.param(KILLS_PYTEST, GOLD, 4, "labelled run",
                 {"agent_pre": "no summary line"}, id="test kills pytest before the fix"),
])
def test_instance_without_a_verdict_gives_the_reason(sandbox, agent_patch, gold, run_count, reason, run_reasons):
    instance = run_patch(agent_patch, gold)
    assert len(instance.runs) == len(sandbox.calls) == run_count
    assert labelled_reasons(instance) == run_reasons
    assert instance.reason == reason
    assert instance.verdict is None


def test_unreadable_patch_is_stored_as_none(sandbox):
    assert run_patch(new_file("t/my test.py", "x = 1\n")).patch is None


@pytest.mark.parametrize("agent_patch, targets", [
    pytest.param(NOTES, (), id="only markdown"),
    pytest.param(b"", (), id="empty patch"),
    pytest.param(WRONG_CONTEXT, (OLD_FILE,), id="agent patch does not apply"),
])
def test_patch_is_kept_without_a_verdict(sandbox, agent_patch, targets):
    instance = run_patch(agent_patch)
    assert instance.verdict is None
    assert instance.patch.targets == targets


def test_patch_is_kept_with_a_verdict(sandbox):
    instance = run_patch(OLD_WITH_TALL + TEST)
    assert instance.verdict is not None
    assert instance.patch.targets == (OLD_FILE, NEW_FILE)
    assert instance.patch.existing == (OLD_FILE,)


KILLS = [
    pytest.param({"timed_out": True}, "timeout", id="timeout"),
    pytest.param({"oom_killed": True, "exit_code": 0}, "memory kill", id="memory kill"),
]


@pytest.mark.parametrize("fields, run_reason", KILLS)
@pytest.mark.parametrize("name", ["base_pre", "base_post", "agent_pre", "agent_post"])
def test_any_killed_run_means_no_verdict(sandbox, name, fields, run_reason):
    sandbox.change_result(expected_stdin(TEST)[name], [NEW_FILE], **fields)
    instance = run_patch(TEST)
    assert len(instance.runs) == len(sandbox.calls) == 4
    assert labelled_reasons(instance) == {name: run_reason}
    assert instance.reason == "labelled run"
    assert instance.verdict is None


@pytest.mark.parametrize("fields, run_reason", KILLS)
@pytest.mark.parametrize("name, stdin_bytes", [("base2_pre", None), ("base2_post", GOLD)])
def test_killed_second_base_run_keeps_the_verdict(sandbox, name, stdin_bytes, fields, run_reason):
    sandbox.change_result(stdin_bytes, [OLD_FILE], **fields)
    instance = run_patch(OLD_WITH_TALL + TEST)
    assert len(instance.runs) == len(sandbox.calls) == 6
    assert labelled_reasons(instance) == {name: run_reason}
    assert instance.reason is None
    assert instance.verdict.resolved is True


def test_container_that_never_starts_means_no_verdict(sandbox):
    sandbox.change_result(GOLD + TEST, [NEW_FILE], exit_code=None, oom_killed=None, output=b"", output_bytes_total=0)
    instance = run_patch(TEST)
    assert len(instance.runs) == len(sandbox.calls) == 4
    assert labelled_reasons(instance) == {"agent_post": "never started"}
    assert instance.reason == "labelled run"
    assert instance.verdict is None


def test_each_run_gets_its_own_patches(sandbox):
    calls = sandbox.calls_by_name(run_patch(TEST).runs)
    assert {name: call["stdin_bytes"] for name, call in calls.items()} == expected_stdin(TEST)


def test_second_base_runs_get_no_agent_patch_and_only_existing_files(sandbox):
    agent_patch = OLD_WITH_TALL + TEST
    calls = sandbox.calls_by_name(run_patch(agent_patch).runs)
    both = [OLD_FILE, NEW_FILE]
    assert {name: call["stdin_bytes"] for name, call in calls.items()} == {
        **expected_stdin(agent_patch), "base2_pre": None, "base2_post": GOLD}
    assert {name: call["files"] for name, call in calls.items()} == {
        "base_pre": both, "base_post": both, "agent_pre": both, "agent_post": both,
        "base2_pre": [OLD_FILE], "base2_post": [OLD_FILE]}
    assert all(call["image"] == IMAGE and call["limits"] == LIMITS for call in calls.values())


def test_second_base_runs_do_not_get_a_renamed_file(sandbox):
    calls = sandbox.calls_by_name(run_patch(OLD_WITH_TALL + rename(WIDE_FILE, WIDER_FILE)).runs)
    both = [OLD_FILE, WIDER_FILE]
    assert {name: call["files"] for name, call in calls.items()} == {
        "base_pre": both, "base_post": both, "agent_pre": both, "agent_post": both,
        "base2_pre": [OLD_FILE], "base2_post": [OLD_FILE]}


def test_file_that_is_not_a_target_stays_in_the_patch(sandbox):
    agent_patch = TEST + NOTES
    calls = sandbox.calls_by_name(run_patch(agent_patch).runs)
    assert {name: call["files"] for name, call in calls.items()} == {
        "base_pre": [NEW_FILE], "base_post": [NEW_FILE], "agent_pre": [NEW_FILE], "agent_post": [NEW_FILE]}
    assert {name: call["stdin_bytes"] for name, call in calls.items()} == expected_stdin(agent_patch)


@pytest.mark.parametrize("agent_patch, counts", [
    pytest.param(WIDE_WITH_TALL, {"base_pre": {"failed": 1}, "base_post": {"passed": 1},
                                  "agent_pre": {"failed": 2}, "agent_post": {"passed": 2}}, id="four runs"),
    pytest.param(WIDE_WITH_TALL + TEST, {"base_pre": {}, "base_post": {},
                                         "agent_pre": {"failed": 3}, "agent_post": {"passed": 3},
                                         "base2_pre": {"failed": 1}, "base2_post": {"passed": 1}}, id="six runs"),
])
def test_each_result_is_stored_under_its_name(sandbox, agent_patch, counts):
    runs = run_patch(agent_patch).runs
    assert {name: run.record.report.counts for name, run in runs.items()} == counts
