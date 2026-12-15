"""compare5: shipped, sky level 0.70, slope 0.70 + sky 0.85, and the photograph - every label measured.

Equal-brightness cut numbers are computed HERE by scaling each build to shipped's near mean, because the
raw numbers are mostly the dimming (tests/structure.txt, tests/level70.txt).
    python3 tests/compare5.py -> /downloads/compare-darker-2026-12-16.png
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
NEAR = (700, 907)
OUT = '/downloads/compare-darker-2026-12-16.png'
TITLES = ['SHIPPED', 'SKY 0.70  (darker, no shader change)', 'SLOPE 0.70 + SKY 0.85', 'PHOTOGRAPH  (context)']


def main():
    vert, b = NF.shader_builds()
    base = b[0][1]
    l70 = P.sub(base, GRAD, '  return mix(zn,hz*glowAz,g)*0.70;', 'level 0.70')
    s70 = P.sub(base, NEND, NEND + '\n  n=normalize(mix(vec3(0.,1.,0.),n,0.700));', 'slope 0.70')
    pair = P.sub(s70, GRAD, '  return mix(zn,hz*glowAz,g)*0.85;', 'level 0.85')
    builds = [('ship', base), ('l70', l70), ('pair', pair)]
    hashes = P.distinct(dict(builds), 'the three builds')
    print('positive control: %d distinct (%s)' % (len(set(hashes.values())), ', '.join(hashes.values())))
    hz = NF.row_at(0.0)
    r15 = int(round(hz + 0.15 * (WC.WATER_END - hz)))
    r75 = int(round(hz + 0.75 * (WC.WATER_END - hz)))
    R = NF.render_session(vert, [(k, fa, None, None) for k, fa in builds])
    L = {k: NF.lum(R[k][:, :, :3]) for k, _ in builds}
    ms = float(np.nanmean(L['ship'][NEAR[0]:NEAR[1]]))

    labels, imgs = [], []
    for k in ('ship', 'l70', 'pair'):
        m = float(np.nanmean(L[k][NEAR[0]:NEAR[1]]))
        gain = ms / m
        a = WC.mass_interval(L[k] * gain, r15, 0.50)
        c = WC.mass_interval(L[k] * gain, r75, 0.50)
        labels.append('near meanL %.4f (%+.0f%%)  equal-brightness cuts %.1f%% / %.1f%%'
                      % (m, 100 * (m / ms - 1), 100 * a['w'], 100 * c['w']))
        imgs.append(R[k][:, :, :3])
    ref = np.nan_to_num(NF.reference_linear(), nan=0.0)
    labels.append('the reference the verdict used - context, not a target')
    imgs.append(ref)

    W, pad, head = 330, 6, 40
    H = int(round(915 * W / 412.0))
    canvas = Image.new('RGB', (2 * W + 3 * pad, 2 * (H + head) + 3 * pad), (16, 16, 18))
    d = ImageDraw.Draw(canvas)
    for i, (im, t, lb) in enumerate(zip(imgs, TITLES, labels)):
        col, row = i % 2, i // 2
        x = pad + col * (W + pad)
        y = pad + row * (H + head + pad)
        canvas.paste(Image.fromarray((np.clip(im, 0, 1) * 255).astype(np.uint8)).resize((W, H), Image.LANCZOS), (x, y + head))
        d.text((x, y + 2), t, fill=(255, 255, 255))
        d.text((x, y + 16), lb, fill=(200, 200, 200))
        d.text((x, y + 29), 'same frame, same sun, one session', fill=(110, 110, 110))
    canvas.save(OUT)
    print('wrote %s (%d x %d)' % (OUT, canvas.size[0], canvas.size[1]))
    for t, lb in zip(TITLES, labels):
        print('  %-40s %s' % (t, lb))


main()
