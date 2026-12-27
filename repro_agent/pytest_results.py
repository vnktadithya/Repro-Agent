import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass

@dataclass(frozen=True)
class PytestReport:
    results: tuple[tuple[str, str], ...]
    skipped: tuple[str, ...]
    counts: dict[str, int] | None

@dataclass(frozen=True)
class FailureRecord:
    classname: str
    name: str
    phase: str
    message: str
    traceback: str

SUMMARY_WORDS = ["passed", "failed", "skipped", "xfailed", "xpassed", "error", "warning", "deselected"]
CASE_MAP = {
    "warnings": "warning",
    "errors": "error"
    }
STATUS_WORDS = ["PASSED", "FAILED", "ERROR", "XFAIL", "XPASS"]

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

def parse_status_line(line: str) -> tuple[str, str] | None:
    partitions = line.partition(" ")
    status = partitions[0]
    text = partitions[2]
    if status in STATUS_WORDS:
        open_bracket_count = 0
        closed_bracket_count = 0
        nodeid = ""
        # the nodeid ends at first space outside [], with unbalanced brackets, 
        # rest of the line is taken which is correct for PASSED lines, 
        # but would include the message for FAILED or ERROR lines.
        for char in text:
            if char == " " and open_bracket_count == closed_bracket_count:
                break
            elif char == "[":
                open_bracket_count += 1
            elif char == "]":
                closed_bracket_count += 1
            nodeid += char

        return (status, nodeid)

    elif status == "SKIPPED":
        return (status, text)

    else:
        return None


def parse_pytest_output(text: str) -> PytestReport:
    
    lines = text.splitlines()
    header, summary = find_section(lines)
    counts = None
    if summary is not None:
        summary_line = re.fullmatch(summary_line_pattern, lines[summary]) # can't be None as find_section() already matched the line
        counts = parse_counts(summary_line.group(1))
    if header is None:
        return PytestReport(results=(), skipped=(), counts=counts)
    
    results = []
    skipped = []
    for line in lines[header+1 : summary]:
        result = parse_status_line(line)
        if result is None:
            continue
        elif result[0] == "SKIPPED":
            skipped.append(result[1])
        else:
            results.append(result)

    pytest_report = PytestReport(results=tuple(results), skipped=tuple(skipped), counts=counts)
    return pytest_report


def read_failures(xml_text: str) -> tuple[FailureRecord, ...]:
    if "<!DOCTYPE" in xml_text:
        raise ValueError("The XML text contains '<!DOCTYPE'. Possible 'billion laughs' attack")

    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError as e:
        raise ValueError(f"{e}") from e

    failure_records = []
    for testcase in root.iter("testcase"):
        classname = testcase.get("classname")
        name = testcase.get("name")
        for child in testcase:
            message = child.get("message") or ""
            if child.tag not in ("failure", "error"):
                continue
            elif child.tag == "failure":
                phase = "call"
            elif child.tag == "error":
                if message == "collection failure":
                    phase = "collection"
                elif message.startswith("failed on setup"):
                    phase = "setup"
                elif message.startswith("failed on teardown"):
                    phase = "teardown"
                else:
                    raise ValueError(f"unknown error message: {message!r}")

            traceback = child.text or ""

            record = FailureRecord(classname=classname, name=name, phase=phase, message=message, traceback=traceback)
            failure_records.append(record)

    return tuple(failure_records)

def _find_err_type(message: str) -> str | None:
    if message.startswith("assert "):
        err_type = "AssertionError"
    else:
        err_type = message.partition(":")[0]
        text_words = err_type.split(".")
        if not all(word.isidentifier() for word in text_words):
            return None
    return err_type

def error_type(record: FailureRecord) -> str | None:
    if record.phase == "collection":
        error_lines = list(reversed(record.traceback.splitlines()))
        start_index, end_index = None, None
        for index, line in enumerate(error_lines):
            if line.startswith("E   ") and start_index is None:
                start_index = index
            elif start_index is not None and not line.startswith("E   "):
                end_index = index
                break
        if start_index is None:
            return None
        error_lines = list(reversed(error_lines[start_index:end_index]))
        err_type = None
        for line in error_lines:
            if not line[4:5].isspace():
                err_type = _find_err_type(line[4:])
                break

        return err_type

    message = record.message
    if record.phase in ("setup", "teardown"):
        message = message.removeprefix(f"failed on {record.phase} with \"").removesuffix("\"")
    err_type = _find_err_type(message)
    return err_type
