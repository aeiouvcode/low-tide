"""slopesplit: the facet slope spread per band, split into swell and detail, against the bright core's width.

WHY. The specular-exponent arm established that the bright region's angular extent is set by the FACET SLOPE
DISTRIBUTION and not by the exponent: four times the exponent cut the bright population in half and left the core at
5.09 degrees from 5.64. And this lane already has one number that fits: a tilt sigma of 5.96 degrees in band 1 against
a core half-width of 5.64. So the width is a slope problem.

BUT THE LANE HAS JUST MEASURED THAT OUR TEXTURE IS 1.1 TO 3.0 TIMES FINER THAN THE REFERENCE'S IN f50, which pulls the
other way: a finer texture with a larger normal spread means the spread is NOT coming from the fine detail. So the
sigma is measured twice - from the full normal field and with the detail octaves suppressed - and if it barely moves
the swell is the whole story, while if it collapses the detail is carrying it. That split decides which change to make.

HOW. The shader is compiled with a diagnostic fragment that writes the surface normal into the frame instead of the
colour, once as shipped and once with `det` forced to zero so waveN's detail block is skipped. Tilt is
acos(n.y) in degrees, taken over each band's pixels. The bright core per band is the horizontal interval holding half
of that band's bright pixels, at the same 0.25 linear threshold, on the shipped colour render and on the reference at
matched resolution.

    python3 tests/slopesplit.py
"""
import base64, json, math, os, sys
import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cdp, capture, fogshare as F

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
W, H, R0 = F.W, F.H, F.R0
SEA = (1.472, 0.6897, 0.1222)
OUR_DPP = 0.07827
REF_FPX, REF_HZ, REF_DPP = 3941.5, 1257, 0.01454
BANDS = [(0.51, 4.50), (4.50, 8.36), (8.36, 12.22), (12.22, 15.97), (15.97, 19.59)]
EDGES = [400] + [400 + int(round((907 - 400) * i / 10.0)) for i in range(1, 11)]


def run(s, vert, fa, normals):
    js = (F.JS.replace('__VERT__', json.dumps(vert)).replace('__FS__', json.dumps(fa))
            .replace('__RW__', str(W)).replace('__RH__', str(H)).replace('__R0__', str(R0))
            .replace("gl.uniform3f(L('sea'),1.,1.,0.);", "gl.uniform3f(L('sea'),%s,%s,%s);" % SEA))
    b64 = s.evaluate('(function(){try{return (' + js + ')}catch(e){return "ERR "+(e&&e.message||e)}})()')
    if b64 is None or str(b64).startswith('ERR '):
        raise SystemExit('slopesplit: the probe did not run: %s' % b64)
    a = np.frombuffer(base64.b64decode(b64), dtype=np.uint8).reshape(H - R0, W, 4)[::-1].astype(np.float32) / 255.0
    return a


def main():
    src = open(os.path.join(ROOT, 'shader.js')).read()
    vert = src.split('const vertex=`', 1)[1].split('`;', 1)[0]
    base = src.split('const fragment=`', 1)[1].split('`;', 1)[0]

    def normalised(fa):
        f = fa.replace('vec3 col;vec3 hit;', 'vec3 col;vec3 hit;vec3 gn=vec3(0.,1.,0.);')
        f = f.replace('vec3 n=waveN(hit.xz,.35);', 'vec3 n=waveN(hit.xz,.35);gn=n;')
        f = f.replace('frag=vec4(col+gr,1.);', 'frag=vec4(gn*0.5+0.5,1.);')
        return f

    def no_detail(fa):
        return fa.replace('float det=smoothstep(150.,30.,d);', 'float det=0.;')

    builds = {'full': normalised(base), 'nodetail': normalised(no_detail(base))}

    def go(s):
        s.goto('file://' + os.path.join(ROOT, 'index.html'), 2.6)
        s.evaluate(capture.STRIP_JS % {'CELL': capture.CELL, 'NCELL': capture.NCELL,
                                       'BITS': json.dumps([0] * capture.NCELL)})
        out = {k: run(s, vert, v, True) for k, v in builds.items()}
        out['colour'] = run(s, vert, base, False)
        return out

    R = cdp.with_session(W, H, 3, go)

    def tilt(a):
        n = a[:, :, :3] * 2.0 - 1.0
        ny = np.clip(n[:, :, 2], -1, 1)
        return np.degrees(np.arccos(np.abs(ny)))

    def core50(L):
        b = L > 0.25
        if b.sum() < 50:
            return float('nan')
        cols = np.repeat(np.arange(L.shape[1]), b.sum(axis=0))
        q25, q75 = np.percentile(cols, [25, 75])
        return (q75 - q25) * OUR_DPP

    col = R['colour']
    c = np.where(col[:, :, :3] <= 0.04045, col[:, :, :3] / 12.92, ((col[:, :, :3] + 0.055) / 1.055) ** 2.4)
    Lc = 0.2126 * c[:, :, 0] + 0.7152 * c[:, :, 1] + 0.0722 * c[:, :, 2]

    ref = np.asarray(Image.open('/downloads/ref-original.jpg').convert('RGB'), dtype=np.float64) / 255.0
    half = int(round(32.2 / REF_DPP / 2))
    c0, c1 = ref.shape[1] // 2 - half, ref.shape[1] // 2 + half
    rc = np.where(ref <= 0.04045, ref / 12.92, ((ref + 0.055) / 1.055) ** 2.4)
    Lref = 0.2126 * rc[..., 0] + 0.7152 * rc[..., 1] + 0.0722 * rc[..., 2]

    print('FACET TILT PER BAND, and the bright core at the same band. Threshold 0.25 linear, native 412x915.')
    print('  band   tilt sigma full   tilt sigma no detail   ratio   ours core50   ref core50   sigma/core(full)')
    for i, (a0, a1) in enumerate(BANDS):
        sl = slice(EDGES[i] - R0, EDGES[i + 1] - R0)
        tf = tilt(R['full'][sl]); tn = tilt(R['nodetail'][sl])
        oc = core50(Lc[sl])
        r0 = int(REF_HZ + REF_FPX * math.tan(math.radians(a0)))
        r1 = int(REF_HZ + REF_FPX * math.tan(math.radians(a1)))
        crop = Lref[r0:r1, c0:c1].astype(np.float32)
        nh = max(2, int(round((r1 - r0) * 412.0 / (c1 - c0))))
        rr = np.asarray(Image.fromarray(crop, mode='F').resize((412, nh), Image.LANCZOS), dtype=np.float64)
        rcv = core50(rr)
        print('  %d      %8.2f deg      %8.2f deg       %5.2f      %6.2f deg    %6.2f deg      %5.2f'
              % (i + 1, tf.std(), tn.std(), tn.std() / tf.std(), oc, rcv, tf.std() / (oc / 2.0) if oc == oc else float('nan')))
    return 0


if __name__ == '__main__':
    sys.exit(main())
