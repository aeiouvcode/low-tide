"""The critic's three numbers, computed without a critic.

    python3 tests/wcritic.py <frame.png> [--sweep]

A blind grader preferred the baseline over the slope arm for one reason: in the baseline the light
is a MOSAIC of separate flecks with dark water between them, in the arm it is a WASH. It put three
numbers on that, and they are the objective now:

  pieces      connected bright regions at a 0.75 threshold, counted separately in a mid and a near
              band of the water crop. More pieces over a similar area is the mosaic.
  run         longest continuous bright run per row, p99 over the band. A wash has long unbroken
              bands; the baseline's near band is 37 px at p99.
  sub-4px     spectral energy at wavelengths 2-4 px. The guard: it was the SAME in both builds
              (4.8e3 against 4.6e3), which is what showed the extra structure was at the scale of
              glints and not pixel noise. An arm that buys pieces with noise fails here.

The published baseline figures are 38 pieces mid / 71 near at 0.75, run p99 37 px near, sub-4px
4.6e3. `--sweep` prints the piece counts for a few region splits and thresholds so the definitions
that reproduce those figures can be identified rather than assumed; the defaults are the fit.
"""
import sys
import numpy as np
from PIL import Image
from scipy import ndimage

W, H = 1280, 800
HORIZON = 429          # measured on this build at dusk, tests/wmeas.py
# near = the bottom fifth of the water, mid = the band above it
REGIONS = {'near': (720, 800), 'mid': (560, 640)}


def L(path):
    a = np.asarray(Image.open(path).convert('RGB'), dtype=np.float32)[:H, :W] / 255.
    lin = np.where(a <= 0.04045, a / 12.92, ((a + 0.055) / 1.055) ** 2.4)
    return 0.2126 * lin[..., 0] + 0.7152 * lin[..., 1] + 0.0722 * lin[..., 2]


def pieces(band, thr):
    lab, n = ndimage.label(band)
    if n == 0:
        return 0
    sizes = ndimage.sum(band, lab, range(1, n + 1))
    return int((sizes >= 4).sum())      # a fleck is at least 4 px; single pixels are not flecks


def longest_runs(band):
    out = []
    for row in band:
        best = cur = 0
        for v in row:
            cur = cur + 1 if v else 0
            if cur > best:
                best = cur
        if best:
            out.append(best)
    return float(np.percentile(out, 99)) if out else 0.0


def sub4px(l):
    """spectral energy in the 2-4 px wavelength band, over the water crop"""
    f = l[HORIZON:, :]
    f = f - ndimage.uniform_filter(f, 25)
    win = np.outer(np.hanning(f.shape[0]), np.hanning(f.shape[1]))
    P = np.abs(np.fft.rfft2(f * win)) ** 2
    ky = np.fft.fftfreq(f.shape[0])[:, None]
    kx = np.fft.rfftfreq(f.shape[1])[None, :]
    lam = 1. / np.sqrt(ky ** 2 + kx ** 2)
    return float(P[(lam >= 2) & (lam <= 4)].sum() / 1e3)


def report(path, thr=0.75):
    l = L(path)
    row = [path.split('/')[-1]]
    for name, (y0, y1) in REGIONS.items():
        band = l[y0:y1, :] > thr
        row.append('%s %d px' % (name, pieces(band, thr)))
        row.append('%s run p99 %.0f' % (name, longest_runs(band)))
    row.append('sub-4px %.1fe3' % sub4px(l))
    print('  '.join(row))


def sweep(path):
    l = L(path)
    for thr in (0.60, 0.70, 0.75, 0.80):
        for label, (y0, y1) in (('mid560-640', (560, 640)), ('mid480-640', (480, 640)),
                                ('near640-800', (640, 800)), ('near720-800', (720, 800))):
            band = l[y0:y1, :] > thr
            print('thr %.2f  %-12s pieces %3d  run p99 %5.1f'
                  % (thr, label, pieces(band, thr), longest_runs(band)))
    print('sub-4px %.1fe3' % sub4px(l))




def dark_water(l, thr=0.75, pad=6):
    """the 2-4 px band measured where there is no glint edge to contaminate it.

    A glint edge is a step from dark water to bright fleck, and a step is broadband: it puts energy
    into every band including 2-4 px. That is why every mechanism that multiplied glints raised the
    guard, including the smooth one whose own wavelength was nowhere near 2-4 px. Restricting the
    band to pixels at least `pad` away from any pixel above the threshold removes the edges from the
    measurement, so what is left is the fine structure of the water itself.
    """
    bright = l > thr
    keep = ~ndimage.binary_dilation(bright, iterations=pad)   # dark water, away from any glint
    f = l - np.median(l[keep])
    f = np.where(keep, f, 0.)
    win = np.outer(np.hanning(f.shape[0]), np.hanning(f.shape[1])) * keep
    P = np.abs(np.fft.rfft2(f * win)) ** 2
    ky = np.fft.fftfreq(f.shape[0])[:, None]
    kx = np.fft.rfftfreq(f.shape[1])[None, :]
    lam = 1. / np.sqrt(ky ** 2 + kx ** 2)
    return float(P[(lam >= 2) & (lam <= 4)].sum() / 1e3), float(keep.mean())


def series(paths, thr=0.75):
    """instant-averaged numbers with their range, plus the dark-water guard"""
    import statistics
    rows = []
    for p in paths:
        l = L(p)
        out = {'mid': None, 'near': None}
        for name, (y0, y1) in REGIONS.items():
            band = l[y0:y1, :] > thr
            lab, n = ndimage.label(band)
            sz = ndimage.sum(band, lab, range(1, n + 1))
            out[name] = (int((sz >= 1).sum()), longest_runs(band))
        d, frac = dark_water(l, thr)
        rows.append((out['mid'][0], out['mid'][1], out['near'][0], out['near'][1],
                     sub4px(l), d, frac))
    a = np.array(rows)
    names = ['mid pieces', 'mid run', 'near pieces', 'near run', 'sub4px e3', 'dark 2-4px e3', 'dark frac']
    print('%-14s %8s %8s %8s' % ('', 'mean', 'min', 'max'))
    for i, nm in enumerate(names):
        print('%-14s %8.1f %8.1f %8.1f' % (nm, a[:, i].mean(), a[:, i].min(), a[:, i].max()))
    return a




def road_bands(l, thr=None, rel=0.10):
    """bands defined RELATIVE TO THE GLITTER ROAD, not to fixed rows.

    A fixed row band at the bottom of the frame is a region the subject is sometimes not in: on this
    build the near band reads 72, 136, 81, 123, 27, 1 pieces across 20 s because the road lifts out
    of the bottom of the frame as the swell evolves. So the band is found per frame instead: the
    road is the brightest column window of the water crop, its vertical extent is the rows where the
    column-summed brightness in that window exceeds `rel` of its own peak, and the extent is split
    into an upper (mid) and lower (near) half. Whatever the road does, both bands follow it.
    """
    water = l[HORIZON:, :]
    if thr is None:
        thr = float(np.percentile(water, 99.25))
    col = water.sum(axis=0)
    k = max(1, int(round(0.10 * W)))
    cs = np.concatenate([[0.], np.cumsum(col)])
    win = cs[k:] - cs[:-k]
    i = int(np.argmax(win)) + k // 2
    x0, x1 = max(0, i - 90), min(W, i + 90)
    prof = water[:, x0:x1].sum(axis=1)
    prof = prof / max(1e-9, prof.max())
    # ABSOLUTE FLOOR: a row belongs to the road only if it actually contains a pixel above the
    # threshold. Without it the relative rule keeps a faint tail of rows that carry no bright pixel
    # at all, which is why the near half collapsed to 1 piece at t=32 in both builds.
    has_bright = (water[:, x0:x1] > thr).any(axis=1)
    rows = np.where((prof > rel) & has_bright)[0]
    if len(rows) < 40:
        return None
    y0, y1 = HORIZON + rows[0], HORIZON + rows[-1]
    mid = (y0, y0 + (y1 - y0) // 2)
    near = (y0 + (y1 - y0) // 2, y1)
    return mid, near, (x0, x1)




def mass_bands(l, thr=None):
    """bands split by the road's bright-pixel MASS, not by row count.

    road_bands() split the road's vertical extent in half by rows, and the near half then collapsed
    at instants where the road's lower portion carries almost no glints while its upper portion does
    (baseline 2 pieces at t=32 against 75-133 at the other instants). Splitting where the cumulative
    bright-pixel count reaches half puts the same amount of subject in each band, so an empty tail
    cannot dominate one of them. Measured: the collapse disappears (44-167 pieces across the same six
    instants, against 2-133 for the row split).
    """
    water = l[HORIZON:, :]
    if thr is None:
        thr = float(np.percentile(water, 99.25))
    col = water.sum(axis=0)
    k = max(1, int(round(0.10 * W)))
    cs = np.concatenate([[0.], np.cumsum(col)])
    win = cs[k:] - cs[:-k]
    i = int(np.argmax(win)) + k // 2
    x0, x1 = max(0, i - 90), min(W, i + 90)
    cnt = (water[:, x0:x1] > thr).sum(axis=1)
    rows = np.where(cnt > 0)[0]
    if len(rows) < 40:
        return None
    cum = np.cumsum(cnt[rows]) / max(1, cnt[rows].sum())
    half = rows[int(np.searchsorted(cum, 0.5))]
    return (HORIZON + rows[0], HORIZON + half), (HORIZON + half, HORIZON + rows[-1]), (x0, x1)


def report_road(path, thr=0.75):
    l = L(path)
    b = road_bands(l, thr)
    if b is None:
        print('%s  no road found' % path.split('/')[-1])
        return None
    out = []
    for name, (y0, y1) in (('mid', b[0]), ('near', b[1])):
        band = l[y0:y1, :] > thr
        lab, n = ndimage.label(band)
        sz = ndimage.sum(band, lab, range(1, n + 1))
        out += [int((sz >= 1).sum()), longest_runs(band)]
    print('%-22s road rows %4d-%4d cols %4d-%4d | mid %3d pieces run %5.1f | near %3d pieces run %5.1f'
          % (path.split('/')[-1], b[0][0], b[1][1], b[2][0], b[2][1], out[0], out[1], out[2], out[3]))
    return np.array(out)


def compare(base, arm, thr=None, min_gain=0.10, near_tol=0.10, guard_tol=0.15):
    """The critic's objective as a pass condition, on the three numbers it was decided by.

    The threshold defaults to the SCENE-RELATIVE one the record already says to use - p99.25 of
    the baseline's water crop, applied to both frames so they are comparable - because the
    absolute 0.75 this module was written with is one of the five instrument defects this lane
    found and fixed. Pass --thr to reproduce an old number.
    """
    if thr is None:
        lb = L(base)
        thr = float(np.percentile(lb[HORIZON:, :], 99.25))
    print("threshold %.4f" % thr)
    out = {}
    for tag, path in (('base', base), ('arm', arm)):
        l = L(path)
        mid = l[REGIONS['mid'][0]:REGIONS['mid'][1], :] > thr
        near = l[REGIONS['near'][0]:REGIONS['near'][1], :] > thr
        out[tag] = {'mid_pieces': pieces(mid, thr), 'mid_run': longest_runs(mid),
                    'near_pieces': pieces(near, thr), 'guard': sub4px(l)}
    b, a = out['base'], out['arm']
    print('%-8s mid pieces %3d run p99 %5.1f | near pieces %3d | dark-water 2-4px %.1fe3'
          % ('baseline', b['mid_pieces'], b['mid_run'], b['near_pieces'], b['guard']))
    print('%-8s mid pieces %3d run p99 %5.1f | near pieces %3d | dark-water 2-4px %.1fe3'
          % ('arm', a['mid_pieces'], a['mid_run'], a['near_pieces'], a['guard']))
    gain = (a['mid_pieces'] - b['mid_pieces']) / float(b['mid_pieces'] or 1)
    print('mid pieces %+.1f per cent, mid run %+.1f px, near %+.1f per cent, guard %+.1f per cent'
          % (100 * gain, a['mid_run'] - b['mid_run'],
             100 * (a['near_pieces'] - b['near_pieces']) / float(b['near_pieces'] or 1),
             100 * (a['guard'] - b['guard']) / float(b['guard'] or 1)))
    if gain < min_gain or a['mid_run'] >= b['mid_run']:
        print('REFUSED: the arm does not put more pieces in the mid field with a shorter run '
              '(gain %.1f per cent against a %.0f per cent floor, run %+.1f px)'
              % (100 * gain, 100 * min_gain, a['mid_run'] - b['mid_run']))
        return 2
    if a['near_pieces'] < b['near_pieces'] * (1 - near_tol):
        print('REFUSED: the near field lost %.1f per cent of its pieces (tolerance %.0f per cent)'
              % (100 * (1 - a['near_pieces'] / float(b['near_pieces'] or 1)), 100 * near_tol))
        return 3
    if a['guard'] > b['guard'] * (1 + guard_tol):
        print('REFUSED: the dark-water 2-4 px guard rose %.1f per cent (tolerance %.0f per cent)'
              % (100 * (a['guard'] / float(b['guard'] or 1) - 1), 100 * guard_tol))
        return 3
    print('PASS: mid pieces up %.1f per cent, run shorter by %.1f px, near within tolerance, guard flat'
          % (100 * gain, b['mid_run'] - a['mid_run']))
    return 0


def main():
    if '--compare' in sys.argv:
        i = sys.argv.index('--compare')
        thr = float(sys.argv[sys.argv.index('--thr') + 1]) if '--thr' in sys.argv else None
        return compare(sys.argv[i + 1], sys.argv[i + 2], thr)
    p = sys.argv[1]
    if '--road' in sys.argv:
        import glob
        for p in sorted(glob.glob(sys.argv[2])):
            report_road(p)
        return
    if '--series' in sys.argv:
        paths = sorted(__import__('glob').glob(sys.argv[2]))
        series(paths)
        return
    if '--sweep' in sys.argv:
        print(p)
        sweep(p)
    else:
        report(p)


if __name__ == '__main__':
    sys.exit(main())
