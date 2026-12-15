"""largest-stability: does the largest near component survive a nudge of the threshold?

THE QUESTION, from the parent: the largest-component column is not monotone across the grid - 186 shipped,
926 slope only, 1655 level only, 167 both - and that is the signature of a threshold-merge statistic, where
two sheets join into one component at some exposures and separate at others. If 167 does not survive a
nudge it is not load-bearing and must not carry the candidate.

    python3 tests/largest-stability.py
"""
import os, sys
import numpy as np
from scipy import ndimage

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import nearfield as NF
import patchlib as P

NEND = ('n=normalize(n+vec3((n0-nx)*.16+(m0-mx)*.10,0.,(n0-nz)*.16+(m0-mz)*.10)*det*(1.+nearBoost*.9));')
GRAD = '  return mix(zn,hz*glowAz,g);'
THRS = [0.18, 0.20, 0.22, 0.25, 0.28, 0.30]


def comps(L, thr, r0=700, r1=907):
    m = L[r0:r1] > thr
    lab, n = ndimage.label(m)
    if not n:
        return 0, 0.0
    areas = ndimage.sum(m, lab, range(1, n + 1))
    return int(n), float(areas.max())


def main():
    vert, b = NF.shader_builds()
    base = b[0][1]
    s70 = P.sub(base, NEND, NEND + '\n  n=normalize(mix(vec3(0.,1.,0.),n,0.700));', 'slope 0.70')
    s70l = P.sub(s70, GRAD, '  return mix(zn,hz*glowAz,g)*0.85;', 'level 0.85')
    builds = [('ship', base), ('0.70/0.85', s70l)]
    hashes = P.distinct(dict(builds), 'shipped and the candidate')
    print('positive control: %d distinct (%s)' % (len(set(hashes.values())), ', '.join(hashes.values())))
    R = NF.render_session(vert, [(k, fa, None, None) for k, fa in builds])
    Ls = {k: NF.lum(R[k][:, :, :3]) for k, _ in builds}

    print('\n  threshold   shipped: comps  largest    candidate 0.70/0.85: comps  largest')
    for t in THRS:
        a = comps(Ls['ship'], t)
        c = comps(Ls['0.70/0.85'], t)
        print('  %.2f        %8d  %7.0f      %8d  %7.0f' % (t, a[0], a[1], c[0], c[1]))

    vals = [comps(Ls['0.70/0.85'], t)[1] for t in THRS]
    ship = [comps(Ls['ship'], t)[1] for t in THRS]
    print('\n  candidate largest across the sweep: min %.0f max %.0f  ratio %.1fx' % (min(vals), max(vals), max(vals) / min(vals) if min(vals) else float('inf')))
    print('  shipped   largest across the sweep: min %.0f max %.0f  ratio %.1fx' % (min(ship), max(ship), max(ship) / min(ship) if min(ship) else float('inf')))


main()
