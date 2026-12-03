import json, urllib.request
try:
    from packaging.specifiers import SpecifierSet; from packaging.version import Version
except ImportError:
    from pip._vendor.packaging.specifiers import SpecifierSet; from pip._vendor.packaging.version import Version
def releases(pkg):
    import time
    for i in range(6):
        try:
            with urllib.request.urlopen(f"https://pypi.org/pypi/{pkg}/json", timeout=60) as r:
                return json.load(r)["releases"]
        except OSError as e:
            print(f"   retry {i+1} {pkg}: {e}", flush=True); time.sleep(2 * (i + 1))
    raise SystemExit(f"PyPI unreachable for {pkg}")
def pick(pkg, cap, py, tag=None, allow_yanked=False):
    rows = []
    for v, files in releases(pkg).items():
        try: ver = Version(v)
        except Exception: continue
        if ver.is_prerelease: continue
        ok = []
        for f in files:
            if f.get("yanked") and not allow_yanked: continue
            rp = f.get("requires_python")
            if rp:
                try:
                    if py not in SpecifierSet(rp): continue
                except Exception: pass
            if tag and not (tag in f["filename"] and "manylinux" in f["filename"] and "x86_64" in f["filename"]): continue
            ok.append(f)
        if not ok: continue
        up = min(f["upload_time_iso_8601"] for f in ok)
        if up < cap: rows.append((ver, up, any(f.get("yanked") for f in ok)))
    rows.sort()
    if not rows: return f"{pkg} -> NONE before cap"
    ver, up, y = rows[-1]
    return f"{pkg:20s} py{py:5s} cap {cap}Z -> {ver} (first upload {up[:19]}Z{', YANKED' if y else ''})"
CASES = [
    ("pydicom 1.3 d22f89b9", "pytest", "2019-07-26T10:54:37", "3.6", None, False),
    ("pydicom 2.0 f4934c5a", "pytest", "2020-06-25T18:40:40", "3.8", None, False),
    ("pydicom 2.1 3ace548e", "pytest", "2020-11-02T22:16:05", "3.9", None, False),
    ("pydicom 2.3 667943fb", "pytest", "2022-08-31T19:05:30", "3.10", None, False),
    ("pyvista 0.39 83cf27a8", "vtk", "2023-04-20T10:38:46", "3.9", "cp39", False),
    ("sqlfluff 0.6 14bb3829", "types-pkg_resources", "2021-10-07T19:03:09", "3.9", None, True),
    ("sqlfluff 0.8 8643660d", "types-pkg_resources", "2022-01-22T12:35:28", "3.9", None, True),
    ("astroid-1866 (2.13)", "setuptools", "2022-11-08T07:46:52", "3.9", None, False),
    ("astroid-1978 (2.14)", "setuptools", "2023-01-22T14:31:44", "3.9", None, False),
]
for label, pkg, cap, py, tag, ay in CASES:
    print(f"{label:22s} | {pick(pkg, cap, py, tag, ay)}")
print("-- types-pkg_resources releases:")
for v, fs in releases("types-pkg_resources").items():
    print(f"   {v}: {min(f['upload_time_iso_8601'] for f in fs)[:19]}Z yanked={all(f.get('yanked') for f in fs)}")
