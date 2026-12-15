"""compare6: ONE AXIS - shipped, sky 0.70, sky 0.45 - with the photograph as the far end of that axis.

Every number on every label is measured in this session. The equal-brightness cut numbers are shown for
0.70 only, as a footnote, and 0.45 is marked not measured at equal brightness rather than implied.
    python3 tests/compare6.py -> /downloads/compare-sky-axis-2026-12-16.png
"""
import os, sys
import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import nearfield as NF
import patchlib as P
import widthcut as WC

GRAD = '  return mix(zn,hz*glowAz,g);'
NEAR = (700, 907)
OUT = '/downloads/compare-sky-axis-2026-12-16.png'
TITLES = ['SHIPPED  sky 1.00', 'SKY 0.70', 'SKY 0.45', 'PHOTOGRAPH  (context)']


def main():
    vert, b = NF.shader_builds()
    base = b[0][1]
    l70 = P.sub(base, GRAD, '  return mix(zn,hz*glowAz,g)*0.70;', 'level 0.70')
    l45 = P.sub(base, GRAD, '  return mix(zn,hz*glowAz,g)*0.45;', 'level 0.45')
    builds = [('ship', base), ('l70', l70), ('l45', l45)]
    hashes = P.distinct(dict(builds), 'the three sky levels')
    print('positive control: %d distinct (%s)' % (len(set(hashes.values())), ', '.join(hashes.values())))
    hz = NF.row_at(0.0)
    r15 = int(round(hz + 0.15 * (WC.WATER_END - hz)))
    r75 = int(round(hz + 0.75 * (WC.WATER_END - hz)))
    R = NF.render_session(vert, [(k, fa, None, None) for k, fa in builds])
    L = {k: NF.lum(R[k][:, :, :3]) for k, _ in builds}
    ms = float(np.nanmean(L['ship'][NEAR[0]:NEAR[1]]))

    labels, imgs = [], []
    for k in ('ship', 'l70', 'l45'):
        m = float(np.nanmean(L[k][NEAR[0]:NEAR[1]]))
        sky = float(np.nanmean(L[k][NF.row_at(-10.0):NF.row_at(-2.0), :]))
        lb = 'meanL %.4f (%+.0f%%)  sky %.4f' % (m, 100 * (m / ms - 1), sky)
        if k == 'l70':
            a = WC.mass_interval(L[k] * (ms / m), r15, 0.50)
            c = WC.mass_interval(L[k] * (ms / m), r75, 0.50)
            lb += '\nEQ-BRIGHT CUTS %.1f%% / %.1f%%' % (100 * a['w'], 100 * c['w'])
        if k == 'l45':
            lb += '\nEQ-BRIGHT CUTS NOT MEASURED'
        labels.append(lb)
        imgs.append(R[k][:, :, :3])
    ref = np.nan_to_num(NF.reference_linear(), nan=0.0)   # rows the photo does not reach stay black
    labels.append('sky peak 0.2761\nour 0.45 level sits near it\nblack = outside its frame')
    imgs.append(ref)

    W, pad, head = 330, 6, 44
    H = int(round(915 * W / 412.0))
    canvas = Image.new('RGB', (2 * W + 3 * pad, 2 * (H + head) + 3 * pad), (16, 16, 18))
    d = ImageDraw.Draw(canvas)
    for i, (im, t, lb) in enumerate(zip(imgs, TITLES, labels)):
        col, row = i % 2, i // 2
        x = pad + col * (W + pad)
        y = pad + row * (H + head + pad)
        canvas.paste(Image.fromarray((np.clip(im, 0, 1) * 255).astype(np.uint8)).resize((W, H), Image.LANCZOS), (x, y + head))
        d.text((x, y + 2), t, fill=(255, 255, 255))
        for j, line in enumerate(lb.split('\n')):
            d.text((x, y + 15 + 13 * j), line, fill=(205, 205, 205))
    canvas.save(OUT)
    print('wrote %s (%d x %d)' % (OUT, canvas.size[0], canvas.size[1]))
    for t, lb in zip(TITLES, labels):
        print('  %-34s %s' % (t, lb))


main()
