"""structure: does the candidate's high-cut advantage survive the dimming being factored out?

THE QUESTION, from the parent: the high cut is an ABSOLUTE 0.75 threshold and the candidate is 18 per cent
dimmer, so a pixel at 0.80 shipped becomes 0.656 in the candidate and drops below the cut purely because
the image got darker. Then "13.8 -> 1.5 per cent" would be a restatement of the dimming, and the two
levers "multiplying" would be two ways of darkening the same pixels. Two tests, both run:

  1. NORMALISED: scale the candidate's luminance so its near mean matches shipped, then re-measure both
     cuts at the same absolute thresholds. If the advantage survives at equal brightness it is structure.
  2. SHAPE STATISTICS that cannot move with a global shift: the fraction of near pixels above mean+2 sigma,
     the 99th percentile over the median, and the kurtosis of the near luminance histogram.

    python3 tests/structure.py
"""
import os, sys
import numpy as np
from scipy import stats as st

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import nearfield as NF
import patchlib as P
import widthcut as WC

NEND = ('n=normalize(n+vec3((n0-nx)*.16+(m0-mx)*.10,0.,(n0-nz)*.16+(m0-mz)*.10)*det*(1.+nearBoost*.9));')
GRAD = '  return mix(zn,hz*glowAz,g);'
NEAR = (700, 907)


def main():
    vert, b = NF.shader_builds()
    base = b[0][1]
    s70 = P.sub(base, NEND, NEND + '\n  n=normalize(mix(vec3(0.,1.,0.),n,0.700));', 'slope 0.70')
    cand = P.sub(s70, GRAD, '  return mix(zn,hz*glowAz,g)*0.85;', 'level 0.85')
    builds = [('ship', base), ('cand', cand)]
    hashes = P.distinct(dict(builds), 'shipped and the candidate')
    print('positive control: %d distinct (%s)' % (len(set(hashes.values())), ', '.join(hashes.values())))
    hz = NF.row_at(0.0)
    r15 = int(round(hz + 0.15 * (WC.WATER_END - hz)))
    r75 = int(round(hz + 0.75 * (WC.WATER_END - hz)))
    R = NF.render_session(vert, [(k, fa, None, None) for k, fa in builds])
    L = {k: NF.lum(R[k][:, :, :3]) for k, _ in builds}

    m_ship = float(np.nanmean(L['ship'][NEAR[0]:NEAR[1]]))
    m_cand = float(np.nanmean(L['cand'][NEAR[0]:NEAR[1]]))
    k = m_ship / m_cand
    print('\nnear mean luminance: shipped %.4f  candidate %.4f  (candidate is %.1f%% dimmer); normalising by x%.3f'
          % (m_ship, m_cand, 100 * (m_cand / m_ship - 1), k))

    print('\n  measurement                        0.15 cut   0.75 cut')
    for tag, key, gain in (('shipped, raw', 'ship', 1.0), ('candidate, raw', 'cand', 1.0),
                           ('candidate, NORMALISED to shipped mean', 'cand', k)):
        M = L[key] * gain
        a = WC.mass_interval(M, r15, 0.50)
        c = WC.mass_interval(M, r75, 0.50)
        print('  %-35s %6.1f%%    %6.1f%%' % (tag, 100 * a['w'] if a else float('nan'),
                                              100 * c['w'] if c else float('nan')))

    print('\nSHAPE STATISTICS over the near band (rows 700-907), which a global dim cannot move:')
    print('  build      frac > mean+2sd    p99/median    kurtosis    skew')
    for key in ('ship', 'cand'):
        v = L[key][NEAR[0]:NEAR[1]].ravel()
        v = v[~np.isnan(v)]
        m, s = float(v.mean()), float(v.std())
        f2 = float((v > m + 2 * s).mean())
        p99 = float(np.percentile(v, 99)) / float(np.median(v))
        print('  %-9s %10.4f%%        %6.2f      %7.2f    %5.2f'
              % (key, 100 * f2, p99, float(st.kurtosis(v)), float(st.skew(v))))


main()
