"""incidence: the viewing angle at which each band meets the water, and the Fresnel weight it implies.

WHY. Band 1's luminance is 55 per cent of the horizon sky's. If that is the Fresnel reflectance of water at the
angle the band is seen at, the far field's brightness is physics and the reference's darker far water is a
different camera, not a defect. If it is well above the reflectance, something is adding light that should not be
there. This reads the angle out of the shader's own ray and normal rather than inferring it from the camera.

    python3 tests/incidence.py
"""
import base64, json, os, sys
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cdp, capture, glitter_geom as G, fogshare as F

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
W, H = F.W, F.H
R0 = F.R0
HORIZON = F.HORIZON
SKY = F.SKY
ANCHOR_N = '  vec3 n=waveN(hit.xz,.35);'
FS_INC = ANCHOR_N + """
  {float c=clamp(dot(-rd,n),0.,1.);
   float v=clamp(c,-.999,.999)*.5+.5, w=clamp(n.y,-.999,.999)*.5+.5;
   frag=vec4(floor(v*255.)/255.,fract(v*255.),floor(w*255.)/255.,fract(w*255.)); return;}
"""


def draw_raw(s, vert, fa):
    js = (F.JS.replace('__VERT__', json.dumps(vert)).replace('__FS__', json.dumps(fa))
            .replace('__RW__', str(W)).replace('__RH__', str(H)).replace('__R0__', str(R0)))
    b64 = s.evaluate('(function(){try{return (' + js + ')}catch(e){return "ERR "+(e&&e.message||e)}})()')
    if b64 is None or str(b64).startswith('ERR '):
        raise SystemExit('incidence: the probe did not run: %s' % b64)
    return np.frombuffer(base64.b64decode(b64), dtype=np.uint8).reshape(H - R0, W, 4)[::-1].astype(np.float64)


def fresnel(cosi, n2=1.333):
    """Unpolarised Fresnel reflectance of water, incidence cosine in, per-pixel."""
    c = np.clip(cosi, 1e-4, 1.0)
    s2 = (1.0 / n2) ** 2 * (1.0 - c ** 2)
    ct = np.sqrt(np.clip(1.0 - s2, 0.0, None))
    rs = (c - n2 * ct) / (c + n2 * ct)
    rp = (n2 * c - ct) / (n2 * c + ct)
    return 0.5 * (rs ** 2 + rp ** 2)


def main():
    src = open(os.path.join(ROOT, 'shader.js')).read()
    vert = src.split('const vertex=`', 1)[1].split('`;', 1)[0]
    base = src.split('const fragment=`', 1)[1].split('`;', 1)[0]
    assert base.count(ANCHOR_N) == 1

    def go(s):
        s.goto('file://' + os.path.join(ROOT, 'index.html'), 2.6)
        s.evaluate(capture.STRIP_JS % {'CELL': capture.CELL, 'NCELL': capture.NCELL,
                                       'BITS': json.dumps([0] * capture.NCELL)})
        out = {'inc': draw_raw(s, vert, base.replace(ANCHOR_N, FS_INC)),
               'col': F.draw(s, vert, base)}
        return out

    R = cdp.with_session(W, H, 3, go)
    inc = R['inc']
    cos = (inc[..., 0] + inc[..., 1] / 255.0) / 255.0 * 2.0 - 1.0
    lin, srgb = R['col']
    g = np.zeros((H, W)); g[R0:] = lin
    sky = float(np.median(g[SKY[0]:SKY[1]]))
    bands = G.bands_below(g, HORIZON, 4, 10)
    print('incidence  horizon sky %.4f   (water Fresnel, n = 1.333, unpolarised)' % sky)
    print('  band   rows      incidence deg   mean Fresnel R   band 1 mean / sky   R x sky')
    for i, (r0, r1) in enumerate(bands, 1):
        c = cos[r0 - R0:r1 - R0]
        m = g[r0:r1].mean()
        ang = float(np.degrees(np.arccos(np.clip(c.mean(), 0, 1))))
        Rm = float(fresnel(c).mean())
        print('  %2d    %4d-%4d    %7.2f        %8.3f        %8.3f        %8.4f'
              % (i, r0, r1, ang, Rm, m / sky, Rm * sky))
    return 0


if __name__ == '__main__':
    sys.exit(main())
