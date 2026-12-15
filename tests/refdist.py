"""refdist: how far is our water from the reference water, per band, in a dimensionless feature space.

WHY A DISTANCE AND NOT A SCORE. A global "more texture is better" scalar cannot order this page's own frames: it
separates them on whether a light source is in shot, and it ranks the approved quiet opening below the weak storm
(tests/labelled.py). A distance to a reference does not have that failure, because a quiet frame is close to a quiet
reference rather than ranked below a bright one.

THE REFERENCE AND ITS ONE RULE. docs/frames/reference-ocean-surface-412x915.png in aeiouvcode/ocean-backup, branch
lane-2026-12-13: one still of real ocean at low sun, 412x915, md5 e90ff08d, horizon edge at row 224. It has been
HORIZONTALLY RESAMPLED - its sky carries acX +0.57 at lag 1 with acY at zero - so no horizontal statistic may be
taken from it. Every feature here is vertical or isotropic:

    vertical autocorrelation profile   ACF down the columns, at lags 2 / 4 / 8 / 16, and the lag at which it falls to 0.5
    luminance percentile spread        (p95 - p50) / p50 and (p50 - p5) / p50
    band-pass energy                   std(box 15 - box 61) / median

Bands are fractions of the WATER region between the horizon and the bottom of the frame, so a 412x915 reference and
a 412x915 render are compared at the same place in the water rather than at the same row.

    python3 tests/refdist.py /downloads/ocean-ref/docs/frames/reference-ocean-surface-412x915.png /downloads/rev-pin
"""
import os, sys
import numpy as np
from PIL import Image

BANDS = [('far', 0.00, 0.10), ('mid', 0.10, 0.30), ('near', 0.30, 0.60), ('front', 0.60, 1.00)]

# THE ANCHOR, COMPUTED FROM THE AUTHORED CAMERA. The ray is
#     rd = normalize(vec3(uv.x + pan, uv.y + camPitch, -1.6))
# so the horizon - where rd.y is zero - sits at uv.y = -camPitch, and in image rows from the top that is
#     row = H * (1 + camPitch) / 2
# At camPitch = 0 that is exactly the vertical centre, which is the known-answer case this formula is tested
# against. Both DETECTORS in this file have been wrong on our frames: the luminance edge lands anywhere the copy
# and HUD put a strong gradient, and the texture edge finds the CLOUD BASE, because our sky is textured and the
# reference's clear sky is not. The camera is authored, so this is the anchor that does not need detecting.
SCENES = [0, 0.149, 1, 1, 1, 1.568, 2, 2, 2, 2.937, 3, 3]     # the recorded scene value of each 412-XX frame

def smoothstep(a, b, x):
    t = min(1.0, max(0.0, (x - a) / (b - a)))
    return t * t * (3 - 2 * t)

def cam_pitch(scene):
    storm = smoothstep(.45, 1., scene) * (1. - smoothstep(1.2, 2., scene))
    nightF = smoothstep(1.35, 2.1, scene) * (1. - smoothstep(2.5, 3., scene))
    dawn = smoothstep(2.3, 3., scene)
    p = -0.14 + (-0.34 + 0.14) * storm
    p = p + (-0.19 - p) * nightF
    p = p + (-0.17 - p) * dawn
    return p

def computed_row(H, scene):
    return H * (1.0 + cam_pitch(scene)) / 2.0
LAGS = (2, 4, 8, 16)

def horizon(x):
    """The horizon is where fine detail STARTS, not where brightness changes.

    A luminance-edge detector is falsified by its own results: on our product frames it lands at 0.45, 0.54, 0.67 and
    0.81 of the height across four frames of the same sea, because the copy and the HUD are the strongest brightness
    edges in the picture. It gave a near-band acf8 of 0.00 to 0.10 where a texture-edge detector gives 0.34 to 0.56,
    and the first of those was briefly reported as a deficit against the reference. The sky is smooth and the water is
    not, so the first row where the high-pass energy rises is the horizon. Validated on the reference, where this
    detector lands at 223 against the 224 given in its README.
    """
    k = 5
    pad = np.pad(x, k // 2, mode='edge')
    hp = x - np.lib.stride_tricks.sliding_window_view(pad, (k, k)).mean(axis=(2, 3))
    tr = hp.std(axis=1)
    H = x.shape[0]
    lo, hi = int(0.05 * H), int(0.95 * H)
    seg = tr[lo:hi]
    thr = 0.25 * np.median(seg[seg > 0])
    return lo + int(np.argmax(seg > thr))

def features(x, hz):
    H, W = x.shape
    water = H - hz
    k = 5
    pad = np.pad(x, k // 2, mode='edge')
    hp = x - np.lib.stride_tricks.sliding_window_view(pad, (k, k)).mean(axis=(2, 3))
    b15 = np.lib.stride_tricks.sliding_window_view(np.pad(x, 7, mode='edge'), (15, 15)).mean(axis=(2, 3))
    b61 = np.lib.stride_tricks.sliding_window_view(np.pad(x, 30, mode='edge'), (61, 61)).mean(axis=(2, 3))
    n = min(b15.shape[0], b61.shape[0])          # the two box filters leave different borders; compare the overlap
    band_pass = b15[:n] - b61[:n]
    out = {}
    for name, a, b in BANDS:
        r0, r1 = int(hz + a * water), int(hz + b * water)
        c = x[r0:r1]
        med = float(np.median(c)) + 1e-9
        col = c - c.mean(axis=0, keepdims=True)
        ac = np.mean([np.correlate(col[:, j], col[:, j], 'full')[len(col) - 1:] for j in range(0, c.shape[1], 7)], axis=0)
        ac /= ac[0]
        half = next((i for i in range(1, len(ac)) if ac[i] < 0.5), len(ac))
        p95 = float(np.percentile(c, 95)); p50 = float(np.percentile(c, 50)); p5 = float(np.percentile(c, 5))
        rr1 = min(r1, n)
        bp = float(band_pass[r0:rr1].std()) if rr1 > r0 else 0.0
        out[name] = dict(ac={L: float(ac[L]) for L in LAGS if L < len(ac)}, half=float(half),
                         up=(p95 - p50) / max(p50, 1e-9), down=(p50 - p5) / max(p50, 1e-9),
                         bp=bp / med, med=p50)
    return out

def vec(f):
    return np.array([f['ac'].get(2, 0), f['ac'].get(4, 0), f['ac'].get(8, 0), f['ac'].get(16, 0),
                     f['half'] / 20.0, f['up'], f['down'], f['bp']])

def main():
    ref_path, frame_dir = sys.argv[1], sys.argv[2]
    ref = np.asarray(Image.open(ref_path).convert('L')).astype(np.float64)
    rhz = 224                                   # the reference's horizon is given; detecting it lands 16 rows into the glitter
    print('reference %s  %dx%d  horizon row %d (given: 224)' % (os.path.basename(ref_path), ref.shape[1], ref.shape[0], rhz))
    print('GRID: every frame below is resampled to the reference raster before any lag is taken, so a 16-row lag is the'
          ' same fraction of height on both sides. The shapes are printed per frame to prove it rather than assert it.')
    rf = features(ref, rhz)
    print('  band    acf2    acf4    acf8   acf16   half   up      down    bp      median')
    for name, _, _ in BANDS:
        f = rf[name]
        print('  %-6s %6.3f  %6.3f  %6.3f  %6.3f  %4.0f  %5.3f  %5.3f  %6.3f   %5.1f'
              % (name, f['ac'].get(2, 0), f['ac'].get(4, 0), f['ac'].get(8, 0), f['ac'].get(16, 0),
                 f['half'], f['up'], f['down'], f['bp'], f['med']))
    print()
    print('our frames, downsampled to the reference raster (412x915), distance per band and total:')
    print('  frame  chapter       far    mid   near  front   TOTAL      grid')
    held = []
    for i in range(12):
        p = os.path.join(frame_dir, '412-%02d.png' % i)
        if not os.path.exists(p):
            continue
        im = Image.open(p).convert('L').resize((ref.shape[1], ref.shape[0]), Image.LANCZOS)
        x = np.asarray(im).astype(np.float64)
        assert x.shape == ref.shape, 'grids differ: %s against %s' % (x.shape, ref.shape)
        hz = int(round(computed_row(x.shape[0], SCENES[i])))     # the authored anchor, not a detected one
        f = features(x, hz)
        ds = {n: float(np.linalg.norm(vec(f[n]) - vec(rf[n]))) for n, _, _ in BANDS}
        total = float(np.sqrt(sum(d * d for d in ds.values())))
        ch = 'last light' if i < 2 else 'storm' if i < 6 else 'night' if i < 9 else 'first light'
        if ch == 'night':
            held.append((i, ds, total, x.shape[1], x.shape[0], hz, horizon(x)))
            continue
        print('  %02d     %-12s %5.2f  %5.2f  %5.2f  %5.2f   %5.2f      %dx%d  horizon %3d (computed, detected %3d)'
              % (i, ch, ds['far'], ds['mid'], ds['near'], ds['front'], total, x.shape[1], x.shape[0],
                 hz, horizon(x)))
    if held:
        print()
        print('  NOT DISTANCES - THE REFERENCE IS A LOW SUN, so these measure the light and not the water.')
        print('  They are printed for completeness and must not be lifted as distances:')
        for i, ds, total, w, h, hz, det in held:
            print('    frame %02d  night   far %.2f  mid %.2f  near %.2f  front %.2f  TOTAL %.2f   (no reference)'
                  % (i, ds['far'], ds['mid'], ds['near'], ds['front'], total))

if __name__ == '__main__':
    main()

