"""skylevel: the sky LEVEL swept, with every reference FIXED OUTSIDE the build under test.

THE RULE THIS IMPLEMENTS, from four failures in one night: A REFERENCE MUST BE FIXED OUTSIDE THE THING
UNDER TEST. The half-level used for the sky width here is computed once from the PHOTOGRAPH (its own floor
and peak) and then applied unchanged to every build, so the reference cannot move when a build changes.
The low cut's threshold stays the lane's absolute 0.25, which is also fixed.

THE PREDICTION, WRITTEN BEFORE THE RENDER. The parent's reading of the shipped-vs-photograph sky table is
that the whole profile is scaled by about 2.24 uniformly - peak 0.6149/0.2761 = 2.23, floor 0.3820/0.1697
= 2.25, excess 0.2329/0.1064 = 2.19 - i.e. an exposure difference, not a shape difference. So:
  - the sky's half-width should stay NEARLY CONSTANT across the level sweep, because scaling a profile
    does not change its shape;
  - the LOW cut should fall with the level, since the low cut tracks the reflection's brightness;
  - a level near 1/2.24 = 0.45 should bring the low cut toward the photograph's.
IF THE HALF-WIDTH MOVES WITH THE LEVEL, the width was a brightness artefact all along and the "1.55x too
wide" claim in tests/sky-glow.txt has to be withdrawn.

    python3 tests/skylevel.py
"""
import os, sys
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import nearfield as NF
import patchlib as P
import widthcut as WC

GRAD = '  return mix(zn,hz*glowAz,g);'
SKY_BAND = (-10.0, -2.0)
LEVELS = [1.00, 0.85, 0.70, 0.55, 0.45]


def prof(L, r0, r1):
    return np.nanmean(L[r0:r1, :], axis=0)


def width_above(profile, level):
    """Width of the contiguous run around the peak that stays above a level FIXED ELSEWHERE."""
    pk = int(np.argmax(profile))
    if profile[pk] <= level:
        return float('nan'), (float('nan'), float('nan'))
    lo = hi = pk
    while lo - 1 >= 0 and profile[lo - 1] >= level:
        lo -= 1
    while hi + 1 < len(profile) and profile[hi + 1] >= level:
        hi += 1
    return (hi - lo + 1) / float(len(profile)), (lo / float(len(profile)), hi / float(len(profile)))


def main():
    vert, b = NF.shader_builds()
    base = b[0][1]
    builds = [('ship', base)] + [('level %.2f' % k, P.sub(base, GRAD, '  return mix(zn,hz*glowAz,g)*%.2f;' % k, 'level %g' % k))
                                  for k in LEVELS if k != 1.00]
    hashes = P.distinct(dict(builds), 'shipped and the level sweep')
    hz = NF.row_at(0.0)
    sr0, sr1 = NF.row_at(SKY_BAND[0]), NF.row_at(SKY_BAND[1])
    print('positive control: %d builds, %d distinct (%s)' % (len(builds), len(set(hashes.values())), ', '.join(hashes.values())))

    R = NF.render_session(vert, [(k, fa, None, None) for k, fa in builds])
    refL = NF.lum(NF.reference_linear())
    rp = prof(refL, sr0, sr1)
    rpk, rfl = float(np.max(rp)), float(np.percentile(rp, 5))
    LEVEL = rfl + 0.5 * (rpk - rfl)          # FIXED, from the photograph, used for every build
    print('FIXED REFERENCE LEVEL from the photograph: peak %.4f floor %.4f -> half-level %.4f' % (rpk, rfl, LEVEL))
    rw, rpos = width_above(rp, LEVEL)
    print('photograph at that level: half-width %.1f%%  position %.3f-%.3f' % (100 * rw, rpos[0], rpos[1]))

    print('\n  build         sky width@fixed   low cut 0.15   0.75 ABS   near comps  largest   meanL near')
    for k, _ in builds:
        L = NF.lum(R[k][:, :, :3])
        w, pos = width_above(prof(L, sr0, sr1), LEVEL)
        lo = WC.mass_interval(L, int(round(hz + 0.15 * (WC.WATER_END - hz))), 0.50)
        hi = WC.mass_interval(L, int(round(hz + 0.75 * (WC.WATER_END - hz))), 0.50)
        st = NF.stats(L, 700, 907, 0.25)
        r75 = int(round(hz + 0.75 * (WC.WATER_END - hz)))
        mn = float(np.nanmean(L[r75 - 3:r75 + 4]))
        print('  %-13s %8.1f%%  pos %.2f-%.2f   %6.1f%%    %6.1f%%   %8d  %7.0f   %.4f'
              % (k, 100 * w, pos[0], pos[1], 100 * lo['w'], 100 * hi['w'], st['n'], st['mx'], mn))


main()
