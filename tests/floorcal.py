"""floorcal: the calibration strip, the reflection-off floor test, and the two-knob build - one pass.

WHY THE STRIP COMES FIRST. Every ratio in this lane is a comparison of a threshold-crossing fraction between OUR render
and a JPEG photograph. That is only legitimate if both frames are put on the same linear scale. Our frame's values come
out of a WebGL framebuffer through readPixels; the reference's are sRGB-encoded bytes in a JPEG. If the framebuffer is
untagged, the bytes ARE the shader's tone-mapped linear values and the sRGB inverse this lane has been applying to both
sides has been DARKENING OUR SIDE, which would make every bright share understated. If instead the buffer is encoded,
the inverse is right. This is not a matter to reason about: five known constants go through the same path and the bytes
are read back.

THE THREE QUESTIONS THIS FILE ANSWERS, in order:
  1. WHAT IS OUR FRAME'S CURVE? Five constant fragments at 0.05, 0.10, 0.20, 0.40 and 0.80, bytes read back through the
     same probe, against the sRGB encode of each. The curve is whichever matches.
  2. DOES THE FLOOR MOVE WHEN THE REFLECTION IS SWITCHED OFF? With the two-knob build (body 0.60, peak 0.20), band 4
     still carries 1.38 times the reference's bright share with the specular at zero. The reflection is the last term
     left that can put a pixel over 0.25 at 9.4 to 12.5 m.
  3. WHAT ARE THE BAND-4 NUMBERS UNDER THE CORRECT CURVE? Both decodings are printed side by side, so if the strip says
     identity, the correction is visible in the same table rather than in a later file.

PREDICTIONS, written before the render:
  - the framebuffer is UNTAGGED, so the bytes match the shader's value times 255 and NOT the sRGB encode;
  - switching the reflection off moves band 4's floor by less than 10 per cent, because the floor read identically at
    peak 0.10 and peak 0.00 and something other than the specular is holding it up;
  - if the first prediction holds, every bright share in this lane has been understated and the band-4 excess is larger
    than recorded, not smaller.

    python3 tests/floorcal.py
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
FRES = 'float fres=.02+.98*pow(1.-max(dot(-rd,n),0.),5.);'
# the output write, in whichever form the tree currently has it: the encode was added and reverted on 2026-12-15, so the
# instrument must read the pipeline as it stands rather than assume one shape
OUTS = ['  frag=vec4(ce,1.);', 'frag=vec4(col+gr,1.);']
LEVELS = [0.05, 0.10, 0.20, 0.40, 0.80]


def srgb_encode(x):
    return np.where(x <= 0.0031308, 12.92 * x, 1.055 * x ** (1 / 2.4) - 0.055)


def srgb_decode(x):
    return np.where(x <= 0.04045, x / 12.92, ((x + 0.055) / 1.055) ** 2.4)


def main():
    src = open(os.path.join(ROOT, 'shader.js')).read()
    vert = src.split('const vertex=`', 1)[1].split('`;', 1)[0]
    base = src.split('const fragment=`', 1)[1].split('`;', 1)[0]
    P.keep(base, BODY, 'the body scale')
    P.keep(base, GAIN, 'the specular peak')
    P.keep(base, FRES, 'the fresnel weight')
    OUT = next((o for o in OUTS if base.count(o) == 1), None)
    assert OUT is not None, 'floorcal: no known output write in the shader, so the strip cannot be run'
    print('the output write this run is measuring: %r' % OUT)

    twok = P.sub(P.sub(P.sub(base, BODY, BODY.replace('*0.16;', '*0.60;'), 'body 0.60'),
                       GAIN, 'mix(0.2000,0.0233,rough)', 'peak 0.20'),
                 FRES, 'float fres=(.02+.98*pow(1.-max(dot(-rd,n),0.),5.))*0.0;', 'reflection off')
    builds = {
        'two-knob': P.sub(P.sub(base, BODY, BODY.replace('*0.16;', '*0.60;'), 'body 0.60'),
                          GAIN, 'mix(0.2000,0.0233,rough)', 'peak 0.20'),
        'two-knob, reflection off': twok,
        'ship': base,
    }
    for lv in LEVELS:
        builds['const %.2f' % lv] = P.sub(base, OUT, 'frag=vec4(%.4f,%.4f,%.4f,1.);' % (lv, lv, lv),
                                          'constant %.2f' % lv)
    print('POSITIVE CONTROL: %s' % ', '.join('%s %s' % (k, h) for k, h in P.distinct(builds).items()))

    cache = '/tmp/floorcal-cache.npz'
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

    print('\n1. THE CALIBRATION STRIP. A constant is written straight to the framebuffer and the byte is read back:')
    print('   value in   byte out   byte/255   sRGB encode of it   identity?')
    ident, enc = [], []
    for lv in LEVELS:
        a = R['const %.2f' % lv][:, :, :3]
        b = float(np.median(a)) * 255.0
        e = float(srgb_encode(np.array(lv)))
        ident.append(abs(b / 255.0 - lv))
        enc.append(abs(b / 255.0 - e))
        print('   %.2f       %6.1f     %.4f        %.4f              %s'
              % (lv, b, b / 255.0, e, 'YES' if abs(b / 255.0 - lv) < abs(b / 255.0 - e) else 'no'))
    is_identity = float(np.mean(ident)) < float(np.mean(enc))
    print('   THE FRAMEBUFFER IS %s: mean error %.4f against identity and %.4f against sRGB.'
          % ('UNTAGGED - the bytes are the shader\'s linear values' if is_identity else 'ENCODED sRGB',
             float(np.mean(ident)), float(np.mean(enc))))
    print('   CONSEQUENCE: %s'
          % ('the sRGB inverse this lane applies to OUR frames has been darkening them, so every bright share recorded'
             ' so far is an UNDERSTATEMENT and the band-4 excess is larger than recorded.'
             if is_identity else 'the sRGB inverse is correct on both sides and the ratios stand as recorded.'))

    # the reference: sRGB bytes in a JPEG, so its decode is the sRGB inverse
    ref = np.asarray(Image.open('/downloads/ref-original.jpg').convert('RGB'), dtype=np.float64) / 255.0
    icc = Image.open('/downloads/ref-original.jpg').info.get('icc_profile')
    print('   the reference file carries %s ICC profile.' % ('an' if icc else 'no'))

    def lum_of(arr, decode):
        c = arr[..., :3].astype(np.float64)
        c = srgb_decode(c) if decode else c
        return 0.2126 * c[..., 0] + 0.7152 * c[..., 1] + 0.0722 * c[..., 2]

    Lref = lum_of(ref, True)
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

    print('\n2. AND 3. THE FLOOR AND THE BAND NUMBERS, under the decode the strip just established for our side and')
    print('   the sRGB inverse for the reference. Both decodings are printed so the correction is visible.')
    for k in ('ship', 'two-knob', 'two-knob, reflection off'):
        print('  %s' % k)
        for dec, tag in ((True, 'both sides sRGB-decoded (the lane method, and the commensurable one)'),
                         (False, 'our bytes as scene-linear vs the reference display-linear')):
            L = lum_of(R[k], decode=dec)
            cells = []
            for i in range(5):
                Lb = L[EDGES[i] - R0:EDGES[i + 1] - R0]
                sh = float((Lb > THR).mean()); mn = float(Lb.mean())
                cells.append('%5.2fx/%4.2f' % (sh / rsh[i] if rsh[i] > 0 else float('nan'), mn / rmn[i]))
            print('    %-58s %s' % (tag, ''.join('  b%d %s' % (i + 1, cells[i]) for i in range(4))))
    def mean8(arr, rows):
        a = arr[rows][..., :3]
        return float((0.2126 * a[..., 0] + 0.7152 * a[..., 1] + 0.0722 * a[..., 2]).mean() * 255.0)
    print('\n  FRAME MEAN over the water, in 8-bit display terms (encoded bytes, no decode):')
    for k in ('ship', 'two-knob', 'two-knob, reflection off'):
        print('    %-26s %6.2f' % (k, mean8(R[k], slice(400 - R0, 907 - R0))))
    print('    %-26s %6.2f' % ('reference (rows 1257-2663)', mean8(ref, slice(1257, 2663))))
    print('    and the same frames as they read BEFORE the encode was added (the tone-mapped linear values, which is')
    print('    what the untagged buffer used to display):')
    for k in ('ship', 'two-knob', 'two-knob, reflection off'):
        L = lum_of(R[k], decode=True)
        print('    %-26s %6.2f' % (k, float(L[400 - R0:907 - R0].mean()) * 255.0))

    print('\n  band 4 absolute, reference share %.5f, mean %.5f, under the sRGB decode the lane uses:' % (rsh[3], rmn[3]))
    for k in ('ship', 'two-knob', 'two-knob, reflection off'):
        L = lum_of(R[k], decode=True)
        Lb = L[EDGES[3] - R0:EDGES[4] - R0]
        print('    %-26s share %.5f  ratio %5.2fx  mean ratio %4.2f'
              % (k, float((Lb > THR).mean()), float((Lb > THR).mean()) / rsh[3], float(Lb.mean()) / rmn[3]))
    return 0


if __name__ == '__main__':
    sys.exit(main())
