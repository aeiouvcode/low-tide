"""strip: the calibration strip as a gate. Five known constants through the real probe, and the framebuffer's curve.

THIS IS WHAT THE PRE-COMMIT HOOK RUNS. It answers one question and nothing else: are the bytes coming out of the
framebuffer the values the shader wrote (IDENTITY), or are they an sRGB encode of them? The lane's whole basis depends on
the answer being IDENTITY, because the grade was authored against an untagged buffer - see tests/output-encode.txt and
the comment at the output line in shader.js.

Exit status 0 = IDENTITY, which is what the tree must be. Exit status 1 = not identity, with the reason printed.

    python3 tests/strip.py
"""
import json, os, sys
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cdp, capture, fogshare as F, patchlib as P, seaderive as SD

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LEVELS = [0.05, 0.10, 0.20, 0.40, 0.80]
# the output write, in whichever form the tree has it: the encode was added and reverted on 2026-12-15
OUTS = ['  frag=vec4(ce,1.);', 'frag=vec4(col+gr,1.);']


# A TRANSFER FUNCTION IN THE OUTPUT PATH IS THE REGRESSION THIS GATE EXISTS FOR, AND IT CANNOT BE CAUGHT EMPIRICALLY:
# the constant builds below REPLACE the output write, so an encode written AT that write is bypassed and the strip reads
# identity on a shader that encodes. Proved on 2026-12-15 15:31: the 15 Dec encode, restored verbatim, read IDENTITY and
# PASSED. So the shader's own output path is checked in the source, and the render below is kept for the different
# question it does answer: whether the FRAMEBUFFER hands back the values the shader wrote.
ENCODE_TOKENS = ['1./2.4', '1./2.2', '1.0/2.4', '1.0/2.2', '12.92', '1.055', '.0031308', '0.0031308']


def lint_output(base):
    lines = base.splitlines()
    idx = [i for i, l in enumerate(lines) if l.strip().startswith('frag=vec4(')]
    if not idx:
        return 'no output write (frag=vec4(...)) in the shader, so the output path cannot be checked'
    i = idx[-1]
    window = [(j, l) for j, l in enumerate(lines[max(0, i - 8):i + 1], start=max(0, i - 8))
              if not l.strip().startswith('//')]
    hits = []
    for j, l in window:
        for t in ENCODE_TOKENS:
            if t in l:
                hits.append('line %d: %s  <- carries %s' % (j + 1, l.strip(), t))
    if hits:
        return ('the shader output path carries a transfer function, so the framebuffer cannot be reading the '
                'values the shader wrote:\n  ' + '\n  '.join(hits) +
                '\nstrip: the tree must write tone-mapped linear to the untagged buffer. See tests/output-encode.txt.')
    return None


def srgb_encode(x):
    return 12.92 * x if x <= 0.0031308 else 1.055 * x ** (1 / 2.4) - 0.055


def main():
    src = open(os.path.join(ROOT, 'shader.js')).read()
    vert = src.split('const vertex=`', 1)[1].split('`;', 1)[0]
    base = src.split('const fragment=`', 1)[1].split('`;', 1)[0]
    bad = lint_output(base)
    if bad:
        print('strip: FAIL - ' + bad)
        return 1
    out = next((o for o in OUTS if base.count(o) == 1), None)
    if out is None:
        print('strip: FAIL - the output write is not in a form the constant builds can replace, so the strip cannot run')
        return 1
    builds = {}
    for lv in LEVELS:
        builds['const %.2f' % lv] = P.sub(base, out, 'frag=vec4(%.4f,%.4f,%.4f,1.);' % (lv, lv, lv),
                                          'constant %.2f' % lv)
    P.distinct(builds)

    def go(s):
        s.goto('file://' + os.path.join(ROOT, 'index.html'), 2.6)
        s.evaluate(capture.STRIP_JS % {'CELL': capture.CELL, 'NCELL': capture.NCELL,
                                       'BITS': json.dumps([0] * capture.NCELL)})
        return {k: SD.render(s, vert, v) for k, v in builds.items()}

    R = cdp.with_session(F.W, F.H, 3, go)
    err_id, err_srgb = [], []
    print('  value in   byte out   byte/255   sRGB encode   reads as')
    for lv in LEVELS:
        b = float(np.median(R['const %.2f' % lv][:, :, :3])) * 255.0
        e = srgb_encode(lv)
        err_id.append(abs(b / 255.0 - lv))
        err_srgb.append(abs(b / 255.0 - e))
        print('  %.2f       %6.1f     %.4f     %.4f        %s'
              % (lv, b, b / 255.0, e, 'identity' if abs(b / 255.0 - lv) < abs(b / 255.0 - e) else 'sRGB'))
    mi, ms = float(np.mean(err_id)), float(np.mean(err_srgb))
    if mi < 0.01 and mi < ms:
        print('strip: IDENTITY - mean error %.4f against identity and %.4f against sRGB. PASS' % (mi, ms))
        return 0
    print('strip: FAIL - the framebuffer reads as sRGB, mean error %.4f against identity and %.4f against sRGB.' % (mi, ms))
    print('strip: the tree must write tone-mapped linear to the untagged buffer. See tests/output-encode.txt before')
    print('strip: changing this: the encode was tried on 2026-12-15 and it cost the grade.')
    return 1


if __name__ == '__main__':
    sys.exit(main())
