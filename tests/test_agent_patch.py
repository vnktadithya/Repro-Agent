import pytest
from repro_agent.agent_patch import read_agent_patch


def edit(path):
    return f"""\
diff --git a/{path} b/{path}
index 1111111..2222222 100644
--- a/{path}
+++ b/{path}
@@ -1 +1 @@
-old
+new
""".encode()


def add(path):
    return f"""\
diff --git a/{path} b/{path}
new file mode 100644
index 0000000..3333333
--- /dev/null
+++ b/{path}
@@ -0,0 +1 @@
+new
""".encode()


def delete(path):
    return f"""\
diff --git a/{path} b/{path}
deleted file mode 100644
index 1111111..0000000
--- a/{path}
+++ /dev/null
@@ -1 +0,0 @@
-old
""".encode()


def rename(old_path, new_path):
    return f"""\
diff --git a/{old_path} b/{new_path}
similarity index 100%
rename from {old_path}
rename to {new_path}
""".encode()


NEW = "t/test_new.py"
OLD = "t/test_old.py"
OLDER = "t/test_older.py"
OTHER = "t/test_other.py"

# (id, patch, targets, existing, flags, needs_second_base)
VALID = [
    ("new_file", add(NEW), (NEW,), (), (), False),
    ("edited_file", edit(OLD), (OLD,), (OLD,), (), False),
    ("edited_and_new", edit(OLD) + add(NEW), (OLD, NEW), (OLD,), (), True),
    ("renamed", rename(OLD, OLDER), (OLDER,), (), ("renamed_file",), False),
    ("edited_and_renamed", edit(OTHER) + rename(OLD, OLDER), (OTHER, OLDER), (OTHER,), ("renamed_file",), True),
    ("deleted", delete(OLD), (OLD,), (OLD,), ("deleted_file",), False),
    ("deleted_and_new", delete(OLD) + add(NEW), (OLD, NEW), (OLD,), ("deleted_file",), True),
    ("new_and_markdown", add(NEW) + add("notes.md"), (NEW,), (), (), False),
    ("edited_test_and_source", edit(OLD) + edit("pkg.py"), (OLD, "pkg.py"), (OLD, "pkg.py"), (), False),
    ("only_json", add("data.json"), (), (), (), False),
    ("new_and_shell_script", add(NEW) + add("script.sh"), (NEW, "script.sh"), (), (), False),
]

# "datacsv" is dropped too: the ending is "csv", without a dot.
DROPPED = ["a.json", "a.png", "a.csv", "datacsv", "a.txt", "a.md", "a.jpg", "a.jpeg", "a.pkl", "a.yml", "a.yaml", "a.toml"]


@pytest.mark.parametrize("case_id, patch, targets, existing, flags, needs_second_base", VALID, ids=[c[0] for c in VALID])
def test_patch_gives_expected_fields(case_id, patch, targets, existing, flags, needs_second_base):
    agent_patch = read_agent_patch(patch)
    assert agent_patch.targets == targets
    assert agent_patch.existing == existing
    assert agent_patch.flags == flags
    assert agent_patch.needs_second_base is needs_second_base


@pytest.mark.parametrize("path", DROPPED)
def test_non_test_endings_are_dropped(path):
    assert read_agent_patch(add(path)).targets == ()


def test_unreadable_header_raises():
    with pytest.raises(ValueError):
        read_agent_patch(edit("t/my test.py"))
