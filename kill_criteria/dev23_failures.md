# Dev 23 gold run 1 — failure classification

Run: `gold-dev23-1` (Tue Dec 1, 2026) · harness logic-star-ai/swt-bench @ be12d4c · dataset nmuendler/SWT-bench_Lite_bm25_27k_zsb @ 2c5fc9df · host: laptop WSL2, local image builds.
Result: 5 resolved / 11 unresolved / 7 error (of 23).

**Suite ran at pre-fix** = pytest printed a final summary line in `pred_pre__gold/<id>/test_output.txt`. A test_output file alone does not count.
**Network at test time:** yes for all 23 — `eval.sh` runs `python -m pip install -e .` inside the eval container before the tests.

| instance | repo | version | status | image built? | suite ran at pre-fix? | class | cause | evidence (log line) |
|---|---|---|---|---|---|---|---|---|
| marshmallow-code__marshmallow-1343 | marshmallow-code/marshmallow | 2.20 | resolved | yes | yes | — | gold patch valid | 1 failed, 24 passed, 2 warnings in 0.33s |
| marshmallow-code__marshmallow-1359 | marshmallow-code/marshmallow | 3.0 | resolved | yes | yes | — | gold patch valid | 1 failed, 76 passed, 1 warning in 0.51s |
| pvlib__pvlib-python-1072 | pvlib/pvlib-python | 0.7 | unresolved | yes | no | dependency drift | numpy 2.0.2 installed (unpinned); `np.Inf` removed in NumPy 2.0 -> conftest import fails | E   AttributeError: `np.Inf` was removed in the NumPy 2.0 release. Use `np.inf` instead. |
| pvlib__pvlib-python-1154 | pvlib/pvlib-python | 0.8 | unresolved | yes | no | dependency drift | numpy 2.0.2 installed (unpinned); `np.Inf` removed in NumPy 2.0 -> conftest import fails | E   AttributeError: `np.Inf` was removed in the NumPy 2.0 release. Use `np.inf` instead. |
| pvlib__pvlib-python-1606 | pvlib/pvlib-python | 0.8 | unresolved | yes | no | dependency drift | numpy 2.0.2 installed (unpinned); `np.Inf` removed in NumPy 2.0 -> conftest import fails | E   AttributeError: `np.Inf` was removed in the NumPy 2.0 release. Use `np.inf` instead. |
| pvlib__pvlib-python-1707 | pvlib/pvlib-python | 0.9 | unresolved | yes | no | dependency drift | numpy 2.0.2 installed (unpinned); `np.Inf` removed in NumPy 2.0 -> conftest import fails | E   AttributeError: `np.Inf` was removed in the NumPy 2.0 release. Use `np.inf` instead. |
| pvlib__pvlib-python-1854 | pvlib/pvlib-python | 0.9 | unresolved | yes | no | dependency drift | numpy 2.0.2 installed (unpinned); `np.Inf` removed in NumPy 2.0 -> conftest import fails | E   AttributeError: `np.Inf` was removed in the NumPy 2.0 release. Use `np.inf` instead. |
| pydicom__pydicom-1139 | pydicom/pydicom | 2.0 | unresolved | yes | no | env spec gap | pytest is not in the env spec and nothing installs it | ImportError: No module named pytest |
| pydicom__pydicom-1256 | pydicom/pydicom | 2.1 | unresolved | yes | no | env spec gap | pytest is not in the env spec and nothing installs it | ImportError: No module named pytest |
| pydicom__pydicom-1413 | pydicom/pydicom | 2.1 | unresolved | yes | no | env spec gap | pytest is not in the env spec and nothing installs it | ImportError: No module named pytest |
| pydicom__pydicom-1694 | pydicom/pydicom | 2.3 | unresolved | yes | no | env spec gap | pytest is not in the env spec and nothing installs it | ImportError: No module named pytest |
| pydicom__pydicom-901 | pydicom/pydicom | 1.3 | unresolved | yes | no | env spec gap | pytest is not in the env spec and nothing installs it | ImportError: No module named pytest |
| pylint-dev__astroid-1196 | pylint-dev/astroid | 2.12 | resolved | yes | yes | — | gold patch valid | 2 failed, 24 passed in 1.50s |
| pylint-dev__astroid-1268 | pylint-dev/astroid | 2.9 | resolved | yes | yes | — | gold patch valid | 1 failed, 91 passed, 5 skipped, 1 warning in 6.54s |
| pylint-dev__astroid-1333 | pylint-dev/astroid | 2.10 | resolved | yes | yes | — | gold patch valid | 1 failed, 46 passed, 1 warning in 0.95s |
| pylint-dev__astroid-1866 | pylint-dev/astroid | 2.13 | error | env yes, instance no | no | tooling drift | current pip requires PEP 660 editable hook; repo build backend at this commit lacks it -> instance image build fails | ERROR: Project file:///testbed uses a build backend that is missing the 'build_editable' hook |
| pylint-dev__astroid-1978 | pylint-dev/astroid | 2.14 | error | env yes, instance no | no | tooling drift | current pip requires PEP 660 editable hook; repo build backend at this commit lacks it -> instance image build fails | ERROR: Project file:///testbed uses a build backend that is missing the 'build_editable' hook |
| pyvista__pyvista-4315 | pyvista/pyvista | 0.39 | unresolved | yes | no | dependency drift | vtk 9.6.2 installed (unpinned); removed class -> import fails | ImportError: cannot import name 'vtkCompositePolyDataMapper2' from 'vtkmodules.vtkRenderingOpenGL2' |
| sqlfluff__sqlfluff-1517 | sqlfluff/sqlfluff | 0.6 | error | no (env build failed) | no | dependency gone | `types-pkg_resources` has no installable version on PyPI -> env image build fails | ERROR: No matching distribution found for types-pkg_resources |
| sqlfluff__sqlfluff-1625 | sqlfluff/sqlfluff | 0.6 | error | no (env build failed) | no | dependency gone | `types-pkg_resources` has no installable version on PyPI -> env image build fails | ERROR: No matching distribution found for types-pkg_resources |
| sqlfluff__sqlfluff-1733 | sqlfluff/sqlfluff | 0.6 | error | no (env build failed) | no | dependency gone | `types-pkg_resources` has no installable version on PyPI -> env image build fails | ERROR: No matching distribution found for types-pkg_resources |
| sqlfluff__sqlfluff-1763 | sqlfluff/sqlfluff | 0.6 | error | no (env build failed) | no | dependency gone | `types-pkg_resources` has no installable version on PyPI -> env image build fails | ERROR: No matching distribution found for types-pkg_resources |
| sqlfluff__sqlfluff-2419 | sqlfluff/sqlfluff | 0.8 | error | no (env build failed) | no | dependency gone | `types-pkg_resources` has no installable version on PyPI -> env image build fails | ERROR: No matching distribution found for types-pkg_resources |

## Summary

- Suite ran at pre-fix: **5 / 23 candidates (22%)**, all 5 the resolved ones. The dev 20 is not formed yet: per DESIGN #8 (7b9dbb0) it is the candidates passing both gold runs; after gold-dev23-1, 5 of 23 can still qualify. Measured on all 23 candidates before selection, against the 70% bar.
- All 18 failures are environment-side. Instance defects (bad test_patch / F2P lists): **0**. Date bombs: **0**.
- Causes by count: dependency drift 6 (pvlib ×5 numpy 2, pyvista ×1 vtk) · env spec gap 5 (pydicom, no pytest) · dependency gone 5 (sqlfluff, types-pkg_resources) · tooling drift 2 (astroid, PEP 660 editable install).
- Each cause is shared by every failing instance of that repo; so failures come in whole-repo blocks, not one-offs.
- Benign in all 32 test outputs, including the resolved ones: trailing `git apply /root/pre_state.patch` → `error: unrecognized input`.
- No instance excluded. No instance field (test_patch, FAIL_TO_PASS, PASS_TO_PASS) edited.