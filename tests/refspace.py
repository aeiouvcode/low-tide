"""refspace: WAS THE REFERENCE LINEARISED BEFORE IT WAS MEASURED?

THE QUESTION. A JPEG's channel values are sRGB-ENCODED. Every statistic in this lane is quoted in "linear luminance",
and the ratios in the angular report compare our render against the photograph. If the photograph's numbers were
taken on encoded values while ours were taken on linear ones, the comparison is across two transfer functions and a
ratio of 2.8 would really be 2.8**2.2 = 9.6. So this measures BOTH ways, on both images, with one instrument, and
prints the pair. The answer is which mode reproduces the numbers already in the record.

MODES
  lin   piecewise sRGB inverse, c/12.92 below 0.04045 and ((c+0.055)/1.055)**2.4 above, then Rec.709 luma
  enc   Rec.709 luma of the encoded values, no inverse (what an image library gives you for free)
  g22   the 2.2 approximation, for the size of the error that approximation alone makes

ANCHORS, given rather than detected
  reference original 3552x2664, horizon row 1257, F_PX 3941.5 (22.0 mm at 4550.626 px/in), angle = atan((row-hz)/F_PX)
  reference thumbnail 1280x960, horizon row 453
  ours 412x915 capture, horizon row 400, angle from the shader's own ray atan(-(uv.y+camPitch)/1.6)
  sky = median of the rows 60 to 20 above the horizon on the reference, 30 to 5 above on ours, both in the same mode
"""
import sys
import numpy as np
from PIL import Image

REF = '/downloads/ref-original.jpg'
THUMB = '/downloads/low-sun-sea-reference-31dd44c7.jpg'
OURS = '/tmp/cap-ship/f-00.png'

REF_HZ, REF_FPX = 1257, 3941.5
TH_HZ = 453
OUR_HZ, OUR_CAM_PITCH, OUR_F = 400, -0.17, 1.6


def load(p):
    return np.asarray(Image.open(p).convert('RGB'), dtype=np.float64) / 255.0


def transfer(a, mode):
    if mode == 'lin':
        c = np.where(a <= 0.04045, a / 12.92, ((a + 0.055) / 1.055) ** 2.4)
    elif mode == 'g22':
        c = a ** 2.2
    else:
        c = a
    return 0.2126 * c[..., 0] + 0.7152 * c[..., 1] + 0.0722 * c[..., 2]


def sky_of(g, hz, above, below, rows):
    lo = max(0, hz - above)
    hi = hz - below
    return float(np.median(g[lo:hi, rows[0]:rows[1]]))


def ref_bins(g, hz, fpx, lo=6, hi=20):
    """mean and bright share per 1-degree bin below the horizon, over the full width."""
    H, W = g.shape
    ang = np.degrees(np.arctan((np.arange(H) - hz) / fpx))
    out = {}
    for b in range(lo, hi):
        rows = np.where((ang >= b) & (ang < b + 1))[0]
        if rows.size == 0:
            continue
        c = g[rows]
        out[b] = (float(c.mean()), float((c > 0.25).mean()))
    return out


def our_bins(g, hz, cam_pitch, f, lo=6, hi=20):
    H, W = g.shape
    ang = np.degrees(np.arctan(-((np.arange(H) / H) * 2.0 - 1.0 + cam_pitch) / f))
    ang = -ang                      # positive below the horizon
    out = {}
    for b in range(lo, hi):
        rows = np.where((ang >= b) & (ang < b + 1))[0]
        if rows.size == 0:
            continue
        c = g[rows]
        out[b] = (float(c.mean()), float((c > 0.25).mean()))
    return out


def report(tag, path, hz, binner, skywin, want):
    a = load(path)
    H, W = a.shape[:2]
    print('\n%s  %s  %dx%d  horizon %d  sky rows %d-%d' % (tag, path, W, H, hz, hz - skywin[0], hz - skywin[1]))
    res = {}
    for mode in ('lin', 'enc', 'g22'):
        g = transfer(a, mode)
        sky = sky_of(g, hz, skywin[0], skywin[1], (0, W))
        b = binner(g, hz)
        res[mode] = (sky, b)
        cells = []
        for k, v in sorted(b.items()):
            cells.append('%d-%d %6.3f/%.4f' % (k, k + 1, v[0] / sky, v[1]))
        print('  %-3s  sky %.4f   %s' % (mode, sky, '  '.join(cells)))
    print('  recorded in the lane: %s' % want)
    return res


def main():
    print('REFSPACE: the transfer function test. "a/b" is mean/sky then the share above 0.25.')
    R = report('REFERENCE ORIGINAL', REF, REF_HZ,
               lambda g, hz: ref_bins(g, hz, REF_FPX, 6, 14), (60, 20),
               'sky 0.3115; band 4 (6.14-8.16 deg) mean/sky 0.165, above 0.25 L 0.0112')
    T = report('REFERENCE THUMBNAIL', THUMB, TH_HZ,
               lambda g, hz: ref_bins(g, hz, REF_FPX * 1280.0 / 3552.0, 6, 14), (50, 15),
               'sky 0.2603; band 1 mean/sky 0.250, above 0.25 L 0.0030')
    O = report('OURS (shipped capture)', OURS, OUR_HZ,
               lambda g, hz: our_bins(g, hz, OUR_CAM_PITCH, OUR_F, 6, 14), (30, 5),
               'sky 0.2670; band 1 mean/sky 0.463, above 0.25 L 0.0355')

    print('\nTHE RATIO AT MATCHED ANGLE, both ways (ours 6-7 deg against the reference 6-8 deg):')
    for mode in ('lin', 'enc', 'g22'):
        so, bo = O[mode]
        sr, br = R[mode]
        o = sum(bo[k][0] for k in (6, 7)) / 2.0 / so
        r = sum(br[k][0] for k in (6, 7)) / 2.0 / sr
        print('  %-3s  ours %.3f   reference %.3f   ratio %.2f' % (mode, o, r, o / r))
    so, bo = O['lin']; sr, br = R['lin']
    o = sum(bo[k][0] for k in (6, 7)) / 2.0 / so
    r = sum(br[k][0] for k in (6, 7)) / 2.0 / sr
    print('  the encoded ratio predicted from the linear one, (%.2f)**(1/2.2) = %.2f' % (o / r, (o / r) ** (1 / 2.2)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
