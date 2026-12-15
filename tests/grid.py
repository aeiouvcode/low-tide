"""grid: slope x sky level, both levers together, because they are not independent.

THE PREDICTION, WRITTEN BEFORE THE RENDER: at every level the slope still takes the high cut down by a
similar factor, so the two effects MULTIPLY rather than substitute; and slope 0.70 with level 0.85 is the
best structure per unit of lost near luminance. If instead the level dominates and the slope stops
mattering once the sky is dimmed, that is the finding and it collapses the candidate set to one lever -
an exposure value rather than a shader change.

References fixed outside the build: the low and high cuts use the lane's absolute 0.25 threshold, set
before any of this and never recomputed.

    python3 tests/grid.py
"""
import os, sys
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import nearfield as NF
import patchlib as P
import widthcut as WC

NEND = ('n=normalize(n+vec3((n0-nx)*.16+(m0-mx)*.10,0.,(n0-nz)*.16+(m0-mz)*.10)*det*(1.+nearBoost*.9));')
GRAD = '  return mix(zn,hz*glowAz,g);'
CELLS = [(1.00, 1.00), (0.70, 1.00), (1.00, 0.85), (0.70, 0.85), (1.00, 0.70), (0.70, 0.70)]


def build(base, slope, level):
    fa = base
    if slope < 0.999:
        fa = P.sub(fa, NEND, NEND + '\n  n=normalize(mix(vec3(0.,1.,0.),n,%.3f));' % slope, 'slope %g' % slope)
    if level < 0.999:
        fa = P.sub(fa, GRAD, '  return mix(zn,hz*glowAz,g)*%.2f;' % level, 'level %g' % level)
    return fa


def main():
    vert, b = NF.shader_builds()
    base = b[0][1]
    builds = [('%.2f/%.2f' % c, build(base, *c)) for c in CELLS]
    hashes = P.distinct(dict(builds), 'the slope x level grid')
    hz = NF.row_at(0.0)
    print('positive control: %d cells, %d distinct shaders' % (len(builds), len(set(hashes.values()))))
    R = NF.render_session(vert, [(k, fa, None, None) for k, fa in builds])

    print('\n  slope/level   low cut 0.15   0.75 ABS   near comps  largest   meanL near   meanL sky')
    rows = {}
    for k, _ in builds:
        L = NF.lum(R[k][:, :, :3])
        lo = WC.mass_interval(L, int(round(hz + 0.15 * (WC.WATER_END - hz))), 0.50)
        hi = WC.mass_interval(L, int(round(hz + 0.75 * (WC.WATER_END - hz))), 0.50)
        st = NF.stats(L, 700, 907, 0.25)
        r75 = int(round(hz + 0.75 * (WC.WATER_END - hz)))
        mn = float(np.nanmean(L[r75 - 3:r75 + 4]))
        sky = float(np.nanmean(L[NF.row_at(-10.0):NF.row_at(-2.0), :]))
        rows[k] = dict(lo=lo['w'], hi=hi['w'], n=st['n'], mx=st['mx'], mn=mn, sky=sky)
        print('  %-11s   %6.1f%%      %6.1f%%   %8d  %7.0f   %.4f      %.4f'
              % (k, 100 * lo['w'], 100 * hi['w'], st['n'], st['mx'], mn, sky))

    print('\nINTERACTION, the high cut:')
    b00, b70 = rows['1.00/1.00']['hi'], rows['0.70/1.00']['hi']
    l85, both = rows['1.00/0.85']['hi'], rows['0.70/0.85']['hi']
    print('  shipped %.1f%% -> slope only %.1f%% (x%.2f)  level only %.1f%% (x%.2f)  both %.1f%% (x%.2f)'
          % (100 * b00, 100 * b70, b70 / b00, 100 * l85, l85 / b00, 100 * both, both / b00))
    print('  product of the two factors x%.2f against the measured x%.2f for both together'
          % ((b70 / b00) * (l85 / b00), both / b00))


main()
