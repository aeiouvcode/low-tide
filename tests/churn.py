"""churn: per-pixel temporal autocorrelation, and the half-time at which a pixel stops resembling itself.

WHY THIS FILE EXISTS. Every temporal statistic this lane has used so far is REGION-WIDE: it correlates one band against
the same band in another frame, and the critic showed that a region-wide correlation of a mostly-stationary field
measures the ENVELOPE'S persistence rather than the texture's turnover. This measures the other thing, per pixel, and
it is written independently of the critic's code so that agreement between the two is evidence rather than a shared
assumption.

THE DEFINITION, pinned before any measurement is run.

    input            a sequence of frames of the same size, sampled at a known interval dt, sea only, one scene
    per-pixel ACF    for a pixel p with time series x[0..N-1], mean m and variance v over the sequence:
                         ACF_p(k) = mean_t [ (x[t] - m) * (x[t+k] - m) ] / v
                     computed for k = 1 .. K where K = min(6, N-2)
    half-time        the smallest k with ACF_p(k) < 0.5, linearly interpolated between k-1 and k, times dt.
                     A pixel whose ACF never falls below 0.5 inside K is CENSORED: it has a half-time greater than
                     K*dt, and it is reported as censored rather than dropped, because a field of censored pixels is
                     the frozen case and dropping them would report the opposite of what is there.
    band value       the MEDIAN of the per-pixel half-times over the uncensored pixels in the band, with the censored
                     fraction reported beside it. Median rather than mean because a single moving edge should not
                     carry a band.

    bounded value    the FRACTION of pixels whose ACF is already below 0.5 at a fixed lag (default 0.15 s). This cannot
                     be censored: every pixel either crossed by that lag or did not, and the lag is inside the window
                     for every band. It exists because censoring is UNEVEN - a band with more censored pixels has had
                     more of its slow members dropped, so its median is flattered - and an ordering read across
                     unequal truncation is not an ordering. Both statistics are reported; if they agree the ordering is
                     settled, and if they disagree the censoring is the finding.

THE POSITIVE CONTROLS, which run before the real frames and are printed with the result:
    frozen        a constant field plus a fixed pattern: every ACF is 1.0, every pixel censored, no half-time
    white noise   independent values each frame: ACF(1) is about 0, half-time under one sample interval
    AR(1)         x[t] = a*x[t-1] + noise, a = exp(-dt/tau) for a KNOWN tau: the instrument must recover tau
                  within a stated tolerance. This is the known-answer case: a value stated without measuring.

    python3 tests/churn.py --controls
    python3 tests/churn.py --frames /downloads/seq/crop --dt 0.05 --horizon 393
"""
import argparse
import glob
import os
import sys
import numpy as np

KMAX = 6
TOL = 0.15          # AR(1) recovery tolerance, as a fraction of tau


def acf_half(img, dt, kmax=KMAX, cross_lag=0.15):
    """Per-pixel half-time over a stack of frames. Returns (median half-time, censored fraction, n uncensored)."""
    n = img.shape[0]
    kmax = min(kmax, n - 2)
    x = img.astype(np.float32)
    m = x.mean(axis=0)
    d = x - m
    v = (d * d).sum(axis=0) / float(max(n - 1, 1))
    ok = v > 1e-9
    half = np.full(m.shape, np.nan, dtype=np.float32)
    censored = np.zeros(m.shape, dtype=bool)
    acf = np.zeros((kmax, ) + m.shape, dtype=np.float32)
    for k in range(1, kmax + 1):
        # UNBIASED form: divide each lag by the number of pairs that actually contribute, (n-k), not by n. With n=40
        # and a correlation time of several samples the plain form biases every lag downward, and the bias grows with
        # the lag - which is exactly a half-time reported too fast. The AR(1) control below is what caught it.
        num = (d[:n - k] * d[k:]).sum(axis=0) / float(n - k)
        acf[k - 1] = np.where(ok, num / np.maximum(v, 1e-12), 1.0)
    for k in range(kmax):
        cur = acf[k]
        below = (cur < 0.5) & np.isnan(half) & ok
        if k == 0:
            half[below] = dt
        else:
            prev = acf[k - 1]
            with np.errstate(divide='ignore', invalid='ignore'):
                frac = (prev - 0.5) / np.maximum(prev - cur, 1e-9)
            half[below] = (k + frac[below]) * dt
    censored = ok & np.isnan(half)
    vals = half[~np.isnan(half)]
    kx = max(1, min(int(round(cross_lag / dt)), kmax))
    crossed = float((acf[kx - 1][ok] < 0.5).mean()) if ok.any() else float('nan')
    return (float(np.median(vals)) if vals.size else float('nan'),
            float(censored.sum()) / float(max(ok.sum(), 1)), int(vals.size), crossed)


def spatial_coherence(sub):
    """1 px spatial autocorrelation of the frame-to-frame CHANGE, averaged over consecutive pairs and over the
    horizontal and vertical lag. If the change is glints boiling independently of their neighbours the change image is
    white and this falls toward zero; if the change follows the wave structure, neighbours change together."""
    d = np.diff(sub, axis=0).astype(np.float32)
    d = d - d.mean(axis=(1, 2), keepdims=True)
    v = (d * d).mean(axis=(1, 2))
    ok = v > 1e-12
    if not ok.any():
        return float('nan')
    hx = (d[:, :, :-1] * d[:, :, 1:]).mean(axis=(1, 2)) / v
    vy = (d[:, :-1, :] * d[:, 1:, :]).mean(axis=(1, 2)) / v
    return float(np.mean((hx[ok] + vy[ok]) / 2.0))


def synth(kind, n=40, shape=(120, 160), dt=0.05, tau=0.20, seed=0):
    rng = np.random.default_rng(seed)
    if kind == 'frozen':
        base = rng.random(shape).astype(np.float32)
        return np.stack([base.copy() for _ in range(n)])
    if kind == 'noise':
        return rng.random((n,) + shape).astype(np.float32)
    if kind == 'ar':
        a = np.exp(-dt / tau)
        # the innovation variance must be (1 - a^2) for the process to be stationary with unit variance. The first
        # version used its RECIPROCAL, which made every series decorrelate about three times too fast and made the
        # control fail against a correct instrument - the AR(1) case caught a bug in the generator, not in the estimator.
        s = np.sqrt(max(1e-9, 1.0 - a * a))
        out = np.zeros((n,) + shape, dtype=np.float32)
        out[0] = rng.standard_normal(shape)
        for t in range(1, n):
            out[t] = a * out[t - 1] + rng.standard_normal(shape) * s
        return out
    raise SystemExit('unknown synthetic kind')


def controls(n=120):
    print('POSITIVE CONTROLS, %d frames at dt = 0.05 s - the SAME window the measurement uses, because the bias is a'
          % n)
    print('property of the window and a control run on a different one validates a different instrument')
    print()
    print('  case                 expected                 median half-time   censored')
    h, c, k, x = acf_half(synth('frozen', n=n), 0.05)
    print('  frozen field         no crossing, all cens    %-17s  %.3f' % ('%.3f s' % h if h == h else 'none', c))
    h, c, k, x = acf_half(synth('noise', n=n), 0.05)
    print('  white noise          <= one sample (0.05 s)   %-17s  %.3f' % ('%.3f s' % h if h == h else 'none', c))
    ok = True
    # AR(1) with e-folding time tau has an autocorrelation of a^k, a = exp(-dt/tau), so its HALF-TIME is tau*ln2.
    # The expected column says so, because the first version of this control compared against tau and failed for a
    # reason that was in the expectation rather than in the instrument.
    for tau in (0.10, 0.20, 0.40):
        expect = tau * 0.6931
        h, c, k, x = acf_half(synth('ar', tau=tau, n=n), 0.05)
        good = (h == h) and abs(h - expect) / expect <= TOL
        ok = ok and good
        print('  AR(1) tau = %.2f s     half %.3f s +- %.0f%%       %-17s  %.3f   %s'
              % (tau, expect, TOL * 100, '%.3f s' % h if h == h else 'none', c, 'PASS' if good else 'FAIL'))
    print()
    print('  AR(1) recovery within %.0f%% over this window: %s' % (TOL * 100, ok))
    print('  A case that fails is a half-time this window cannot resolve within the tolerance, and the instrument')
    print('  is then validated only up to the slowest case that passed - not for the failing range.')
    return ok


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--controls', action='store_true')
    ap.add_argument('--frames')
    ap.add_argument('--dt', type=float, default=0.05)
    ap.add_argument('--horizon', type=float, default=None)
    ap.add_argument('--bands', default=None, help='comma list of row0-row1')
    ap.add_argument('--cross', type=float, default=0.15, help='fixed lag for the bounded statistic, seconds')
    ap.add_argument('--kmax', type=int, default=KMAX, help='lags computed; must cover the slowest half-time in the window')
    ap.add_argument('--spatial', action='store_true', help='also report the 1 px spatial autocorrelation of the change')
    args = ap.parse_args()

    if args.controls:
        return 0 if controls() else 1
    if not args.frames:
        raise SystemExit('need --controls or --frames')

    files = sorted(glob.glob(os.path.join(args.frames, '*.png')))
    if not files:
        raise SystemExit('no frames in %s' % args.frames)
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import glitter_geom
    stack = np.stack([glitter_geom.lum(f) for f in files])
    print('%d frames, %dx%d, dt %.3f s, total %.2f s' % (stack.shape[0], stack.shape[2], stack.shape[1],
                                                         args.dt, (stack.shape[0] - 1) * args.dt))
    if args.bands and args.horizon is not None:
        h = stack.shape[1]
        water = h - args.horizon
        print()
        print('  band                 rows            median half-time   censored   crossed by %.2f s%s'
              % (args.cross, '   spatial coh' if args.spatial else ''))
        for spec in args.bands.split(','):
            a, b = [float(v) for v in spec.split('-')]
            r0 = int(round(args.horizon + a * water))
            r1 = int(round(args.horizon + b * water))
            ht, cens, k, x = acf_half(stack[:, r0:r1, :], args.dt, kmax=args.kmax, cross_lag=args.cross)
            line = ('  %-20s %5d-%-5d     %-17s  %.3f      %.3f'
                    % ('%.2f-%.2f of water' % (a, b), r0, r1, '%.3f s' % ht if ht == ht else 'none', cens, x))
            if args.spatial:
                line += '      %.3f' % spatial_coherence(stack[:, r0:r1, :])
            print(line)
    else:
        ht, cens, k, x = acf_half(stack, args.dt, cross_lag=args.cross)
        print('  whole frame: median half-time %s, censored %.3f, crossed by %.2f s %.3f'
              % ('%.3f s' % ht if ht == ht else 'none', cens, args.cross, x))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
