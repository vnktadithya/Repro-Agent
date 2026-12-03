import sys
p = sys.argv[1]
def rep(old, new):
    s = open(p).read(); assert s.count(old) == 1, old[:70]; open(p, "w").write(s.replace(old, new))
rep('"pre_install": ["apt-get update && apt-get install -y libgl1"]',
    '"pre_install": ["for i in 1 2 3 4 5; do rm -rf /var/lib/apt/lists/*; apt-get -o Acquire::Retries=3 update && apt-get install -y --no-install-recommends libgl1 && break; sleep 15; done", "test -f /usr/lib/x86_64-linux-gnu/libGL.so.1"]')
rep('system library added at the instance layer via pre_install (apt libgl1).',
    'system library added at the instance layer via pre_install (apt libgl1), in a retry loop followed by a file check: in pins-smoke-3, apt-get update hit index Hash Sum mismatches and failed, but set -e does not stop on a failure inside an && list, so the image built without libgl1.')
print("ok")
