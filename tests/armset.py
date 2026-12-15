"""armset: the sheet arm as a labelled pair, in the same form as the four held variants.

He will look at this one rather than read a score, so it is rendered at the same size, with the same two labels in the same
places, as held-1 to held-4: SHIPPED BASELINE on the left, the arm on the right, 2x, no numbers burned in - the numbers
travel in the message and in tests/near-sheet.txt, where they scale to any screen.

THE ARM: `col=mix(body,refl,fres)` gains `*mix(1.,.30,smoothstep(22.,14.,dist))`. A 70 per cent cut to the near field's
body and reflection, ramping to nothing by 22 m, which is above the shared band's measured 12.0 to 16.9 m and below the far
band's measured 23.3 m - so the far band does not move at all, which is measured rather than argued. The specular term is
untouched, so the flecks stay where they are.

    python3 tests/armset.py
"""
import base64, json, os, sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cdp, capture, fogshare as F, patchlib as P

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
W, H = F.W, F.H
COL = 'col=mix(body,refl,fres);'
ARM = ('col=mix(body,refl,fres)*mix(1.,.30,smoothstep(22.,14.,dist));', 'SHEET ARM 0.30 UNDER 22 m')
OUT = '/downloads/held-5-sheet-arm.png'


def render_full(s, vert, fa):
    js = (F.JS.replace('__VERT__', json.dumps(vert)).replace('__FS__', json.dumps(fa))
            .replace('__RW__', str(W)).replace('__RH__', str(H)).replace('__R0__', '0')
            .replace("gl.uniform3f(L('sea'),1.,1.,0.);", "gl.uniform3f(L('sea'),1.472,0.6897,0.1222);"))
    b64 = s.evaluate('(function(){try{return (' + js + ')}catch(e){return "ERR "+(e&&e.message||e)}})()')
    if b64 is None or str(b64).startswith('ERR '):
        raise SystemExit('armset: %s' % b64)
    return np.frombuffer(base64.b64decode(b64), dtype=np.uint8).reshape(H, W, 4)[::-1].astype(np.float32) / 255.0


def main():
    src = open(os.path.join(ROOT, 'shader.js')).read()
    vert = src.split('const vertex=`', 1)[1].split('`;', 1)[0]
    base = src.split('const fragment=`', 1)[1].split('`;', 1)[0]
    P.keep(base, COL, 'the body/reflection mix')
    arm = P.sub(base, COL, ARM[0], ARM[1])
    hashes = P.distinct({'ship': base, 'arm': arm}, 'the pair')
    print('POSITIVE CONTROL: %s' % ', '.join('%s %s' % (k, h) for k, h in hashes.items()))

    def go(s):
        s.goto('file://' + os.path.join(ROOT, 'index.html'), 2.6)
        s.evaluate(capture.STRIP_JS % {'CELL': capture.CELL, 'NCELL': capture.NCELL,
                                       'BITS': json.dumps([0] * capture.NCELL)})
        return {k: render_full(s, vert, v) for k, v in (('ship', base), ('arm', arm))}

    R = cdp.with_session(W, H, 3, go)
    font = ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf', 34)
    scale, strip = 2, 58
    out = Image.new('RGB', (W * 2 * scale + 12, H * scale + strip), (18, 18, 20))
    for i, (k, lab) in enumerate((('ship', 'SHIPPED BASELINE'), ('arm', ARM[1]))):
        im = Image.fromarray((np.clip(R[k][:, :, :3], 0, 1) * 255).astype(np.uint8))
        out.paste(im.resize((W * scale, H * scale), Image.LANCZOS), (i * (W * scale + 12), strip))
    d = ImageDraw.Draw(out)
    for x, t in ((10, 'SHIPPED BASELINE'), (W * scale + 22, ARM[1])):
        d.text((x, 12), t, font=font, fill=(240, 240, 240))
    out.save(OUT)
    print('written %s %s' % (OUT, out.size))
    return 0


if __name__ == '__main__':
    sys.exit(main())
