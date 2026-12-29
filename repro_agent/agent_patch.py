from dataclasses import dataclass
from repro_agent.runspec import diff_header_pattern

# The same endings as SWT-bench, where "csv" has no dot.
NON_TEST_ENDINGS = (".json", ".png", "csv", ".txt", ".md", ".jpg", ".jpeg", ".pkl", ".yml", ".yaml", ".toml")


@dataclass(frozen=True)
class AgentPatch:
    targets: tuple[str, ...]
    existing: tuple[str, ...]
    flags: tuple[str, ...]

    @property
    def needs_second_base(self) -> bool:
        """True when the patch mixes files the base run has with files it doesn't have (new or renamed).

        pytest runs nothing if one of its files is missing, so the existing files need a run of their own.
        """
        return 0 < len(self.existing) < len(self.targets)


def read_agent_patch(patch: bytes) -> AgentPatch:
    files = []
    # Only \n ends a line in a diff. str.splitlines() also splits on characters such as \f,
    # so a line of file content could be read as a header.
    for line in patch.split(b"\n"):
        if line.startswith(b"diff --git"):
            items = diff_header_pattern.match(line.decode("utf-8"))   # UnicodeDecodeError is a ValueError
            if items is None:
                raise ValueError(f"The line {line!r} didn't match the expected diff header format.")
            files.append({"name": items.group(2), "new": False, "renamed": False, "deleted": False})

        elif line.startswith((b"new file mode", b"rename to", b"deleted file mode")):
            if not files:
                raise ValueError(f"{line!r} appeared before any diff header.")
            if line.startswith(b"new file mode"):
                files[-1]["new"] = True
            elif line.startswith(b"rename to"):
                files[-1]["renamed"] = True
            else:
                files[-1]["deleted"] = True

    files = [file for file in files if not file["name"].endswith(NON_TEST_ENDINGS)]

    flags = []
    if any(file["renamed"] for file in files):
        flags.append("renamed_file")
    if any(file["deleted"] for file in files):
        flags.append("deleted_file")

    return AgentPatch(targets=tuple(file["name"] for file in files),
                      existing=tuple(file["name"] for file in files if not file["new"] and not file["renamed"]),
                      flags=tuple(flags))
