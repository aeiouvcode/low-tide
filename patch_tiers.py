"""Add a real smoke tier to tests/run.sh: one command, under a minute, unconditional.

The 260 s "fast tier" was a tier people skip. The smoke tier is the handful of checks that catch a
broken build before anything expensive starts: the waterline regression at two breakpoints, and the
viewport assert at both shapes. Everything else runs in the full tier.
"""
s = open('tests/run.sh').read()

s = s.replace("""set -u
ROOT=$(cd "$(dirname "$0")/.." && pwd)""",
"""#
# TWO TIERS, and the names mean what they say:
#   smoke  - under a minute, unconditional, run it before anything else. Catches a broken build.
#   full   - about 400 s, before a deploy. Everything that can run unattended.
#   bash tests/run.sh smoke   |   bash tests/run.sh full   (default)
set -u
TIER=${1:-full}
ROOT=$(cd "$(dirname "$0")/.." && pwd)""")

s = s.replace("""echo
echo "---- gate summary ----\"""",
"""echo
echo "---- gate summary ($TIER) ----\"""")

# everything except the two viewport checks and wl is full-tier only
for line in ('run guard-selftest python3 tests/guard_selftest.py',
             'run pause-freezes python3 tests/sea8.py "$OUT/sea8" 412 915 2.626',
             'run pause-freezes-pairs env MOTION_GAP=3 python3 tests/sea9.py "$OUT/sea9" 412 915 2.626',
             'run forecast-absent-blocked python3 tests/sea3.py blocked "$OUT/sea3-blocked" 412 915 2.626',
             'run forecast-absent-offline python3 tests/sea3.py offline "$OUT/sea3-offline" 412 915 2.626',
             'run contrast-night python3 tests/covmask.py night 21 3 412x915 12',
             'run contrast-dense python3 tests/dense.py opening 18 3 412x915 12,18,24'):
    assert s.count(line) == 1, line
    s = s.replace(line, 'if [ "$TIER" != smoke ]; then ' + line + '; fi')

open('tests/run.sh', 'w').write(s)
print('smoke tier added')
