"""brightwidth: how wide is the bright region, and what colour is the water where it is not bright.

WHY THESE TWO BEFORE ANY RENDER. The frame comparison says our builds are a broad warm field with sparkle across much
of the width while the reference is a cool, finely rippled sea with one narrow vertical sun path. If that is so, the
glitter lobe is too broad and the water is carrying too much sun colour, and both are upstream of every texture
question: no spectral work touches a lobe width or a hue. So these are measured first, on frames that already exist.

WHAT IS MEASURED, identically on both images, over the water region only (ours rows 400 to 907, the reference rows
1257 to 2663):
  bright      a pixel above 0.25 in LINEAR luminance - the lane's existing absolute threshold, not a per-image k-share,
              so the two images are measured against the same number
  width       the central interval of the bright pixels' columns holding 80 per cent of them (and 50 per cent), as a
              fraction of the frame width AND in degrees, because the two frames have different horizontal fields and
              a fraction of width is not comparable between them
  warmth      over the NOT-bright water only: the mean ratio of linear red to linear blue, and the fraction of those
              pixels whose red exceeds their blue

    python3 tests/brightwidth.py
"""
import glob
import numpy as np
from PIL import Image

OUR_ROWS = (400, 907)
REF_ROWS = (1257, 2663)
OUR_DPP = 0.07827
REF_DPP = 0.01454
THR = 0.25


def rgb(p):
    a = np.asarray(Image.open(p).convert('RGB'), dtype=np.float64) / 255.0
    return np.where(a <= 0.04045, a / 12.92, ((a + 0.055) / 1.055) ** 2.4)


def stats(lin, rows, dpp, tag):
    r = lin[rows[0]:rows[1]]
    L = 0.2126 * r[..., 0] + 0.7152 * r[..., 1] + 0.0722 * r[..., 2]
    b = L > THR
    H, W = L.shape
    out = {'tag': tag, 'W': W, 'bright_share': float(b.mean()), 'n': int(b.sum())}
    if b.sum() > 100:
        cols = np.repeat(np.arange(W), b.sum(axis=0))
        q10, q50a, q90 = np.percentile(cols, [10, 50, 90])
        q25, q75 = np.percentile(cols, [25, 75])
        out['w80'] = (q90 - q10) / W
        out['w50'] = (q75 - q25) / W
        out['w80_deg'] = (q90 - q10) * dpp
        out['w50_deg'] = (q75 - q25) * dpp
        out['centre'] = float(q50a) / W
    else:
        for k in ('w80', 'w50', 'w80_deg', 'w50_deg', 'centre'):
            out[k] = float('nan')
    nb = ~b
    R = float(r[..., 0][nb].mean()); G = float(r[..., 1][nb].mean()); B = float(r[..., 2][nb].mean())
    out['rb'] = R / B
    out['warm_frac'] = float((r[..., 0][nb] > r[..., 2][nb]).mean())
    out['rgb'] = (R, G, B)
    return out


def main():
    ref = rgb('/downloads/ref-original.jpg')
    rs = stats(ref, REF_ROWS, REF_DPP, 'reference')
    frames = sorted(glob.glob('/tmp/cap-fbmD/f-*.png'))
    acc = [stats(rgb(f), OUR_ROWS, OUR_DPP, 'ours') for f in frames]
    os_ = {k: float(np.mean([a[k] for a in acc])) for k in acc[0] if isinstance(acc[0][k], float)}
    os_['tag'] = 'ours'; os_['W'] = acc[0]['W']
    os_['rgb'] = tuple(float(np.mean([a['rgb'][i] for a in acc])) for i in range(3))

    print('BRIGHT REGION, threshold 0.25 linear on both images')
    print('  %-10s bright share  width holding 80%% (deg)   width holding 50%% (deg)   centre' % 'image')
    for s in (os_, rs):
        print('  %-10s   %6.4f       %5.2f of width %6.1f      %5.2f of width %6.1f      %.2f'
              % (s['tag'], s['bright_share'], s['w80'], s['w80_deg'], s['w50'], s['w50_deg'], s['centre']))
    print('  the two frames have different horizontal fields: ours %.1f deg, the reference %.1f deg'
          % (os_['W'] * OUR_DPP, rs['W'] * REF_DPP))
    print('\nWARMTH, over the NOT-bright water only')
    print('  %-10s  mean R/B   fraction with R>B   mean linear R,G,B' % 'image')
    for s in (os_, rs):
        print('  %-10s   %6.3f        %6.3f          %.4f %.4f %.4f'
              % (s['tag'], s['rb'], s['warm_frac'], s['rgb'][0], s['rgb'][1], s['rgb'][2]))
    return 0


if __name__ == '__main__':
    main()
