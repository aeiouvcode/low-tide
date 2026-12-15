"""specpeak: from the body arm's landing point, lower the specular peak until band 4's bright share reaches the reference's.

FROM tests/bodyarm.py. The body arm is taken first and it landed exactly on its measured target: BODY 0.60 puts band 4's
mean at 0.02437 against the reference's 0.0244, 1.00 times, while the bright share moved only 2.3 per cent - the
prediction that the body buys level and not population held. Bands 2 and 3 improved with it (1.17 to 1.27, 0.65 to 0.81)
and their shares did not move (1.7 to 1.8, 1.8 to 1.8).

WHAT IS LEFT is band 4's population: 5.56 times the reference's 0.0008 with the body at 0.60. The specular carries three
quarters of it, and tests/band-4-gain.txt established that the share is SUBLINEAR in the gain - a large share of the
bright pixels sit near the lobe's peak - so this arm sweeps the peak far enough to find where it actually goes, and it
includes zero so the floor is measured rather than extrapolated.

PREDICTION, written before the render: the share falls with the peak but stays above the reference's even at zero,
because with the specular off the residual was 1.4 times the reference at the shipped body and the body arm does not
remove bright pixels. FALSIFIED IF the share reaches 1.0 times the reference at some non-zero peak, which would mean the
peak alone closes band 4.

    python3 tests/specpeak.py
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
BODY = 'vec3 body=mix(deep,shallow,clamp(crest*.8,0.,1.))*0.16;'
GAIN = 'mix(3.,.35,rough)'
SPECLINE = 'col+=sunCol*spec*bandBump*(1.-cloudCov*.5);'
BODY60 = BODY.replace('*0.16;', '*0.60;')
PEAKS = [3.0, 1.5, 0.75, 0.40, 0.20, 0.10, 0.0]


def main():
    src = open(os.path.join(ROOT, 'shader.js')).read()
    vert = src.split('const vertex=`', 1)[1].split('`;', 1)[0]
    base = src.split('const fragment=`', 1)[1].split('`;', 1)[0]
    P.keep(base, BODY, 'the body scale')
    P.keep(base, GAIN, 'the specular peak')
    b60 = P.sub(base, BODY, BODY60, 'body 0.60')
    builds = {}
    for g in PEAKS:
        if g == 3.0:
            builds['peak 3.00'] = b60
        elif g == 0.0:
            builds['peak 0.00'] = P.sub(b60, SPECLINE, 'col+=vec3(0.);', 'specular off')
        else:
            builds['peak %.2f' % g] = P.sub(b60, GAIN, 'mix(%.4f,%.4f,rough)' % (g, .35 * g / 3.0), 'peak %.2f' % g)
    print('POSITIVE CONTROL: %s' % ', '.join('%s %s' % (k, h) for k, h in P.distinct(builds).items()))

    cache = '/tmp/specpeak-cache.npz'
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

    print('\nTHE PEAK ARM, body held at 0.60. Share ratio and level ratio against the reference, all five bands:')
    print('  build        ' + ''.join('  b%d share/level' % (i + 1) for i in range(5)))
    out = {}
    for k in builds:
        L = SD.lum(SD.lin(R[k]))[WATER]
        cells, vals = [], []
        for i in range(5):
            Lb = L[EDGES[i] - R0 - WATER.start:EDGES[i + 1] - R0 - WATER.start]
            sh = float((Lb > THR).mean()); mn = float(Lb.mean())
            vals.append((sh, mn))
            cells.append('%5.2fx/%4.2f' % (sh / rsh[i] if rsh[i] > 0 else float('nan'), mn / rmn[i]))
        out[k] = vals
        print('  %-11s %s' % (k, ''.join('  ' + c for c in cells)))
    print('\n  band 4 absolute: reference share 0.0008, mean 0.0244')
    print('  build        share       ratio   mean      ratio')
    for k in builds:
        sh, mn = out[k][3]
        print('  %-11s  %8.5f   %5.2fx  %8.5f   %5.2fx' % (k, sh, sh / rsh[3], mn, mn / rmn[3]))
    print('\n  the peak at which band 4\'s share reaches the reference\'s, by interpolation between the bracketing')
    print('  rows, if any row brackets it:')
    keys = ['peak %.2f' % g for g in PEAKS]
    for j in range(len(keys) - 1):
        s0, s1 = out[keys[j]][3][0], out[keys[j + 1]][3][0]
        if s0 >= rsh[3] >= s1:
            f = (s0 - rsh[3]) / (s0 - s1)
            g = PEAKS[j] + f * (PEAKS[j + 1] - PEAKS[j])
            print('    between peak %.2f (%.5f) and %.2f (%.5f): peak %.3f' % (PEAKS[j], s0, PEAKS[j + 1], s1, g))
            break
    else:
        print('    NO PEAK IN THIS SWEEP REACHES IT, including zero - the population floor with the specular gone is')
        print('    higher than the reference\'s share, so the peak cannot close band 4 and the floor has to be')
        print('    attributed to whatever still puts pixels over 0.25 with no specular in the frame at all.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
