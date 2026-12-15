"""compare3: shipped, slope 0.70, and slope 0.70 + gated glow - one session, one frame, one sun, labelled.

    python3 tests/compare3.py      -> /downloads/compare-slope-candidates.png
"""
import os, sys
import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import nearfield as NF
import patchlib as P

NEND = ('n=normalize(n+vec3((n0-nx)*.16+(m0-mx)*.10,0.,(n0-nz)*.16+(m0-mz)*.10)*det*(1.+nearBoost*.9));')
SLOPE70 = NEND + '\n  n=normalize(mix(vec3(0.,1.,0.),n,0.700));'
REFL = 'vec3 refl=sky(r,rough)*mix(1.,.72,smoothstep(24.,7.,dist));'
BGATE = ('vec3 refl=(skyGrad(r)+(sky(r,rough)-skyGrad(r))'
         '*smoothstep(0.9848,0.9986,dot(normalize(r),sunDir)))'
         '*mix(1.,.72,smoothstep(24.,7.,dist));')
OUT = '/downloads/compare-slope-candidates.png'
LABELS = [('SHIPPED', 'high cut 13.8%   near comps 573   largest 186 px   meanL 0.2103'),
          ('SLOPE 0.70', 'high cut 3.6%   near comps 377   largest 926 px   meanL 0.1829'),
          ('0.70 + GATED GLOW', 'high cut 2.6%   near comps 372   largest 900 px   meanL 0.1800')]


def main():
    vert, b = NF.shader_builds()
    base = b[0][1]
    s70 = P.sub(base, NEND, SLOPE70, 'slope 0.70')
    s70b = P.sub(s70, REFL, BGATE, 'slope 0.70 + gated glow')
    builds = [('ship', base), ('s70', s70), ('s70b', s70b)]
    hashes = P.distinct(dict(builds), 'the three candidate builds')
    print('positive control: %d distinct (%s)' % (len(set(hashes.values())), ', '.join(hashes.values())))
    R = NF.render_session(vert, [(k, fa, None, None) for k, fa in builds])

    W = 250
    H = int(round(915 * W / 412.0))
    pad, head = 8, 44
    canvas = Image.new('RGB', (3 * W + 4 * pad, H + head + pad), (16, 16, 18))
    d = ImageDraw.Draw(canvas)
    for i, k in enumerate(['ship', 's70', 's70b']):
        img = (np.clip(R[k][:, :, :3], 0, 1) * 255).astype(np.uint8)
        im = Image.fromarray(img).resize((W, H), Image.LANCZOS)
        x = pad + i * (W + pad)
        canvas.paste(im, (x, head))
        d.text((x, 8), LABELS[i][0], fill=(255, 255, 255))
        d.text((x, 22), LABELS[i][1], fill=(190, 190, 190))
        d.text((x, 34), 'same frame, same sun, one session', fill=(120, 120, 120))
    canvas.save(OUT)
    print('wrote %s (%d x %d)' % (OUT, canvas.size[0], canvas.size[1]))


main()
