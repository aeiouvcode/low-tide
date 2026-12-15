"""encode_pair: the shipped frame as the untagged buffer displayed it, and as it displays with the output encode."""
import base64, json, os, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cdp, capture, fogshare as F, patchlib as P

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
W, H = F.W, F.H
NEW_OUT = '  frag=vec4(ce,1.);'
OLD_OUT = '  frag=vec4(col+gr,1.);'
OUT = '/downloads/pair-encode-2026-12-15.png'


def render_full(s, vert, fa):
    js = (F.JS.replace('__VERT__', json.dumps(vert)).replace('__FS__', json.dumps(fa))
            .replace('__RW__', str(W)).replace('__RH__', str(H)).replace('__R0__', '0')
            .replace("gl.uniform3f(L('sea'),1.,1.,0.);", "gl.uniform3f(L('sea'),1.472,0.6897,0.1222);"))
    b64 = s.evaluate('(function(){try{return (' + js + ')}catch(e){return "ERR "+(e&&e.message||e)}})()')
    if b64 is None or str(b64).startswith('ERR '):
        raise SystemExit('encode_pair: %s' % b64)
    return np.frombuffer(base64.b64decode(b64), dtype=np.uint8).reshape(H, W, 4)[::-1].astype(np.float32) / 255.0


def main():
    src = open(os.path.join(ROOT, 'shader.js')).read()
    vert = src.split('const vertex=`', 1)[1].split('`;', 1)[0]
    base = src.split('const fragment=`', 1)[1].split('`;', 1)[0]
    P.keep(base, NEW_OUT, 'the encoded output')
    # the pre-encode build writes the tone map straight out, as the untagged buffer used to display it
    builds = {'old': P.sub(base, NEW_OUT, OLD_OUT, 'pre-encode output'), 'new': base}
    print('POSITIVE CONTROL: %s' % ', '.join('%s %s' % (k, h) for k, h in P.distinct(builds).items()))

    def go(s):
        s.goto('file://' + os.path.join(ROOT, 'index.html'), 2.6)
        s.evaluate(capture.STRIP_JS % {'CELL': capture.CELL, 'NCELL': capture.NCELL,
                                       'BITS': json.dumps([0] * capture.NCELL)})
        return {k: render_full(s, vert, v) for k, v in builds.items()}

    R = cdp.with_session(W, H, 3, go)
    scale, strip = 2, 58
    out = Image.new('RGB', (W * 2 * scale + 12, H * scale + strip), (18, 18, 20))
    for i, k in enumerate(('old', 'new')):
        im = Image.fromarray((np.clip(R[k][:, :, :3], 0, 1) * 255).astype(np.uint8))
        out.paste(im.resize((W * scale, H * scale), Image.LANCZOS), (i * (W * scale + 12), strip))
    d = ImageDraw.Draw(out)
    font = None
    for path in ('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf',
                 '/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf'):
        if os.path.exists(path):
            font = ImageFont.truetype(path, 34)
            break
    for x, t in ((10, 'NO OUTPUT ENCODE (what shipped)'), (W * scale + 22, 'OUTPUT ENCODE ADDED')):
        if font is not None:
            d.text((x, 12), t, fill=(240, 240, 240), font=font)
        else:
            d.text((x, 12), t, fill=(240, 240, 240))
    out.save(OUT)
    print('PAIR WRITTEN: %s' % OUT)
    return 0


if __name__ == '__main__':
    sys.exit(main())
