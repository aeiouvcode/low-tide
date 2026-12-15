"""narrowglow: narrow the sky's azimuthal glow toward the photograph's width, and measure what follows.

THE PREDICTION, WRITTEN BEFORE THE RENDER. Our sky glow's half-width is 36.2 per cent of frame against
the photograph's 23.3 (tests/sky-glow.txt), and the low cut's bright mass is that glow MIRRORED (the peak
arm: removing the reflection takes the low cut 31.1 -> 6.1 per cent). So narrowing the glow's azimuthal
exponent should bring the sky's half-width toward 23.3 per cent, bring the LOW cut down with it, and leave
the high cut and the sheet count alone, since those are the slope term.
IF THE LOW CUT DOES NOT MOVE WITH THE GLOW, the control result is contradicted and that is worth knowing
before any frame goes to the owner.

    python3 tests/narrowglow.py
"""
import os, sys
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import nearfield as NF
import patchlib as P
import widthcut as WC

GLOW = 'float glowAz=.30+.70*pow(.5+.5*az,2.);'
SKY_BAND = (-10.0, -2.0)


def glow(n):
    return 'float glowAz=.30+.70*pow(.5+.5*az,%.1f);' % n


def half_width(prof):
    pk = int(np.argmax(prof))
    floor = float(np.percentile(prof, 5))
    half = floor + 0.5 * (prof[pk] - floor)
    lo = hi = pk
    while lo - 1 >= 0 and prof[lo - 1] >= half:
        lo -= 1
    while hi + 1 < len(prof) and prof[hi + 1] >= half:
        hi += 1
    return (hi - lo + 1) / float(len(prof))


def main():
    vert, b = NF.shader_builds()
    base = b[0][1]
    builds = [('ship', base)] + [('glow^%.0f' % n, P.sub(base, GLOW, glow(n), 'glow exp %g' % n)) for n in (3.0, 4.0, 6.0)]
    hashes = P.distinct(dict(builds), 'shipped and the narrowed glows')
    hz = NF.row_at(0.0)
    sr0, sr1 = NF.row_at(SKY_BAND[0]), NF.row_at(SKY_BAND[1])
    print('positive control: %d builds, %d distinct (%s)' % (len(builds), len(set(hashes.values())), ', '.join(hashes.values())))

    R = NF.render_session(vert, [(k, fa, None, None) for k, fa in builds])
    refL = NF.lum(NF.reference_linear())
    refsky = half_width(np.nanmean(refL[sr0:sr1, :], axis=0))
    print('\n  build       sky half-width   0.15 ABS   0.75 ABS   near comps  largest   meanL near')
    print('  photograph  %11.1f%%' % (100 * refsky))
    for k, _ in builds:
        L = NF.lum(R[k][:, :, :3])
        sky = half_width(np.nanmean(L[sr0:sr1, :], axis=0))
        lo = WC.mass_interval(L, int(round(hz + 0.15 * (WC.WATER_END - hz))), 0.50)
        hi = WC.mass_interval(L, int(round(hz + 0.75 * (WC.WATER_END - hz))), 0.50)
        st = NF.stats(L, 700, 907, 0.25)
        r75 = int(round(hz + 0.75 * (WC.WATER_END - hz)))
        mn = float(np.nanmean(L[r75 - 3:r75 + 4]))
        print('  %-11s %11.1f%%      %6.1f%%      %6.1f%%   %8d  %7.0f   %.4f'
              % (k, 100 * sky, 100 * lo['w'], 100 * hi['w'], st['n'], st['mx'], mn))


main()
