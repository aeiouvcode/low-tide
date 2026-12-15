"""banddist: match the bright-pixel DISTRIBUTION across bands, measured count against measured count.

WHY THIS AND NOT AN INVERSION. Two estimators for the reference's tilt spread failed in tests/sea-derive.txt - the
glint-spread calibration at R2 0.029 and the per-band core, which is not monotone in amplitude. The parent's correction
is the right one: the target that needs no model is the DISTRIBUTION OF BRIGHT PIXELS ACROSS BANDS, which is a count of
pixels over a threshold, measured the same way on both images, and which IS the visual difference - the reference's
bright pixels are a horizon event, ours are spread across the field.

    reference, bright pixels per band 1 to 5:   508, 215, 42, 18, 0

BAND 5 IS THE BINARY CONSTRAINT: the reference has ZERO bright pixels in the nearest comparable band. Ours has them in
every band. So the arm is run as a sweep over the tilt amplitude and judged first on whether band 5 comes back to zero,
then on how closely bands 1 to 4 match the reference's shares. Nothing is inverted; the amplitude that matches is
reported as an empirical result.

Shares, not raw counts, are what the two images are compared on, because the bands hold different numbers of pixels on
each side (the reference is resampled to our 412 px width, but its band heights are set by its own focal length).

    python3 tests/banddist.py
"""
import base64, json, math, os, sys
import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cdp, capture, fogshare as F, patchlib as P, seaderive as SD

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
W, H, R0 = F.W, F.H, F.R0
OUR_DPP = 0.07827
REF_FPX, REF_HZ, REF_DPP = 3941.5, 1257, 0.01454
THR = 0.25
EDGES = [400] + [400 + int(round((907 - 400) * i / 10.0)) for i in range(1, 11)]
WATER = slice(400 - R0, 907 - R0)
OUR_HZ, OUR_PITCH, OUR_F = 393.45, -0.14, 1.6
AMPS = [0.08, 0.12, 0.16, 0.20, 0.25, 0.30, 0.35]


def our_angle(rows):
    uv_y = 1.0 - 2.0 * rows / 915.0
    return np.degrees(np.arctan(-(uv_y + OUR_PITCH) / OUR_F))


def ref_rows(a0, a1):
    return int(REF_HZ + REF_FPX * math.tan(math.radians(a0))), int(REF_HZ + REF_FPX * math.tan(math.radians(a1)))


def main():
    src = open(os.path.join(ROOT, 'shader.js')).read()
    vert = src.split('const vertex=`', 1)[1].split('`;', 1)[0]
    base = src.split('const fragment=`', 1)[1].split('`;', 1)[0]
    builds = {'ship': base}
    for a in AMPS:
        builds['a=%.2f' % a] = SD.sea_patch(base, a)

    print('POSITIVE CONTROL: %s' % ', '.join('%s %s' % (k, h) for k, h in P.distinct(builds).items()))

    cache = '/tmp/banddist-cache.npz'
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

    # the reference, per band, at our pixel width, resampled in linear light
    ref = np.asarray(Image.open('/downloads/ref-original.jpg').convert('RGB'), dtype=np.float64) / 255.0
    rl = np.where(ref <= 0.04045, ref / 12.92, ((ref + 0.055) / 1.055) ** 2.4)
    Lref = SD.lum(rl)
    half = int(round(32.2 / REF_DPP / 2))
    c0, c1 = ref.shape[1] // 2 - half, ref.shape[1] // 2 + half
    rshare, rcount, rnote = [], [], []
    for i in range(10):
        a0 = float(our_angle(np.array([float(EDGES[i])]))[0])
        a1 = float(our_angle(np.array([float(EDGES[i + 1])]))[0])
        r0, r1 = ref_rows(a0, a1)
        if r1 > ref.shape[0] - 1:
            rshare.append(float('nan')); rcount.append(-1); rnote.append('beyond the photograph')
            continue
        crop = Lref[r0:r1, c0:c1].astype(np.float32)
        nh = max(2, int(round((r1 - r0) * 412.0 / (c1 - c0))))
        rr = np.asarray(Image.fromarray(crop, mode='F').resize((412, nh), Image.LANCZOS), dtype=np.float64)
        b = rr > THR
        rshare.append(float(b.mean())); rcount.append(int(b.sum())); rnote.append('')

    print('BRIGHT-PIXEL DISTRIBUTION ACROSS BANDS. Threshold 0.25 linear, both images at 412 px wide, bands set by')
    print('the same ten angles in both frames. Shares are what is compared; counts are printed for the record.')
    print('\n  band   angle range        reference share   ref count        note')
    for i in range(10):
        a0 = float(our_angle(np.array([float(EDGES[i])]))[0])
        a1 = float(our_angle(np.array([float(EDGES[i + 1])]))[0])
        print('  %2d     %5.2f - %5.2f deg     %8.4f       %6d      %s'
              % (i + 1, a0, a1, rshare[i], rcount[i], rnote[i]))

    print('\n  band ' + ''.join('  a=%.2f' % a for a in AMPS))
    tab = {}
    for i in range(10):
        row = []
        for a in AMPS:
            L = SD.lum(SD.lin(R['a=%.2f' % a]))[WATER]
            b = L[EDGES[i] - R0 - WATER.start:EDGES[i + 1] - R0 - WATER.start] > THR
            tab[(i, a)] = (float(b.mean()), int(b.sum()))
            row.append('%7.4f' % tab[(i, a)][0])
        print('  %2d   %s' % (i + 1, ''.join(row)))
    print('  ref  ' + ''.join('  %6.4f' % rshare[i] if rshare[i] == rshare[i] else '     -  ' for i in range(5)))

    print('\n  THE BINARY CONSTRAINT - bright pixels in band 5 (the nearest comparable band, where the reference has')
    print('  none) and in bands 6 to 10 (beyond the photograph, diagnostic only):')
    for a in AMPS:
        print('    a=%.2f   band5 count %4d   bands 6-10 counts %s'
              % (a, tab[(4, a)][1], '  '.join('%4d' % tab[(i, a)][1] for i in range(5, 10))))

    print('\n  DISTRIBUTION ERROR over bands 1 to 5, sum of |share - reference share| (lower is better):')
    best, besta = None, None
    for a in AMPS:
        e = sum(abs(tab[(i, a)][0] - rshare[i]) for i in range(5) if rshare[i] == rshare[i])
        zero = tab[(4, a)][1] == 0
        print('    a=%.2f   error %6.4f   band 5 zero: %s' % (a, e, 'YES' if zero else 'no'))
        if zero and (best is None or e < best):
            best, besta = e, a
    if besta is None:
        print('\n  NO AMPLITUDE IN THIS SWEEP PUTS BAND 5 AT ZERO. The nearest band carries bright pixels at every')
        print('  amplitude tried, so the wash that fills it is not the specular term and cutting the sea amplitude')
        print('  cannot clear it. That is a result: the constraint then belongs to whatever term carries band 5, and')
        print('  the sweep is reported as the negative result it is.')
        besta = min(AMPS, key=lambda a: sum(abs(tab[(i, a)][0] - rshare[i]) for i in range(5) if rshare[i] == rshare[i]))
        print('  the closest distribution in the sweep is a=%.2f at error %.4f, and it is not a match.' % (besta, best))
    else:
        print('\n  THE ARM: a=%.2f puts band 5 at zero and gives the smallest distribution error in the sweep, %.4f.'
              % (besta, best))
        print('  Empirically chosen, not inverted. Bands 1-5 shares at that amplitude: %s'
              % '  '.join('%.4f' % tab[(i, besta)][0] for i in range(5)))
        print('  reference:                                                  %s'
              % '  '.join('%6.4f' % rshare[i] if rshare[i] == rshare[i] else '     -' for i in range(5)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
