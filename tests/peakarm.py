"""peakarm: the specular peak, on top of slope 0.70, against the low cut.

THE PREDICTION, WRITTEN BEFORE THE RENDER. The slope lever is measured to its knee (tests/slope-sweep.txt)
and the low cut was shown to be a brightness effect rather than a roughness one, so the next lever is the
specular peak itself:
  P1  first-lobe gain mix(3.,.35,rough) -> mix(1.8,.21,rough), i.e. 60 per cent, base slope 0.70
      predicted: the low cut's ABSOLUTE width and its mean luminance fall TOGETHER, the high cut barely
      moves, because the high cut is slope-driven.
  P2  a highlight ROLLOFF on the specular, spec = spec/(1+0.8*spec), same base
      predicted: the low cut's absolute width falls WITHOUT costing as much luminance as a gain cut,
      because a rolloff compresses the saturated peak and leaves the mid-tones alone.
IF THE ROLLOFF COSTS THE SAME LUMINANCE PER UNIT OF WIDTH AS THE GAIN CUT, the rolloff buys nothing and
that is the finding.

    python3 tests/peakarm.py
"""
import os, sys
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import nearfield as NF
import patchlib as P
import widthcut as WC

NEND = ('n=normalize(n+vec3((n0-nx)*.16+(m0-mx)*.10,0.,(n0-nz)*.16+(m0-mz)*.10)*det*(1.+nearBoost*.9));')
SLOPE70 = NEND + '\n  n=normalize(mix(vec3(0.,1.,0.),n,0.700));'
GAIN = 'mix(3.,.35,rough)'
SPEC = 'float spec=pow(max(dot(n,hv),0.),mix(4000.,800.,rough))*mix(3.,.35,rough)+pow(max(dot(n,hv),0.),240.)*.10;'
DEPTHS = WC.DEPTHS


def base70(base):
    return P.sub(base, NEND, SLOPE70, 'slope 0.70')


def main():
    vert, b = NF.shader_builds()
    base = b[0][1]
    s70 = base70(base)
    p1 = P.sub(s70, GAIN, 'mix(1.8,.21,rough)', 'P1 gain 60%')
    p2 = P.sub(s70, SPEC, SPEC + '\n    spec=spec/(1.+0.8*spec);', 'P2 rolloff')
    # TWO CONTROLS THAT PROVE THE INJECTION FIRES AND LOCATE THE LOW CUT'S BRIGHTNESS: specular off
    # entirely, and the body term at zero. If the low cut's width barely moves with the specular gone, the
    # low cut's bright pixels are not specular at all and the lever is the wrong one.
    specoff = P.sub(s70, SPEC, 'float spec=0.;', 'spec off')
    bodyoff = P.sub(s70, ',clamp(crest*.8,0.,1.))*0.16;', ',clamp(crest*.8,0.,1.))*0.00;', 'body off')
    REFL = 'vec3 refl=sky(r,rough)*mix(1.,.72,smoothstep(24.,7.,dist));'
    refloff = P.sub(s70, REFL, 'vec3 refl=vec3(0.);', 'refl off')
    builds = [('ship', base), ('s70', s70), ('P1 gain 60%', p1), ('P2 rolloff', p2),
              ('spec off', specoff), ('body off', bodyoff), ('refl off', refloff)]
    hashes = P.distinct(dict(builds), 'shipped, slope 0.70 and the two peak arms')
    hz = NF.row_at(0.0)
    print('HORIZON %d; positive control: %d builds, %d distinct (%s)'
          % (hz, len(builds), len(set(hashes.values())), ', '.join(hashes.values())))

    runs = []
    for _ in (1, 2):
        R = NF.render_session(vert, [(k, fa, None, None) for k, fa in builds])
        runs.append({k: NF.lum(R[k][:, :, :3]) for k, _ in builds})

    print('\n  build          0.15 ABS   0.15 REL(p95)   meanL    0.75 ABS   0.75 REL   meanL   near comps  >20px  largest')
    for k, _ in builds:
        cells = {}
        for d in DEPTHS:
            r = int(round(hz + d * (WC.WATER_END - hz)))
            ab, rl, lm = [], [], []
            for i in (0, 1):
                L = runs[i][k]
                m = WC.mass_interval(L, r, 0.50)
                ab.append(m['w'] if m else float('nan'))
                p95 = float(np.percentile(L[r], 95))
                m2 = WC.mass_interval(L, r, 0.50, thr=0.5 * p95)
                rl.append(m2['w'] if m2 else float('nan'))
                lm.append(float(np.nanmean(L[r - 3:r + 4])))
            cells[d] = (0.5 * (ab[0] + ab[1]), 0.5 * (rl[0] + rl[1]), 0.5 * (lm[0] + lm[1]))
        st = NF.stats(runs[0][k], 700, 907, 0.25)
        print('  %-15s %7.1f%%   %8.1f%%   %.4f   %7.1f%%   %7.1f%%   %.4f   %8d  %5d  %7.0f'
              % (k, 100 * cells[DEPTHS[0]][0], 100 * cells[DEPTHS[0]][1], cells[DEPTHS[0]][2],
                 100 * cells[DEPTHS[1]][0], 100 * cells[DEPTHS[1]][1], cells[DEPTHS[1]][2],
                 st['n'], 0, st['mx']))

    print('\nSPREAD (0.15 ABS) between sessions:')
    worst = 0.0
    for k, _ in builds:
        r = int(round(hz + DEPTHS[0] * (WC.WATER_END - hz)))
        a = WC.mass_interval(runs[0][k], r, 0.50)['w']
        c = WC.mass_interval(runs[1][k], r, 0.50)['w']
        worst = max(worst, abs(a - c))
    print('  worst %.4f of frame width' % worst)

    print('\nTHE TRADE, against slope 0.70 alone:')
    r = int(round(hz + DEPTHS[0] * (WC.WATER_END - hz)))
    b0 = WC.mass_interval(runs[0]['s70'], r, 0.50)['w']
    l0 = float(np.nanmean(runs[0]['s70'][r - 3:r + 4]))
    for k in ('P1 gain 60%', 'P2 rolloff'):
        w = WC.mass_interval(runs[0][k], r, 0.50)['w']
        lm = float(np.nanmean(runs[0][k][r - 3:r + 4]))
        print('  %-14s width %.1f%% (%+.1f%%)  meanL %.4f (%+.1f%%)  luminance cost per unit of width %.2f'
              % (k, 100 * w, 100 * (w / b0 - 1), lm, 100 * (lm / l0 - 1),
                 abs((lm / l0 - 1) / (w / b0 - 1)) if w != b0 else float('inf')))


main()
