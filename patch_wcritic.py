"""Give wcritic a pass condition: --compare BASELINE ARM, the critic's objective as an assertion.

The three numbers were quoted in decisions tonight (dusk mid pieces +60..+96, runs shorter; storm
+54..+109; night parity by construction) and until now the module could only print them. The assertion
is the objective itself, on the mid field: pieces UP in the arm and the longest run DOWN, with the near
field not materially worse and the dark-water 2-4 px guard not materially up.

    python3 tests/wcritic.py --compare BASE.png ARM.png [--thr 0.75]

exit 0 pass, 2 refuse (no improvement), 3 refuse (near field or guard regression).
Comparing a frame with itself is the plant: pieces are equal, so it must refuse.
"""
s = open('tests/wcritic.py').read()

anchor = "def main():"
assert s.count(anchor) == 1

new = '''def compare(base, arm, thr=0.75, min_gain=0.10, near_tol=0.10, guard_tol=0.15):
    """The critic's objective as a pass condition, on the three numbers it was decided by."""
    out = {}
    for tag, path in (('base', base), ('arm', arm)):
        l = L(path)
        mid = l[REGIONS['mid'][0]:REGIONS['mid'][1], :] > thr
        near = l[REGIONS['near'][0]:REGIONS['near'][1], :] > thr
        out[tag] = {'mid_pieces': pieces(mid, thr), 'mid_run': longest_runs(mid)[0],
                    'near_pieces': pieces(near, thr), 'guard': sub4px(l)}
    b, a = out['base'], out['arm']
    print('%-8s mid pieces %3d run p99 %5.1f | near pieces %3d | dark-water 2-4px %.1fe3'
          % ('baseline', b['mid_pieces'], b['mid_run'], b['near_pieces'], b['guard']))
    print('%-8s mid pieces %3d run p99 %5.1f | near pieces %3d | dark-water 2-4px %.1fe3'
          % ('arm', a['mid_pieces'], a['mid_run'], a['near_pieces'], a['guard']))
    gain = (a['mid_pieces'] - b['mid_pieces']) / float(b['mid_pieces'] or 1)
    print('mid pieces %+.1f per cent, mid run %+.1f px, near %+.1f per cent, guard %+.1f per cent'
          % (100 * gain, a['mid_run'] - b['mid_run'],
             100 * (a['near_pieces'] - b['near_pieces']) / float(b['near_pieces'] or 1),
             100 * (a['guard'] - b['guard']) / float(b['guard'] or 1)))
    if gain < min_gain or a['mid_run'] >= b['mid_run']:
        print('REFUSED: the arm does not put more pieces in the mid field with a shorter run '
              '(gain %.1f per cent against a %.0f per cent floor, run %+.1f px)'
              % (100 * gain, 100 * min_gain, a['mid_run'] - b['mid_run']))
        return 2
    if a['near_pieces'] < b['near_pieces'] * (1 - near_tol):
        print('REFUSED: the near field lost %.1f per cent of its pieces (tolerance %.0f per cent)'
              % (100 * (1 - a['near_pieces'] / float(b['near_pieces'] or 1)), 100 * near_tol))
        return 3
    if a['guard'] > b['guard'] * (1 + guard_tol):
        print('REFUSED: the dark-water 2-4 px guard rose %.1f per cent (tolerance %.0f per cent)'
              % (100 * (a['guard'] / float(b['guard'] or 1) - 1), 100 * guard_tol))
        return 3
    print('PASS: mid pieces up %.1f per cent, run shorter by %.1f px, near within tolerance, guard flat'
          % (100 * gain, b['mid_run'] - a['mid_run']))
    return 0


def main():'''
s = s.replace(anchor, new)

old = """def main():
    p = sys.argv[1]"""
assert s.count(old) == 1
new2 = """def main():
    if '--compare' in sys.argv:
        i = sys.argv.index('--compare')
        thr = float(sys.argv[sys.argv.index('--thr') + 1]) if '--thr' in sys.argv else 0.75
        return compare(sys.argv[i + 1], sys.argv[i + 2], thr)
    p = sys.argv[1]"""
s = s.replace(old, new2)

s = s.replace("""if __name__ == '__main__':
    main()""", """if __name__ == '__main__':
    sys.exit(main())""")

open('tests/wcritic.py', 'w').write(s)
print('wcritic --compare added:', 'def compare(' in s)
