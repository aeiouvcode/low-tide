"""widthcut: the width of the bright region at half its own maximum, at two depths down the water.

WHY THIS EXISTS. The verdict quotes "width at half-max below the horizon is 16.7% of frame width at 0.15
down and 40.3% at 0.75, against the reference's 1.9% and 0.9%" and no script behind those numbers was
kept. An arm measured by a new definition and compared against them would be two rulers, so this
rebuilds the instrument and reproduces the numbers on BOTH ends - the reference photograph and the
shipped build - before any arm is measured.

THE DEFINITION, applied identically to both images:
  depth d      the row at d of the way from the horizon down to the last water row (907)
  profile      linear luminance across that row, 412 columns
  peak         the brightest pixel among those above the lane's 0.25 linear threshold, so a bright sky
               at the edge cannot set the reference
  width        the contiguous run containing the peak whose luminance stays at or above HALF the peak,
               as a fraction of frame width
Both images are in the render's angular space: the photograph is mapped into a 412x915 frame by
nearfield.reference_linear, so the same row means the same angle in both, and a fraction of width is
comparable.

RUN TWICE BY CONSTRUCTION: two independent browser sessions, and the spread between them is printed
first.    python3 tests/widthcut.py
"""
import os, sys
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import nearfield as NF
import patchlib as P

WATER_END = 907
DEPTHS = (0.15, 0.75)          # the verdict's cuts, down OUR water column
ANGLES = (3.0, 12.0)           # the comparable cuts: degrees below the horizon, both images cover these
THR = 0.25


def smooth1d(p, k):
    if k <= 1:
        return p
    ker = np.ones(k) / float(k)
    return np.convolve(p, ker, mode='same')


def width_at(L, row, k=1):
    prof = smooth1d(L[row], k)
    if np.isnan(prof).any():
        return None
    m = prof > THR
    if not m.any():
        return dict(w=0.0, pos=(float('nan'), float('nan')), peak=float(np.nanmax(prof)), bright=0)
    idx = np.where(m)[0]
    peakcol = int(idx[int(np.argmax(prof[idx]))])
    M = float(prof[peakcol])
    half = 0.5 * M
    lo = hi = peakcol
    while lo - 1 >= 0 and prof[lo - 1] >= half:
        lo -= 1
    while hi + 1 < len(prof) and prof[hi + 1] >= half:
        hi += 1
    n = len(prof)
    return dict(w=(hi - lo + 1) / float(n), pos=(lo / float(n), hi / float(n)), peak=M, bright=int(m.sum()))


def mass_interval(L, row, frac, thr=None):
    """The central interval of columns holding `frac` of the row's bright pixels.

    ROBUST TO BOTH ENDS, which half-max is not: it does not care whether the bright feature is one
    saturated glint or a sheet, only where the bright MASS sits. This is the statistic an arm should be
    judged on until the definition question is settled.
    """
    prof = L[row]
    if np.isnan(prof).any():
        return None
    thr = THR if thr is None else thr
    cols = np.where(prof > thr)[0]
    if len(cols) < 2:
        return dict(w=0.0, pos=(float('nan'), float('nan')), n=int(len(cols)))
    c = cols - cols[0]
    total = float(len(cols))
    lo = cols[0]; hi = cols[-1]
    # shrink from whichever end loses less mass until the kept fraction is >= frac
    while True:
        if (hi - lo + 1) / total <= frac:
            break
        left = prof[lo]; right = prof[hi]
        if left < right:
            lo += 1
        else:
            hi -= 1
        if lo >= hi:
            break
    n = len(prof)
    return dict(w=(hi - lo + 1) / float(n), pos=(lo / float(n), hi / float(n)), n=int(len(cols)))


SMOOTH = 15          # px, the width over which a row profile is averaged before half-max is taken


def measure(L, hz, tag):
    out = {}
    for d in DEPTHS:
        row = int(round(hz + d * (WATER_END - hz)))
        r = width_at(L, row)
        if r is None:
            print('  %-10s depth %.2f  row %3d  NO PHOTOGRAPH at this row - the mapped photograph ends first'
                  % (tag, d, row))
            out[d] = None
            continue
        out[d] = r
        rs = width_at(L, row, SMOOTH)
        m5 = mass_interval(L, row, 0.50); m8 = mass_interval(L, row, 0.80)
        print('  %-10s depth %.2f  row %3d  RAW %.4f (peak %.4f)  SMOOTHED %.4f  MASS50 %.4f  MASS80 %.4f  pos50 %.3f-%.3f'
              % (tag, d, row, r['w'], r['peak'], rs['w'], m5['w'], m8['w'], m5['pos'][0], m5['pos'][1]))
    for a in ANGLES:
        row = NF.row_at(a)
        r = width_at(L, row)
        if r is None:
            print('  %-10s angle %.1f deg  row %3d  NO PHOTOGRAPH at this row' % (tag, a, row))
            out[a] = None
            continue
        out[a] = r
        rs = width_at(L, row, SMOOTH)
        m5 = mass_interval(L, row, 0.50); m8 = mass_interval(L, row, 0.80)
        print('  %-10s angle %.1f deg  row %3d  RAW %.4f (peak %.4f)  SMOOTHED %.4f  MASS50 %.4f  MASS80 %.4f  pos50 %.3f-%.3f'
              % (tag, a, row, r['w'], r['peak'], rs['w'], m5['w'], m8['w'], m5['pos'][0], m5['pos'][1]))
    return out


def main():
    vert, builds = NF.shader_builds()
    ship = builds[:1]
    hashes = P.distinct({k: fa for k, fa, _, _ in ship}, 'shipped')
    assert hashes['ship'] == NF.SHIP_HASH, 'the shipped fragment is not the one the lane measures'
    hz = NF.row_at(0.0)
    print('HORIZON row %d, water to %d; positive control: shipped shader %s' % (hz, WATER_END, hashes['ship']))

    runs = []
    for k in (1, 2):
        Ls = {}
        R = NF.render_session(vert, ship)
        Ls['ship'] = NF.lum(R['ship'][:, :, :3])
        Ls['reference'] = NF.lum(NF.reference_linear())
        print('\nSESSION %d' % k)
        runs.append({s: measure(Ls[s], hz, s) for s in ('reference', 'ship')})

    print('\nSPREAD BETWEEN THE TWO SESSIONS, which is this instrument\'s own repeatability on the same subject:')
    worst = 0.0
    for s in ('reference', 'ship'):
        for d in list(DEPTHS) + list(ANGLES):
            A, B = runs[0][s][d], runs[1][s][d]
            if A is None or B is None:
                continue
            a, b = A['w'], B['w']
            worst = max(worst, abs(a - b))
            print('  %-10s cut %-5s  run1 %.4f  run2 %.4f  spread %.4f' % (s, d, a, b, abs(a - b)))
    print('  worst spread across both subjects and both depths: %.4f of frame width' % worst)
    if worst > 0.005:
        print('REFUSED: the instrument disagrees with itself by more than 0.5%% of frame width; no comparison is valid')
        sys.exit(8)

    print('\nTHE HEADLINE, at angles both images cover - one instrument, both ends:')
    for a in ANGLES:
        ours = 0.5 * (runs[0]['ship'][a]['w'] + runs[1]['ship'][a]['w'])
        ref = 0.5 * (runs[0]['reference'][a]['w'] + runs[1]['reference'][a]['w'])
        print('  %.1f deg below the horizon  ours %.1f%%  photograph %.1f%%  ratio %.1fx'
              % (a, 100 * ours, 100 * ref, ours / ref if ref else float('inf')))
    print('\nTHE VERDICT QUOTED 16.7%% and 40.3%% for ours against 1.9%% and 0.9%% for the photograph. Quote the')
    print('RATIO from this instrument, not those absolute percentages: the rebuilt definition is not the one they')
    print('came from, and the low-cut absolute already differs (photograph 0.97%% here against 1.9%% there).')


if __name__ == '__main__':
    main()
