"""churnwin: a churn half-time with its window spread and its above-Nyquist fraction attached.

WHY. Two rules on this lane were bought with withdrawn numbers:

  1. every half-time carries its window, because the near field's rate moves by a factor of 2.6 between
     two-second windows of the same build (HANDOFF, 2026-12-15 08:29);
  2. every half-time carries the fraction of that band's temporal power above the sampling Nyquist,
     because 8.1 per cent of the far band's power was above the 20 fps Nyquist and every 20 fps
     half-time on the lane folded it (HANDOFF, 2026-12-15 08:36).

So this prints, per band: the whole-window half-time, the per-sub-window half-times with their median and
range, and the power fractions above two frequencies. It computes nothing new - acf_half is churn.py's and
lum is capture.py's - it only refuses to print a number without the two things that qualify it.

    python3 tests/churnwin.py --frames /downloads/s60L-base/crop --dt 0.017 --horizon 393 \
        --bands 0.00-0.10,0.10-0.30,0.30-0.60,0.60-1.00 --windows 4 --spectrum 10,15,20

A band is a fraction of the water depth below --horizon, the same convention as churn.py, so a band spec
means the same rows in both tools.
"""
import argparse, glob, os, sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import capture
import churn


def rows_for(spec, horizon, height):
    water = height - horizon
    a, b = [float(v) for v in spec.split('-')]
    return int(round(horizon + a * water)), int(round(horizon + b * water))


def power_fractions(stack, dt, freqs):
    """Fraction of the band's temporal power above each frequency, Hann-windowed, DC excluded."""
    x = stack - stack.mean(axis=0, keepdims=True)
    win = np.hanning(x.shape[0])[:, None, None]
    spec = np.abs(np.fft.rfft(x * win, axis=0)) ** 2
    p = spec.mean(axis=(1, 2))[1:]                      # drop DC
    f = np.fft.rfftfreq(x.shape[0], dt)[1:]
    total = p.sum()
    return [(q, float((p[f > q].sum() / total) if total > 0 else float('nan')), float(f[-1])) for q in freqs]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--frames', required=True)
    ap.add_argument('--dt', type=float, required=True)
    ap.add_argument('--horizon', type=float, required=True)
    ap.add_argument('--bands', default='0.00-0.10,0.10-0.30,0.30-0.60,0.60-1.00')
    ap.add_argument('--kmax', type=int, default=24)
    ap.add_argument('--cross', type=float, default=0.15)
    ap.add_argument('--windows', type=int, default=4)
    ap.add_argument('--spectrum', default='10,15,20')
    ap.add_argument('--stride', type=int, default=4, help='column stride for the spectrum only')
    args = ap.parse_args()

    files = sorted(glob.glob(os.path.join(args.frames, '*.png')))
    if not files:
        raise SystemExit('no frames in %s' % args.frames)
    stack = np.stack([capture.lum(f) for f in files])
    n, h, w = stack.shape
    print('%d frames, %dx%d, dt %.4f s, total %.3f s, horizon %.1f' % (n, w, h, args.dt, (n - 1) * args.dt,
                                                                      args.horizon))
    freqs = [float(v) for v in args.spectrum.split(',')]

    # a window boundary that was captured in a separate page load shows up as a step in the change series
    d = np.abs(np.diff(stack, axis=0)).mean(axis=(1, 2))
    per = n // args.windows
    print('mean |change| per step: median %.5f, max %.5f at step %d' % (np.median(d), d.max(), int(d.argmax())))
    for k in range(1, args.windows):
        i = k * per - 1
        print('  boundary at step %d (frames %d->%d): %.5f  against local median %.5f'
              % (i, i, i + 1, d[i], np.median(d[max(0, i - 5):i + 5])))

    for spec in args.bands.split(','):
        r0, r1 = rows_for(spec, args.horizon, h)
        band = stack[:, r0:r1, :]
        ht, cens, _, crossed = churn.acf_half(band, args.dt, kmax=args.kmax, cross_lag=args.cross)
        print()
        print('band %s of water, rows %d-%d' % (spec, r0, r1))
        print('  whole window %.3f s, censored %.3f, crossed by %.2f s %.3f' % (ht, cens, args.cross, crossed))
        vals = []
        for k in range(args.windows):
            sub = band[k * per:(k + 1) * per]
            v, c, _, _ = churn.acf_half(sub, args.dt, kmax=args.kmax, cross_lag=args.cross)
            vals.append(v)
        arr = np.array([v for v in vals if v == v])
        print('  per %d-frame window: %s' % (per, ' '.join('%.3f' % v if v == v else 'none' for v in vals)))
        if arr.size:
            print('  median %.3f, range %.3f - %.3f, spread +-%.0f%%'
                  % (np.median(arr), arr.min(), arr.max(),
                     100 * (arr.max() - arr.min()) / 2.0 / np.median(arr)))
        sub = band[:, :, ::args.stride]
        fr = power_fractions(sub, args.dt, freqs)
        print('  power above: ' + ', '.join('%.0f Hz %.1f%%' % (q, 100 * v) for q, v, _ in fr)
              + '   (band top %.1f Hz, columns strided %d)' % (fr[0][2], args.stride))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
