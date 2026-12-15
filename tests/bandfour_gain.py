"""bandfour_gain: is the specular the carrier in band 4, and if it is, is the excess a population of marginal pixels?

FROM tests/band-4.txt. Band 4 (12.22 to 15.97 degrees, about 9.4 to 12.5 m) sits at 5.4 times the reference's bright
share and 0.77 of its level. The structural read eliminated the rake (5.3x), the near-field ambient (5.1x) and the foam
trail (5.4x); all three off leaves it at 4.9x. What is left is the specular and the near-field cap octave.

A HIGH SHARE WITH A LOW LEVEL means many pixels DIM JUST OVER THE THRESHOLD, not few brilliant ones - a sharp specular
would give the opposite pair. So the hypothesis is a GAIN question: the gain is 3x with the exponent at 4000 at this
distance, and a high gain pushes a larger slice of the lobe across the threshold, each pixel landing just above it.

THE PREDICTIONS, written before the render and carried over from the record unchanged:
  - "SPEC OFF" is decisive on the carrier: if the specular is what puts bright pixels in band 4, its share should fall
    towards the reference's 1.0 ratio, not merely a little;
  - HALVING THE GAIN cuts band 4's bright share by MORE than half and moves its band mean by LESS than 0.1 of the
    reference's. FALSIFIED IF the share falls proportionally and the level falls with it, which would mean the pixels
    are not marginal and the gain reading is wrong.

    python3 tests/bandfour_gain.py
"""
import json, os, sys
import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cdp, capture, fogshare as F, patchlib as P, seaderive as SD, banddist as BD

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
W, H, R0 = F.W, F.H, F.R0
THR = 0.25
EDGES, WATER = BD.EDGES, BD.WATER
SPECLINE = 'col+=sunCol*spec*bandBump*(1.-cloudCov*.5);'
GAIN = 'mix(3.,.35,rough)'
CAP = 'float cap=smoothstep(26.,4.,d);'


def main():
    src = open(os.path.join(ROOT, 'shader.js')).read()
    vert = src.split('const vertex=`', 1)[1].split('`;', 1)[0]
    base = src.split('const fragment=`', 1)[1].split('`;', 1)[0]
    P.keep(base, SPECLINE, 'the specular add')
    P.keep(base, GAIN, 'the specular gain')
    P.keep(base, CAP, 'the cap octave gate')
    builds = {
        'ship': base,
        'spec off': P.sub(base, SPECLINE, 'col+=vec3(0.);', 'specular off'),
        'gain half': P.sub(base, GAIN, 'mix(1.5,.175,rough)', 'specular gain half'),
        'gain quarter': P.sub(base, GAIN, 'mix(0.75,.0875,rough)', 'specular gain quarter'),
        'cap off': P.sub(base, CAP, 'float cap=0.;', 'cap octave off'),
    }
    print('POSITIVE CONTROL: %s' % ', '.join('%s %s' % (k, h) for k, h in P.distinct(builds).items()))

    cache = '/tmp/bandfour_gain-cache.npz'
    if os.path.exists(cache):
        z = np.load(cache)
        R = {k: z[k] for k in z.files}
    else:
        def go(s):
            s.goto('file://' + os.path.join(ROOT, 'index.html'), 2.6)
            s.evaluate(capture.STRIP_JS % {'CELL': capture.CELL, 'NCELL': capture.NCELL,
                                           'BITS': json.dumps([0] * capture.NCELL)})
            return {k: SD.render(s, vert, v) for k, v in builds.items()}
        R = cdp.with_session(W, H, 3, go)
        np.savez(cache, **R)

    ref = np.asarray(Image.open('/downloads/ref-original.jpg').convert('RGB'), dtype=np.float64) / 255.0
    rl = np.where(ref <= 0.04045, ref / 12.92, ((ref + 0.055) / 1.055) ** 2.4)
    Lref = SD.lum(rl)
    half = int(round(32.2 / BD.REF_DPP / 2))
    c0, c1 = ref.shape[1] // 2 - half, ref.shape[1] // 2 + half
    rsh, rmn = [], []
    for i in range(5):
        a0 = float(BD.our_angle(np.array([float(EDGES[i])]))[0])
        a1 = float(BD.our_angle(np.array([float(EDGES[i + 1])]))[0])
        r0, r1 = BD.ref_rows(a0, a1)
        crop = Lref[r0:r1, c0:c1].astype(np.float32)
        nh = max(2, int(round((r1 - r0) * 412.0 / (c1 - c0))))
        rr = np.asarray(Image.fromarray(crop, mode='F').resize((412, nh), Image.LANCZOS), dtype=np.float64)
        rsh.append(float((rr > THR).mean())); rmn.append(float(rr.mean()))

    print('\nSHARE AND LEVEL PER BAND, threshold 0.25, ratio to the reference:')
    print('  build                ' + ''.join('  b%d share/ratio/level' % (i + 1) for i in range(5)))
    out = {}
    for k in builds:
        L = SD.lum(SD.lin(R[k]))[WATER]
        cells, vals = [], []
        for i in range(5):
            Lb = L[EDGES[i] - R0 - WATER.start:EDGES[i + 1] - R0 - WATER.start]
            sh = float((Lb > THR).mean()); mn = float(Lb.mean())
            vals.append((sh, mn))
            cells.append('%6.4f/%5.1fx/%4.2f' % (sh, sh / rsh[i] if rsh[i] > 0 else float('nan'), mn / rmn[i]))
        out[k] = vals
        print('  %-20s %s' % (k, ''.join('  ' + c for c in cells)))
    print('  %-20s %s' % ('reference', ''.join('  %6.4f/    - /1.00' % rsh[i] for i in range(5))))

    print('\nBAND 4, THE NUMBERS THE PREDICTION IS JUDGED ON (12.22-15.97 deg, 9.4-12.5 m):')
    print('  build             share      vs ship    ratio to ref   level ratio   level vs ship')
    s0 = out['ship'][3]
    for k in builds:
        sh, mn = out[k][3]
        print('  %-17s %6.4f    %+7.1f%%    %5.1fx        %4.2f          %+7.1f%%'
              % (k, sh, 100 * (sh - s0[0]) / s0[0] if s0[0] else float('nan'), sh / rsh[3], mn / rmn[3],
                 100 * (mn - s0[1]) / s0[1] if s0[1] else float('nan')))
    print('\n  THE PREDICTION: halving the gain cuts band 4\'s share by MORE than half and moves the level by LESS than')
    print('  0.1 of the reference\'s (level ratio change under 0.10). Falsified if the share falls proportionally and the')
    print('  level falls with it.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
