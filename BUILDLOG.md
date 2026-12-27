# BUILDLOG

## Wed Oct 21, 2026 — instance definitions

### Worked example: OpenHands/software-agent-sdk PR #4876 (issue #4863)
- Merge method: squash — evidence: 1) all the file edits exists between the parent commit and the squashed commit on main, 2) the parent is the main commit while the PR is having 13 commits, this is only possible by squash as all the commits in the PR will combined to 1 and squashed on to the main, so its parent is the one on the tip of the main branch, right before the squash commit lands
- Pre-fix commit: 856d99d… — derived as: 09e8980^
- Split: 3 source, 2 test, 1 other
- Apply check: test patch exit 0, source patch exit 0
- Environment: the pre-fix environment is created through the command `uv sync --dev --frozen`. --frozen means: install exactly the versions pinned in uv.lock at that commit, without re-resolving them

| Run | test_remote_workspace.py | test_cloud_workspace_repos.py |
|---|---|---|
| Pre-fix (baseline) | 68 passed, exit 0 | 64 passed, exit 0 |
| + test patch | 4 failed, 70 passed, exit 1 | 1 failed, 64 passed, exit 1 |
| + test + source patch | 74 passed, exit 0 | 65 passed, exit 0 |

- FAIL_TO_PASS (5): `test_load_skills_from_agent_server_preserves_base_context_when_found`, `test_load_skills_from_agent_server_preserves_base_context_on_fallback`, `test_load_skills_from_agent_server_preserves_current_datetime`, `test_load_skills_from_agent_server_applies_disabled_skills` in `test_remote_workspace.py`
and `test_load_skills_from_agent_server_preserves_base_context` in `test_cloud_workspace_repos.py`
- PASS_TO_PASS: 134, including the 2 new tests that passed pre-fix
- Exit-code drills: 
2 → caused by an import in a test file which is not present in the environment. It is caused by a missing or broken dependency.So it is environment failure.  
5 → caused by searching for the function which doesn't exist in the test file. Ex: `uv run pytest tests/workspace/test_cloud_workspace_repos.py -k zzz_nothing`. here after `-k` it looks for `zzz_nothing` in the functions inside the file `test_cloud_workspace_repos.py` which doesn't exist. This pytest command will be created by our sandbox environment, so it is a harness failure. 
**Note:** when the agent writes a repro test and runs a bad command, that's an agent failure, scored as a failed repro, not a sandbox failure.
4 → occurs when the command includes an unrecognized argument. Ex:  `uv run pytest tests/workspace/test_cloud_workspace_repos.py --not-a-flag`.
Also caused when the test path doesn't exist.

### Definitions
1. **Pre-fix commit:** 
-> For merge-commit: the merge commit has 2 parents. Parent 1 is the  tip of the main branch before the fix landed and Parent 2 is the last commit in the PR branch. The pre-fix commit is the one on the main-branch. <sha>^1
-> For squash-merge: it combines all the commits in a PR and make it as a single commit on the main thread. It's parent is the last commit on main branch. So, the pre-fix commit is the one on the main branch. <sha>^
-> For rebase: it copies each commit from the PR on to the main branch one by one and the pre-fix commit (the commit before the PR on the main branch) lies N commits behind where N is is number of commits in the PR. <sha>~N

-> hot the method is detected:
1) 2 parents: merge-commit
2) 1 parents and commit diff includes all file edits: squash
3) otherwise: rebase

=> For a PR with s single commit, both squash and rebase looks identical, but `^` and `~` gives the same commit. So, it doesn't matter which one we call.
=> A derived pre-fix commit is passed only if both patches (`source patch` and `test patch`) pass `git apply --check`.

2. **Test/source/other split:**
-> Test file: any file under a directory named `test/` or `tests/`, any file whose name starts with `test_` or ends with `_test.py`, and any `conftest.py` (pytest loads fixtures from it automatically, so the test patch can't run without it). Non-`.py` files under test directories (fixture data like `.json`, `.txt`) go in the test patch, because the test patch must run on its own.
-> Source file: everything else the fix needs in order to work — `.py` code, plus config like `pyproject.toml` or `setup.cfg` when the fix changes them.
-> Other: files that pytest doesn't collect, the package doesn't import, and neither patch needs — docs, changelogs, temporary PR artifacts. Example: OpenHands' `.pr/` directory lands on main with the squashed commit and is removed later by an automated cleanup PR (`.github/workflows/pr-artifacts.yml`), so it is in the history but belongs to neither patch.
-> Localization ground truth: only the `.py` files in the source patch. Config files are in the source patch but are not where a bug lives. PR #4876: 3 files.

3. **Valid instance:**
-> Candidate (static checks only - the eval-set check counts these):
   1) the PR is merged
   2) the PR closes exactly one issue (PRs closing more than one issue are excluded for now)
   3) the test patch touches at least 1 test `.py` file
   4) the source patch touches at least 1 source `.py` file
   5) the pre-fix commit is derived per definition 1, and both patches pass `git apply --check` at it
-> Validated (needs execution): a candidate where at least 1 FAIL_TO_PASS test is observed — fails with only the test patch applied, passes with both patches applied. PASS_TO_PASS is recorded for every validated instance.
-> the environment check samples 20 candidates, fixed before any run.

4. **"The suite runs":**
-> Which tests: the test files touched by the test patch that already exist at the pre-fix commit. If the PR only adds new test files, run all existing tests in the directory the new files go into. If that directory doesn't exist yet, use its nearest existing parent.
-> Pass rule: exit code 0 or 1, AND at least 1 test passed. Exit 1 counts because criterion 2 measures the environment, not the test results — a failing test means the environment ran it.
-> Record for every run: passed / failed / error counts, exit code, and runtime.
-> Failure labels:
   exit 1 with 0 passed → environment (every test errored during setup)
   exit 2 → environment (collection/import failure: missing or broken dependency)
   exit 3 → environment (pytest internal error, usually a plugin/version mismatch)
   exit 4 → harness (unrecognized argument or nonexistent path in the command we built)
   exit 5 → harness (selection matched nothing) or repo (`testpaths` / `python_files` config) — check which
   timeout → environment (usually waiting on network or a service), or harness if the limit itself was too short
-> Denominator is fixed at 20. A failure is never removed after the run. A harness bug gets fixed and all 20 are rerun; both results are reported.

### Open questions
- Hangs: the harness enforces a wall-clock timeout per run, separately for install and for tests, and kills the whole process tree (inside Docker: stops the container). Saturday's sample runs with a generous provisional limit and records every runtime; the final limit = slowest healthy run × 3, recorded here with its data. Timeout label: environment, unless evidence shows the limit was too short (harness).
- Issue linking: how "the PR closes exactly one issue" is detected in code — decided when the mining code is written.
- Partial-error environments (some tests pass, many error): counted as "runs" under the current rule; the error counts recorded Saturday will show whether the rule needs tightening.
- PRs closing more than one issue: excluded for now; revisit if the candidate count runs short.

---

## Fri Oct 23, 2026 — issue linking + path classifier

### Issue linking (closes the Oct 21 open question)
- Source: The `closingIssueReferences` field in the response object shows the list of issues closed by the PR which are recorded by GitHub. It covers all the links made in the UI 
- Why not REST / body regex: REST has no linked issue data at all. And for the Regex, it misses the links present in the UI and also, regex cannot find the cross repo issue references. It just check the issue number and returns as if the issue was from that repo.
- Known blind spot: when the test like `Fixes #xxxx` is present only in the commit message and not in the PR body, we will miss those PR's which affects the `recall` metric. I am not patching a fix around this right now. Will look into this in future. 
- Check 2 scope (same repo only?): Yes, we select the PR's which solves the issues in the same repo only. We can confirm this by looking into the returned **JSON** Response. We just compare each closing reference's `repository.nameWithOwner` to the PR's own repo, and reject the PR if they don't match. Cross-Repo PR's are excluded for now.
- Verified on PR #4876: 
   -> closing reference → {'totalCount': 1, 'nodes': [{'number': 4863, 'repository': {'nameWithOwner': 'OpenHands/software-agent-sdk'}}]} (output from GraphQL query)
   -> files → `.pr/verify_base_context_preserved.py`, `openhands-sdk/openhands/sdk/context/agent_context.py`, `openhands-sdk/openhands/sdk/workspace/remote/base.py`, `openhands-workspace/openhands/workspace/cloud/workspace.py`, `tests/sdk/workspace/remote/test_remote_workspace.py`, `tests/workspace/test_cloud_workspace_repos.py`
   -> result: 3 source / 2 test / 1 other matching the same result as Oct 21.
   -> merge commit → `09e8980c37abe4e02e29bb9bbfb869811415cfd5`

### Path classifier
- Dot-folder rule: Considered all the root-folders which start with a `.` to be in the `other` patch. Ex: `.github`, `.example-test-results` etc.
- Excluded directories (their `.py` = other):
   - docs -> The `.py` files present in the docs folder are not imported by any package or not used by test patch, so they are excluded.
   - examples -> These are the scripts user runs. The package never imports them. So they are excluded. 
- Config files counted as source: configuration files are considered under source patch when modified like `pyproject.toml`, `setup.cfg`(as of now). Because, when they change, they matter for testing the bug which was claimed to be solved. `setup.py` wich is also a config file is directly considered as `source` as it is already a `.py` file. 
- Folder matching depth: In the code, folders can be matched at any depth and can be listed under respective patch. **The trade-off:** Because of this, any `examples` or `docs` present inside any packages are considered to be `other`. The `.pyi` files are considered under `other` patch as they contain the structural definition of a package and not the executable code.
- Deleted files and check 3: Usually, the check is when the test_patch is applied, they should fail and they should pass when source_patch is applied on top of it. But, when the change type is `Deleted` and when any of the test files are deleted, we cannot do the Fail_To_Pass test on it. A test file is counted only if the change type is anything other than `DELETED`.
- Tests: 17 paths — `python -m pytest tests/test_classify_path.py` → 17 passed

### Measured
- GraphQL cost: single-PR query = 1 point; 4,997 of 5,000 remaining after the probe

---

## Sun Oct 25, 2026 — candidate check (checks 1–4)

### Status table (first-failure order)
| # | Status | Field read | Fails when |
|---|---|---|---|
| 1 | not_merged | `merged` | False |
| 2 | no_closing_issue | `closingIssuesReferences.totalCount` | count = 0 |
| 3 | multiple_issues | `closingIssuesReferences.totalCount` | count > 1 |
| 4 | cross_repo_issue | `closingIssuesReferences.nodes[0].repository.nameWithOwner` | The issue and PR are from different repos |
| 5 | files_truncated | `files.totalCount` | count > 100 |
| 6 | no_test_file | `files.nodes.path`, `files.nodes.changeType` | when the test patch contains no `.py` whose `changeType` is not `DELETED`|
| 7 | no_source_file | `files.nodes.path`, `files.nodes.changeType` | when the source patch contains no `.py` whose `changeType` is present in `SOURCE_COUNTED_CHANGE_TYPES` in `utils.py` |
| 8 | candidate | - | - |

- Why `totalCount`, not `len(nodes)`: I fixed `closingIssuesReferences(first: 5)`. So at max, it will show 5. So the `len(nodes)` might be 5 in cases where there are more actual closing issues than 5.
- Repo comparison: repo name is compared after normalizing using `.lower()` as the names are case-insensitive. 
- Why the order is fixed: Each PR which passes through the candidate check exactly get one status which is the first check it fails. If we reorder the checks, the PR's might ge the status as a different failure mode. So, these numbers can't be comparable from different runs if the checks are reordered. Also, for some checks prior checks are important.
- Why `files_truncated` sits before checks 3–4: The checks 3 and 4 are to check if the test patch and the source contain the `.py` files. The truncated files check is before because we set the limit to 100 and if the number of files are above 100, the files which are next to the 100 are not fetched. If the only `.py` file in the test patch is in those above 100, the status for the PR will be `no_test_file` whih is wrong. A misreport will corrupt the funnel.

### Check 4: source change-type allow-list
- What check 4 guarantees: It guarantees that the source patch contain atleast one `.py` file and it's `changeType` is one from the `SOURCE_COUNTED_CHANGE_TYPES` in `utils.py`.

- Link to definition 2: localiczation ground truth is the `.py` files which are present in the source patch and their `changeType` is `MODIFIED`.
- `PatchStatus` values (from GitHub's schema):
   - MODIFIED → changes in existing files
   - DELETED → delete an existing file
   - ADDED → add a new file 
   - COPIED → the content of one file is copied bit by bit to another file, but this new path doesn't exist at pre-fix commit.
   - RENAMED → the file name is renamed and it doesn't contain any previous-path field. so it's pre-fix name can't be confirmed.
   - CHANGED → the file type is changed. Ex: regular file -> symlink.
- Fails closed: added an allow-list which includes the `changeTypes` which are considered. If a deny-list in used instead of an allow-list, it will silently accept cases which I forgot to add
- "At least one" rule and mixed PRs: A PR with `ADDED` and `MODIFIED` `changeType` on different files in the source patch passes on the `MODIFIED` one.
- Verified on PR #4876: 3 source files (all `MODIFIED`), 2 test files (both `MODIFIED`), 1 `ADDED` file under .pr/ → other. Result: `candidate`

### Why `.py` lives in `check_candidate`, not `decide_patch`
- `decide_patch` is just to check which patch the file belongs to. `check_candidate` is responsible for checking whether the candidate has met the eligibility criteria and can become an instance. So the `.py` check is the eligibility criteria that the files has to meet for the candidate to become eligible, so it is in `candidate_check.py`.

### Limitations
- Feature PRs: They are ignored as their previous versions doesn't include the files which are newly added in this PR. So,when a test patch is applied first, it fails with an import error or attribute error which is a trivial `Fail_to_Pass` which inflates the headline rate. In feature implementations, all the files in the source patch's `changeType` is `ADDED` and they are ignored as we dont get a true result of `Fail_to_Pass` output. There's no ground truth localization target
Note: Feature PR's is a POSSIBLE EXTENSION in future.

- Mixed PRs and localization ground truth: For the mixed PR's where it includes the `changeType` as `ADDED` and `MODIFIED` for different files in the source patch, the ground truth must hold the ones whose `changeType` is in allowed-list.

### Bug: `.py` requirement
- What slipped: Initially missed the `.py` check in `candidate_check.py` for the cases `no_test_file` and `no_source_file`. 
- Why the tests missed it: The tests missed them, because my PR #4876 contains `.py` files in the both test and source.  
- Takeaway: A fixture-mutation test only covers a rule if some test feeds in an input where that rule changes the output.

### Measured
- Tests: `python -m pytest` → 31 tests passed

---

## Mon Oct 26, 2026 — discovery (pagination, state, retries)

### Query shape
- Connection and arguments: connection is `repository(owner, name).pullRequests(...)`. Its arguments are `states: [MERGED]`, `orderBy: {field: CREATED_AT, direction: ASC}`, `first: $first` and `after: $cursor`. 
- Fields per node: totalCount, pageInfo { hasNextPage endCursor }, nodes {number, merged, mergedAt, baseRefName, mergeCommit {oid}, commits {totalCount}, closingIssueRefrences(first: 5){ totalCount, nodes{number, repository {nameWithOwner}}}, files(first: 100) { totalCount, nodes{path, changeType}} }
- Why `CREATED_AT ASC`: The cursor marks a position in the sort order. A PRs creation time never changes, so a cursor's position never changes. So, the pages stay identical across a run and a resume. With `UPDATED_AT` instead of `CREATED_AT ASC`, a PR edited mid-run would jump to a new position and get skipped or fetched twice.
- What a cursor encodes: cursor points to the last PR of the page that is just fetched and it encodes the PR 's sort key. When decoded, it is `cursor:v2:` + the created-at timestamp + an integer id. `after:` cursor then returns the PRs after that position.
- Why `states: [MERGED]`, and what it does to `not_merged`: it ensures that all the PR's which are fetched are merged and for any PR which is fetched, it's status cannot be `not_merged`.
- Completeness denominator: `len(statuses)` = `totalCount`, 2739 = 2739

### State design
- Shape of `state.json`: {"cursor": <points to the last PR in the current page>,
                          "next_page": <next page to be fetched>,
                          "total_count": <number of PRs in the repo>,
                          "has_next_page": <bool value defining if next page is present>,
                          "statuses": {"<owner/repo#pr_number>": <status>}
                          }
- Key format: `<Owner>/<Repo_name>#<PR_number>`
- When it is written: once per page, in a single `save_state()` call inside `record_page()` function after the page is fectched, saved and checked.
- Why statuses and cursor reach disk together: They both are the data fetched from each page during pagination. The cursor is a pointer pointing to the next page to fetch. It means, the current page entries should be updated while updating the cursor so that their statuses aren't lost. If cursor is updated before the statuses and if there is a failure in between, we lose the statuses of PR's in a page. If statuses are updated before cursor and if there is a failure in between, the cursor will be pointing to the same page leading to wasted fetch and rewrites the old entries  with the same information. They are written through atomic write where hey both land or neither does.
- Why per-page keys were rejected: we are using PR-level keys, so that when a page is re-processed, the entries are overwritten, that the funnel count will not be doubled.
- Atomic write: `record_page` updates the memory, `save_state` writes the whole new state into a temp file in the same directory. `os.replace` then swaps it in with the already existing `state.json` file. So, when there is an interruption mid-write, the old `state.json` is left untouched.The temp file has to be in the same directory because os.replace is only atomic within one filesystem.

### Retry policy
| Condition | Retried? | Wait |
|---|---|---|
| Timeout / ConnectionError | yes | wait for the time computed by `compute_backoff` based on the attempt |
| 5xx | yes | wait for the time computed by `compute_backoff` based on the attempt |
| 429 | yes | if `Retry-After`, wait according to it, else if `x-ratelimit-remaining: 0`, wait based on `x-ratelimit-reset` + 1, else computed by `compute_backoff` based on the attempt |
| 403 with `Retry-After` or `x-ratelimit-remaining: 0` | yes | if `Retry-After`, wait according to it, else if `x-ratelimit-remaining: 0`, wait based on `x-ratelimit-reset` |
| 403 without rate-limit headers | no | raises immediately |
| 401 / 404 / other 4xx | no | raises immediately |
| GraphQL `errors` in a 200 | no | raises immediately |
| After `MAX_ATTEMPTS` | no | raises immediately with runtime error right after the `MAX_ATTEMPTS` without any wait |

- Provenance: the funcitons `fetch_with_retry` and `_rate_limit_wait` are written by agent as the same logic is already written by me in my `rca-lora-scaling` project. Reusing the `compute_backoff` to handle wait time from `rca-lora-scaling` project.
- Budget check (points per page × pages vs hourly budget): 1 point per page, total of 55 pages which is a total of 55 points per the whole run again GitHub's GraphQL ratelimit of 5000 per hour. Rate limit could't have stopped this run. But, for the production level code, the rate limit handling is required where there can be too many requests.

### Limitations
- Created-order vs merge-time: 
 -> The connection is sorted by creation date and filtered to MERGED.
 -> A PR created before the cursor’s position that merges after that page was fetched lands behind the cursor.
 -> A single run detects this: totalCount on the last page exceeds the PRs processed.
 -> A resume run from the saved cursor misses it silently.
- Snapshot date: 25 October 2026 22:47:50

### Bug: double-encoding risk
- What slipped: the `reponse.text` field from GraphQL response in already in json format. I tried to encode it again before saving it to json file
- Why the tests missed it: because of a missing test which check the round trip `save_raw_page` -> `parse_page` returning a dict.
- Takeaway: `response.text` is already a JSON string, so `json.dump` of it stores a quoted string, and `json.loads` returns a str, not a dict.

### Bug: bare `repo_name`
- What slipped: initially just used `repo_name` for the candidate check instead of `owner/repo_name` which lead to 18 cross_repo_issues which is false.
- Why the tests missed it: every test passed the full name `OpenHands/software-agent-sdk`. So they didn't catch this issue.
- Takeaway: a rule is only covered when some test feeds an input where that rule changes the output.

### Bug: `next_page` saved as the current page
- What slipped: Initially, I saved the current page number as `next_page` instead of `cur_page + 1` in `state.json` file. It won't lead to any issues in the initial run. But, when there is a failure in the mid-run and the pipeline stops, it starts from the stopped page when restarted. As the next_page field is pointing to the current page now, the cursor correctly fetches the next page contents as it is pointing to it, but it rewrites the previous page content as the `page_num` is pointing to it.
- Why the tests missed it: there are no test cases to test this
- Takeaway: always store the `next_page` field as `cur_page + 1` in the `state.json` file.

### Measured
- Run: 
repo: `OpenHands/software-agent-sdk`, 2739 merged PRs (`totalCount`), 55 pages with 50 instances per page, cost per page is 1

| Status | Count |
|---|---|
| no_closing_issue | 1782  |
| candidate | 646 |
| no_test_file | 161 |
| no_source_file | 108 |
| cross_repo_issue | 29 |
| multiple_issues | 13 |
| not_merged | 0 |
| files_truncated | 0 |
| **Total** | 2739|

- Sum = `totalCount`: the sum of all the processed PR's is exactly equals to the count retuned by GraphQL API. `2739 = 2739`
- PR #4876: a valid `candidate`
- Resume test: stopped mid-run after fetching 17 pages and reran it. Exactly pickedup the state and fetched the remaining pages. compared the result with no-failure run. 
 -> Result: `True 2739 2739`
- Tests: all 31 tests passed

---

## Tue Dec 1 – Fri Dec 4, 2026 — feasibility gate (pins, gold runs)

### Pins

- Rule:
   * The rule how caps are chosen and the fallback mechanism is present in Section 8 in `DESIGN.md`.
   * A date-capped pin always installs the dependencies as they were when the code was written. So, we never pick a version with future knowledge. We only pin the packages that caused a failure because all the pins we add are the deviation from SWT-bench's environment. The more I change, the less my numbers actually mean in benchmarks. Also, a package which didn't break doesn't have any evidence for picking a version. Choosing it randomly will conflict my own rules.
   * The date-capped pins mechanism prevents choosing pins by trial and error. Picking whatever makes the gold tests pass overfits the environment to the answer.
- Exceptions:
   * **astroid 2.13/2.14:**  `setup.py` is not present, so pip needs the PEP 660 `build_editable` hook, and the Astroid's declared requirement `setuptools~=62.6` has no `build_editable` hook which is why the editable install fails. They use `setuptools==65.5.1` and `setuptools==66.1.1` respectively instead as they are the latest versions which supports `build_editable` hook that are released right before the date-cap of those instances. The install runs pip with `--no-build-isolation` to use the `setuptools==65.5.1` and `setuptools==66.1.1` instead of its declared dependency. And they are changed at the instance layer as those 2 shares the environment with other 3 `astroid` instances and if we change the environment image, the hash changes for the other 3 instances as well and they even need a rerun as the environment changes. Astroid declares `wheel~=0.37.1`, so the pin is in the declared range.
   * **pyvista:** It draws 3d graphics using `vtk==9.2.6`. vtk python modules are C++ compiled libraries. When imported, they load the system libraries `libGL.so.1` and `libXrender.so.1`. They both are not python packages and come from Ubuntu's archive server. So, apt is used to install them and there is no chance to download the date-capped version and should install only the ones present in the archive server. Initially, the images apt sources pointed at `http://archive.ubuntu.com`. On my network, they arrived corrupted. So, the fix switches the source to `https://` to download the packages. Here, only the apt libraries are the exception and not the whole pyvista package. `vtk==9.2.6` is still the date-capped version.
   * **pydicom:** Fallback case. The harness's test command uses `--no-header`, which no pytest before the caps of pydicom 1.3 and 2.0 supports (1.3's pre-cap pin, 5.0.1, failed in smoke 1). So the fallback picks `6.0.0`, the earliest release that supports it.
- Versions:
   * **v1 (837a073, 682ed5d):** Found 18 failures in 23-dev instances(`dev23_failures.md`). 10 pinned entries for the failed instances with causes. The hash check(after applying the pins): 16 env + 2 instance hashes changed. That is exactly the 18 failing instances; the 5 instances that passed run 1 kept identical hashes, so their images and results stayed valid without a rebuild.
   * **v2 (89eb36f):** smoke 1 (a gold run on 11 instances, 1–2 per pinned environment, before the full 23) ran 8 of 11 suites. The 3 that didn't: pydicom-901 and pydicom-1139 (pre-cap pytest rejects `--no-header`) and pyvista-4315 (no `libGL`). Added `pytest 6.0.0` for `pydicom 1.3/2.0` and `libgl1` for `pyvista`
   * **v3-v5 (3f4970e):** pyvista's `libgl1` + `libxrender1` via HTTPS apt with retries and file-checks. smoke runs 2-6 were followed and each run revealed a different failure case and the final run led every instance to test summary.
   * **5cb185f:** the editor reformatted the pin file and it was restored byte-identical.
- Evidence:
   * `kill_criteria/dev23_failures.md`: run 1's classification for all the 23 instances with their respective causes for cases which failed. shows all the 18 environment failures
   * `kill_criteria/pins/dev23_pins.json`: the 10 pin entries for all the 18 failures. some instances share the environments which is why it contains 10 entries. Every entry is stated with the failure reason.
   * `kill_criteria/pins/swt-bench_be12d4c_dev23-pins.patch`: the changes I applied to upstream `be12d4c` of SWT-Bench with the pin-loader and constraints. It exactly reproduces my harness(`42cea99`, same git tree `0e9905c6…`), so anyone can rebuild it.
   * `kill_criteria/pins/check_env_hashes.py`: the hash-check script which proves that the pins changes only the 18 failing instances' images.
   * `kill_criteria/evidence/pins-2026-12-03/`: all the raw outputs, release-date look-ups, hash tables v1-v5, smoke run outputs


### Gold runs

- Runs:
   * gold-dev23-2: Dec 3, 23 instances, 23 resolved, exit 0.
   * gold-dev23-3: Dec 3, 23 instances, 23 resolved, exit 0.
   * gold-dev23-cache11: Dec 4, the 11 stale-cache instances, 11 resolved, exit 0.
   * **Note:** "resolved" is the harness's own report. Gold validity is a separate check done by `gold_check.py`.
   * All 3 runs: harness `42cea99`(SWT-bench-commit `be12d4c` + my pins patch `kill_criteria/pins/swt-bench_be12d4c_dev23-pins.patch` ), `python -m src.main --dataset_name princeton-nlp/SWE-bench_Lite --split dev --predictions_path gold --max_workers 1 --run_id <id>`. `gold-dev23-cache11` also passed `--instance_ids` with the 11 stale-cache instances.
   * Run 1 (`gold-dev23-1`, Dec 1, before the pins) was 5/23 and doesn't count, as the pins changed the environment.
   * `start_run3.sh` and `start_cache11.sh` (in `kill_criteria/evidence/gold-2026-12-04/`) refuse to start a run unless every pre-flight check passes:
      * the image has `vtk 9.2.6` and both `.so` files;
      * the harness is at `42cea99` with a clean `src/`;
      * the pin file loads;
      * no outputs from an earlier attempt of the same run exist;
      * `start_cache11.sh` only: the 44 stale cache folders (11 instances × `gold_pre`, `gold_post`, `base_pre`, `base_post`) are moved to `stale_caches_run1/` first, and the run doesn't start unless 44/44 moved and 0 are left.

- Suite ran at pre-fix:
   * 23/23 instances in run 2, 23/23 instances in run 3 and 11/11 instances in cache_11, so the dev set is 20/20, against a ≥70% go/no-go bar I set before measuring.
   * all measured on the SWT-bench harness's containers, not my own sandbox (not built yet).

- Gold check:
   * `gold_check.py` (F2P fail→pass, P2P pass→pass, gold patch applied; reads only the run-scoped outputs, see the cache bug below): 23/23 gold-valid in both runs 2 and 3, listed-test statuses agree 23/23, `other-test-diffs=0`(unlisted tests which behaved identically across runs 2 and 3) on all 23. The 11 cache instances agree across 3 runs (`gold_check_r2r3.txt`, `gold_check_cache11_r2r3.txt`).
   * Cross-check from separate code (`check_run.py` → `check_run2.txt`, pytest summary lines only): every instance's listed F2P/P2P counts are ≤ its pre-fix failed/passed counts. Equal for 19 of 23; smaller for 4 (astroid-1866, sqlfluff-1517, -1625, -1763), e.g. sqlfluff-1517 lists F2P 1 and P2P 42 against 3 failed and 56 passed. The lists are a subset of the tests that ran; nothing contradicts the gold check.

- Limitations:
   * Mean coverage over run 2 is 0.8634 and over run 3 is 0.8902 even though they used the same images and caches; Unexplained.
   * The coverage in cache11 is 0.9968 and it is not comparabale as it is only for 11 instances.
   * sqlfluff-1733's shared base outputs (base_pre/base_post) have no summary line; unexplained. Its run-scoped pred outputs are fine (1 failed, 3 passed → 4 passed), and the base outputs aren't part of any Section-8 criterion in `DESIGN.md`.
   * 0 flaky means across 2 runs (3 for the 11), same images; SWT-bench's authors used 5 runs, and image rebuilds weren't tested.


### Bug: stale shared cache in the harness

- What slipped:
   * The harness stores the `gold`/`base` outputs in `run_instance_swt_logs/<patch_id>/<id>/<directives>/` folder with no run ID and no environment hash. So the later runs reuse the existing cache for those instances.
   * Run 1 wrote the outputs on the broken pre-pin environments for 11 instances(pvlib ×5, pydicom ×5, pyvista-4315) and the runs 2 & 3 silently reused them, so the harness "resolved" was partly graded against stale outputs.
   * How the bug was found: `kill_criteria/evidence/gold-2026-12-04/cache_diag.py`. The output file timestamps were older than the pins, (`2026-12-01`, run 1) and had no pytest summary line. Evidence in `kill_criteria/evidence/gold-2026-12-04/cache_diag.txt`
   * The fix: moved the stale output to `stale_caches_run1/` as evidence and regenerated them with `gold-dev23-cache11`(`kill_criteria/evidence/gold-2026-12-04/cache_diag_after.txt`) and made the gold-check read only run-scoped outputs.

- Why it went unnoticed:
   * Both runs 2 & 3 exited with code `0` and reported 23 resolved.
   * The harness gave no warning when it re-used the cache.
   * I checked result counts, but not where the each file came from.

- Takeaway:
   * A cache key must contain every input that can change the result. This harness's cache key lacked the environment.
   * A check must read an output which is produced in the current run and not whatever the folder holds.
   * Second time I've hit this: once in RCA LoRA scaling study. There I used a `lora_int_id` argument as `1` in both `LoRARequest` objects I instantiated for ft20 and ft500 adapters respectively. vLLM caches loaded adapters by `lora_int_id`, so the ft500 request silently got the cached ft20 weights. So, both sets of results came from the ft20 weights and I didn't recognize it initially as I didn't use greedy decoding. And the second time here, the harness keyed outputs by patch/instance/directives with no environment hash, so runs 2 and 3 got run 1's outputs. In both cases, `Repro-Agent` and `RCA`, the outputs looked fine which is the reason I didn't identify them initially. So, from now, before reading any result, check where each input came from (timestamps, IDs, summary lines), as `cache_diag.py` did here.


### Bug: set -e didn't stop a failed apt install (pyvista)

- What slipped:
   * The pyvista image build ran `apt-get update && apt-get install -y libgl1` under `set -e` (`kill_criteria/evidence/pins-2026-12-03/diag3.txt`).
   * In pins-smoke-3, `apt-get update` failed with "Hash Sum mismatch" errors, the build kept going, and the image had no `libGL.so.1` (`smoke3_then_run2.out` line 9: `cannot access '/usr/lib/x86_64-linux-gnu/libGL.so.1'`).
   * The fix (`dev23_pins.json`, pyvista `pre_install`): apt over HTTPS, a 5-attempt retry loop, then `test -f` on `libGL.so.1` and `libXrender.so.1` as standalone commands.

- Why it went unnoticed:
   * The rule (bash manual, `set -e`): the shell does not exit when the failing command is part of an `&&` or `||` list, except the command after the final `&&`/`||`.
   * pins-smoke-3 reported `Instances with errors: 0` and `exit=0` (`smoke3_then_run2.out` lines 2, 6); the build log only had apt's `E: Some index files failed to download. They have been ignored` (`diag3.txt` line 350). The missing library surfaced only as `ImportError: libGL.so.1` in pyvista's tests and in the pre-flight image check before run 2 (`smoke3_then_run2.out` lines 8–11: `CHECK FAILED -> run 2 NOT started`).

- Takeaway:
   * `set -e` stops the execution only when the last command in the chain (ex: `&&`) fails. Here, in the command `apt-get update && apt-get install -y libgl1`, the first command failed, so `&&` skips the second command and moves next in the execution which is why it isn't caught by `set -e`. Later, the gap was caught by the pre-flight image check before run 2. So, always check the result and not the exit status alone.
   * Trying with retry loops helps to retry when there is a connection or network error. Here, as the required libraries are fetched through `HTTP`, they are not dropped, even when they are corrupted, so trying with retry loop alone didn't help us.
   * HTTPS makes the retries useful; the file check makes sure the library exists.

---

## Sat Dec 5, 2026 — eval set v1 (dev 20, held-out 276)

### Eval set v1 (`2fe05a8`)

- Source:
   * Dev: `princeton-nlp/SWE-bench_Lite` at revision `6ec7bb89b9342f664a54a6e0a6ea6501d3437cc2`, split `dev` (23 instances).
   * Held-out: the same revision, split `test` (300 instances) minus the 24 IDs in `evals/sets/v1/swt_filter_lite.txt` (a copy of SWT-bench's `filter_cases_lite.txt` at `be12d4c`) = 276.
   * The 276 match `nmuendler/SWT-bench_Lite_bm25_27k_zsb` at `2c5fc9df` exactly: 0 IDs on only one side, 0 duplicates (`manifest.json`, `zsb_cross_check`). Dev and held-out share 0 IDs.
- Eligible: all 23 dev instances are gold-valid (Dec 1–4 entry, gold check), so 23 are eligible and no test instance was needed to cover a shortfall.
- Draw (`evals/sets/v1/draw.py`):
   * seed `20261204`, fixed before the draw; key = `sha256(f"{seed}:{instance_id}")` as hex; sort the 23 by key, keep the first 20.
   * unused: `pvlib__pvlib-python-1707`, `pydicom__pydicom-1256`, `sqlfluff__sqlfluff-2419`.
- Frozen:
   * `manifest.json` records both dataset revisions, the filter file's sha256, the draw rule, the counts and a sha256 of each ID file. v1 does not change after this commit; any change is v2.
   * The loader (`evals/load.py`) raises if an ID file's hash or count doesn't match the manifest, or if the manifest belongs to another version.
   * `python -m evals.load --check v1` loads both splits from the pinned revisions and re-runs the held-out cross-check: `OK` (`kill_criteria/evidence/eval-set-v1/check_v1.txt`).
- Agent view (`AGENT_FIELDS` in `evals/load.py`):
   * the agent sees: `instance_id`, `repo`, `base_commit`, `problem_statement`, `version`, `created_at`.
   * grader only: `patch`, `test_patch`, `FAIL_TO_PASS`, `PASS_TO_PASS`, `environment_setup_commit`.
   * hidden: `text`, `hints_text`, and any field added later, until I approve it.
- Tests: `tests/test_eval_load.py`, 15 tests on offline fixtures.
- Agent-written code: The files `evals/hf.py`, `evals/ids.py`, `evals/load.py`, `evals/sets/v1/draw.py`, `kill_criteria/evidence/gold-2026-12-04/cache_diag.py`, `kill_criteria/evidence/gold-2026-12-04/check_run.py`, `kill_criteria/evidence/gold-2026-12-04/gold_check.py` and `tests/test_eval_load.py` are written by Claude Code under my review.
- Hash ranking - hash is used instead of `random.sample`, because hash value never changes unless the seed or the instance id changes and `random.sample` doesn't guarantee the same value for a seed value across python versions. Also, anyone can recompute it in any language.
- Hidden fields - the field `hints_text` is hidden from the agent view as it contains clues from the comments in the issue which points to the fix. Also, the `text` field is hidden, as it is the code retrieved by `BM25` and is only present in SWT-Bench variant. In live issues, a maintainer has access to none of these, so the agent should get only what a maintainer gets when the issue arrives.
- Split: the held-out set comes from the test-set and the eval-set comes from the dev-set. The harness and the numbers are solely tuned on the dev set and no data from test is used for this purpose. So, the numbers computed from held-out set doesn't overstate any claim as they aren't used to tune the numbers and harness. And the leaderboard comparison is entirely on test-set.

---

## Mon Dec 7 – Fri Dec 18, 2026 — Env-Check on dev 20

### Sandbox (`repro_agent/sandbox.py`, `2c230d4`)

- What it does: `run(image, argv, limits, stdin_bytes=None)` starts one fresh container per call and returns a `RunResult`: exit code, timeout flag, out-of-memory flag, duration, capped output, total output bytes, a truncation flag and errors.
- Security policy, fixed in the code and never set by the caller: `--user 1000:1000`, `--cap-drop ALL`, `--security-opt no-new-privileges`, `--network none`. The sandbox holds no repo facts; the image, the command and stdin come from the caller.
- Limits (`Limits`): memory (`--memory-swap` equal to `--memory`, so no swap), processes (`--pids-limit`), CPUs (`--cpus`), a wall-clock timeout and an output cap. `Limits` rejects booleans, wrong types, non-finite values and values ≤ 0.
- Lifecycle:
   * each container gets the label `repro-agent=1` and a `repro-` name with 12 random hex characters;
   * the deadline is enforced from outside the container: at the timeout the sandbox runs `docker kill`;
   * `docker inspect` reads the out-of-memory flag and the exit code before `docker rm -f` removes the container;
   * Docker's own commands (`kill`, `inspect`, `rm`) time out at 30 s.
- Output: stdout and stderr merged; above the cap it keeps the first half and the last half with a `[... N bytes truncated ...]` marker, and still counts every byte.
- `exit_code` is `None` only when no container ran (Docker missing, daemon down, image missing, inspect failed). It never means "tests failed".
- Tests: 125 unit tests in `tests/test_sandbox.py`, plus 14 live Docker tests in `tests/test_sandbox_docker.py` (skipped when no Docker daemon is reachable). After every live test, a check asserts that no container with the label is left behind.
- Controls shown by the live tests:
   * a connect to a public IP fails with `Network is unreachable`;
   * a loop starting 100 processes stops at a 64-process limit before the deadline;
   * `sleep 60` with a 2 s deadline is reported as timed out;
   * a memory hog running as PID 1 exits 137, not as a timeout;
   * the container runs as uid 1000;
   * 1 MB of output with a 64 KiB cap is truncated and fully drained.
- Measured (Dec 11, Docker 29.10.1, cgroup v2): the out-of-memory flag was true in 9 of 10 identical PID-1 memory kills. When the killed process is a child, `sh` survives and exits 0, so the exit code hides the kill.
- Agent-written code: The test data was drafted by Claude in chat whereas the whole sandbox.py and the test-suite was handwritten by me.
**Note**: In the security policy using `--user 1000:1000` alone leave the non-root user with  0 usable capabilities. But it can gain back upto 14 capabilities through a `setuid-root` program such as `sudo` if the image has that command. To prevent the process from gaining the capabilities we use `--security-opt no-new-privileges`. By using `--cap-drop ALL` alone, the process is still uid 0, so it owns every root owned file in the image. So, all three flags are used together to prevent the process to run as root and becoming root.

### Images (`repro_agent/images.py`, `ef070a0`)
- `images.py` maps each dev instance to the image gold run 3 (`gold-dev23-3`) used, from that run's `image_build_dir` link (`:` → `__`, harness `src/utils.py:261`).
- The env and instance hashes, recomputed with the harness at `42cea99` (`be12d4c` + my pins patch), must equal the hashes in the image name, and the image must exist: 20/20 match, 20/20 exist.
- Each image is tagged `repro/<id>:<env_hash>-<instance_hash>`; `evals/images/dev20.json` holds 20 entries with 20 distinct image IDs; `resolve` returns the tag only if it still points at the recorded image ID.
- Mutation: `{22}` → `{21,22}` in `KEY_RE` → 1 failed.
- Claude Code wrote `images.py` and `tests/test_images.py` (29 tests) under my review.
- Initially, the recipe hashes are recomputed and checked against the ones in the `image_build_dir` link, both in the dry run and with `--apply`. If any of them doesn't match, none of them will be tagged. During an instance run, the image ID in `dev20.json` is compared with the one the repo's own tag points to. If they don't match, `resolve()` raises an `ImageError`. We always rely on the image ID rather than the SWT-bench name or the repo's own tag, because the SWT-bench name moves if the image is rebuilt, and the repo's own tag can be moved by anyone using `docker tag`. But the ID cannot be moved and it always stays the same.
- Limit: Someone can rebuild the images between the last gold run and the `--apply` which cannot be noticed by the chain as the tags now will be pointing to the newly created images and not to the ones in the last gold run. As the same recipe is used to create the images, the hashes still match and nothing is raised; the old names(SWT-Bench names) will be now pointing to the new images and tags are created only during `--apply`, so they also point directly to the new images.

### Bug: the harness never cleans up images
- `src/docker_utils.py:332–340` at `be12d4c`: `should_remove` only matches image names starting with `sweb.` (SWE-bench's prefix). This harness names every image `exec.base…`, `exec.env…` or `exec.eval…` (`src/exec_spec.py:133, 144, 154`), so `--cache_level` and `--clean` never remove an image.
- On my machine: the Dec 1 build log says `Removed 0 images`; on Dec 7, 70 images took 83.95 GB.
- Filed upstream: https://github.com/logic-star-ai/swt-bench/issues/55

### Which tests count (`repro_agent/runspec.py`)
- `env_check_targets` (`7b2c38b`) picks the test files a PR touches that exist at the pre-fix commit (the `a/` path); if none, the new files' folders; if neither, it raises.
- Dev 20: 18 single files; pydicom-901 → `pydicom/tests`; sqlfluff-1733 → `test/rules/std_L016_L36_combo.py` (a rename; only the old name exists before the fix).
- Mutation: `.endswith(".py")` → `True` → 3 failed.
- `build_env_check` (`ae505e0`): activation, `cd /testbed`, an import guard that stops with exit 13 unless the package imports from `/testbed/`, pytest last; exit codes 10–13. Mutation: `/testbed/*` → `*/testbed/` → 2 failed.
- Tests: 41 in `tests/test_runspec.py`.
- The import guard: when the script tries to import the package, it exits 12 if the package cannot be imported and exits 13 if the package is imported from anywhere outside `/testbed/`. If a package imported from outside is accepted and doesn't exit, the measurement is not on the pre-fix commit and the results would be meaningless.

### Result parser (`repro_agent/pytest_results.py`, `8018763`, `9df99a8`)
- Turns pytest `-rA` output into counts (from the final summary line only) and per-test results (from the short-summary section only); an unknown summary format raises.
- Tested on six real outputs, including pytest 6.0.0 (pydicom-901) and 8.4.2 (marshmallow-1343); 37 tests in `tests/test_pytest_results.py`.
- Mutations: header search starting at the end instead of before the summary → 1 failed (`[summary, header]` case); reading from the top instead of after the header → 1 failed (captured-output case).
- Claude drafted the test data and the throwaway check scripts; I wrote the functions and the tests.
- What the parser guarantees: The `counts` always comes from the summary. The summary line survives truncation because the cap keeps the tail of the output even if the output is truncated. The `results` comes from the short test summary section. It records each nodeid along with its status. The text above the header section can't inflate them.
- Known limits: folded SKIPPED lines carry no node IDs (counts only); node IDs with an unbalanced `[`; lines in the section that aren't status lines are skipped silently; the pytest version varies across images. 

### Environment-check verdict (`repro_agent/env_check.py`, `3a6d8e0`)
- Turns one sandbox `RunResult` into one verdict: passed or not, a bucket, a label (environment or harness), a reason, the parsed pytest report and flags.
- Order, first match wins: timeout → out-of-memory flag (any exit code) → never started (no exit code) → exit 137 with no timeout and no memory flag → guard exits 10–13 → pytest exits 2 and 3 (environment) → pytest exits 4 and 5 (harness) → exits 0 and 1, the only ones parsed → any other exit code (harness).
- Pass rule: exit 0 or 1 and the summary line shows at least 1 passed. Failures and errors next to it are allowed: pydicom-901 passes with 1 failed, 6 errors and 1168 passed.
- No summary line → harness (for example, pytest missing from the image's env). An unknown summary word → harness, with the parser's message. 0 passed → environment; on exit 0 the reason says "all skipped".
- Flags, not failures: `truncated`; `oom_during_timeout`; `passed_count_mismatch` when the PASSED entries in the short summary differ from the summary line's count.
- Tests: 29 in `tests/test_env_check.py`, on the marshmallow-1343 and pydicom-901 outputs plus synthetic outputs (all skipped, all failed, a non-UTF-8 byte, pytest missing, empty output, an unknown summary word, output cut the way the sandbox cuts it, 1 passed + 1 failed).
- Mutation: the pass rule `>= 1` → `> 1` → 1 failed (the 1-passed case).
- Claude drafted the test data and the throwaway check scripts; I wrote the verdict function and the tests.
- Why each decision:
   * unknown exit codes are labeled as a `harness` failure because all the environment failures are handled and anything unknown means, it's the job of the harness to handle it.
   * the count in `counts` field might mismatch from the count computed from the `results` field as the output will be truncated when it exceeds the cap. So, we just flag it instead of raising it.
   * `all skipped` case is labeled as  `environment` as 0 tests run in the environment, so we cannot confirm that the instance runs in the environment.
   * `exit 137` without the memory flag means the process got SIGKILL which could come from memory killer, from `docker kill` or anything else outside these two. As per the order, the timeout case is ruled out. In an evidence run the memory flag missed 1 out of 10 real memory kills. So, "no flag" doesn't prove not a memory kill. The verdict can't tell the reason, so it is labeled as `harness` as the harness has to find out the root cause. 
- What `passed` guarantees: exit code 0 or 1, contains a pytest summary line with atleast 1 test passed. Every not-passed verdict carries a label and a non-empty reason which helps to diagnose.

### Measurement script (`evals/env_check_run.py`, `4bcdd37`)
- Runs the environment check on every instance of an eval split: it resolves the image (the tag must still point at the recorded image ID), runs the test files the PR touches at the pre-fix commit in the sandbox, saves the raw output, then classifies it.
- Each run writes one JSON to `evals/results/`, named with the eval-set version, the split and a timestamp (one row per instance, plus a summary with the commit, a dirty-tree flag, the limits and `--only`), and the raw pytest output of every instance in a folder next to it.
- An instance that raises becomes a harness row (bucket `exception`); the run goes on, and the denominator stays at the number of instances.
- It stops with exit 2 before loading any data when Docker is unreachable or `--only` matches nothing.
- Tests: 7 in `tests/test_env_check_run.py` (a passed row, a timeout row, an exception row, a mixed summary, three invalid totals). Mutation: counting flags without skipping rows that have none → 1 failed (the mixed summary).
- Before the commit, two bugs raised inside the per-instance `except` and would have turned every instance into a fake `exception` row: a call with missing arguments (found when Claude ran my `main` against fakes in review) and a local name shadowing an imported function (`UnboundLocalError`, found by the throwaway check with fake Docker, fake image lookups and a fake sandbox).
- Claude drafted the test data and the throwaway check scripts, gave the one line for the dirty-tree check on request, and tightened my docstring's wording; I wrote the functions and the tests.
- The 70% bar over 20 instances was set prior to the run, so that I dont change the count later just to meet the requirement.
- All the outputs of instances and their verdicts were recorded per version. If we stop at a failing instance, it is a partial run and the `share` field no longer computes over the number of instances. So, we dont stop at a failing instance as it records a partial run.
- The `share` field in the record is `passed` / `total`. Here, `passed` is the number of instances that passed the env-check and `total` is the total number of instances in the env-check. The denominator always stays the same despite number of instances `passed` and number of instances `failed` as everything is recorded.
- `exit 0` means every instance had got a row in the record.

### Measured (results in `96e3247`)
- Environment check on eval set v1, dev split (20 instances), script at `4bcdd37`, clean working tree: 20/20 pass (bar 14/20, set before the run). 19 exit 0; pydicom-901 exits 1 with 1 failed, 6 errors and 1168 passed. sqlfluff-1733 runs under its old file name: 3 passed. No flags, no Docker errors, 20 distinct image IDs.
- Limits per run: 4 GiB memory, 512 processes, 2 CPUs, 900 s, 8 MiB output. Sum of run times 86.4 s with the images already on disk; slowest instance 11.9 s (sqlfluff-1625).
- Results: `evals/results/env_check_v1_dev_20261218-160255.json` and the raw outputs next to it (3.6 MB).

### AGENTS.md changes
- `70c1813` (Dec 11): `repro_agent/sandbox.py` marked as hand-written core. Agents may not modify it, and it must never hold repo facts (`/testbed`, `conda`, `pytest`, test files, repo names).
- `f091822` (Dec 12): memory and CPU limits removed from the list of security policies (they are resource limits, set per run), and a line added saying `exit_code` `None` means no container ran, never "tests failed".
- The above two rules were preventive and not rules written from agent failures.

### Upstream issues (`logic-star-ai/swt-bench`, at `be12d4c`)
- #54 `prepare_images.py` fails on import; #55 `--cache_level`/`--clean` never remove an image; #56 base coverage on removed lines is read from the post-fix run (filed Dec 19); #57 gold/base outputs reused across runs because the cache key has no run ID or environment hash (filed Dec 20).

### Known limits
- pydicom-901 passes with 1 failed and 6 errors; their cause is not yet confirmed against the gold log.
- The out-of-memory flag missed 1 of 10 PID-1 memory kills, and a killed child can hide behind exit 0.
- Not measured: whether pytest runs as PID 1 inside the env-check script; cold-build time (the run used images already on disk).
- 0 LLM calls so far: no agent number yet.

---

## Tue Dec 22, 2026 — README, license, requirements

- `ccb04e1` adds `README.md`, the MIT `LICENSE`, `THIRD_PARTY_NOTICES.md` (SWT-bench's license, for the filter list and the pins patch) and `requirements.txt` (`datasets==5.2.0`, `huggingface_hub==2.5.0`, `pytest==9.2.0`).
- `mining/` also needs `requests` and `python-dotenv`; they are not in `requirements.txt`.
- Claude wrote the README; I reviewed it and checked every number against its source.

---

## Fri Dec 25, 2026 — fail-to-pass metric, part 1

### Test statuses and buckets (`repro_agent/fail_to_pass.py`)
- `status_map` gives each test one letter: `P` if every entry is PASSED, else `F` if any entry is FAILED, else `X` (ERROR, XFAIL, XPASS, or PASSED together with ERROR).
- `transitions` compares the letters from before and after the fix and puts each test into one of five buckets: `FAIL_TO_PASS`, `PASS_TO_PASS`, `FAIL_TO_FAIL`, `PASS_TO_FAIL`, `UNMATCHED`. A test missing from one run counts as `X` there.
- The bucket rule is SWT-bench's (`src/grading.py:155–180` at `be12d4c`).
- Tests: 24 in `tests/test_fail_to_pass.py`, including the real marshmallow-1343 output.
- Mutations: reading only the tests from before the fix, and removing the sort → 2 failed, one test for each.
- Claude gave the spec and the test inputs; I wrote the functions, the tests and the expected values.
- Not built yet: the rule for a whole instance and the stricter version of the metric. No agent score yet.
- A missing test before the fix is considered `X` and not skipped because it can be the one which matters for the `fail-to-pass` score of the agent. If it is skipped, the score will be reduced even though the agent did the correct thing.
- The `transitions` guarantees that every test falls into one bucket and none of the buckets share an entry and no test is ever dropped.
- What this rule can still get wrong: `f2p_swt` counts a test as `fail-to-pass` even when it failed before the fix only because of an import error for something outside the repo's own package. It checks that the test failed before and passed after, not why. `f2p_strict` will reject this case. Details below.
- `AGENTS.md`: marked `repro_agent/fail_to_pass.py` as hand-written core that agents may not modify. This is preventive, not a response to an agent failure.

### Two versions of the metric (decided Dec 20, not built yet)
Both will be reported side by side.
- `f2p_swt`: SWT-bench's own rule, so the number can be compared with published results. It checks that a test failed before the fix and passed after it, but not why.
- `f2p_strict`: my stricter version. An instance counts only if all four hold:
   1. It passes `f2p_swt`.
   2. It is stable: 3 runs before the fix agree with each other, and so do 3 runs after it. If not, it is labelled flaky and reported separately.
   3. It touches the fix: at least one fail-to-pass test runs a line that the fix changed inside a function body. `def` and `class` lines don't count, because they run on import.
   4. It fails for a usable reason: the failure before the fix is not an import error for something outside the repo's own package. An import error inside the package is allowed, because it can be the bug itself.
- Known limit: a test can meet all four and still check the wrong behaviour. Only reading the failures can catch that.

---

## Sat Dec 26, 2026 — fail-to-pass metric, part 2

### Instance rule (`swt_verdict` in `repro_agent/fail_to_pass.py`)
- `swt_verdict` compares the agent's run with the base run (the repo's own tests, before and after the real fix) and gives one answer per instance: resolved or not, plus four sorted tuples of test names: `added_f2p`, `missing_f2p`, `added_p2f`, `added_f2f`.
- Resolved needs all three: no fail-to-pass test from the base run is missing, nothing is added to `PASS_TO_FAIL` or `FAIL_TO_FAIL`, and at least one test is added to `FAIL_TO_PASS`.
- The rule is SWT-bench's (`get_resolution_success`, `src/grading.py:205–222` at `be12d4c`). Like SWT-bench, it does not read `PASS_TO_PASS` or `UNMATCHED`.
- Tests: 9 more in `tests/test_fail_to_pass.py`, 33 in total: seven agent cases for the yes/no answer, one for the four tuples, one that the verdict can't be changed.
- Mutations: ignoring missing fail-to-pass tests, and not subtracting the base run's fail-to-fail tests → 1 failed each.
- Claude gave the spec and the test inputs; I wrote the function, the tests and the expected values.
- This finishes the rule for `f2p_swt`. `f2p_strict` and the code that runs the tests before and after the fix are not built yet. No agent score yet.
- Corrected the SWT-bench line range in the Dec 25 entry.
- Why a "no" carries the test names: even when the `resolved` field in the verdict is `False`, we need to know the exact reason for which the case is not considered for fail-to-pass.
- Why the agent's run is compared with the base run: If we looked only at the agent's run, in a case where the test which is already present failed on the old code and passed after, the agent gets the credit even though it didn't write the test. In the case where the test which is already present fails on both old and new code, the agent gets blamed for the wrong reason.
- What this rule can still get wrong: The rule above can still go wrong when the tests go from fail-to-pass but for the wrong reason without reproducing the actual bug. Because, the rule just reads if the test went from `X` or `F` to `P` and not the exact reason whether it reproduces the bug.


### Failure records (`read_failures` in `repro_agent/pytest_results.py`)
- `read_failures` reads pytest's XML report (`--junitxml`) and returns one record per failure: class name, test name, phase (`call`, `setup`, `teardown` or `collection`), message and traceback.
- Design change: the plan was to read this from pytest's printed output. Claude tried both and found that two tests with the same name in different files get the same heading there, and that the short summary cuts long messages. I switched to the XML report.
- A report with `<!DOCTYPE`, a broken report and an unknown error message all raise `ValueError`.
- Bug found in review: an `<error>` without a message raised `AttributeError` instead of `ValueError`. The test for it failed before the fix and passes after.
- Tests: 11 in `tests/test_read_failures.py`, two of them on real pytest reports made from a small throwaway project (`tests/fixtures/junit/`).
- Mutations: removing the `<!DOCTYPE` check, and labelling setup errors as `call` → 1 failed each.
- Claude gave the spec, the test inputs and the expected values for the two real reports; I wrote the function and the tests.
- Not built yet: getting the error type out of a record, and producing the report inside the sandbox.
- Known limit: the test code runs in the same process that writes the report, so it could forge it.
- Why XML and not the printed output: In printed output, 2 different files containing tests of same names cannot be differentiated when they are missing from the failure heading, whereas in XML output, the fields are properly arranged and they are easy to extract without writing any own regex. Also, in the normal output, the error messages in the test summary will be truncated when it exceeds the cap.
- Why a report with `<!DOCTYPE` is refused: a small report can expand hugely when parsed(billion laughs) and these shortcuts can only be defined inside a `<!DOCTYPE` block and pytest reports never have one.

---

## Sun Dec 27, 2026 — error type of a failure

### Error type (`error_type` in `repro_agent/pytest_results.py`, `c19a7bc`)
- `error_type` takes one failure record and returns the name of the exception, for example `TypeError` or `test_m.Custom`. It returns `None` when there isn't one.
- Call, setup and teardown failures: the name is the part of the message before the first colon. For setup and teardown, pytest's own wrapper text is removed first. A bare `assert` has no name in the message, so it is returned as `AssertionError`.
- Collection failures: pytest's message is only `collection failure`, so the name comes from the traceback. The rule is the last group of `E` lines, and in it the first line that isn't indented further.
- The very last `E` line is not enough: for an `ImportError` with a message over several lines, it would return `numpy` as the type.
- There is no list of known exceptions. Any valid Python name counts, so exceptions defined in a repo are found too.
- Tests: 22 in `tests/test_error_type.py`, two of them on the real pytest reports.
- Mutation: accepting any message that starts with `assert`, without the space after it → 1 failed.
- Claude gave the spec, the test inputs and the test ids; I wrote the function, the tests and the expected values.
- Not built yet: grouping the types into categories, and producing the report inside the sandbox.
- Why it returns `None` instead of a guess: if the code returns any wrong failure type, it is put into a wrong group in error analysis. So, it will affect the `fail-to-pass` score for `f2p_strict` metric. It doesn't affect `f2p_swt` as it doesn't consider the failure type and just counts fail-to-pass.
- What the error type can't tell me about a failure: when the agent's test fails with the same type as the actual bug, then it can't be differentiated and we cannot prove that the test actually reproduced the bug. 

### Build order of the metric
- The first number will use `f2p_swt` only and will be labelled as SWT-bench's rule. The two conditions of `f2p_strict` that need extra test runs (3 runs per side, and touching the fix) come straight after it. The design in the Dec 25 entry doesn't change.
- Why in this order: The `f2p_strict` needs to rerun the test cases for another two times. The rerun reuses the test cases which are already written by the agent during the first run and the agent is not called again. Also, `f2p_strict` needs `coverage` which checks if atleast one new fail-to-pass test written by the agent runs a changed line. The `coverage` is not required by `f2p_swt`.

### A broken test file can hide the others
- If a test file can't be imported before the fix, pytest stops and runs nothing. Passing tests in the other files are then missing from that run, count as `X`, and become fail-to-pass after the fix.
- Claude tried it on pytest 6.0.0 and 8.4.2 with my metric code: a file from the agent with one import and no test was resolved. SWT-bench's rule gives the same answer.
- Decision: `f2p_swt` keeps SWT-bench's rule and command. `f2p_strict` needs proof that a test failed before the fix: the test itself failed or errored, or its own file couldn't be imported and the test is new.
- Why not change the pytest command: `f2p_swt` stays comparable with the SWT-bench and `f2p_strict` gives the honest result, so we compute both.

### Which files the base run uses
- The base run gets the test files named in the agent's patch, as in SWT-bench. A file the agent created doesn't exist there yet, so pytest runs nothing (exit code 4) and the base run is empty.
- This matters only when the agent adds a new file and also edits an existing one. Claude tried it on pytest 6.0.0 and 8.4.2 with my metric code: a test that always fails was counted against the agent, and a correct reproduction was not resolved.
- Decision: `f2p_swt` keeps SWT-bench's base run. When a patch edits an existing test file and also adds a new one, the runner flags it and makes a second base run with only the files that already exist. `f2p_strict` will use that second run, so in these cases it can say yes where `f2p_swt` says no.
- In dev 20, 18 of the 20 real fixes edited an existing test file.
- Why the agent may still edit existing test files: In production, most of the times, it is adding new test cases or editing existing ones in existing test files. In very rare cases, a new test file is added. So, for the agent to be production ready, it should be able to edit existing files.

### Checking the metric with useless agents
- Claude ran six agents that reproduce nothing through my metric code, on pytest 6.0.0 and 8.4.2. SWT-bench's rule accepted five of them: a failing import added to an old file, a crashing leftover script, a broken file that hides a passing test, a test skipped before the fix, and a test whose name exists only after the fix.
- The cause is the same in all five: a test that is missing before the fix counts as failed.
- With the new rule, `f2p_strict` would reject all six and still accept three honest cases. It is not built yet.
- If the run before the fix crashes and gives no results, every test that passes afterwards looks like fail-to-pass. The runner will label such a run and not grade it.
- These agents become a permanent check: the metric has to say no to them, not only yes to the real tests.
- Why a metric needs cases it must reject: the 20 real tests only show that the metric can say yes. A broken metric that always says yes would also get 20/20 on them. Only useless agents show whether it can say no.