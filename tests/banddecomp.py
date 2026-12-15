"""banddecomp: name the term that owns the far field's excess, band by band, at matched angle.

WHY. On the corrected row-to-angle mapping the level ratio against the reference is not monotonic - 0.94 to 1.01 at
2 to 5 degrees and at 7 to 8, but 1.53 at 13-14, 1.52 at 14-15 and 2.32 at 18-19 (tests/angle-match.txt). A bump in the
middle of a profile is a term behaving specifically, not a global bias, so this removes one term at a time and reads
each band's mean-to-sky ratio. The answer names an arm.

THE PROBE'S OWN VALIDITY IS CHECKED FIRST, against the frame, at the same band edges. The probe pins t and sea and the
record says both have invalidated measurements, so sea is passed explicitly as the page's value and the bands are
compared with the frame's before any decomposition is read.

    python3 tests/banddecomp.py
"""
import base64, json, os, sys
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cdp, capture, glitter_geom as G, fogshare as F, nearshare as N

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
W, H, R0, HORIZON = F.W, F.H, F.R0, F.HORIZON
SEA = (1.472, 0.6897, 0.1222)          # the page's own sea uniform, not the probe's default
SKY_MATCHED = (368, 389)               # 0.35 to 2.0 degrees above the geometric horizon
FRAME = '/tmp/cap-ship/f-00.png'
EDGES = [400] + [400 + int(round((907 - 400) * i / 10.0)) for i in range(1, 11)]


def draw(s, vert, fa, t='12.0'):
    js = (F.JS.replace('__VERT__', json.dumps(vert)).replace('__FS__', json.dumps(fa))
            .replace('__RW__', str(W)).replace('__RH__', str(H)).replace('__R0__', str(R0))
            .replace("gl.uniform3f(L('sea'),1.,1.,0.);",
                     "gl.uniform3f(L('sea'),%s,%s,%s);" % SEA)
            .replace("L('t'),12.0", "L('t'),%s" % t)
            .replace("L('tg'),12.0", "L('tg'),%s" % t))
    b64 = s.evaluate('(function(){try{return (' + js + ')}catch(e){return "ERR "+(e&&e.message||e)}})()')
    if b64 is None or str(b64).startswith('ERR '):
        raise SystemExit('banddecomp: the probe did not run: %s' % b64)
    a = np.frombuffer(base64.b64decode(b64), dtype=np.uint8).reshape(H - R0, W, 4)[::-1]
    a = a[:, :, :3].astype(np.float32) / 255.0
    lin = np.where(a <= 0.04045, a / 12.92, ((a + 0.055) / 1.055) ** 2.4)
    return 0.2126 * lin[..., 0] + 0.7152 * lin[..., 1] + 0.0722 * lin[..., 2]


def frame_lum(path):
    from PIL import Image
    a = np.asarray(Image.open(path).convert('RGB'), dtype=np.float64) / 255.0
    c = np.where(a <= 0.04045, a / 12.92, ((a + 0.055) / 1.055) ** 2.4)
    return 0.2126 * c[..., 0] + 0.7152 * c[..., 1] + 0.0722 * c[..., 2]


def grid(lin):
    g = np.zeros((H, W)); g[R0:] = lin
    return g


def stats(g):
    sky = float(np.median(g[SKY_MATCHED[0]:SKY_MATCHED[1]]))
    return sky, [float(g[EDGES[i]:EDGES[i + 1]].mean()) / sky for i in range(10)]


def main():
    src = open(os.path.join(ROOT, 'shader.js')).read()
    vert = src.split('const vertex=`', 1)[1].split('`;', 1)[0]
    base = src.split('const fragment=`', 1)[1].split('`;', 1)[0]
    for k in N.LINES:
        N.drop(base, k)

    def go(s):
        s.goto('file://' + os.path.join(ROOT, 'index.html'), 2.6)
        s.evaluate(capture.STRIP_JS % {'CELL': capture.CELL, 'NCELL': capture.NCELL,
                                       'BITS': json.dumps([0] * capture.NCELL)})
        out = {'ship': draw(s, vert, base)}
        for k in N.LINES:
            out[k] = draw(s, vert, N.drop(base, k))
        return out

    R = cdp.with_session(W, H, 3, go)
    sky0, B0 = stats(grid(R['ship']))
    g = frame_lum(FRAME)
    fsky, FB = stats(g)

    print('THE PROBE AGAINST THE FRAME, same band edges, same sky rows %d-%d, sea passed as the page value' % SKY_MATCHED)
    print('  probe sky %.4f   frame sky %.4f' % (sky0, fsky))
    print('  band   probe/sky  frame/sky   probe-frame')
    for i in range(10):
        print('  %2d      %7.3f    %7.3f     %+6.1f per cent' % (i + 1, B0[i], FB[i], 100 * (B0[i] - FB[i]) / FB[i]))

    print('\nDECOMPOSITION, band mean-to-sky with one term removed at a time, probe at t = 12, sea as the page')
    print('  band   shipped   ' + '  '.join('%-9s' % k for k in N.LINES) + '   largest')
    rows = {}
    for i in range(10):
        vals = {}
        for k in N.LINES:
            vals[k] = stats(grid(R[k]))[1][i]
        rows[i] = vals
        drop = max(vals, key=lambda k: B0[i] - vals[k])
        print('  %2d     %7.3f   ' % (i + 1, B0[i]) + '  '.join('%9.3f' % vals[k] for k in N.LINES) +
              '   %s %+.0f per cent' % (drop, 100 * (B0[i] - vals[drop]) / B0[i]))

    print('\nAS SHARES OF THE BAND MEAN (marginal, leave-one-out, they do not sum to a whole):')
    print('  band   ' + '  '.join('%-8s' % k for k in N.LINES))
    for i in range(5):
        print('  %2d     ' % (i + 1) + '  '.join('%7.1f%%' % (100 * (B0[i] - rows[i][k]) / B0[i]) for k in N.LINES))
    return 0


if __name__ == '__main__':
    sys.exit(main())
