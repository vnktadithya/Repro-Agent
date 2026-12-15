import re

SUMMARY_WORDS = ["passed", "failed", "skipped", "xfailed", "xpassed", "error", "warning", "deselected"]
CASE_MAP = {
    "warnings": "warning",
    "errors": "error"
    }

summary_line_pattern = re.compile(r"=+ ([a-zA-Z0-9 ,]+) in \d+\.\d+s(?: \(\d+:\d+:\d+\))? =+")
header_pattern = re.compile(r"=+ short test summary info =+")

def parse_counts(body: str) -> dict[str, int]:
    if body == "no tests ran":
        return {}

    result_dict = {}
    results = body.split(", ")
    for result in results:
        parts = result.split(" ")
        if len(parts) == 2:
            count, case = parts
        else:
            raise ValueError(f"The item {result!r} in {body!r} is not in the expected format '<count> <case>'")
        try:
            count = int(count)
        except ValueError:
            raise ValueError(f"{count!r} is not a number in {body!r}")
        if case in CASE_MAP:
            case = CASE_MAP[case]
        if case not in SUMMARY_WORDS:
            raise ValueError(f"The body {body!r} contains {case!r} which is not considered.")
        result_dict[case] = count

    return result_dict

def find_section(lines: list[str]) -> tuple[int | None, int | None]:
    header = None
    summary = None
    header_start = 0
    for i in range(len(lines)-1, -1, -1):
        if re.fullmatch(summary_line_pattern, lines[i]):
            summary = i
            break

    if summary is not None:
        header_start = summary-1
    else:
        header_start = len(lines)-1

    for i in range(header_start, -1, -1):
        if re.fullmatch(header_pattern, lines[i]):
            header = i
            break

    return header, summary
