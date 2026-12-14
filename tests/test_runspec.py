import pytest
import shlex
import re
import subprocess
from repro_agent.runspec import env_check_targets, build_env_check, IMPORT_NAMES, EXIT_CODES

MODIFIED_1343 = """\
diff --git a/tests/test_marshalling.py b/tests/test_marshalling.py
index 1111111..2222222 100644
--- a/tests/test_marshalling.py
+++ b/tests/test_marshalling.py
@@ -1 +1 @@
-old
+new
"""

NEW_ONLY_901 = """\
diff --git a/pydicom/tests/test_config.py b/pydicom/tests/test_config.py
new file mode 100644
index 0000000..3333333
--- /dev/null
+++ b/pydicom/tests/test_config.py
@@ -0,0 +1 @@
+def test_x(): pass
"""

NEW_AND_RENAME_1733 = """\
diff --git a/test/rules/std_L003_L036_L039_combo_test.py b/test/rules/std_L003_L036_L039_combo_test.py
new file mode 100644
index 0000000..4444444
--- /dev/null
+++ b/test/rules/std_L003_L036_L039_combo_test.py
@@ -0,0 +1 @@
+def test_y(): pass
diff --git a/test/rules/std_L016_L36_combo.py b/test/rules/std_L016_L36_combo_test.py
similarity index 100%
rename from test/rules/std_L016_L36_combo.py
rename to test/rules/std_L016_L36_combo_test.py
"""

PY_AND_YML = """\
diff --git a/t/fixtures/case.yml b/t/fixtures/case.yml
index 1111111..2222222 100644
--- a/t/fixtures/case.yml
+++ b/t/fixtures/case.yml
@@ -1 +1 @@
-a: 1
+a: 2
diff --git a/t/test_a.py b/t/test_a.py
index 1111111..2222222 100644
--- a/t/test_a.py
+++ b/t/test_a.py
@@ -1 +1 @@
-old
+new
"""

CONTENT_LOOKS_LIKE_HEADER = """\
diff --git a/t/test_a.py b/t/test_a.py
index 1111111..2222222 100644
--- a/t/test_a.py
+++ b/t/test_a.py
@@ -1 +1,2 @@
-old
+new file mode 100644
+diff --git a/t/test_fake.py b/t/test_fake.py
"""

NEW_AT_ROOT = """\
diff --git a/test_root.py b/test_root.py
new file mode 100644
index 0000000..5555555
--- /dev/null
+++ b/test_root.py
@@ -0,0 +1 @@
+def test_z(): pass
"""

TWO_NEW_SAME_DIR = """\
diff --git a/t/test_b.py b/t/test_b.py
new file mode 100644
--- /dev/null
+++ b/t/test_b.py
@@ -0,0 +1 @@
+x = 1
diff --git a/t/test_c.py b/t/test_c.py
new file mode 100644
--- /dev/null
+++ b/t/test_c.py
@@ -0,0 +1 @@
+x = 2
"""

DELETED = """\
diff --git a/t/test_old.py b/t/test_old.py
deleted file mode 100644
index 1111111..0000000
--- a/t/test_old.py
+++ /dev/null
@@ -1 +0,0 @@
-def test_old(): pass
"""

ONLY_YML = PY_AND_YML.split("diff --git a/t/test_a.py")[0]

PATH_WITH_SPACE = """\
diff --git a/t/my test.py b/t/my test.py
index 1111111..2222222 100644
"""

NEW_YML_ONLY = """\
diff --git a/t/fixtures/new_case.yml b/t/fixtures/new_case.yml
new file mode 100644
--- /dev/null
+++ b/t/fixtures/new_case.yml
@@ -0,0 +1 @@
+a: 1
"""

VALID = [
    ("modified_1343", MODIFIED_1343, ["tests/test_marshalling.py"]),
    ("new_only_901", NEW_ONLY_901, ["pydicom/tests"]),
    ("new_and_rename_1733", NEW_AND_RENAME_1733, ["test/rules/std_L016_L36_combo.py"]),
    ("py_and_yml", PY_AND_YML, ["t/test_a.py"]),
    ("content_looks_like_header", CONTENT_LOOKS_LIKE_HEADER, ["t/test_a.py"]),
    ("new_at_root", NEW_AT_ROOT, ["."]),
    ("two_new_same_dir", TWO_NEW_SAME_DIR, ["t"]),
    ("deleted", DELETED, ["t/test_old.py"]),
]

INVALID = [
    ("empty", ""),
    ("only_yml", ONLY_YML),
    ("path_with_space", PATH_WITH_SPACE),
    ("new_yml_only", NEW_YML_ONLY)
]

VALID_ENV_CHECK_INPUTS = [
    ("marshmallow-code/marshmallow", ["tests/test_marshalling.py"]),
    ("pydicom/pydicom", ["pydicom/tests"]),
    ("sqlfluff/sqlfluff", ["test/rules/std_L016_L36_combo.py"]),
    ("pvlib/pvlib-python", ["tests/test x.py"]),
]

INVALID_ENV_CHECK_INPUTS = [
    ("psf/requests", ["tests/test_a.py"]),
    ("pydicom/pydicom", []),
    ("pydicom/pydicom", ["-k"])
]

GUARD_PATHS = [
    ("/testbed/src/marshmallow/__init__.py", 0),
    ("/opt/miniconda3/envs/testbed/lib/python3.9/site-packages/marshmallow/__init__.py", 13),
    ("/x/testbed/", 13),
]

@pytest.mark.parametrize("ID, case, valid_list", VALID)
def test_valid_runspec_cases(ID, case, valid_list):
    output = env_check_targets(case)
    assert output == valid_list

@pytest.mark.parametrize("ID, case", INVALID)
def test_invalid_runspec_cases_raises(ID, case):
    with pytest.raises(ValueError):
        env_check_targets(case)
    
@pytest.mark.parametrize("repo, targets", VALID_ENV_CHECK_INPUTS)
def test_activation_before_python_and_guard_before_pytest(repo, targets):
    script = build_env_check(repo, targets)
    lines = script.splitlines()
    activation_line = next(i for i, l in enumerate(lines) if "conda activate" in l)
    python_line = next(i for i, l in enumerate(lines) if "python" in l)
    guard_line = next(i for i, l in enumerate(lines) if "guard" in l)
    pytest_line = next(i for i, l in enumerate(lines) if "pytest" in l)
    assert activation_line < python_line
    assert guard_line < pytest_line

@pytest.mark.parametrize("repo, import_name", IMPORT_NAMES.items())
def test_guard_imports_the_repo_import_name(repo, import_name):
    targets = ["tests/test_marshalling.py"]
    script = build_env_check(repo, targets)
    assert f'import {import_name}; print({import_name}.__file__)' in script

@pytest.mark.parametrize("repo, targets", VALID_ENV_CHECK_INPUTS)
def test_last_line_is_pytest_with_quoted_targets(repo, targets):
    script = build_env_check(repo, targets)
    last_line = script.splitlines()[-1]
    files = " ".join(shlex.quote(t) for t in targets)
    assert last_line.startswith("python -m pytest")
    assert last_line.endswith(files)

def test_targets_exist_inside_quotes():
    repo = "pvlib/pvlib-python"
    targets = ["tests/test x.py"]
    expected_target = "'tests/test x.py'"
    script = build_env_check(repo, targets)
    assert expected_target in script

@pytest.mark.parametrize("repo, targets", VALID_ENV_CHECK_INPUTS)
def test_exit_codes_match_EXIT_CODES(repo, targets):
    script = build_env_check(repo, targets)
    exit_codes = re.findall(r"exit (\d+)", script)
    exit_codes = set(int(code) for code in exit_codes)
    assert exit_codes == set(EXIT_CODES.keys())
    assert all(6 <= c <= 124 for c in exit_codes)

@pytest.mark.parametrize("repo, targets", VALID_ENV_CHECK_INPUTS)
def test_script_passes_bash_syntax_check(repo, targets):
    script = build_env_check(repo, targets)
    run = subprocess.run(["bash", "-n", "-c", script], capture_output=True, text=True)
    assert (run.returncode, run.stderr) == (0, "")

@pytest.mark.parametrize("repo, targets", INVALID_ENV_CHECK_INPUTS)
def test_invalid_inputs_raise(repo, targets):
    with pytest.raises(ValueError):
        build_env_check(repo, targets)

@pytest.mark.parametrize("path, exit_code", GUARD_PATHS)
def test_guard_accepts_only_paths_under_testbed(path, exit_code):
    script = build_env_check("marshmallow-code/marshmallow", ["tests/test_marshalling.py"])
    lines = script.splitlines()
    case_line = next(line for line in lines if line.startswith("case "))
    run = subprocess.run(["bash", "-c", f'v="$1"\n{case_line}', "_", path], capture_output=True)
    assert run.returncode == exit_code
    
