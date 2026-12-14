"""Dense sweep: the cell value is the MINIMUM p1 over a dense sample, not a value at three instants.

    python3 tests/dense.py <chapter> <hour> <dpr> <window> <t0,t1,...>

A player sees every instant, so the number that describes what a player sees is the worst one. p1 is
already a percentile; taking it at one instant and calling it the cell's value is the same category
error as taking the mean when the unit is the p70.

Reports, per instant: p1, n (eroded pixel count), median. Then the minimum p1, the instant it occurred
at, and the spread. n is reported beside every p1 because a percentile without its population cannot
be checked.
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
    ch, hr, dpr, win = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), sys.argv[4]
    ts = [int(x) for x in sys.argv[5].split(',')]
    # --below-cut ROW restricts the mask to rows at or below ROW (device px). Required for any cell
    # whose gate figure is defined on a region rather than the whole block - the opening's gate is the
    # below-cut p1, and a whole-block p1 of the same frame is a different, lower number. Tabulating
    # the two together would be a definition swap.
    cut = None
    if '--below-cut' in sys.argv:
        cut = int(sys.argv[sys.argv.index('--below-cut') + 1])
    box = BOX[ch][dpr]
    sweep.build(ch)
    rows = []
    for t in ts:
        if '--plant' in sys.argv:
            for f in ('S-%s.html' % ch, 'S-%s-nt.html' % ch):
                src = open(f).read()
                open(f, 'w').write(src.replace('</head>', '<style>.panel .stage{opacity:.35}</style></head>', 1))
        chrome('http://localhost:8899/S-%s.html?inst=1&clock=freeze&hour=%d&t=%d' % (ch, hr, t), '/tmp/DN-%s-%d.png' % (ch, t), dpr, win)
        sweep.assert_no_marker('/tmp/DN-%s-%d.png' % (ch, t), '%s t%d' % (ch, t))
        chrome('http://localhost:8899/S-%s-nt.html?inst=1&clock=freeze&hour=%d&t=%d' % (ch, hr, t), '/tmp/DN-%s-%d-nt.png' % (ch, t), dpr, win)
        A, B = L('/tmp/DN-%s-%d.png' % (ch, t)), L('/tmp/DN-%s-%d-nt.png' % (ch, t))
        m = np.abs(A - B) > 0.40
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
            print('t%-3d MASK EMPTY - refusing' % t, flush=True)
            continue
        hi = np.maximum(A[e], B[e]); lo = np.minimum(A[e], B[e])
        r = (hi + .05) / (lo + .05)
        p1 = float(np.percentile(r, 1))
        rows.append((t, p1, int(e.sum()), float(np.median(r))))
        print('t%-3d p1 %.2f  n %6d  median %.2f' % (t, p1, int(e.sum()), np.median(r)), flush=True)
    if not rows:
        return 1
    worst = min(rows, key=lambda x: x[1])
    vals = [r[1] for r in rows]
    print('\nCELL VALUE (minimum) %.2f at t%d, n %d | spread %.2f across %d instants%s'
          % (worst[1], worst[0], worst[2], max(vals) - min(vals), len(rows),
             ' | BELOW CUT row %d' % cut if cut is not None else ' | whole block'))
    # The pass condition, on the minimum across instants rather than on the average: this module's
    # whole point is that the cell value is the minimum. 3.0 is this lane's floor for display type
    # (4.5 is the normal-text threshold and does not apply to a headline set at 100 px and up).
    # 3.0, not 4.5: this is display type set at 100 px and up, where 3.0 is this lane's floor.
    # 4.5 is the normal-text threshold and does not apply here. Raising this turns a passing
    # page red, so it is written beside the constant on purpose.
    floor = float(sys.argv[sys.argv.index('--floor') + 1]) if '--floor' in sys.argv else 3.0
    if worst[1] < floor:
        print('DENSE REFUSED: minimum p1 %.2f at t%d is under the %.2f floor' % (worst[1], worst[0], floor))
        return 2
    print('DENSE OK: minimum p1 %.2f at t%d against a %.2f floor' % (worst[1], worst[0], floor))
    return 0


if __name__ == '__main__':
    sys.exit(main())
