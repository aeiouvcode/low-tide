"""flatshare: how much of a frame carries no subject, as one number.

WHY. The complaint that a frame "has no subject" was a judgement until it had a statistic. This one is
deliberately dumb so it cannot be tuned: the frame's median luminance over the region a viewer actually
sees, and the share of that region within 10 per cent of the median. A frame that is one flat colour reads
near 100 per cent; a frame with a moon, a path and a horizon reads near 10.

    the top 12 per cent of rows and the right 7 per cent of columns are excluded, because the HUD, the
    PAUSE control and the chapter rail are not sea and would otherwise count as subject

    python3 tests/flatshare.py /downloads/rev/1024-*.png
"""
import sys
import numpy as np
from PIL import Image

def flatshare(path, band=0.10):
    a = np.asarray(Image.open(path).convert('RGB')).astype(np.float32) / 255.0
    y = 0.2126 * a[..., 0] + 0.7152 * a[..., 1] + 0.0722 * a[..., 2]
    h, w = y.shape
    c = y[int(0.12 * h):, :int(0.93 * w)]
    med = float(np.median(c))
    flat = float((np.abs(c - med) <= band * med + 0.005).mean())
    return med, flat

if __name__ == '__main__':
    paths = sys.argv[1:]
    for p in paths:
        med, flat = flatshare(p)
        print('%-42s median %.4f  flat-share %5.1f%%' % (p, med, 100 * flat))
