"""wcritic --compare: default the threshold to the scene-relative one the record already says to use."""
s = open('tests/wcritic.py').read()

old = ('def compare(base, arm, thr=0.75, min_gain=0.10, near_tol=0.10, guard_tol=0.15):\n'
       '    """The critic\'s objective as a pass condition, on the three numbers it was decided by."""\n'
       '    out = {}')
assert s.count(old) == 1, s.count(old)
new = ('def compare(base, arm, thr=None, min_gain=0.10, near_tol=0.10, guard_tol=0.15):\n'
       '    """The critic\'s objective as a pass condition, on the three numbers it was decided by.\n'
       '\n'
       '    The threshold defaults to the SCENE-RELATIVE one the record already says to use - p99.25 of\n'
       '    the baseline\'s water crop, applied to both frames so they are comparable - because the\n'
       '    absolute 0.75 this module was written with is one of the five instrument defects this lane\n'
       '    found and fixed. Pass --thr to reproduce an old number.\n'
       '    """\n'
       '    if thr is None:\n'
       '        lb = L(base)\n'
       '        thr = float(np.percentile(lb[HORIZON:, :], 99.25))\n'
       '    print("threshold %.4f" % thr)\n'
       '    out = {}')
s = s.replace(old, new)

old2 = ("        thr = float(sys.argv[sys.argv.index('--thr') + 1]) if '--thr' in sys.argv else 0.75\n"
        "        return compare(sys.argv[i + 1], sys.argv[i + 2], thr)")
assert s.count(old2) == 1, s.count(old2)
new2 = ("        thr = float(sys.argv[sys.argv.index('--thr') + 1]) if '--thr' in sys.argv else None\n"
        "        return compare(sys.argv[i + 1], sys.argv[i + 2], thr)")
s = s.replace(old2, new2)
open('tests/wcritic.py', 'w').write(s)
print('scene-relative threshold installed')
