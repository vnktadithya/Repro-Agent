import os, sys
root = sys.argv[1]; pins_paths = sys.argv[2:]
def rep(p, old, new):
    s = open(p).read(); assert s.count(old) == 1, (p, old[:60]); open(p, "w").write(s.replace(old, new))
c = os.path.join(root, "src/constants.py")
rep(c, '''        changes = pin["set"]
''', '''        changes = pin["set"]
        unknown = set(changes) - {"conda_packages_append", "pip_packages_append", "pip_constraints", "install", "pre_install"}
        if unknown:
            raise KeyError(f"env_pins.json: unknown set keys {sorted(unknown)} for repo {repo!r}")
''')
rep(c, '''            if "install" in changes:
                install["install"] = changes["install"]
''', '''            if "install" in changes:
                install["install"] = changes["install"]
            if "pre_install" in changes:
                install["pre_install"] = list(install.get("pre_install", [])) + list(changes["pre_install"])
''')
for p in pins_paths:
    rep(p, "Pin = latest release before the cap that the environment's installer can install for its Python; if none, the earliest installable release.",
           "Pin = latest release before the cap that the environment's installer can install for its Python and that runs the harness's test command; if none, the earliest release that meets both.")
    rep(p, '"set": {"pip_packages_append": ["pytest==5.0.1"], "pip_constraints": ["pytest==5.0.1"]},',
           '"set": {"pip_packages_append": ["pytest==6.0.0"], "pip_constraints": ["pytest==6.0.0"]},')
    rep(p, '"reason": "pytest never installed (No module named pytest). 5.0.1 is the last release before the cap for Python 3.6 (2019-07-05T11:13:17Z).",',
           '"reason": "pytest never installed (No module named pytest). No release before the cap supports the harness test command flag --no-header (added in pytest 6.0.0rc1), so the rule fallback applies: earliest stable release that supports it and installs for Python 3.6 = 6.0.0 (2020-07-28T19:58:49Z, requires_python >=3.5). 5.0.1 failed in pins-smoke-1: unrecognized arguments: --no-header.",')
    rep(p, '"set": {"pip_packages_append": ["pytest==5.4.3"], "pip_constraints": ["pytest==5.4.3"]},',
           '"set": {"pip_packages_append": ["pytest==6.0.0"], "pip_constraints": ["pytest==6.0.0"]},')
    rep(p, '"reason": "pytest never installed. 5.4.3 is the last release before the cap for Python 3.8 (2020-06-02T16:43:41Z).",',
           '"reason": "pytest never installed. No release before the cap supports the harness test command flag --no-header (added in pytest 6.0.0rc1); rule fallback = earliest stable release that supports it and installs for Python 3.8 = 6.0.0 (2020-07-28T19:58:49Z). 5.4.3 failed in pins-smoke-1: unrecognized arguments: --no-header.",')
    rep(p, '"set": {"pip_constraints": ["vtk==9.2.6"]},',
           '"set": {"pip_constraints": ["vtk==9.2.6"], "pre_install": ["apt-get update && apt-get install -y libgl1"]},')
    rep(p, 'with a cp39 manylinux x86_64 wheel (2023-02-14T15:50:12Z).",',
           'with a cp39 manylinux x86_64 wheel (2023-02-14T15:50:12Z). Its wheel links libGL.so.1, absent from the ubuntu:22.04 base (pins-smoke-1: ImportError libGL.so.1); system library added at the instance layer via pre_install (apt libgl1). Exception: a distro package, not a Python pin, so no date cap.",')
print("ok")
