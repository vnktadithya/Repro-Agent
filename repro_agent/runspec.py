import re
import posixpath
import shlex

IMPORT_NAMES = {
    "marshmallow-code/marshmallow": "marshmallow",
    "pvlib/pvlib-python": "pvlib",
    "pydicom/pydicom": "pydicom",
    "pylint-dev/astroid": "astroid",
    "pyvista/pyvista": "pyvista",
    "sqlfluff/sqlfluff": "sqlfluff"
}

EXIT_CODES = {
    10: "activation failed",
    11: "cd /testbed failed",
    12: "import failed",
    13: "imported from outside /testbed/"
}

PATCH_EXIT_CODES = {
    14: "gold patch did not apply",
    15: "test patch did not apply"
}

XML_PATH = "/tmp/r.xml"

diff_header_pattern = re.compile(r"^diff --git a/(\S+) b/(\S+)$")

def env_check_targets(test_patch: str) -> list[str]:
    lines = test_patch.splitlines()

    patch_test_files = []
    for line in lines:
        if line.startswith("diff --git"):
            items = diff_header_pattern.match(line)
            if items is None:
                raise ValueError(f"The line {line!r} didn't match the expected diff header format.")
            
            file = {'file_name': items.group(1), 'new': False}
            patch_test_files.append(file)

        elif line.startswith("new file mode"):
            try:
                patch_test_files[-1]["new"] = True
            except IndexError:
                raise ValueError("a 'new file mode' appeared before any diff header.")

    test_files = []
    new_file_folders = []
    for file in patch_test_files:
        file_name = file['file_name']
        is_new = file['new']

        if file_name.endswith(".py"):
            if not is_new:
                    test_files.append(file_name)
            else:
                dir_name = posixpath.dirname(file_name)
                if dir_name == "":
                    dir_name = "."
                new_file_folders.append(dir_name)

    if test_files:
        return list(dict.fromkeys(test_files))
    elif new_file_folders:
        return list(dict.fromkeys(new_file_folders))
    
    raise ValueError("The patch contains no test files.")


def _setup_lines(repo: str) -> list[str]:
    """Activate the environment, enter /testbed and check that the package is imported from there."""
    if repo not in IMPORT_NAMES:
        raise ValueError(f"repo {repo!r} unknown")
    import_name = IMPORT_NAMES[repo]

    return ["source /opt/miniconda3/bin/activate || exit 10",
            "conda activate testbed || exit 10",
            "cd /testbed || exit 11",
            f'v=$(python -c "import {import_name}; print({import_name}.__file__)") || exit 12',
            'echo "import guard: $v"',
            'case "$v" in /testbed/*) ;; *) echo "The imported module path is outside the /testbed/ folder: $v"; exit 13 ;; esac']


def _pytest_line(targets: list[str]) -> str:
    if not targets:
        raise ValueError("no targets, empty targets lets pytest to run the entire test suite")
    if any(target.startswith('-') for target in targets):
        raise ValueError("pytest reads files starting with '-' as an option")

    files = " ".join(shlex.quote(t) for t in targets)
    return f"python -m pytest --no-header -rA -p no:cacheprovider {files}"


def build_env_check(repo: str, targets: list[str]) -> str:
    return "\n".join(_setup_lines(repo) + [_pytest_line(targets)])


def build_test_run(repo: str, targets: list[str], gold_size: int | None, test_size: int | None, marker: str) -> str:
    """The script for one run: apply the patches from stdin, run pytest, print the marker and the XML report.

    stdin holds the gold patch and then the test patch. Each size is that patch's
    length in bytes, or None if this run doesn't have it.
    """
    if not marker or marker.split() != [marker]:
        raise ValueError(f"marker must be one word, got {marker!r}")
    for name, size in (("gold_size", gold_size), ("test_size", test_size)):
        if size is not None and size <= 0:
            raise ValueError(f"{name} must be None or > 0, got {size!r}")

    # The import guard is in the setup, so it runs before any patch: if the agent's
    # patch breaks the package, pytest reports it and it isn't taken for a broken image.
    lines = _setup_lines(repo)

    if gold_size is not None or test_size is not None:
        lines.append("git config --global --add safe.directory /testbed")
    if gold_size is not None:
        lines.append(f"head -c {gold_size} | git apply -v - || exit 14")
    if test_size is not None:
        lines.append(f"head -c {test_size} | git apply -v - || exit 15")

    lines += [f"{_pytest_line(targets)} --junitxml={XML_PATH}",
              "code=$?",
              f"printf '\\n%s\\n' {shlex.quote(marker)}",
              f"[ -f {XML_PATH} ] && cat {XML_PATH}",
              "exit $code"]
    return "\n".join(lines)
    