import sys
p = sys.argv[1]
def rep(old, new):
    s = open(p).read(); assert s.count(old) == 1, old[:70]; open(p, "w").write(s.replace(old, new))
rep('apt-get install -y --no-install-recommends libgl1 && break',
    'apt-get install -y --no-install-recommends libgl1 libxrender1 && break')
rep('"test -f /usr/lib/x86_64-linux-gnu/libGL.so.1"]',
    '"test -f /usr/lib/x86_64-linux-gnu/libGL.so.1", "test -f /usr/lib/x86_64-linux-gnu/libXrender.so.1"]')
rep('so the image built without libgl1.',
    'so the image built without libgl1. pins-smoke-4: with libGL present, ldd over every vtkmodules/*.so showed exactly one more missing library, libXrender.so.1 (70 modules), so libxrender1 is added.')
print("ok")
