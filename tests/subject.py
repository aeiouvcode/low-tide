"""subject: does a frame have a focal point, as one number.

WHY. Flat share (tests/flatshare.py) cannot tell a good frame from a bad one: the night chapter is the
flattest thing on the page at 49.9-50.4 per cent and it is the strongest frame, because the moon is one
compact bright subject. This statistic measures that instead. It takes the frame's excess light above its
own median - so a dark frame is not penalised for being dark - and reports the share of that excess that
lands in the single brightest tile of a g x g grid. A frame with one compact subject concentrates it; a
frame with scattered highlights spreads it.

The tile size is a free parameter and it changes the discrimination, so all three grids are printed and
the one used for any comparison is named beside the number. Measured on the pinned frames at 1024x768:

    night  (06-08)   14.5 12.1 12.7  at 1/48    5.9 5.0 5.2  at 1/192    4.0 3.3 3.5  at 1/384
    storm  (02-05)    7.8  7.6 10.6  8.9        3.4 2.8 3.9 4.2          1.5 1.6 1.9 2.6
    opening(00-01)    7.3  6.7                  2.4 3.0                  1.4 1.6

    python3 tests/subject.py /downloads/rev-pin/1024-*.png
"""
import sys
import numpy as np
from PIL import Image

GRIDS = ((6, 8), (12, 16), (16, 24))

def subject(path, gx, gy):
    a = np.asarray(Image.open(path).convert('RGB')).astype(np.float32) / 255.0
    y = 0.2126 * a[..., 0] + 0.7152 * a[..., 1] + 0.0722 * a[..., 2]
    h, w = y.shape
    c = y[int(0.12 * h):, :int(0.93 * w)]
    med = float(np.median(c))
    ex = np.clip(c - med, 0, None)
    tot = float(ex.sum())
    H, W = ex.shape
    th, tw = H // gy, W // gx
    best = max(ex[i * th:(i + 1) * th, j * tw:(j + 1) * tw].mean()
               for i in range(gy) for j in range(gx))
    return (100 * best * th * tw / tot) if tot > 0 else 0.0

if __name__ == '__main__':
    for p in sys.argv[1:]:
        print('%-42s %s' % (p, '  '.join('1/%d %5.1f%%' % (gx * gy, subject(p, gx, gy))
                                          for gx, gy in GRIDS)))
