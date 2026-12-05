# Reading, writing and hashing ID files, shared by every eval-set version.
#
# An ID file has one instance_id per line, sorted, with LF line endings and a
# trailing newline. Its hash is taken over normalized content, so the LF and
# the CRLF checkout of the same file hash the same.
from collections import Counter
from hashlib import sha256


def id_lines(text):
    """Split an ID file into lines, ignoring every \\r and one trailing newline."""
    lines = text.replace("\r", "").split("\n")
    if lines[-1] == "":
        lines.pop()
    return lines


def normalized_sha256(text):
    """sha256 of an ID file with \\r removed, lines joined by \\n, and one trailing \\n.

    git can check a file out with CRLF endings on Windows. This hash is the
    same for the LF and the CRLF copy, so a checkout cannot break the
    manifest check, while any change to an ID still does.
    """
    return sha256(("\n".join(id_lines(text)) + "\n").encode("utf-8")).hexdigest()


def read_ids(path):
    """Read one of our ID files: one ID per line, sorted, no duplicates, no blank lines."""
    ids = id_lines(path.read_bytes().decode("utf-8"))
    bad = [i for i in ids if not i or i != i.strip()]
    if bad:
        raise ValueError(f"{path.name}: blank lines or stray whitespace: {bad}")
    if ids != sorted(ids):
        raise ValueError(f"{path.name}: IDs are not sorted")
    duplicates = sorted(i for i, n in Counter(ids).items() if n > 1)
    if duplicates:
        raise ValueError(f"{path.name}: duplicate IDs: {duplicates}")
    return ids


def ids_text(ids):
    """The exact content of an ID file: sorted, LF endings, a trailing newline."""
    return "".join(f"{i}\n" for i in sorted(ids))
