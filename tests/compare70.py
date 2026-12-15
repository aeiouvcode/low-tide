"""compare70: shipped (slope 1.00) against slope 0.70, same frame, same sun, one session, labelled.

WHY THIS PIECE. The sweep says 0.70 is the knee: it takes the high cut 13.8 -> 3.6 per cent and the near
sheets 573 -> 377 components for 13 per cent of the near water's luminance, and everything past it costs
luminance about twice as fast as it buys structure. What the numbers cannot say is whether the low cut
getting brighter while the mid-field dims is a defect or what a real sea does at low sun. That is an eye
question and this is the frame it is asked on.

    python3 tests/compare70.py      -> /downloads/compare-slope-070.png
"""
import os, sys
import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import nearfield as NF
import patchlib as P

NEND = ('n=normalize(n+vec3((n0-nx)*.16+(m0-mx)*.10,0.,(n0-nz)*.16+(m0-mz)*.10)*det*(1.+nearBoost*.9));')
OUT = '/downloads/compare-slope-070.png'
LABELS = [('SHIPPED  slope 1.00', 'high cut 13.8%   near comps 573   >20px 25   largest 6585 px   meanL near 0.2103'),
          ('SLOPE 0.70', 'high cut  3.6%   near comps 377   >20px 25   largest  926 px   meanL near 0.1829')]


def main():
    vert, b = NF.shader_builds()
    base = b[0][1]
    k70 = P.sub(base, NEND, NEND + '\n  n=normalize(mix(vec3(0.,1.,0.),n,0.700));', 'slope 0.70')
    builds = [('ship', base), ('s70', k70)]
    hashes = P.distinct(dict(builds), 'shipped and slope 0.70')
    print('positive control: %d distinct shaders (%s)' % (len(set(hashes.values())), ', '.join(hashes.values())))
    R = NF.render_session(vert, [(k, fa, None, None) for k, fa in builds])

    W, H = 412, 915
    pad, head = 8, 46
    canvas = Image.new('RGB', (2 * W + 3 * pad, H + head + pad), (16, 16, 18))
    d = ImageDraw.Draw(canvas)
    for i, (k, label, nums) in enumerate(zip(['ship', 's70'], [l for l, _ in LABELS], [n for _, n in LABELS])):
        img = (np.clip(R[k][:, :, :3], 0, 1) * 255).astype(np.uint8)
        x = pad + i * (W + pad)
        canvas.paste(Image.fromarray(img), (x, head))
        d.text((x, 8), label, fill=(255, 255, 255))
        d.text((x, 22), nums, fill=(190, 190, 190))
        d.text((x, 36), 'same frame, same sun, one session', fill=(120, 120, 120))
    canvas.save(OUT)
    print('wrote %s (%d x %d)' % (OUT, canvas.size[0], canvas.size[1]))


main()
