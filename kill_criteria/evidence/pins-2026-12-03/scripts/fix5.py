import sys
p = sys.argv[1]
def rep(old, new):
    s = open(p).read(); assert s.count(old) == 1, old[:70]; open(p, "w").write(s.replace(old, new))
rep('"pre_install": ["for i in 1 2 3 4 5;',
    '"pre_install": ["sed -i \'s|http://archive.ubuntu.com|https://archive.ubuntu.com|g; s|http://security.ubuntu.com|https://security.ubuntu.com|g\' /etc/apt/sources.list", "for i in 1 2 3 4 5;')
rep('so libxrender1 is added.',
    'so libxrender1 is added. pins-smoke-5: all 5 apt attempts hit index Hash Sum mismatches over plain HTTP (corruption in transit; the same link gives TLS resets on PyPI), so apt is switched to HTTPS for archive/security.ubuntu.com, which turns corruption into retryable transport errors.')
print("ok")
