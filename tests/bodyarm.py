"""bodyarm: raise the body until band 4's mean reaches the reference's, one knob, four bands, before the peak is touched.

WHY. tests/band-4-gain.txt closed the gain door: the specular carries three quarters of band 4's excess population but
its contribution falls sublinearly (0.0031 / 0.0018 / 0.0010 across full / half / quarter gain), so a four-fold cut
removes two thirds and still sits at 2.7 times the reference. The unified statement says both sides are wrong in
opposite directions - our water is darker between the glints and glintier than the reference's - so the arm moves the
level side first, and the target is measured rather than chosen:

    band 4        reference        shipped          headroom
    bright share    0.0008          0.0041
    band mean       0.0244          0.0188           +30 per cent to reach it

THE ORDER MATTERS. The body is taken FIRST and every band is measured, because raising the body may move bands 2 and 3
too and those are already at 1.7 and 1.8 times the reference's share. One knob, four bands, one measurement; the peak
arm comes after this one has been read.

PREDICTION, written before the render: the body raises each band's mean roughly in proportion to how much of that band's
light the body carries, which is largest in the far bands and smallest in the near ones, and it leaves the bright share
close to flat - tests/body-sensitivity.txt measured 0 to 3 per cent across a 2.8-fold body range at half reflection.
FALSIFIED IF the bright share in any band moves by more than 10 per cent while the mean rises.

    python3 tests/bodyarm.py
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
SCALES = [0.16, 0.30, 0.45, 0.60, 0.80, 1.00]


def main():
    src = open(os.path.join(ROOT, 'shader.js')).read()
    vert = src.split('const vertex=`', 1)[1].split('`;', 1)[0]
    base = src.split('const fragment=`', 1)[1].split('`;', 1)[0]
    P.keep(base, BODY, 'the body scale')
    builds = {}
    for b in SCALES:
        # patchlib refuses a replacement identical to its anchor, which is exactly right: 0.16 IS the shipped scale, so
        # it is the baseline rather than a patch. The guard caught this file trying to patch a build to itself.
        builds['body %.2f' % b] = base if b == 0.16 else P.sub(
            base, BODY, BODY.replace('*0.16;', '*%.2f;' % b), 'body %.2f' % b)
    print('POSITIVE CONTROL: %s' % ', '.join('%s %s' % (k, h) for k, h in P.distinct(builds).items()))

    cache = '/tmp/bodyarm-cache.npz'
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

    print('\nTHE BODY ARM. Share ratio and level ratio against the reference, all four bands, one knob at a time:')
    print('  build        ' + ''.join('  b%d share/level' % (i + 1) for i in range(5)))
    out = {}
    for k in builds:
        L = SD.lum(SD.lin(R[k]))[WATER]
        cells, vals = [], []
        for i in range(5):
            Lb = L[EDGES[i] - R0 - WATER.start:EDGES[i + 1] - R0 - WATER.start]
            sh = float((Lb > THR).mean()); mn = float(Lb.mean())
            vals.append((sh, mn))
            cells.append('%5.1fx/%4.2f' % (sh / rsh[i] if rsh[i] > 0 else float('nan'), mn / rmn[i]))
        out[k] = vals
        print('  %-11s %s' % (k, ''.join('  ' + c for c in cells)))

    print('\n  BAND 4 ABSOLUTE, against the reference mean 0.0244 and share 0.0008:')
    print('  build        band 4 mean   vs reference   band 4 share   vs reference   share vs body 0.16')
    s0 = out['body 0.16'][3]
    for k in builds:
        sh, mn = out[k][3]
        print('  %-11s   %8.5f     %5.2fx        %8.5f     %5.2fx          %+6.1f%%'
              % (k, mn, mn / rmn[3], sh, sh / rsh[3], 100 * (sh - s0[0]) / s0[0] if s0[0] else float('nan')))
    print('\n  the body scale that puts band 4\'s mean on the reference\'s, by linear interpolation between the two')
    print('  scales that bracket it:')
    for j in range(len(SCALES) - 1):
        m0, m1 = out['body %.2f' % SCALES[j]][3][1], out['body %.2f' % SCALES[j + 1]][3][1]
        if m0 <= rmn[3] <= m1:
            f = (rmn[3] - m0) / (m1 - m0)
            b = SCALES[j] + f * (SCALES[j + 1] - SCALES[j])
            print('    between %.2f (%.5f) and %.2f (%.5f): body %.2f' % (SCALES[j], m0, SCALES[j + 1], m1, b))
            break
    else:
        print('    NO SCALE IN THIS SWEEP REACHES IT - the body cannot carry band 4\'s mean to the reference\'s on its')
        print('    own, and that is the answer rather than a reason to sweep higher.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
