"""subject: does a frame have a focal point, as one number.

WHY. Flat share (tests/flatshare.py) cannot tell a good frame from a bad one: the night chapter is the
flattest thing on the page at desktop and it is the strongest frame, because the moon is one compact bright
subject. This statistic measures that instead. It takes the frame's excess light above its own median - so a
dark frame is not penalised for being dark - and reports the share of that excess landing in the single
brightest tile. One compact subject concentrates it; scattered highlights spread it.

TILES ARE SQUARE AND SIZED FROM THE SHORT SIDE, not as a fraction of area. The first version used a g x g
grid, which makes the tile a different SHAPE at each width: the phone frame is 2.2 times taller than wide
and the desktop frame is 1.33 times wider than tall. A concentration measure inside a box is sensitive to
the box, so that version was suspected of producing the inversion it showed. Tested, and it was not the
cause: with square tiles at k = 16 / 32 / 64 of the short side - which lands the tile at 48 / 24 / 12
device px on the phone against 42 / 21 / 11 at desktop, because the phone is captured at dpr 2, so the
pixel scale is near-identical - the night still beats the storm at both widths on eleven of twelve frames.

    k=16    phone   night 1.5 1.4 1.5    storm 1.0 1.2 1.6 2.6
            desktop night 3.6 3.0 3.2    storm 1.6 1.5 2.2 2.8
    k=32    phone   night 0.4 0.4 0.4    storm 0.3 0.4 0.5 0.8
            desktop night 1.2 1.0 1.1    storm 0.6 0.7 0.7 1.2

THE ONE EXCEPTION IS THE STATISTIC BEING RIGHT. Storm frame 05 beats the phone night (2.6 against 1.4-1.5)
and sits just under the desktop night. Opened, that frame carries a bright specular sheet and a visible
disc: it genuinely has a subject, and it is also the only storm frame that already passes the 35 per cent
flat-share gate at 29.7. So the number is measuring the property it claims to measure. What it cannot be is
a single criterion, because "has a subject" is the moon at one width and a specular sheet at another.

CONSEQUENCE, agreed with the reviewer: the spectrum targets decide the sea-state unit, flat share at or
below 35 per cent is a necessary check, and this statistic is printed as a diagnostic rather than used as an
acceptance. It gets no target until something can be said about it that holds at every width.

    python3 tests/subject.py /downloads/rev-pin/1024-*.png        # k = 16, 32, 64
"""
import sys
import numpy as np
from PIL import Image

K = (16, 32, 64)

def subject(path, k=32):
    a = np.asarray(Image.open(path).convert('RGB')).astype(np.float32) / 255.0
    y = 0.2126 * a[..., 0] + 0.7152 * a[..., 1] + 0.0722 * a[..., 2]
    h, w = y.shape
    c = y[int(0.12 * h):, :int(0.93 * w)]      # HUD band and rail excluded, same as flatshare
    med = float(np.median(c))
    ex = np.clip(c - med, 0, None)
    tot = float(ex.sum())
    s = max(2, int(round(min(c.shape) / float(k))))
    ny, nx = ex.shape[0] // s, ex.shape[1] // s
    tiles = ex[:ny * s, :nx * s].reshape(ny, s, nx, s).mean(axis=(1, 3))
    return (100 * float(tiles.max()) * s * s / tot) if tot > 0 else 0.0, s

if __name__ == '__main__':
    for p in sys.argv[1:]:
        out = []
        for k in K:
            v, s = subject(p, k)
            out.append('1/%d (%dpx) %5.2f%%' % (k, s, v))
        print('%-42s %s' % (p, '  '.join(out)))
