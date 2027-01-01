import os
import shlex
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

from repro_agent.sandbox import RunResult


class FakeSandbox:
    """Plain bash in place of the sandbox. Like a container, every run starts from a fresh copy of the repo."""

    def __init__(self, folder, repo_files):
        """repo_files maps each path in the repo to its content."""
        self.folder = folder
        self.repo_files = repo_files
        self.calls = []
        self.changes = []

    def change_result(self, stdin_bytes, files, **fields):
        """Change these RunResult fields in the run that gets this stdin and these test files."""
        self.changes.append((stdin_bytes, files, fields))

    def run(self, image, argv, limits, stdin_bytes=None):
        home = self.folder / f"run_{len(self.calls)}"
        repo = home / "repo"
        for path, content in self.repo_files.items():
            (repo / path).parent.mkdir(parents=True, exist_ok=True)
            (repo / path).write_text(content)

        pytest_line = next(line for line in argv[2].splitlines() if line.startswith("python -m pytest"))
        words = shlex.split(pytest_line)
        files = [word for word in words[words.index("no:cacheprovider") + 1:] if not word.startswith("--junitxml=")]
        self.calls.append({"image": image, "script": argv[2], "limits": limits, "stdin_bytes": stdin_bytes, "files": files})

        # HOME points at the run's own folder, so git config --global can't touch the real config.
        env = {**os.environ, "HOME": str(home), "PYTHONPATH": str(repo),
               "PATH": f"{Path(sys.executable).parent}{os.pathsep}{os.environ['PATH']}"}
        done = subprocess.run(argv, input=stdin_bytes or b"", stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                              env=env, cwd=repo)
        result = RunResult(image=image, limits=limits, container_name="c", exit_code=done.returncode,
                           timed_out=False, oom_killed=False, duration_s=0.1, output=done.stdout,
                           output_bytes_total=len(done.stdout), truncated=False)
        for changed_stdin, changed_files, fields in self.changes:
            if (stdin_bytes, files) == (changed_stdin, changed_files):
                result = replace(result, **fields)
        return result

    def calls_by_name(self, runs):
        """Find each stored run's call by its marker, so a run stored under the wrong name shows up."""
        by_name = {}
        for name, single_run in runs.items():
            [by_name[name]] = [call for call in self.calls if single_run.marker in call["script"]]
        return by_name
