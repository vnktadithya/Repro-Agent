import re
import posixpath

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
            except IndexError:     # check if 'new file mode' line occurs at line 1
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
