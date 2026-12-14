"""Water crop measure: how concentrated the glitter field is, and how much it flickers.

    python3 tests/wmeas.py <frame.png> [more.png ...]

Every frame given is treated as one instant of the same build and scene; the first is the one the
field numbers come from and the whole set is used for flicker.

DEFINITIONS, because a number without one is not a measurement:
  water      rows from the detected horizon to the bottom of the 1280x800 viewport.
  horizon    first row, scanning down, whose horizontal high-frequency energy is at least 4x the
             median of the rows above it and stays above for 40 rows. Water is textured, sky is
             smooth, so this is the first row that belongs to the sea.
  glitter    L - 1.6 * (row median L), floored at zero, where L is linear luminance. A glint is
             what stands out from the water around it at its own height in the frame; the row
             median removes the sky glow and the vignette so the measure is about structure.
  energy     sum of glitter over the water crop.
  axis       the brightest 5%-of-width window of the column profile, centre column. The glitter
             road is a vertical strip; this is where it actually is, not where it should be.
  within X%W  share of glitter energy in columns within X% of the frame width of the axis.
  flicker    p99 of |dL| between consecutive frames over water pixels, and the mean.

The reference targets recorded by the previous lane are 66.3% within 3.2%W and 94.1% within 5%W.
"""
import sys
import numpy as np
from PIL import Image

W, H = 1280, 800


def lin(c):
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def L(path):
    a = np.asarray(Image.open(path).convert('RGB'), dtype=np.float32)[:H, :W] / 255.
    l = lin(a)
    return 0.2126 * l[..., 0] + 0.7152 * l[..., 1] + 0.0722 * l[..., 2]


def hf(row_band):
    """horizontal high-frequency energy per row"""
    return np.abs(np.diff(row_band, axis=1)).mean(axis=1)


def horizon(l):
    h = hf(l)
    base = np.median(h[:120])
    for y in range(40, H - 60):
        if h[y] > 4 * base and h[y:y + 40].min() > 2.5 * base:
            return y
    return int(np.argmax(h))


def glitter(l, y0):
    water = l[y0:, :]
    rowmed = np.median(water, axis=1, keepdims=True)
    g = np.clip(water - 1.6 * rowmed, 0, None)
    return g


def profile(g):
    return g.sum(axis=0)


def axis_of(p, frac=0.05):
    k = max(1, int(round(frac * W)))
    cs = np.concatenate([[0.], np.cumsum(p)])
    win = cs[k:] - cs[:-k]
    i = int(np.argmax(win))
    return i + k // 2


def within(p, x, frac):
    d = int(round(frac * W))
    lo, hi = max(0, x - d), min(W, x + d + 1)
    tot = p.sum()
    return 0.0 if tot <= 0 else float(p[lo:hi].sum() / tot)


def main():
    frames = [L(p) for p in sys.argv[1:]]
    l0 = frames[0]
    y0 = horizon(l0)
    g = glitter(l0, y0)
    p = profile(g)
    x = axis_of(p)
    print('horizon row %d (%.0f%% of height), axis column %d (%.1f%%W), water px %d'
          % (y0, 100. * y0 / H, x, 100. * x / W, g.shape[0] * W))
    print('energy %.0f' % p.sum())
    for frac in (0.032, 0.05):
        print('within %.1f%%W  %.1f%%' % (100 * frac, 100 * within(p, x, frac)))
    # a coarse shape of the profile, so a number can be argued with
    q = p.reshape(16, -1).sum(axis=1)
    q = q / q.sum()
    print('profile by 16ths: ' + ' '.join('%.2f' % v for v in q))
    if len(frames) > 1:
        d = [np.abs(frames[i + 1][y0:, :] - frames[i][y0:, :]) for i in range(len(frames) - 1)]
        d = np.concatenate([x.ravel() for x in d])
        print('flicker p99 %.4f  mean %.4f  n %d pairs' % (np.percentile(d, 99), d.mean(), len(d)))


if __name__ == '__main__':
    main()
