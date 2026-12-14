import pytest
from repro_agent.runspec import env_check_targets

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

@pytest.mark.parametrize("ID, case, valid_list", VALID)
def test_valid_runsepc_cases(ID, case, valid_list):
    output = env_check_targets(case)
    assert output == valid_list

@pytest.mark.parametrize("ID, case", INVALID)
def test_invalid_runspec_cases_raises(ID, case):
    with pytest.raises(ValueError):
        env_check_targets(case)
    