"""compare4: shipped, slope 0.70, slope 0.70 + sky 0.85, and the photograph - one session, labels measured.

Every number on every label is computed from the frames in THIS session. Nothing is typed by hand.
    python3 tests/compare4.py  -> /downloads/compare-candidates-2026-12-16.png
"""
import os, sys
import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import nearfield as NF
import patchlib as P
import widthcut as WC

NEND = ('n=normalize(n+vec3((n0-nx)*.16+(m0-mx)*.10,0.,(n0-nz)*.16+(m0-mz)*.10)*det*(1.+nearBoost*.9));')
GRAD = '  return mix(zn,hz*glowAz,g);'
OUT = '/downloads/compare-candidates-2026-12-16.png'
TITLES = ['SHIPPED', 'SLOPE 0.70', 'SLOPE 0.70 + SKY 0.85', 'PHOTOGRAPH']


def main():
    vert, b = NF.shader_builds()
    base = b[0][1]
    s70 = P.sub(base, NEND, NEND + '\n  n=normalize(mix(vec3(0.,1.,0.),n,0.700));', 'slope 0.70')
    s70l = P.sub(s70, GRAD, '  return mix(zn,hz*glowAz,g)*0.85;', 'level 0.85')
    builds = [('ship', base), ('s70', s70), ('s70l85', s70l)]
    hashes = P.distinct(dict(builds), 'the three builds')
    print('positive control: %d distinct (%s)' % (len(set(hashes.values())), ', '.join(hashes.values())))
    R = NF.render_session(vert, [(k, fa, None, None) for k, fa in builds])
    hz = NF.row_at(0.0)

    imgs, labels = [], []
    for k in ('ship', 's70', 's70l85'):
        rgb = R[k][:, :, :3]
        L = NF.lum(rgb)
        hi = WC.mass_interval(L, int(round(hz + 0.75 * (WC.WATER_END - hz))), 0.50)
        st = NF.stats(L, 700, 907, 0.25)
        labels.append('high cut %.1f%%  comps %d  largest %.0f px' % (100 * hi['w'], st['n'], st['mx']))
        imgs.append(rgb)
    ref = NF.reference_linear()
    Lr = NF.lum(ref)
    hir = WC.mass_interval(Lr, int(round(hz + 0.75 * (WC.WATER_END - hz))), 0.50)
    str_ = NF.stats(Lr, 700, 907, 0.25)
    labels.append('high cut %.1f%%  comps %d  largest %.0f px' % (100 * hir['w'] if hir else float('nan'),
                                                                  str_['n'], str_['mx']))
    imgs.append(np.nan_to_num(ref, nan=0.0))

    W, pad, head = 320, 6, 40
    H = int(round(915 * W / 412.0))
    canvas = Image.new('RGB', (2 * W + 3 * pad, 2 * (H + head) + 3 * pad), (16, 16, 18))
    d = ImageDraw.Draw(canvas)
    for i, (im, t, lb) in enumerate(zip(imgs, TITLES, labels)):
        col, row = i % 2, i // 2
        x = pad + col * (W + pad)
        y = pad + row * (H + head + pad)
        arr = (np.clip(im, 0, 1) * 255).astype(np.uint8)
        canvas.paste(Image.fromarray(arr).resize((W, H), Image.LANCZOS), (x, y + head))
        d.text((x, y + 2), t, fill=(255, 255, 255))
        d.text((x, y + 15), lb, fill=(200, 200, 200))
        d.text((x, y + 28), 'same frame, same sun, one session', fill=(110, 110, 110))
    canvas.save(OUT)
    print('wrote %s (%d x %d)' % (OUT, canvas.size[0], canvas.size[1]))


main()
