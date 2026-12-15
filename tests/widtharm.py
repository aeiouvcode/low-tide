"""widtharm: ARM A against the constant second lobe, judged on MASS50 at both cuts.

THE PREDICTION, WRITTEN BEFORE THE RENDER (the lane's rule, and the parent's falsifier):
  A1  second lobe DELETED        the HIGH cut (0.75 down) falls MOST, because a constant halo is a
                                 large share of the bright pixels there; the low cut moves less.
  A2  second lobe gain x mix(3.,.35,rough), i.e. given the same roughness factor as the first lobe
                                 both cuts fall, the high cut more, by less than A1.
IF THE LOW CUT FALLS MOST INSTEAD, the width model is wrong about which term dominates at which depth,
and that refutation is the finding - it is worth more than the fix would have been.

Judged on MASS50 (tests/widthcut.py): the central interval holding half a row's bright pixels. NOT on
the verdict's absolute percentages, which the rebuilt instrument does not reproduce, and NOT on gain:
an arm that narrows the low cut by going dark without moving the high cut is a subtraction, not a path.
So the mean luminance of the water is reported beside every row, and an arm that buys width with light
has to say so.

    python3 tests/widtharm.py
"""
import os, sys
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import nearfield as NF
import patchlib as P
import widthcut as WC

LOBE2 = '+pow(max(dot(n,hv),0.),240.)*.10'
A1 = ''
A2 = '+pow(max(dot(n,hv),0.),240.)*.10*mix(3.,.35,rough)'

BUILDS = ['ship', 'A1 lobe deleted', 'A2 lobe roughness-scaled']


def builds():
    vert, b = NF.shader_builds()
    base = b[0][1]
    return vert, [('ship', base), ('A1 lobe deleted', P.sub(base, LOBE2, A1, 'A1')),
                  ('A2 lobe roughness-scaled', P.sub(base, LOBE2, A2, 'A2'))]


def row(L, hz, d):
    return int(round(hz + d * (WATER_END - hz)))


WATER_END = WC.WATER_END
DEPTHS = WC.DEPTHS


def run_session(vert, bs, hz, tag):
    R = NF.render_session(vert, [(k, fa, None, None) for k, fa in bs])
    out = {}
    print('\n%s' % tag)
    for k, _ in bs:
        L = NF.lum(R[k][:, :, :3])
        rowd = {}
        for d in DEPTHS:
            r = row(L, hz, d)
            m = WC.mass_interval(L, r, 0.50)
            rowd[d] = dict(mass=m['w'], pos=m['pos'],
                           mean=float(np.nanmean(L[r - 3:r + 4])), peak=float(np.nanmax(L[r])))
        out[k] = rowd
        print('  %-26s 0.15 down: MASS50 %5.1f%% pos %.3f-%.3f meanL %.4f  |  0.75 down: MASS50 %5.1f%% pos %.3f-%.3f meanL %.4f'
              % (k, 100 * rowd[DEPTHS[0]]['mass'], rowd[DEPTHS[0]]['pos'][0], rowd[DEPTHS[0]]['pos'][1],
                 rowd[DEPTHS[0]]['mean'], 100 * rowd[DEPTHS[1]]['mass'], rowd[DEPTHS[1]]['pos'][0],
                 rowd[DEPTHS[1]]['pos'][1], rowd[DEPTHS[1]]['mean']))
    return out


def main():
    vert, bs = builds()
    hashes = P.distinct({k: fa for k, fa in bs}, 'shipped and the two arm A forms')
    assert hashes['ship'] == NF.SHIP_HASH, 'not the shipped fragment'
    hz = NF.row_at(0.0)
    print('HORIZON row %d; positive control: %d builds, %d distinct shaders (%s)'
          % (hz, len(bs), len(set(hashes.values())), ', '.join(hashes.values())))

    s1 = run_session(vert, bs, hz, 'SESSION 1')
    s2 = run_session(vert, bs, hz, 'SESSION 2')

    print('\nSPREAD BETWEEN SESSIONS (MASS50, per build and cut):')
    worst = 0.0
    for k, _ in bs:
        for d in DEPTHS:
            a, b = s1[k][d]['mass'], s2[k][d]['mass']
            worst = max(worst, abs(a - b))
    print('  worst %.4f of frame width' % worst)
    if worst > 0.005:
        print('REFUSED: the instrument disagrees with itself by more than 0.5%% of frame width')
        sys.exit(8)

    print('\nTHE ARM, against shipped, on the average of the two sessions:')
    for d in DEPTHS:
        base = 0.5 * (s1['ship'][d]['mass'] + s2['ship'][d]['mass'])
        print('  cut %.2f down (shipped %.1f%%):' % (d, 100 * base))
        for k, _ in bs[1:]:
            v = 0.5 * (s1[k][d]['mass'] + s2[k][d]['mass'])
            lm = 0.5 * (s1[k][d]['mean'] + s2[k][d]['mean'])
            lmb = 0.5 * (s1['ship'][d]['mean'] + s2['ship'][d]['mean'])
            print('    %-26s %5.1f%%  (%+.1f%% of shipped)   meanL %.4f vs %.4f (%+.1f%%)'
                  % (k, 100 * v, 100 * (v / base - 1) if base else float('nan'), lm, lmb,
                     100 * (lm / lmb - 1) if lmb else float('nan')))


main()
