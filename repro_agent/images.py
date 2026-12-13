"""Map each instance to its harness-built Docker image, check it against the pinned recipe, and tag it.

    python -m repro_agent.images --harness PATH --runlogs PATH --ids evals/sets/v1/dev20.txt [--apply]

For each instance ID:
  1. <runlogs>/<id>/image_build_dir is a symlink whose basename is the harness's image key,
     exec.eval.x86_64.<env_hash>.<instance_hash>__latest (the build dir name: ':' became '__').
  2. The harness at --harness recomputes env_hash and instance_hash from <runlogs>/<id>/exec_spec.json.
     Both must equal the hashes in the link, so the image was built from the current pinned recipe.
  3. `docker image inspect exec.eval.x86_64.<env>.<inst>:latest` must exit 0.

The default is a dry run: one row per instance and a summary, exit 1 if any row fails.
With --apply, and only if every row passes, each image gets the tag repro/<id>:<env>-<inst>, and
evals/images/<ids file stem>.json records the harness key, the tag and the image ID per instance.
resolve(instance_id) returns the tag after checking that it still points at the recorded image ID.

This module never builds or removes an image: the only docker commands are `image inspect` and `tag`.

Note: env_hash for specs with packages == "requirements.txt" fetches the requirements file from
GitHub (see kill_criteria/pins/check_env_hashes.py), so step 2 may need network access.
"""
import argparse
import dataclasses
import json
import os
import re
import subprocess
import sys
from pathlib import Path

from evals.ids import read_ids
from repro_agent.sandbox import DOCKER_CMD_TIMEOUT_S

HASH_RE = re.compile(r"[0-9a-f]{22}")
KEY_RE = re.compile(r"exec\.eval\.x86_64\.([0-9a-f]{22})\.([0-9a-f]{22})__latest")
# One path component of a Docker repository name (Docker's reference grammar).
REPO_COMPONENT_RE = re.compile(r"[a-z0-9]+(?:(?:[._]|__|-+)[a-z0-9]+)*")
IMAGE_ID_RE = re.compile(r"sha256:[0-9a-f]{64}")

TAG_REPO = "repro"
LINK_NAME = "image_build_dir"
SPEC_NAME = "exec_spec.json"
IMAGES_DIR = Path(__file__).resolve().parents[1] / "evals" / "images"
DEFAULT_MAP_PATH = IMAGES_DIR / "dev20.json"


class ImageError(RuntimeError):
    """A docker command failed, or a tag no longer points at the recorded image."""


def parse_key(name: str) -> tuple[str, str]:
    """Split an image_build_dir basename into (env_hash, instance_hash). The whole name must match."""
    m = KEY_RE.fullmatch(name)
    if m is None:
        raise ValueError(f"not an exec.eval image key: {name!r}")
    return m.group(1), m.group(2)


def image_ref(name: str) -> str:
    """The Docker reference for a build dir name: exec.eval...__latest -> exec.eval...:latest."""
    parse_key(name)
    return name.removesuffix("__latest") + ":latest"


def tag_name(instance_id: str, env_hash: str, inst_hash: str) -> str:
    """repro/<instance_id>:<env_hash>-<inst_hash>"""
    if not REPO_COMPONENT_RE.fullmatch(instance_id):
        raise ValueError(f"instance ID is not a valid Docker repository name component: {instance_id!r}")
    for label, h in (("env_hash", env_hash), ("inst_hash", inst_hash)):
        if not HASH_RE.fullmatch(h):
            raise ValueError(f"{label} must be 22 lowercase hex characters, got {h!r}")
    return f"{TAG_REPO}/{instance_id}:{env_hash}-{inst_hash}"


def read_links(runlogs: Path, ids: list[str]) -> dict[str, str]:
    """Return {instance_id: image key basename} from each <runlogs>/<id>/image_build_dir symlink.

    Every missing link, non-link and bad basename is collected and reported in one ValueError.
    """
    names: dict[str, str] = {}
    problems: list[str] = []
    for instance_id in ids:
        link = runlogs / instance_id / LINK_NAME
        try:
            target = os.readlink(link)
        except FileNotFoundError:
            problems.append(f"{instance_id}: missing {link}")
            continue
        except OSError as e:
            problems.append(f"{instance_id}: {link} is not a symlink ({e.strerror})")
            continue
        name = Path(target).name
        try:
            parse_key(name)
        except ValueError:
            problems.append(f"{instance_id}: {link} -> {target!r}: basename is not exec.eval.x86_64.<22 hex>.<22 hex>__latest")
            continue
        names[instance_id] = name
    if problems:
        raise ValueError(f"{len(problems)} bad image_build_dir link(s):\n  " + "\n  ".join(problems))
    return names


def recompute_hashes(harness: Path, runlogs: Path, ids: list[str]) -> dict[str, tuple[str, str]]:
    """Return {instance_id: (env_hash, instance_hash)} as the harness computes them now.

    Reference: kill_criteria/pins/check_env_hashes.py (ExecSpec(**fields) and the import-path guard).
    The harness is imported here only, so the rest of the module and its tests need no harness.
    """
    harness = Path(os.path.expanduser(harness)).resolve()
    sys.path.insert(0, str(harness))
    from src.exec_spec import ExecSpec  # noqa: E402
    import src.exec_spec

    if not Path(src.exec_spec.__file__).resolve().is_relative_to(harness):
        raise RuntimeError(f"imported src.exec_spec from {src.exec_spec.__file__}, not from {harness}")

    field_names = {f.name for f in dataclasses.fields(ExecSpec)}
    hashes = {}
    for instance_id in ids:
        raw = json.loads((runlogs / instance_id / SPEC_NAME).read_text(encoding="utf-8"))
        spec = ExecSpec(**{k: v for k, v in raw.items() if k in field_names})
        if spec.instance_id != instance_id:
            raise ValueError(f"{runlogs / instance_id / SPEC_NAME}: instance_id is {spec.instance_id!r}")
        hashes[instance_id] = (spec.env_hash, spec.instance_hash)
    return hashes


def _first_line(data: str) -> str:
    return data.splitlines()[0] if data.strip() else "(no stderr)"


def image_exists(ref: str) -> bool:
    res = subprocess.run(
        ["docker", "image", "inspect", ref],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        timeout=DOCKER_CMD_TIMEOUT_S,
    )
    return res.returncode == 0


def image_id(ref: str) -> str:
    """The image ID (sha256:<64 hex>) that ref points at. Raises ImageError if inspect fails."""
    res = subprocess.run(
        ["docker", "image", "inspect", "--format", "{{.Id}}", ref],
        capture_output=True,
        text=True,
        timeout=DOCKER_CMD_TIMEOUT_S,
    )
    if res.returncode != 0:
        raise ImageError(f"docker image inspect {ref}: {_first_line(res.stderr)}")
    value = res.stdout.strip()
    if not IMAGE_ID_RE.fullmatch(value):
        raise ImageError(f"docker image inspect {ref}: unexpected image ID {value!r}")
    return value


def docker_tag(source: str, target: str) -> None:
    res = subprocess.run(
        ["docker", "tag", source, target],
        capture_output=True,
        text=True,
        timeout=DOCKER_CMD_TIMEOUT_S,
    )
    if res.returncode != 0:
        raise ImageError(f"docker tag {source} {target}: {_first_line(res.stderr)}")


@dataclasses.dataclass(frozen=True)
class Row:
    instance_id: str
    key: str            # docker reference of the harness image, exec.eval...:latest
    link_env: str
    link_inst: str
    env_now: str
    inst_now: str
    exists: bool

    @property
    def match(self) -> bool:
        return self.link_env == self.env_now and self.link_inst == self.inst_now

    @property
    def ok(self) -> bool:
        return self.match and self.exists


def check_rows(ids: list[str], links: dict[str, str], hashes_now: dict[str, tuple[str, str]]) -> list[Row]:
    rows = []
    for instance_id in ids:
        name = links[instance_id]
        link_env, link_inst = parse_key(name)
        env_now, inst_now = hashes_now[instance_id]
        key = image_ref(name)
        rows.append(Row(instance_id, key, link_env, link_inst, env_now, inst_now, image_exists(key)))
    return rows


def print_rows(rows: list[Row]) -> None:
    """Table layout copied from kill_criteria/pins/check_env_hashes.py."""
    header = ("instance_id", "link_env", "link_inst", "env_now", "inst_now", "match", "exists")
    table = [(r.instance_id, r.link_env, r.link_inst, r.env_now, r.inst_now,
              "yes" if r.match else "NO", "yes" if r.exists else "NO") for r in rows]
    widths = [max(len(str(r[i])) for r in table + [header]) for i in range(len(header))]
    for r in [header] + table:
        print("  ".join(str(c).ljust(w) for c, w in zip(r, widths)).rstrip())
    print()
    print(f"{len(rows)} instances; hash mismatch: {sum(not r.match for r in rows)}; "
          f"image missing: {sum(not r.exists for r in rows)}; ok: {sum(r.ok for r in rows)}")


def apply(rows: list[Row], out_path: Path) -> dict[str, dict[str, str]]:
    """Tag every image and write the map. Refuses unless every row passes."""
    failed = [r.instance_id for r in rows if not r.ok]
    if failed:
        raise ImageError(f"refusing to tag: {len(failed)} row(s) failed: {failed}")
    entries = {}
    for r in rows:
        tag = tag_name(r.instance_id, r.link_env, r.link_inst)
        docker_tag(r.key, tag)
        entries[r.instance_id] = {"harness_key": r.key, "tag": tag, "image_id": image_id(tag)}
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(entries, indent=2, sort_keys=True) + "\n")
    return entries


def resolve(instance_id: str, map_path: Path = DEFAULT_MAP_PATH) -> str:
    """The tag for instance_id, after checking it still points at the recorded image ID."""
    entries = json.loads(Path(map_path).read_text(encoding="utf-8"))
    if instance_id not in entries:
        raise KeyError(f"{instance_id} not in {map_path}")
    entry = entries[instance_id]
    actual = image_id(entry["tag"])
    if actual != entry["image_id"]:
        raise ImageError(f"{entry['tag']} points at {actual}, but {map_path} records {entry['image_id']}")
    return entry["tag"]


def parse_args(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--harness", required=True, help="swt-bench checkout to import src.exec_spec from")
    ap.add_argument("--runlogs", required=True, help="directory with one subdirectory per instance")
    ap.add_argument("--ids", required=True, help="ID file, one instance ID per line")
    ap.add_argument("--apply", action="store_true", help="tag the images and write the map (default: dry run)")
    return ap.parse_args(argv)


def main(argv=None) -> int:
    args = parse_args(argv)
    ids_path = Path(args.ids)
    runlogs = Path(os.path.expanduser(args.runlogs))
    ids = read_ids(ids_path)

    links = read_links(runlogs, ids)
    hashes_now = recompute_hashes(Path(args.harness), runlogs, ids)
    rows = check_rows(ids, links, hashes_now)
    print_rows(rows)

    if not all(r.ok for r in rows):
        print("FAILED: nothing tagged")
        return 1
    if not args.apply:
        print("dry run: nothing tagged (pass --apply to tag)")
        return 0
    out_path = IMAGES_DIR / f"{ids_path.stem}.json"
    entries = apply(rows, out_path)
    print(f"tagged {len(entries)} images; wrote {out_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
