"""Tests for repro_agent/images.py. No harness and no Docker daemon: the harness hash step is
monkeypatched, and `docker` is a fake script on PATH that logs its argv."""
import json
import os
import stat
import subprocess
import sys

import pytest

from repro_agent import images
from repro_agent.sandbox import DOCKER_CMD_TIMEOUT_S

ENV = "0123456789abcdef012345"
INST = "fedcba9876543210fedcba"
OTHER = "aaaaaaaaaaaaaaaaaaaaaa"
KEY = f"exec.eval.x86_64.{ENV}.{INST}__latest"
REF = f"exec.eval.x86_64.{ENV}.{INST}:latest"
IMAGE_ID = "sha256:" + "a" * 64
OTHER_IMAGE_ID = "sha256:" + "b" * 64
IDS = ["pvlib__pvlib-python-1072", "sqlfluff__sqlfluff-1517"]

posix_only = pytest.mark.skipif(sys.platform == "win32", reason="symlinks and the fake docker script need POSIX (run in WSL)")


# ---------- key parser ----------

def test_parse_key_valid():
    assert images.parse_key(KEY) == (ENV, INST)
    assert images.image_ref(KEY) == REF


@pytest.mark.parametrize("name", [
    f"exec.env.x86_64.{ENV}__latest",                 # env image key
    "exec.base.x86_64__latest",                       # base image key
    f"exec.eval.x86_64.{ENV[:21]}.{INST}__latest",    # 21-char env hash
    f"exec.eval.x86_64.{ENV}.{INST[:21]}__latest",    # 21-char instance hash
    f"exec.eval.x86_64.{ENV.upper()}.{INST}__latest", # uppercase hex
    f"exec.eval.x86_64.{ENV}.{INST}",                 # missing __latest
    f"exec.eval.x86_64.{ENV}.{INST}:latest",          # docker reference, not the build dir name
    f"{KEY}.bak",                                     # extra suffix
    f"{KEY}__latest",                                 # extra suffix
    f"old.{KEY}",                                     # extra prefix
    f"exec.eval.arm64.{ENV}.{INST}__latest",          # other arch
    "",
])
def test_parse_key_invalid(name):
    with pytest.raises(ValueError):
        images.parse_key(name)


# ---------- tag name ----------

def test_tag_name():
    assert images.tag_name("pvlib__pvlib-python-1072", ENV, INST) == f"repro/pvlib__pvlib-python-1072:{ENV}-{INST}"


@pytest.mark.parametrize("instance_id, env, inst", [
    ("Pvlib__pvlib-python-1072", ENV, INST),   # uppercase is not a valid repository name
    ("pvlib/pvlib-1072", ENV, INST),           # would add a path component
    ("-pvlib-1072", ENV, INST),
    ("", ENV, INST),
    ("pvlib__pvlib-python-1072", ENV[:21], INST),
    ("pvlib__pvlib-python-1072", ENV, INST.upper()),
])
def test_tag_name_invalid(instance_id, env, inst):
    with pytest.raises(ValueError):
        images.tag_name(instance_id, env, inst)


# ---------- symlinks ----------

def make_link(runlogs, instance_id, target):
    d = runlogs / instance_id
    d.mkdir(parents=True, exist_ok=True)
    os.symlink(target, d / "image_build_dir")


@posix_only
def test_read_links_valid(tmp_path):
    make_link(tmp_path, IDS[0], f"/home/u/swt-bench/image_build_logs/{KEY}")
    make_link(tmp_path, IDS[1], f"../../image_build_logs/{KEY}/")   # relative, trailing slash
    assert images.read_links(tmp_path, IDS) == {IDS[0]: KEY, IDS[1]: KEY}


@posix_only
def test_read_links_reports_every_problem_in_one_error(tmp_path):
    ids = ["a__a-1", "b__b-2", "c__c-3", "d__d-4", "e__e-5"]
    make_link(tmp_path, "a__a-1", f"/x/{KEY}")                              # ok
    # b__b-2: no instance dir at all -> missing
    (tmp_path / "c__c-3").mkdir()                                            # dir, but no link -> missing
    make_link(tmp_path, "d__d-4", f"/x/exec.env.x86_64.{ENV}__latest")       # bad basename
    (tmp_path / "e__e-5").mkdir()
    (tmp_path / "e__e-5" / "image_build_dir").mkdir()                        # a real dir, not a link

    with pytest.raises(ValueError) as exc:
        images.read_links(tmp_path, ids)
    msg = str(exc.value)
    assert msg.startswith("4 bad image_build_dir link(s)")
    assert "b__b-2: missing" in msg
    assert "c__c-3: missing" in msg
    assert "d__d-4:" in msg
    assert "e__e-5:" in msg and "not a symlink" in msg
    assert "a__a-1" not in msg


# ---------- fake docker ----------

FAKE_DOCKER = """#!/bin/sh
printf '%s\\n' "$*" >> "$FAKE_DOCKER_LOG"
case "$*" in
  *--format*) printf '%s\\n' "$FAKE_DOCKER_ID" ;;
esac
exit 0
"""


@pytest.fixture
def fake_docker(tmp_path, monkeypatch):
    """Put a `docker` on PATH that logs each call's argv (one line per call) and exits 0."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    script = bin_dir / "docker"
    script.write_text(FAKE_DOCKER, encoding="utf-8", newline="\n")
    script.chmod(script.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    log = tmp_path / "docker.log"
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ.get('PATH', '')}")
    monkeypatch.setenv("FAKE_DOCKER_LOG", str(log))
    monkeypatch.setenv("FAKE_DOCKER_ID", IMAGE_ID)

    def calls():
        return log.read_text(encoding="utf-8").splitlines() if log.exists() else []
    return calls


def setup_run(tmp_path, monkeypatch, hashes_now):
    """Links for IDS, an ID file, the harness step replaced by hashes_now, output under tmp_path."""
    runlogs = tmp_path / "runlogs"
    for i in IDS:
        make_link(runlogs, i, f"/x/{KEY}")
    ids_file = tmp_path / "dev20.txt"
    ids_file.write_text("".join(f"{i}\n" for i in IDS), encoding="utf-8")
    monkeypatch.setattr(images, "recompute_hashes", lambda harness, rl, ids: hashes_now)
    monkeypatch.setattr(images, "IMAGES_DIR", tmp_path / "images")
    return ["--harness", str(tmp_path / "no-harness"), "--runlogs", str(runlogs), "--ids", str(ids_file)]


@posix_only
def test_apply_with_one_mismatched_row_makes_no_tag_call(tmp_path, monkeypatch, fake_docker):
    argv = setup_run(tmp_path, monkeypatch, {IDS[0]: (ENV, INST), IDS[1]: (ENV, OTHER)})

    assert images.main(argv + ["--apply"]) == 1

    calls = fake_docker()
    assert calls == [f"image inspect {REF}"] * 2          # the existence check ran for both rows
    assert not any(c.startswith("tag") for c in calls)
    assert not (tmp_path / "images").exists()


@posix_only
def test_dry_run_tags_nothing(tmp_path, monkeypatch, fake_docker):
    argv = setup_run(tmp_path, monkeypatch, {i: (ENV, INST) for i in IDS})

    assert images.main(argv) == 0

    assert not any(c.startswith("tag") for c in fake_docker())
    assert not (tmp_path / "images").exists()


@posix_only
def test_apply_all_pass_tags_and_writes_map(tmp_path, monkeypatch, fake_docker):
    argv = setup_run(tmp_path, monkeypatch, {i: (ENV, INST) for i in IDS})

    assert images.main(argv + ["--apply"]) == 0

    tags = {i: f"repro/{i}:{ENV}-{INST}" for i in IDS}
    calls = fake_docker()
    for i in IDS:
        assert f"tag {REF} {tags[i]}" in calls
        assert f"image inspect --format {{{{.Id}}}} {tags[i]}" in calls
    written = json.loads((tmp_path / "images" / "dev20.json").read_text(encoding="utf-8"))
    assert written == {i: {"harness_key": REF, "tag": tags[i], "image_id": IMAGE_ID} for i in IDS}


# ---------- resolve ----------

def write_map(path, image_id):
    tag = f"repro/{IDS[0]}:{ENV}-{INST}"
    path.write_text(json.dumps({IDS[0]: {"harness_key": REF, "tag": tag, "image_id": image_id}}), encoding="utf-8")
    return tag


@posix_only
def test_resolve_returns_tag_when_id_matches(tmp_path, fake_docker):
    tag = write_map(tmp_path / "map.json", IMAGE_ID)
    assert images.resolve(IDS[0], map_path=tmp_path / "map.json") == tag
    assert fake_docker() == [f"image inspect --format {{{{.Id}}}} {tag}"]


@posix_only
def test_resolve_raises_when_tag_id_differs(tmp_path, fake_docker):
    write_map(tmp_path / "map.json", OTHER_IMAGE_ID)   # fake docker answers IMAGE_ID
    with pytest.raises(images.ImageError, match="points at"):
        images.resolve(IDS[0], map_path=tmp_path / "map.json")


def test_resolve_raises_for_unknown_id(tmp_path):
    write_map(tmp_path / "map.json", IMAGE_ID)
    with pytest.raises(KeyError):
        images.resolve("not__there-1", map_path=tmp_path / "map.json")


# ---------- every docker call: argv list, timeout, no shell ----------

def test_docker_calls_use_argv_lists_and_timeout(monkeypatch):
    seen = []

    def fake_run(cmd, **kwargs):
        seen.append((cmd, kwargs))
        return subprocess.CompletedProcess(cmd, 0, stdout=IMAGE_ID + "\n", stderr="")
    monkeypatch.setattr(images.subprocess, "run", fake_run)

    images.image_exists(REF)
    images.image_id(REF)
    images.docker_tag(REF, f"repro/{IDS[0]}:{ENV}-{INST}")

    assert len(seen) == 3
    for cmd, kwargs in seen:
        assert isinstance(cmd, list) and cmd[0] == "docker"
        assert cmd[1] in ("image", "tag")
        assert "rmi" not in cmd and "build" not in cmd
        assert kwargs.get("timeout") == DOCKER_CMD_TIMEOUT_S
        assert not kwargs.get("shell", False)
