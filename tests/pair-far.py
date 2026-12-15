"""pair-far: the shipped frame against the best measured far-field build, full frame, for the eye.

Left: the shipped sea and sky. Right: reflection weight 0.70 with the body at 0.45 - bands 1 and 2 inside 1.3 times the
reference's bright share AND inside 0.95 to 1.23 on the level, the first build in this lane to hold both at once.
Nothing here is shipped; this is the artifact the look change is judged on.

    python3 tests/pair-far.py
"""
import base64, json, os, sys
import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cdp, capture, fogshare as F, patchlib as P, seaderive as SD

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
W, H = F.W, F.H
FRES = 'float fres=.02+.98*pow(1.-max(dot(-rd,n),0.),5.);'
BODY = 'vec3 body=mix(deep,shallow,clamp(crest*.8,0.,1.))*0.16;'
OUT = '/downloads/pair-far-2026-12-15.png'


def render_full(s, vert, fa):
    """the whole frame, rows 0 to 915, so the sky and the sun are in the picture."""
    js = (F.JS.replace('__VERT__', json.dumps(vert)).replace('__FS__', json.dumps(fa))
            .replace('__RW__', str(W)).replace('__RH__', str(H)).replace('__R0__', '0')
            .replace("gl.uniform3f(L('sea'),1.,1.,0.);",
                     "gl.uniform3f(L('sea'),1.472,0.6897,0.1222);"))
    b64 = s.evaluate('(function(){try{return (' + js + ')}catch(e){return "ERR "+(e&&e.message||e)}})()')
    if b64 is None or str(b64).startswith('ERR '):
        raise SystemExit('pair-far: the probe did not run: %s' % b64)
    return np.frombuffer(base64.b64decode(b64), dtype=np.uint8).reshape(H, W, 4)[::-1].astype(np.float32) / 255.0


def main():
    src = open(os.path.join(ROOT, 'shader.js')).read()
    vert = src.split('const vertex=`', 1)[1].split('`;', 1)[0]
    base = src.split('const fragment=`', 1)[1].split('`;', 1)[0]
    f70 = P.sub(base, FRES, 'float fres=(.02+.98*pow(1.-max(dot(-rd,n),0.),5.))*0.700;', 'fres 0.70')
    best = P.sub(f70, BODY, BODY.replace('*0.16;', '*0.45;'), 'body 0.45')
    builds = {'ship': base, 'best': best}
    print('POSITIVE CONTROL: %s' % ', '.join('%s %s' % (k, h) for k, h in P.distinct(builds).items()))

    def go(s):
        s.goto('file://' + os.path.join(ROOT, 'index.html'), 2.6)
        s.evaluate(capture.STRIP_JS % {'CELL': capture.CELL, 'NCELL': capture.NCELL,
                                       'BITS': json.dumps([0] * capture.NCELL)})
        return {k: render_full(s, vert, v) for k, v in builds.items()}

    R = cdp.with_session(W, H, 3, go)
    scale, strip = 2, 92
    out = Image.new('RGB', (W * 2 * scale + 12, H * scale + strip), (18, 18, 20))
    for i, k in enumerate(('ship', 'best')):
        im = Image.fromarray((np.clip(R[k][:, :, :3], 0, 1) * 255).astype(np.uint8))
        out.paste(im.resize((W * scale, H * scale), Image.LANCZOS), (i * (W * scale + 12), strip))
    d = ImageDraw.Draw(out)
    d.text((8, 8), 'SHIPPED SEA AND SKY', fill=(235, 235, 235))
    d.text((W * scale + 20, 8), 'REFLECTION x0.70, BODY x0.45 - best measured build', fill=(235, 235, 235))
    d.text((8, 26), 'band 1: 1.8x share / 1.41x level', fill=(175, 175, 175))
    d.text((W * scale + 20, 26), 'band 1: 1.3x share / 1.23x level', fill=(175, 175, 175))
    d.text((8, 40), 'band 2: 1.7x / 1.17    band 3: 1.8x / 0.65', fill=(175, 175, 175))
    d.text((W * scale + 20, 40), 'band 2: 0.9x / 0.95    band 3: 1.6x / 0.63', fill=(175, 175, 175))
    d.text((8, 54), 'band 4: 5.4x / 0.77', fill=(175, 175, 175))
    d.text((W * scale + 20, 54), 'band 4: 4.6x / 0.78 - untouched by this build', fill=(175, 175, 175))
    d.text((8, 72), 'THE SKY IS UNCHANGED IN BOTH PANELS - every difference is in the water.  The glitter goes from a '
           'continuous warm sheen to discrete specks and the horizon reads crisper; neither is in the numbers above.',
           fill=(150, 150, 150))
    out.save(OUT)
    print('PAIR WRITTEN: %s (%dx%d)' % (OUT, out.size[0], out.size[1]))
    return 0


if __name__ == '__main__':
    sys.exit(main())
