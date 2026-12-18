"""glitter_geom: the shape of the bright band, measured the same way on our frame and on a reference.

WHY. The critic's spatial verdict names three numbers - the band is five to twenty times too wide, it sits right of
centre, and it never breaks into flecks (13 components at median 20 px against the reference's 167 at median 4 px).
Those are the right quantities to steer by and they were taken with the critic's own code, which this lane does not
have. So this file implements them from the description, states its definitions, and runs the SAME code on our frame
and on both references. A comparison between two images measured by one instrument is worth more than two numbers
from two instruments, and this file's numbers are not interchangeable with the critic's - they are a second reading.

DEFINITIONS, all in the water region between the given horizon row and the bottom of the frame:

    depth t          row = horizon + t * (bottom - horizon), so t is a fraction of the water, not of the frame
    width at half    at that row, baseline = median luminance of the row, peak = max; the band is every column above
                     (baseline + peak) / 2; width is their count as a fraction of the FRAME width, and the span is the
                     first and last such column as fractions of frame width
    components       the water region thresholded at (median + k * (max - median)) over the whole region, 4-connected;
                     a component is reported by its area-equivalent size, sqrt(area), in pixels

    python3 tests/glitter_geom.py --image f.png --horizon 393 --label ours
    python3 tests/glitter_geom.py --image ref.jpg --horizon 452 --label reference
"""
import argparse
import numpy as np
from PIL import Image


def lum(path):
    a = np.asarray(Image.open(path).convert('RGB'), dtype=np.float32) / 255.0
    lin = np.where(a <= 0.04045, a / 12.92, ((a + 0.055) / 1.055) ** 2.4)
    return 0.2126 * lin[..., 0] + 0.7152 * lin[..., 1] + 0.0722 * lin[..., 2]


def lum_lin(path):
    """LINEAR light for a frame OUR BUILD rendered. The canvas writes the shader's linear output straight into the
    byte (the gate's strip: value in 0.05 -> byte 13.0 -> identity), so the byte IS the linear value and applying
    an sRGB decode - which lum() does, correctly for the sRGB reference photograph - understates it.
    CALIBRATION, 19 Dec 00:54, both directions: amp6 near-quarter diffuse byte 0.0646 reads 0.0065 through lum()
    and 0.0646 here; the reference's byte 0.1111 reads 0.0122 through lum() and 0.1111 here, which is why the
    reference must be read with lum() and our frames with this. Round-trip check: write a known value into a probe
    channel, read it back through both functions, and confirm the pair before quoting either.
    """
    a = np.asarray(Image.open(path).convert('RGB'), dtype=np.float32) / 255.0
    return 0.2126 * a[..., 0] + 0.7152 * a[..., 1] + 0.0722 * a[..., 2]


def width_at(g, horizon, t, top_frac=None):
    """Width and span of the bright band at depth t. top_frac limits the columns considered, if given."""
    h, w = g.shape
    row = int(round(horizon + t * (h - horizon)))
    row = min(row, h - 1)
    prof = g[row].copy()
    if top_frac is not None:
        prof = prof[:int(w * top_frac)]
    base = float(np.median(prof))
    peak = float(prof.max())
    if peak <= base:
        return row, 0.0, 0.0, 0.0, base, peak
    half = (base + peak) / 2.0
    idx = np.where(prof > half)[0]
    if idx.size == 0:
        return row, 0.0, 0.0, 0.0, base, peak
    return row, idx.size / float(w), idx[0] / float(w), idx[-1] / float(w), base, peak


def runs(mask_row):
    """[(start, end)] of consecutive True values, end exclusive."""
    if not mask_row.any():
        return []
    d = np.diff(np.concatenate(([0], mask_row.astype(np.int8), [0])))
    starts = np.where(d == 1)[0]
    ends = np.where(d == -1)[0]
    return list(zip(starts.tolist(), ends.tolist()))


def components(mask):
    """4-connected components by row-run union-find. Returns a list of (area, width, height)."""
    parent = {}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[ra] = rb

    boxes = {}          # id -> [minx, maxx, miny, maxy, area]
    prev = []
    nid = 0
    for y in range(mask.shape[0]):
        cur = []
        for s, e in runs(mask[y]):
            nid += 1
            parent[nid] = nid
            boxes[nid] = [s, e, y, y, e - s]
            cur.append((s, e, nid))
        for (s, e, i) in cur:
            for (s2, e2, j) in prev:
                if s < e2 and s2 < e:          # runs overlap horizontally in adjacent rows
                    union(i, j)
        prev = cur
    agg = {}
    for i, (s, e, y0, y1, area) in boxes.items():
        r = find(i)
        if r not in agg:
            agg[r] = [s, e, y0, y1, area]
        else:
            a = agg[r]
            a[0] = min(a[0], s); a[1] = max(a[1], e)
            a[2] = min(a[2], y0); a[3] = max(a[3], y1); a[4] += area
    return [(v[4], v[1] - v[0], v[3] - v[2] + 1) for v in agg.values()]


def sparsity(lo, hi):
    """Count at the loosest threshold over the count at the tightest, or a bound when the tight count is zero.

    THE GLINT SPARSITY RATIO. A count that barely responds to where the threshold is put describes a broad bright
    field; a count that collapses describes a sparse glint tail. It is dimensionless, needs no absolute target, and
    cannot be gamed by choosing a threshold - which is why it is the headline figure for the fleck defect. Where the
    tight count is zero the ratio is unbounded and a bound is reported instead of a number.
    """
    if hi == 0:
        return '>= %d (none at the tight threshold)' % lo
    return '%.2f' % (lo / float(hi))


def field_count(sub, k, own):
    """Components in one field at threshold median + k*(peak - median).

    OWN THRESHOLD. With own=False the threshold comes from the WHOLE water region, which is the contamination this
    fixes: a change in one field's peak moves the threshold in every field, so a near-only change moves the far count.
    With own=True each field sets its own threshold from its own statistics, and a change in one field cannot move
    another field's mask. Both are printed so the size of the contamination stays visible.
    """
    if own:
        b = float(np.median(sub)); pk = float(sub.max())
    else:
        b, pk = field_count.ref
    return len(components(sub > (b + k * (pk - b))))


def horizon_from_frame(g, expected, tol=2.0, sky_frac=0.90):
    """The horizon row taken FROM THE FRAME, with the formula as a cross-check that must agree.

    WHY. Every band on this lane was placed from refdist.computed_row(H, 0.0), which returns 393.45 for a 915-row frame while the
    shader draws the water line at row 400 - six and a half rows of sky inside every water region, and a top tenth whose share moves
    by a factor of two when the horizon moves three rows. A row taken from a formula is not a measurement of the frame.

    METHOD. Sky level is the median of the rows well above the expected horizon; the horizon is the first row below that where the
    mean luminance falls under `sky_frac` of it and stays under for the next ten rows. The formula is asserted against it: a
    disagreement of more than `tol` rows raises, rather than quietly proceeding on either number.
    """
    m = g.mean(axis=1)
    lo = max(0, int(expected) - 60); hi = max(1, int(expected) - 15)
    sky = float(np.median(m[lo:hi]))
    thr = sky_frac * sky
    found = None
    for r in range(max(1, int(expected) - 15), min(len(m) - 11, int(expected) + 40)):
        if m[r] < thr and all(m[r + k] < thr for k in range(1, 11)):
            found = r
            break
    if found is None:
        raise SystemExit('horizon_from_frame: no row below %d falls under %.3f of the sky level %.4f'
                         % (int(expected), sky_frac, sky))
    if abs(found - expected) > tol:
        raise SystemExit('horizon_from_frame: the frame puts the horizon at row %d and the formula at %.1f, a disagreement of %.1f '
                         'rows against a tolerance of %.1f - refusing to measure on either' % (found, expected, abs(found - expected), tol))
    return found, sky, float(expected)


def bands_below(g, hz, offset=4, n=10):
    """Row ranges for n equal bands of the water, starting `offset` rows BELOW the horizon.

    THE OFFSET IS THE POINT. A band that starts at the horizon is dominated by its own edge - the first seven rows of a 51-row top
    tenth are 14 per cent of it - so its value depends on getting a boundary right to the row. Starting every band a few rows below
    the horizon costs a sliver of the top and buys a measurement that does not depend on an edge.
    """
    top = int(hz) + int(offset)
    rows = g.shape[0] - top
    return [(top + int(i * rows / n), top + int((i + 1) * rows / n)) for i in range(n)]


def row_distance(r, H, camH, camPitch):
    """Distance from the camera to the water at image row r, from the shader's own ray construction.

    ro = (0, camH + waveAmp*1.2 + bob, 0), rd = normalize(uv.x + pan, uv.y + camPitch, -1.6), uv.y = 1 - 2*(r+1)/H.
    Row bands are the WRONG variable for a per-field verdict: on this camera the bottom of the "far quarter" sits at
    12.3 m, inside the 40 m detail gate, so a band called far is the near field in the shader's own terms.
    """
    uv = 1.0 - 2.0 * (r + 1) / float(H)
    a = uv + camPitch
    if a >= -1e-9:
        return float('inf')
    return camH * np.sqrt(a * a + 2.56) / (-a)


def distbands(g, horizon, label, cam):
    """Components in distance bands: >40 m, 8-40 m, under 8 m. Our scene only - the reference has no camera."""
    camH, camPitch = cam
    H = g.shape[0]
    rows = np.arange(int(horizon), H)
    d = np.array([row_distance(r, H, camH, camPitch) for r in rows])
    bands = [('>40 m', d >= 40), ('8-40 m', (d >= 8) & (d < 40)), ('<8 m', d < 8)]
    water = g[int(horizon):, :]
    print('%s  %dx%d  horizon %.1f  camera %.2f m at pitch %.2f' % (label, g.shape[1], H, horizon, camH, camPitch))
    print('  %-7s %5s  %s' % ('band', 'rows', '   '.join('k %.2f' % k for k in (0.35, 0.50, 0.65))))
    for name, sel in bands:
        sub = water[sel]
        if sub.size == 0:
            print('  %-7s %5d  none' % (name, 0)); continue
        b = float(np.median(sub)); pk = float(sub.max())
        counts = [len(components(sub > (b + k * (pk - b)))) for k in (0.35, 0.50, 0.65)]
        print('  %-7s %5d  %s   sparsity %s   bright share %.4f'
              % (name, int(sel.sum()), '  '.join('%5d' % c for c in counts),
                 sparsity(counts[0], counts[2]), float((sub > (b + 0.5 * (pk - b))).mean())))
    return 0


def sweep(g, horizon, label):
    """The three-threshold table with the sparsity ratio per field. Every fleck claim reports this, not one threshold."""
    water = g[int(horizon):, :]
    base = float(np.median(water)); peak = float(water.max())
    field_count.ref = (base, peak)
    far = int(0.25 * water.shape[0]); near = int(0.75 * water.shape[0])
    fields = [('total', water), ('far', water[:far]), ('near', water[near:])]
    for own in (True, False):
        rows = []
        print()
        print('  thresholds %s' % ('from EACH FIELD\'s own statistics' if own else 'from the WHOLE water region (contaminated)'))
        print('  k      total   far   near   bright share')
        for k in (0.35, 0.50, 0.65):
            r = tuple(field_count(sub, k, own) for _, sub in fields) + (float((water > (base + k * (peak - base))).mean()),)
            rows.append(r)
            print('  %.2f   %5d  %5d  %5d   %.4f' % ((k,) + r))
        print('  glint sparsity ratio, k 0.35 over k 0.65 - broad bright field near 1, sparse glint tail high')
        print('    total %s     far %s     near %s'
              % (sparsity(rows[0][0], rows[2][0]), sparsity(rows[0][1], rows[2][1]),
                 sparsity(rows[0][2], rows[2][2])))
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--image', required=True)
    ap.add_argument('--horizon', type=float, required=True)
    ap.add_argument('--label', default='image')
    ap.add_argument('--k', type=float, default=0.5, help='component threshold: median + k*(max-median)')
    ap.add_argument('--sweep', action='store_true',
                    help='three thresholds, far/near quarters, and the glint sparsity ratio')
    ap.add_argument('--dist', default=None,
                    help='camH,camPitch - report bands by DISTANCE from the camera instead of by row band')
    args = ap.parse_args()

    g = lum(args.image)
    h, w = g.shape
    print('%s  %dx%d  horizon row %.1f  water rows %d' % (args.label, w, h, args.horizon, h - args.horizon))
    if args.dist:
        return distbands(g, args.horizon, args.label, [float(v) for v in args.dist.split(',')])
    if args.sweep:
        return sweep(g, args.horizon, args.label)
    print()
    print('  depth   row    width at half   span (first..last)')
    for t in (0.15, 0.40, 0.75):
        row, wf, lo, hi, base, peak = width_at(g, args.horizon, t)
        print('  %-7.2f %-6d %-15s %.3f .. %.3f' % (t, row, '%.3f of width' % wf, lo, hi))
    print()
    water = g[int(args.horizon):, :]
    base = float(np.median(water))
    peak = float(water.max())
    thr = base + args.k * (peak - base)
    comps = components(water > thr)
    comps.sort(key=lambda c: -c[0])
    sizes = np.array([np.sqrt(c[0]) for c in comps]) if comps else np.array([])
    print('  components at median + %.2f*(max-median) = %.4f: %d found' % (args.k, thr, len(comps)))
    if len(comps):
        print('    median sqrt(area) %.1f px   largest %.1f px   total bright area %.3f of the water region'
              % (float(np.median(sizes)), float(sizes.max()), float((water > thr).mean())))
        far = int(0.25 * (h - args.horizon))
        near = int(0.75 * (h - args.horizon))
        for name, sub in (('far quarter', (water[:far] > thr)), ('near quarter', (water[near:] > thr))):
            cs = components(sub)
            if cs:
                ss = np.array([np.sqrt(c[0]) for c in cs])
                print('    %-12s %4d components, median %.1f px' % (name, len(cs), float(np.median(ss))))
            else:
                print('    %-12s    0 components' % name)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
