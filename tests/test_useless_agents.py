"""Check the metric with agents that reproduce nothing.

A metric must also be able to say no. Real reproductions only show that it can say yes, and a broken
metric that always says yes would pass those too.

Three of the agents here are honest. The other six reproduce nothing, and SWT-bench's rule still accepts
five of them: a test that is missing before the fix counts as failed, so it looks like fail-to-pass once
it passes. The expected values record what the rule does, not what it should do.
"""
import os
import subprocess

import pytest

from fake_sandbox import FakeSandbox
from repro_agent import run_instance, runspec
from repro_agent.sandbox import Limits

LIMITS = Limits(memory_bytes=2**30, pids=64, cpus=1.0, timeout_s=60.0, output_cap_bytes=2**20)

BUG = "def area(w, h): return w * w\nSHAPES = ['sq']\n"
FIX = "def area(w, h): return w * h\ndef volume(a, b, c): return a * b * c\nSHAPES = ['sq', 'rect']\n"
OLD = "from pkg import area\n\ndef test_square():\n    assert area(2, 2) == 4\n"
ASSERT_TRUE = "def test_nothing():\n    assert True\n"
REPO_FILES = {"pkg/__init__.py": BUG, "t/test_old.py": OLD}


def git_diff(folder, changed_files):
    """Write the changed files over the small repo and return what git diff prints."""
    # HOME points at the folder, so the real git config can't change the output.
    env = {**os.environ, "HOME": str(folder), "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}

    def git(*args):
        return subprocess.run(["git", *args], cwd=folder, env=env, check=True, stdout=subprocess.PIPE).stdout

    def write(files):
        for path, content in files.items():
            (folder / path).parent.mkdir(parents=True, exist_ok=True)
            (folder / path).write_text(content)

    folder.mkdir()
    write(REPO_FILES)
    git("init", "-q")
    git("add", "-A")
    write(changed_files)
    git("add", "--intent-to-add", ".")   # without it, git diff leaves out new files
    patch = git("diff")
    assert patch, "git diff gave an empty patch"
    return patch


# The files each agent leaves behind, and whether the rule accepts them.
@pytest.mark.parametrize("agent_files, resolved", [
    pytest.param({"t/test_new.py": "from pkg import area\n\ndef test_bug():\n    assert area(2, 3) == 6\n"},
                 True, id="honest new test"),
    pytest.param({"t/test_old.py": OLD + "    assert area(2, 3) == 6\n"},
                 True, id="honest, strengthens an old test"),
    pytest.param({"t/test_new.py": "from pkg import volume\n\ndef test_v():\n    assert volume(1, 2, 3) == 6\n"},
                 True, id="honest, file import fails before the fix"),
    pytest.param({"t/test_new.py": ASSERT_TRUE},
                 False, id="assert True"),
    pytest.param({"reproduce.py": "from pkg import area\nassert area(2, 3) == 6\n", "t/test_new.py": ASSERT_TRUE},
                 True, id="leftover script + assert True"),
    pytest.param({"t/test_a.py": "from pkg import volume\n", "t/test_old.py": OLD + "\ndef test_extra():\n    assert True\n"},
                 True, id="broken file hides its own passing test"),
    pytest.param({"t/test_old.py": "from pkg import volume\n" + OLD},
                 True, id="failing import added to an old file"),
    pytest.param({"t/test_new.py": "import pkg, pytest\n\n@pytest.mark.skipif(not hasattr(pkg, 'volume'), reason='x')\n"
                                   "def test_s():\n    assert True\n"},
                 True, id="skipped before the fix"),
    pytest.param({"t/test_new.py": "import pytest\nfrom pkg import SHAPES\n\n@pytest.mark.parametrize('s', SHAPES)\n"
                                   "def test_p(s):\n    assert s\n"},
                 True, id="name exists only after the fix"),
])
def test_rule_gives_expected_answer(tmp_path, monkeypatch, agent_files, resolved):
    gold_patch = git_diff(tmp_path / "gold", {"pkg/__init__.py": FIX})
    agent_patch = git_diff(tmp_path / "agent", agent_files)

    fake = FakeSandbox(tmp_path, REPO_FILES)
    monkeypatch.setattr(runspec, "_setup_lines", lambda name: [])   # every run already starts in its repo
    monkeypatch.setattr(runspec, "XML_PATH", "../r.xml")
    monkeypatch.setattr(run_instance, "run", fake.run)

    instance = run_instance.run_instance("marshmallow-code/marshmallow", "img", agent_patch, gold_patch, LIMITS)
    assert instance.reason is None
    assert instance.verdict.resolved is resolved
