"""heldset: the three held variants, each against the same shipped baseline, as separate labelled pairs.

THE SWEEP IS STOPPED. These are not arms to be judged by a bar; they are three separately inspectable variants for the
owner to look at, each paired with the identical shipped baseline, each labelled on the frame.

  held-1-hue.png              the reflection gradient tinted to the reference's own sky hue, at full weight
  held-2-weight.png           the reflection gradient's weight at 0.75, hue untouched
  held-3-level-estimate.png   the sky's gradient level at 0.96 - AN ESTIMATE, NOT A RESULT
  held-4-level-measured.png   the sky's gradient level at 0.85 - the MEASURED arm, which overshoots

THE 0.96 FRAME IS AN ESTIMATE AND IS LABELLED AS ONE. The measured arms are 1.00 (band 1 at 1.79 times the reference) and
0.85 (0.51 times, a 71.3 per cent fall), and the match lies between them near a 3 to 5 per cent cut - interpolated from
two points on a curve that is not linear in the input. It is included because a 15 per cent cut is a visible change and a
3 to 5 per cent one is not, so the owner can see both ends.

    python3 tests/heldset.py
"""
import base64, json, os, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cdp, capture, fogshare as F, patchlib as P, seaderive as SD

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
W, H = F.W, F.H
REFL = 'vec3 refl=sky(r,rough)*mix(1.,.72,smoothstep(24.,7.,dist));'
GRAD = '  return mix(zn,hz*glowAz,g);'
TINT = 3.881 / 16.648
OUTDIR = '/downloads'


def render_full(s, vert, fa):
    js = (F.JS.replace('__VERT__', json.dumps(vert)).replace('__FS__', json.dumps(fa))
            .replace('__RW__', str(W)).replace('__RH__', str(H)).replace('__R0__', '0')
            .replace("gl.uniform3f(L('sea'),1.,1.,0.);", "gl.uniform3f(L('sea'),1.472,0.6897,0.1222);"))
    b64 = s.evaluate('(function(){try{return (' + js + ')}catch(e){return "ERR "+(e&&e.message||e)}})()')
    if b64 is None or str(b64).startswith('ERR '):
        raise SystemExit('heldset: %s' % b64)
    return np.frombuffer(base64.b64decode(b64), dtype=np.uint8).reshape(H, W, 4)[::-1].astype(np.float32) / 255.0


def main():
    src = open(os.path.join(ROOT, 'shader.js')).read()
    vert = src.split('const vertex=`', 1)[1].split('`;', 1)[0]
    base = src.split('const fragment=`', 1)[1].split('`;', 1)[0]
    P.keep(base, REFL, 'the reflection')
    P.keep(base, GRAD, 'the sky gradient')
    hue = P.sub(base, REFL, 'vec3 refl=(skyGrad(r)*vec3(%.4f,1.,1.)+(sky(r,rough)-skyGrad(r)))'
                            '*mix(1.,.72,smoothstep(24.,7.,dist));' % TINT, 'hue tint')
    weight = P.sub(base, REFL, 'vec3 refl=(skyGrad(r)*0.750+(sky(r,rough)-skyGrad(r)))'
                               '*mix(1.,.72,smoothstep(24.,7.,dist));', 'weight 0.75')
    lvl_est = P.sub(base, GRAD, '  return mix(zn,hz*glowAz,g)*0.960;', 'level 0.96')
    lvl_meas = P.sub(base, GRAD, '  return mix(zn,hz*glowAz,g)*0.850;', 'level 0.85')
    variants = [('held-1-hue.png', 'SKY HUE', hue),
                ('held-2-weight.png', 'REFLECTION WEIGHT 0.75', weight),
                ('held-3-level-estimate.png', 'SKY LEVEL x0.96 (ESTIMATE, NOT A RESULT)', lvl_est),
                ('held-4-level-measured.png', 'SKY LEVEL x0.85 (MEASURED, OVERSHOOTS)', lvl_meas)]
    builds = {'ship': base}
    for f, lab, fa in variants:
        builds[lab] = fa
    print('POSITIVE CONTROL: %s' % ', '.join('%s %s' % (k, h) for k, h in P.distinct(builds).items()))

    def go(s):
        s.goto('file://' + os.path.join(ROOT, 'index.html'), 2.6)
        s.evaluate(capture.STRIP_JS % {'CELL': capture.CELL, 'NCELL': capture.NCELL,
                                       'BITS': json.dumps([0] * capture.NCELL)})
        return {k: render_full(s, vert, v) for k, v in builds.items()}

    R = cdp.with_session(W, H, 3, go)
    font = None
    for path in ('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf',
                 '/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf'):
        if os.path.exists(path):
            font = ImageFont.truetype(path, 34)
            break
    scale, strip = 2, 58
    for fname, lab, _ in variants:
        out = Image.new('RGB', (W * 2 * scale + 12, H * scale + strip), (18, 18, 20))
        for i, k in enumerate(('ship', lab)):
            im = Image.fromarray((np.clip(R[k][:, :, :3], 0, 1) * 255).astype(np.uint8))
            out.paste(im.resize((W * scale, H * scale), Image.LANCZOS), (i * (W * scale + 12), strip))
        d = ImageDraw.Draw(out)
        for x, t in ((10, 'SHIPPED BASELINE'), (W * scale + 22, lab)):
            if font is not None:
                d.text((x, 12), t, fill=(240, 240, 240), font=font)
            else:
                d.text((x, 12), t, fill=(240, 240, 240))
        out.save(os.path.join(OUTDIR, fname))
        print('  written %s/%s' % (OUTDIR, fname))
    return 0


if __name__ == '__main__':
    sys.exit(main())
