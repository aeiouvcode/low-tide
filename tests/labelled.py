"""labelled: candidate frame statistics tested against frames whose verdict is already known.

WHY. Flat share was retired for correlating the wrong way with texture, and the lesson is not "find a better
statistic" but "validate against something a person would recognise". This holds a small labelled set - each
frame with its verdict and WHO gave it - and asks of each candidate statistic only whether it separates the set.

THE SET, and the provenance of every label:
    night frames 06-08     STRONG     the reviewer, on the 1024 frames: "the strongest thing this project has produced"
    storm frames 02-04     WEAK       this lane's harsh-reader list: "two of the twelve frames have no subject"
    opening frame 00       APPROVED   the reviewer kept the placement after the right-margin change
    first light 09-10      APPROVED   no objection recorded across two review rounds

Note what the labels are worth: one is the reviewer's, one is this lane's own. A statistic that cannot even order
those two groups is not ready to be a gate; one that can has earned a place, not a proof.

    python3 tests/labelled.py /downloads/rev-pin
"""
import os, sys
import numpy as np
from PIL import Image

LABELS = {
    0: ('opening', 'approved'), 2: ('storm', 'weak'), 3: ('storm', 'weak'), 4: ('storm', 'weak'),
    6: ('night', 'strong'), 7: ('night', 'strong'), 8: ('night', 'strong'),
    9: ('first light', 'approved'), 10: ('first light', 'approved'),
}

def stats(path):
    x = np.asarray(Image.open(path).convert('L')).astype(np.float64)
    H, W = x.shape
    c = x[int(0.12 * H):, :int(0.93 * W)]
    med = float(np.median(c)) + 1e-9
    def box(a, k):
        pad = np.pad(a, k // 2, mode='edge')
        return np.lib.stride_tricks.sliding_window_view(pad, (k, k)).mean(axis=(2, 3))
    hp = c - box(c, 5)                       # fine structure
    bp = box(c, 15) - box(c, 61)             # band-pass: structure at the scale of a swell crest
    # row autocorrelation length: the lag where the normalised ACF of the de-meaned rows falls below 0.5
    r = c - c.mean(axis=1, keepdims=True)
    ac = np.mean([np.correlate(row, row, 'full')[len(row) - 1:] for row in r[::20]], axis=0)
    ac /= ac[0]
    lag = next((i for i in range(1, len(ac)) if ac[i] < 0.5), len(ac))
    return hp.std() / med, bp.std() / med, float(lag)

if __name__ == '__main__':
    root = sys.argv[1] if len(sys.argv) > 1 else '/downloads/rev-pin'
    rows = []
    for idx, (chapter, verdict) in sorted(LABELS.items()):
        p = os.path.join(root, '1024-%02d.png' % idx)
        if not os.path.exists(p):
            continue
        a, b, c = stats(p)
        rows.append((idx, chapter, verdict, a, b, c))
    print('frame  chapter       verdict    hp/median   band-pass   acf length')
    for r in rows:
        print('  %02d   %-12s %-9s %8.4f  %9.4f   %6d' % (r[0], r[1], r[2], r[3], r[4], r[5]))
    strong = [r for r in rows if r[2] == 'strong']
    weak = [r for r in rows if r[2] == 'weak']
    print()
    for k, name in ((3, 'hp/median'), (4, 'band-pass'), (5, 'acf length')):
        s = [r[k] for r in strong]; w = [r[k] for r in weak]
        ok = (min(s) > max(w)) if name != 'acf length' else (min(s) > max(w))
        print('  %-11s strong %s   weak %s   separates: %s'
              % (name, ['%.4f' % v for v in s] if k < 5 else s,
                 ['%.4f' % v for v in w] if k < 5 else w, 'YES' if ok else 'no'))
