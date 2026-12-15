"""slopesweep: the slope scale, swept, with the sheet statistic beside it.

THE PREDICTION, WRITTEN BEFORE THE RENDER. Arm D at 0.50 took 93.0 per cent off the high cut and made
the low cut 50.5 per cent wider. One point is not a curve, so sweep it and predict:
  - the HIGH cut (0.75 down) falls monotonically as the slopes are reduced;
  - the LOW cut (0.15 down) RISES as the slopes are reduced, because a smoother sea concentrates the
    specular into a brighter, tighter path and lifts more of the upper row over the threshold;
  - there is a scale where the high cut approaches the photograph's width without the near water going
    dark.
IF THE TWO CUTS MOVE IN THE SAME DIRECTION, the split in tests/width-arms.txt is wrong and that
refutation is the finding.

WHY THE SHEET STATISTIC IS REPORTED AT EVERY POINT: a slope change also moves the fleck size and the
population, which is what the earlier sheet work measured (13 components over 20 px, largest 711 px, 81
per cent of bright area in large components, against a photograph with nothing over 20 px). An arm that
narrows the band and brings the sheets back has not improved anything.

    python3 tests/slopesweep.py
"""
import os, sys
import numpy as np
from scipy import ndimage

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import nearfield as NF
import patchlib as P
import widthcut as WC

NEND = ('n=normalize(n+vec3((n0-nx)*.16+(m0-mx)*.10,0.,(n0-nz)*.16+(m0-mz)*.10)*det*(1.+nearBoost*.9));')
SCALES = [1.00, 0.70, 0.50, 0.35]
NEAR = (700, 907)
DEPTHS = WC.DEPTHS
THR = 0.25


def patch(base, k):
    if k >= 0.999:
        return base
    return P.sub(base, NEND, NEND + '\n  n=normalize(mix(vec3(0.,1.,0.),n,%.3f));' % k, 'slope %.2f' % k)


def comps(L, r0, r1):
    m = L[r0:r1] > THR
    lab, n = ndimage.label(m)
    if not n:
        return dict(n=0, over20=0, mx=0.0, share_big=0.0)
    areas = ndimage.sum(m, lab, range(1, n + 1))
    big = areas[areas > 20]
    return dict(n=int(n), over20=int(len(big)), mx=float(areas.max()),
                share_big=float(big.sum() / areas.sum()) if areas.sum() else 0.0)


def main():
    vert, b = NF.shader_builds()
    base = b[0][1]
    builds = [('%.2f' % k, patch(base, k)) for k in SCALES]
    hashes = P.distinct(dict(builds), 'the slope sweep')
    hz = NF.row_at(0.0)
    print('HORIZON row %d; positive control: %d builds, %d distinct shaders (%s)'
          % (hz, len(builds), len(set(hashes.values())), ', '.join(hashes.values())))

    runs = []
    for s in (1, 2):
        R = NF.render_session(vert, [(k, fa, None, None) for k, fa in builds])
        runs.append({k: NF.lum(R[k][:, :, :3]) for k, _ in builds})

    print('\n  slope   0.15 down   meanL   0.75 down   meanL   near comps  >20px  largest  share_big')
    print('  (ABS columns: absolute 0.25 linear threshold. REL columns: HALF of each row 95th percentile - a robust peak, so brightness cancels and a dim row cannot flood it.)')
    for k, _ in builds:
        row = {}
        for d in DEPTHS:
            r = int(round(hz + d * (WC.WATER_END - hz)))
            m = [WC.mass_interval(runs[i][k], r, 0.50)['w'] for i in (0, 1)]
            lm = [float(np.nanmean(runs[i][k][r - 3:r + 4])) for i in (0, 1)]
            row[d] = (0.5 * (m[0] + m[1]), 0.5 * (lm[0] + lm[1]))
        c = comps(runs[0][k], *NEAR)
        rel = {}
        for d in DEPTHS:
            r = int(round(hz + d * (WC.WATER_END - hz)))
            vals = []
            for i in (0, 1):
                pk = float(np.nanmax(runs[i][k][r]))
                # ROBUST PEAK: the 95th percentile, not the maximum. The max stops being a glint as the
                # sea smooths, and half of a max that has sunk into the diffuse field catches everything.
                m = WC.mass_interval(runs[i][k], r, 0.50, thr=0.50 * float(np.percentile(runs[i][k][r], 95)))
                vals.append(m['w'] if m else float('nan'))
            rel[d] = 0.5 * (vals[0] + vals[1])
        fs = NF.stats(runs[0][k], *NEAR, 0.25)
        ffar = NF.stats(runs[0][k], 400, 500, 0.25)
        print('  %-6s %8.1f%%  %.4f  %8.1f%%  %.4f   %8d  %5d  %7.0f  %6.1f%%   REL 0.15 %6.1f%%  0.75 %6.1f%%   fleck med near %5.1f far %5.1f'
              % (k, 100 * row[DEPTHS[0]][0], row[DEPTHS[0]][1], 100 * row[DEPTHS[1]][0],
                 row[DEPTHS[1]][1], c['n'], c['over20'], c['mx'], 100 * c['share_big'],
                 100 * rel[DEPTHS[0]], 100 * rel[DEPTHS[1]], fs['med'], ffar['med']))

    print('\nSPREAD BETWEEN SESSIONS (MASS50):')
    worst = 0.0
    for k, _ in builds:
        for d in DEPTHS:
            r = int(round(hz + d * (WC.WATER_END - hz)))
            a = WC.mass_interval(runs[0][k], r, 0.50)['w']
            b2 = WC.mass_interval(runs[1][k], r, 0.50)['w']
            worst = max(worst, abs(a - b2))
    print('  worst %.4f of frame width' % worst)


main()
