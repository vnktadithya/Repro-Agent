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

diff_header_pattern = re.compile(r"^diff --git a/(\S+) b/(\S+)$")

def env_check_targets(test_patch: str) -> list[str]:
    lines = test_patch.splitlines()

    patch_test_files = []
    for line in lines:
        if line.startswith("diff --git"):
            items = diff_header_pattern.match(line)
            if items is None:   # check if the "diff --git" line matches the expected format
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
    
    raise ValueError("The patch contains no test files.") # the patch contains no test files


def build_env_check(repo: str, targets: list[str]) -> str:

    if repo not in IMPORT_NAMES:
        raise ValueError(f"repo {repo!r} unknown")
    if not targets:
        raise ValueError("no targets, empty targets lets pytest to run the entire test suite")
    if any(target.startswith('-') for target in targets):
        raise ValueError("pytest reads files starting with '-' as an option")

    import_name = IMPORT_NAMES[repo]
    files = " ".join(shlex.quote(t) for t in targets)

    commands = ["source /opt/miniconda3/bin/activate || exit 10",
                "conda activate testbed || exit 10",
                "cd /testbed || exit 11",
                f'v=$(python -c "import {import_name}; print({import_name}.__file__)") || exit 12',
                'echo "import guard: $v"',
                'case "$v" in /testbed/*) ;; *) echo "The imported module path is outside the /testbed/ folder: $v"; exit 13 ;; esac',
                f'python -m pytest --no-header -rA -p no:cacheprovider {files}'
                ]

    return "\n".join(commands)


