"""level70: sky level 0.70 ALONE, normalised to shipped brightness, both cuts.

THE QUESTION, from the parent: at level 0.70 alone the low cut is 19.4 and the high cut 2.7, both better
than shipped's 25.5 and 13.8, for minus 12.8 per cent near luminance. Dimming should push the low cut UP -
slope alone pushed it to 31.1 - and level 0.70 pushed it DOWN, which is a structural effect working against
the dimming. If that holds at equal brightness, the answer is a single exposure value and no shader change.

    python3 tests/level70.py
"""
import os, sys
import numpy as np
from scipy import stats as st

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import nearfield as NF
import patchlib as P
import widthcut as WC

GRAD = '  return mix(zn,hz*glowAz,g);'
NEAR = (700, 907)


def main():
    vert, b = NF.shader_builds()
    base = b[0][1]
    l70 = P.sub(base, GRAD, '  return mix(zn,hz*glowAz,g)*0.70;', 'level 0.70')
    builds = [('ship', base), ('l70', l70)]
    hashes = P.distinct(dict(builds), 'shipped and level 0.70')
    print('positive control: %d distinct (%s)' % (len(set(hashes.values())), ', '.join(hashes.values())))
    hz = NF.row_at(0.0)
    r15 = int(round(hz + 0.15 * (WC.WATER_END - hz)))
    r75 = int(round(hz + 0.75 * (WC.WATER_END - hz)))
    R = NF.render_session(vert, [(k, fa, None, None) for k, fa in builds])
    L = {k: NF.lum(R[k][:, :, :3]) for k, _ in builds}

    ms = float(np.nanmean(L['ship'][NEAR[0]:NEAR[1]]))
    ml = float(np.nanmean(L['l70'][NEAR[0]:NEAR[1]]))
    k = ms / ml
    print('\nnear mean: shipped %.4f  level 0.70 %.4f (%.1f%%); normalising by x%.3f' % (ms, ml, 100 * (ml / ms - 1), k))

    print('\n  measurement                        0.15 cut   0.75 cut')
    for tag, key, gain in (('shipped, raw', 'ship', 1.0), ('level 0.70, raw', 'l70', 1.0),
                           ('level 0.70, NORMALISED', 'l70', k)):
        M = L[key] * gain
        a = WC.mass_interval(M, r15, 0.50)
        c = WC.mass_interval(M, r75, 0.50)
        print('  %-35s %6.1f%%    %6.1f%%' % (tag, 100 * a['w'] if a else float('nan'), 100 * c['w'] if c else float('nan')))

    print('\nSHAPE STATISTICS, near band (a global dim cannot move these):')
    print('  build      frac > mean+2sd    p99/median    kurtosis    skew')
    for key in ('ship', 'l70'):
        v = L[key][NEAR[0]:NEAR[1]].ravel(); v = v[~np.isnan(v)]
        m, s = float(v.mean()), float(v.std())
        print('  %-9s %10.4f%%        %6.2f      %7.2f    %5.2f'
              % (key, 100 * float((v > m + 2 * s).mean()), float(np.percentile(v, 99)) / float(np.median(v)),
                 float(st.kurtosis(v)), float(st.skew(v))))


main()
