"""Contrast measured on a GEOMETRIC coverage mask, not on a contrast-difference mask.

The old mask was |L(on) - L(off)| > threshold, which is defined by the very contrast it measures: a
pixel whose type has collapsed toward the background produces no difference when the text is hidden,
so it drops out of the mask and the metric reports the best possible score for the worst possible
pixel. Demonstrated on ctl/mixed.html: p1 14.95 at threshold 0.40 with 22% of the type at 1.66:1.

This builds the mask from a coverage render - the same page, same layout, all text forced white on
black with every other layer hidden - so coverage is independent of the colours under test. Then the
contrast ratio is computed at those pixels whatever it is, including 1.0.

    python3 tests/covmask.py <chapter> <hour> <dpr> <window> <t> [--below-cut ROW]
"""
import sys, subprocess, os
import numpy as np
from PIL import Image
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sweep

BOX = {'opening': {1: (137, 248, 1310, 620), 3: (78, 960, 1125, 1482)},
       'weather': {1: (648, 268, 1310, 517), 3: (78, 813, 1389, 1275)},
       'night':   {1: (137, 313, 1310, 562), 3: (78, 870, 1125, 1254)},
       'dawn':    {1: (648, 313, 1310, 562), 3: (78, 813, 1389, 1275)}}

# The mask render forces white text on black and hides every other layer. It used to strip
# text-shadow as well, which was wrong: the real render draws a shadow, so the real glyph is a
# few pixels thinner than the mask claimed and the mask called glyph EDGE pixels interior. On the
# opening headline that alone moved block p1 from 2.00 to 2.55 and the share under 3.0 from 3.7%
# to 2.3% at coverage 0.95 with 7 px erosion. COVERAGE_CSS keeps the shadow now.
# COVERAGE_CSS_STRIPPED reproduces the old behaviour, so numbers recorded before this change can
# still be re-derived on the mask they were measured on.
COVERAGE_CSS = ('<style>'
                'canvas,img,video,svg{visibility:hidden!important}'
                'html,body{background:#000!important}'
                '*,*::before,*::after{color:#fff!important;background-color:transparent!important;'
                'background-image:none!important;border-color:transparent!important;'
                'box-shadow:none!important;filter:none!important;'
                '-webkit-text-fill-color:#fff!important}'
                '</style>')
COVERAGE_CSS_STRIPPED = COVERAGE_CSS.replace('box-shadow:none!important;',
                                            'box-shadow:none!important;text-shadow:none!important;')


def lin(c):
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def L(p):
    x = np.asarray(Image.open(p).convert('RGB'), dtype=np.float32) / 255.
    l = lin(x)
    return 0.2126 * l[..., 0] + 0.7152 * l[..., 1] + 0.0722 * l[..., 2]


def chrome(url, out, dpr, win):
    """Render through CDP, so the layout width is the width asked for.

    --window-size cannot do this: headless chrome clamps the window to 500 px wide, so every 390x844
    request used to lay out at 500 and every box calibrated against it described a composition nobody
    sees. Emulation.setDeviceMetricsOverride has no such floor, and mobile stays False because
    mobile=True inflates the layout a further 1.23x.
    """
    w, h = win.lower().split('x')
    import cdp
    cdp.shot(url, out, int(w), int(h), dpr)


def main():
    ch, hr, dpr, win, t = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), sys.argv[4], int(sys.argv[5])
    cut = int(sys.argv[sys.argv.index('--below-cut') + 1]) if '--below-cut' in sys.argv else None
    box = BOX[ch][dpr]
    sweep.build(ch)

    # coverage render: same layout, text white on black, everything else hidden
    src = open('S-%s.html' % ch).read()
    open('S-%s-cov.html' % ch, 'w').write(src.replace('</head>', COVERAGE_CSS + '</head>', 1))
    chrome('http://localhost:8899/S-%s-cov.html?inst=1&clock=freeze&hour=%d&t=%d' % (ch, hr, t),
           '/tmp/CV-cov.png', dpr, win)
    chrome('http://localhost:8899/S-%s.html?inst=1&clock=freeze&hour=%d&t=%d' % (ch, hr, t),
           '/tmp/CV-on.png', dpr, win)
    sweep.assert_no_marker('/tmp/CV-on.png', '%s t%d' % (ch, t))
    chrome('http://localhost:8899/S-%s-nt.html?inst=1&clock=freeze&hour=%d&t=%d' % (ch, hr, t),
           '/tmp/CV-off.png', dpr, win)

    C = L('/tmp/CV-cov.png')
    m = C > 0.50                      # geometric coverage, independent of the colours under test
    crop = np.zeros_like(m)
    crop[box[1]:box[3], box[0]:box[2]] = True
    m &= crop
    if cut is not None:
        above = np.zeros_like(m)
        above[:cut, :] = True
        m &= ~above
    e = m.copy()
    for _ in range(3):
        z = e.copy()
        z[1:-1, 1:-1] = (e[1:-1, 1:-1] & e[:-2, 1:-1] & e[2:, 1:-1] & e[1:-1, :-2] & e[1:-1, 2:])
        z[0, :] = False; z[-1, :] = False; z[:, 0] = False; z[:, -1] = False
        e = z
    if e.sum() == 0:
        print('COVERAGE MASK EMPTY - refusing')
        return 1

    if '--plant' in sys.argv:
        # A dimmed stage: same geometry, a fraction of the contrast. If the floor below does not catch
        # this, the floor is decoration.
        for f in ('S-%s.html' % ch, 'S-%s-nt.html' % ch):
            src = open(f).read()
            open(f, 'w').write(src.replace('</head>', '<style>.panel .stage{opacity:.35}</style></head>', 1))
        chrome('http://localhost:8899/S-%s.html?inst=1&clock=freeze&hour=%d&t=%d' % (ch, hr, t), '/tmp/CV-on.png', dpr, win)
        chrome('http://localhost:8899/S-%s-nt.html?inst=1&clock=freeze&hour=%d&t=%d' % (ch, hr, t), '/tmp/CV-off.png', dpr, win)
    A, B = L('/tmp/CV-on.png'), L('/tmp/CV-off.png')
    hi = np.maximum(A[e], B[e]); lo = np.minimum(A[e], B[e])
    r = (hi + .05) / (lo + .05)
    print('%s t%d dpr%d  coverage px %d eroded %d%s' % (ch, t, dpr, int(m.sum()), int(e.sum()),
                                                        ' below cut %d' % cut if cut is not None else ''))
    share = 100.0 * float((r < 3.0).mean())
    print('  p1 %.2f  p2 %.2f  p5 %.2f  median %.2f  min %.2f  | %.2f%% below the 3.0 floor'
          % (np.percentile(r, 1), np.percentile(r, 2), np.percentile(r, 5), np.median(r), r.min(), share))
    # crossing check: the type mask intersected with a band around the waterline. The invariant is
    # local - at every pixel where type and the waterline band overlap they must differ by at least the
    # floor - and a whole-population statistic cannot tell whether the crossing is fixed.
    if '--band' in sys.argv:
        half = int(sys.argv[sys.argv.index('--band') + 1])
        band_row = int(sys.argv[sys.argv.index('--band-at') + 1]) if '--band-at' in sys.argv else cut
        ys, xs = e.nonzero()
        near = np.abs(ys - band_row) <= half if band_row is not None else np.zeros(len(ys), bool)
        if near.sum() == 0:
            print('  crossing: no mask pixels within %d of the cut' % half)
        else:
            rb = r[near]
            print('  crossing band +/-%dpx: %d px  p1 %.2f  median %.2f  %.1f%% below floor'
                  % (half, int(near.sum()), np.percentile(rb, 1), np.median(rb),
                     100.0 * float((rb < 3.0).mean())))
    # The pass condition: a floor on the 1st percentile of contrast over the type mask, so the floor
    # is on the worst pixels rather than on the average.
    # 3.0, not 4.5: this is display type set at 100 px and up, where 3.0 is this lane's floor.
    # 4.5 is the normal-text threshold and does not apply here. Raising this turns a passing
    # page red, so it is written beside the constant on purpose.
    floor = float(sys.argv[sys.argv.index('--floor') + 1]) if '--floor' in sys.argv else 3.0
    max_below = float(sys.argv[sys.argv.index('--max-below') + 1]) if '--max-below' in sys.argv else 1.0
    p1 = float(np.percentile(r, 1))
    if p1 < floor:
        print('CONTRAST REFUSED: p1 %.2f is under the %.2f floor' % (p1, floor))
        return 2
    if share > max_below:
        print('CONTRAST REFUSED: %.2f%% of type pixels under the 3.0 floor, limit %.2f%%' % (share, max_below))
        return 3
    print('CONTRAST OK: p1 %.2f against a %.2f floor, %.2f%% under 3.0 (limit %.2f%%)' % (p1, floor, share, max_below))
    return 0


if __name__ == '__main__':
    sys.exit(main())
