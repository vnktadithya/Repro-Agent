import hashlib
import json
import re
import shutil
from pathlib import Path

import pytest

from evals.ids import normalized_sha256, read_ids
from evals.load import AGENT_FIELDS, GRADER_FIELDS, EvalSetError, check, load
from evals.sets.v1.draw import draw_key, select_dev

FIXTURES = Path(__file__).parent / "fixtures"
FIXTURE_SETS = FIXTURES / "eval_sets"
FIXTURE_ELIGIBLE = FIXTURE_SETS / "v1" / "eligible_dev23.txt"
# sha256 of the LF fixture file's raw bytes, taken outside Python, so the
# normalized hash is checked against an independent value.
FIXTURE_ELIGIBLE_SHA256 = "430084c03fc97b343aed03b32b192f48dfb08c2a92272d8bec6eff5bb84459c2"
SEED = 20261204


@pytest.fixture
def rows():
    file_path = FIXTURES / "eval_rows.json"

    with open(file_path, 'r', encoding='utf8') as f:
        rows_by_split = json.load(f)

    return rows_by_split


@pytest.fixture
def sets_dir(tmp_path):
    """A private copy of the fixture eval sets, so a test can break it freely."""
    copy = tmp_path / "sets"
    shutil.copytree(FIXTURE_SETS, copy)
    return copy


def fetch_from(rows_by_split):
    """Stands in for evals.hf.load_split: serves fixture rows, never the network."""
    def fetch(dataset, revision, split):
        return rows_by_split[split]
    return fetch


def test_agent_view_has_exactly_agent_fields(sets_dir, rows):
    instances = load("v1", "dev", sets_dir=sets_dir, fetch=fetch_from(rows))

    assert [inst["agent"]["instance_id"] for inst in instances] == ["alpha__alpha-1", "beta__beta-1"]
    for inst in instances:
        assert set(inst) == {"agent", "grader"}
        assert set(inst["agent"]) == set(AGENT_FIELDS)
        assert set(inst["grader"]) == set(GRADER_FIELDS)


def test_grader_test_lists_are_parsed_from_json(sets_dir, rows):
    instances = load("v1", "dev", sets_dir=sets_dir, fetch=fetch_from(rows))
    beta = instances[1]["grader"]

    assert beta["FAIL_TO_PASS"] == ["tests/test_parse.py::test_empty", "tests/test_parse.py::test_blank"]
    assert beta["PASS_TO_PASS"] == ["tests/test_parse.py::test_basic"]


def test_unknown_field_does_not_leak_into_agent_view(sets_dir, rows):
    for row in rows["dev"]:
        row["gold_fix_summary"] = "return an empty dict in load()"

    instances = load("v1", "dev", sets_dir=sets_dir, fetch=fetch_from(rows))

    for inst in instances:
        assert set(inst["agent"]) == set(AGENT_FIELDS)
        assert "gold_fix_summary" not in inst["agent"]
        assert "gold_fix_summary" not in inst["grader"]
        assert "hints_text" not in inst["agent"]


# Each case breaks the fixture set or the fixture rows one way; loading must then raise.
def drop_row(sets_dir, rows):
    rows["dev"] = [row for row in rows["dev"] if row["instance_id"] != "beta__beta-1"]


def duplicate_row(sets_dir, rows):
    rows["dev"].append(dict(rows["dev"][0]))


def change_dev_ids(sets_dir, rows):
    (sets_dir / "v1" / "dev20.txt").write_bytes(b"alpha__alpha-1\nalpha__alpha-2\n")


def change_manifest_count(sets_dir, rows):
    manifest_path = sets_dir / "v1" / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["counts"]["dev"] = 3
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")


def copy_v1_to_v2(sets_dir, rows):
    shutil.copytree(sets_dir / "v1", sets_dir / "v2")


error_cases = [
    (drop_row, "v1", "missing IDs ['beta__beta-1']"),
    (duplicate_row, "v1", "IDs present more than once ['alpha__alpha-1']"),
    (change_dev_ids, "v1", "v1/dev20.txt sha256 is"),
    (change_manifest_count, "v1", "v1/dev20.txt has 2 IDs, manifest says 3"),
    (copy_v1_to_v2, "v2", "is the manifest of 'v1', not 'v2'"),
]

@pytest.mark.parametrize("break_it, version, expected_error", error_cases)
def test_broken_set_raises(sets_dir, rows, break_it, version, expected_error):
    break_it(sets_dir, rows)

    with pytest.raises(EvalSetError, match=re.escape(expected_error)):
        load(version, "dev", sets_dir=sets_dir, fetch=fetch_from(rows))


def test_draw_is_deterministic():
    eligible = read_ids(FIXTURE_ELIGIBLE)

    first = select_dev(eligible, SEED, 2)
    second = select_dev(eligible, SEED, 2)
    reversed_input = select_dev(list(reversed(eligible)), SEED, 2)

    assert first == second == reversed_input
    selected, unused = first
    assert len(selected) == 2 and len(unused) == 1
    assert sorted(selected + unused) == eligible


def test_draw_follows_the_written_method():
    eligible = read_ids(FIXTURE_ELIGIBLE)
    keys = {i: hashlib.sha256(f"{SEED}:{i}".encode("utf-8")).hexdigest() for i in eligible}

    assert all(draw_key(SEED, i) == keys[i] for i in eligible)
    assert select_dev(eligible, SEED, 2)[0] == sorted(sorted(eligible, key=keys.get)[:2])


def test_crlf_and_lf_give_the_same_sha(tmp_path):
    lf = FIXTURE_ELIGIBLE.read_bytes()
    crlf = lf.replace(b"\n", b"\r\n")
    assert b"\r\n" in crlf

    assert normalized_sha256(lf.decode("utf-8")) == FIXTURE_ELIGIBLE_SHA256
    assert normalized_sha256(crlf.decode("utf-8")) == FIXTURE_ELIGIBLE_SHA256

    crlf_path = tmp_path / "eligible_crlf.txt"
    crlf_path.write_bytes(crlf)
    assert read_ids(crlf_path) == read_ids(FIXTURE_ELIGIBLE)


def test_crlf_checkout_still_loads(sets_dir, rows):
    dev_path = sets_dir / "v1" / "dev20.txt"
    dev_path.write_bytes(dev_path.read_bytes().replace(b"\n", b"\r\n"))

    instances = load("v1", "dev", sets_dir=sets_dir, fetch=fetch_from(rows))

    assert [inst["agent"]["instance_id"] for inst in instances] == ["alpha__alpha-1", "beta__beta-1"]


def test_check_passes_on_the_fixture_set(sets_dir, rows):
    assert check("v1", sets_dir=sets_dir, fetch=fetch_from(rows)) == 0


# Each case changes one of the draw's inputs after the draw; check() must then fail.
def change_eligible(sets_dir):
    (sets_dir / "v1" / "eligible_dev23.txt").write_bytes(b"alpha__alpha-1\nalpha__alpha-2\nbeta__beta-2\n")


def change_filter(sets_dir):
    (sets_dir / "v1" / "swt_filter_lite.txt").write_bytes(b"delta__delta-2")


@pytest.mark.parametrize("change_input", [change_eligible, change_filter])
def test_changed_draw_input_fails_check(sets_dir, rows, change_input, capsys):
    change_input(sets_dir)

    assert check("v1", sets_dir=sets_dir, fetch=fetch_from(rows)) == 1
    assert "draw inputs: FAIL" in capsys.readouterr().out
