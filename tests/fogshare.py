"""fogshare: what carries band 1's brightness, and how much atmosphere the far water is wearing.

WHY. The far field's slope spread is ample (tests/slope-far.txt: tilt sigma 4.99 deg in band 1 against 4.82 in the
nearest tenth, 2.56x the specular lobe's half-width) and yet the band is broadly bright: 16.8 per cent of its pixels
above half its own maximum, luminance CV 0.29 against the specular term's 6.34. So a smooth term under the glints
owns the band. This decomposes band 1's luminance into its terms by removing one at a time, and then fits the fog
coefficient to the reference's own far-water-to-sky ratio.

THE REFERENCE'S RATIO, which is the target rather than a direction: its far water is 0.065 against a horizon sky of
0.3063, 21 per cent. Ours is 0.1549 against 0.2709, 57 per cent. Clear air is not vacuum, so the fog is fitted, not
removed.

    python3 tests/fogshare.py
"""
import base64, json, os, sys
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cdp, capture, glitter_geom as G

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
W, H = 412, 915
R0 = 360               # read back from a little above the horizon
HORIZON = 400
SKY = (370, 395)

ANCHORS = {
    'nofog': ('float fog=1.-exp(-dist*.004*(1.+fogAmt*6.));', 'float fog=0.;'),
    'nospec': ('float spec=pow(max(dot(n,hv),0.),mix(1200.,240.,rough))*mix(3.,.35,rough)'
               '+pow(max(dot(n,hv),0.),240.)*.10;', 'float spec=0.;'),
    'norefl': ('float fres=.02+.98*pow(1.-max(dot(-rd,n),0.),5.);', 'float fres=0.;'),
    'nobody': ('vec3 body=mix(deep,shallow,clamp(crest*.8,0.,1.));', 'vec3 body=vec3(0.);'),
}
GRAD = ('  float g=pow(1.-max(h,0.),3.5);\n  return mix(zn,hz,g);',
        '  float g=pow(1.-max(h,0.),3.5);\n'
        '  vec2 dxz=normalize(vec2(d.x,d.z)+vec2(1e-5)),sxz=normalize(vec2(sunDir.x,sunDir.z)+vec2(1e-5));\n'
        '  float az=clamp(dot(dxz,sxz),-1.,1.);\n'
        '  float glowAz=.30+.70*pow(.5+.5*az,2.);\n'
        '  return mix(zn,hz*glowAz,g);')
ANCHORS['az'] = GRAD
FRES = 'float fres=.02+.98*pow(1.-max(dot(-rd,n),0.),5.);'
for _t in ('0.50', '0.35', '0.20'):
    ANCHORS['fres' + _t[2:]] = (FRES, 'float fres=(.02+.98*pow(1.-max(dot(-rd,n),0.),5.))*%s;' % _t)
FOGLINE = 'float fog=1.-exp(-dist*.004*(1.+fogAmt*6.));'

JS = """
(function(){
 var gl=window.__gl; var VS=__VERT__; var cv=gl.canvas;
 cv.width=__RW__; cv.height=__RH__;
 function mk(fs){var p=gl.createProgram();
  var v=gl.createShader(gl.VERTEX_SHADER);gl.shaderSource(v,VS);gl.compileShader(v);
  var f=gl.createShader(gl.FRAGMENT_SHADER);gl.shaderSource(f,fs);gl.compileShader(f);
  if(!gl.getShaderParameter(f,gl.COMPILE_STATUS))throw new Error('frag '+gl.getShaderInfoLog(f));
  gl.attachShader(p,v);gl.attachShader(p,f);gl.linkProgram(p);
  if(!gl.getProgramParameter(p,gl.LINK_STATUS))throw new Error('link '+gl.getProgramInfoLog(p));
  return p;}
 var p=mk(__FS__); gl.useProgram(p);
 function L(n){return gl.getUniformLocation(p,n);}
 gl.uniform2f(L('res'),__RW__,__RH__); gl.uniform1f(L('t'),12.0); gl.uniform1f(L('tg'),12.0);
 gl.uniform3f(L('sea'),1.,1.,0.); gl.uniform1f(L('scene'),0.0);
 while(gl.getError()!==gl.NO_ERROR){}
 gl.viewport(0,0,__RW__,__RH__); gl.drawArrays(gl.TRIANGLES,0,3);
 var ge=gl.getError(); if(ge!==gl.NO_ERROR)throw new Error('gl error after draw: '+ge);
 var b=new Uint8Array(__RW__*(__RH__-__R0__)*4);
 gl.readPixels(0,0,__RW__,__RH__-__R0__,gl.RGBA,gl.UNSIGNED_BYTE,b);  /* gl y=0 is the image bottom */
 var s=''; for(var i=0;i<b.length;i+=8192){s+=String.fromCharCode.apply(null,b.subarray(i,i+8192));}
 return btoa(s);
})()
"""


def frag(fa, name=None, coeff=None):
    if name is not None:
        old, new = ANCHORS[name]
        assert fa.count(old) == 1, 'anchor for %s is not the shape this harness expects' % name
        fa = fa.replace(old, new)
    if coeff is not None:
        assert fa.count(FOGLINE) == 1
        fa = fa.replace(FOGLINE, 'float fog=1.-exp(-dist*%s*(1.+fogAmt*6.));' % coeff)
    return fa


def draw(s, vert, fa):
    js = (JS.replace('__VERT__', json.dumps(vert)).replace('__FS__', json.dumps(fa))
            .replace('__RW__', str(W)).replace('__RH__', str(H)).replace('__R0__', str(R0)))
    b64 = s.evaluate('(function(){try{return (' + js + ')}catch(e){return "ERR "+(e&&e.message||e)}})()')
    if b64 is None or str(b64).startswith('ERR '):
        raise SystemExit('fogshare: the probe did not run: %s' % b64)
    a = np.frombuffer(base64.b64decode(b64), dtype=np.uint8).reshape(H - R0, W, 4)[::-1]
    a = a[:, :, :3].astype(np.float32) / 255.0
    srgb = 0.299 * a[..., 0] + 0.587 * a[..., 1] + 0.114 * a[..., 2]
    lin = np.where(a <= 0.04045, a / 12.92, ((a + 0.055) / 1.055) ** 2.4)
    return (0.2126 * lin[..., 0] + 0.7152 * lin[..., 1] + 0.0722 * lin[..., 2]), srgb


def stats(L):
    lin, srgb = L
    g = np.zeros((H, W)); g[R0:] = lin
    gs = np.zeros((H, W)); gs[R0:] = srgb
    sky = float(np.median(g[SKY[0]:SKY[1]]))
    bands = G.bands_below(g, HORIZON, 4, 10)
    b1 = g[bands[0][0]:bands[0][1]]
    s1 = gs[bands[0][0]:bands[0][1]]
    return {'sky': sky, 'b1': float(b1.mean()), 'ratio': float(b1.mean() / sky),
            'above': float(np.mean(s1 > 0.5 * s1.max())), 'above_lin': float(np.mean(b1 > 0.5 * b1.max())),
            'means': [float(g[a:b].mean()) for a, b in bands]}


def main():
    src = open(os.path.join(ROOT, 'shader.js')).read()
    vert = src.split('const vertex=`', 1)[1].split('`;', 1)[0]
    base = src.split('const fragment=`', 1)[1].split('`;', 1)[0]
    for old, _ in ANCHORS.values():
        assert base.count(old) == 1, 'anchor missing from the shipped shader'

    def go(s):
        s.goto('file://' + os.path.join(ROOT, 'index.html'), 2.6)
        s.evaluate(capture.STRIP_JS % {'CELL': capture.CELL, 'NCELL': capture.NCELL,
                                       'BITS': json.dumps([0] * capture.NCELL)})
        out = {'ship': draw(s, vert, base)}
        for name in ('nofog', 'nospec', 'norefl', 'nobody'):
            out[name] = draw(s, vert, frag(base, name=name))
        for name in ('az',):
            out[name] = draw(s, vert, frag(base, name=name))
        return out

    R = cdp.with_session(W, H, 3, go)
    S = {k: stats(v) for k, v in R.items()}
    sh = S['ship']
    print('fogshare  scene 0, %dx%d, band 1 = rows %d-%d, sky = rows %d-%d'
          % (W, H, G.bands_below(np.zeros((H, W)), HORIZON, 4, 10)[0][0],
             G.bands_below(np.zeros((H, W)), HORIZON, 4, 10)[0][1], SKY[0], SKY[1]))
    print('  shipped: horizon sky %.4f  band 1 %.4f  ratio %.3f  above half %.4f (sRGB, the acceptance statistic),'
          ' %.4f in linear luminance' % (sh['sky'], sh['b1'], sh['ratio'], sh['above'], sh['above_lin']))
    print('  (frame capture of the same build reads band 1 at 0.1549 and sky at 0.2709, ratio 0.572 - the cross-check'
          ' that the probe colour path is the page\'s own)')

    print('\n  DECOMPOSITION, band 1 mean luminance with one term removed at a time:')
    print('  term removed     band 1 mean    drop      share of the band')
    for name in ('nofog', 'norefl', 'nospec', 'nobody'):
        v = S[name]
        drop = sh['b1'] - v['b1']
        print('  %-12s     %8.4f     %+7.4f   %6.1f per cent' % (name, v['b1'], drop, 100 * drop / sh['b1']))
        print('     and with it gone: ratio %.3f, above half %.4f' % (v['ratio'], v['above']))

    print('\n  THE TARGET. far water at 0.20 to 0.22 of the horizon sky (the reference is 0.212), and above half')
    print('  narrowing from 0.168 toward 0.0176. Each row is one build read the same way:')
    print('  build            band 1 mean   ratio to sky   above half   band 2    band 3')
    for name, lab in (('ship', 'shipped'), ('nofog', 'fog off'), ('fres50', 'reflection x0.50'),
                      ('fres35', 'reflection x0.35'), ('fres20', 'reflection x0.20'),
                      ('nofogfres50', 'fog off + refl x0.50'), ('norefl', 'reflection off')):
        v = S[name]
        print('  %-22s %8.4f      %6.3f      %7.4f   %6.4f   %6.4f'
              % (lab, v['b1'], v['ratio'], v['above'], v['means'][1], v['means'][2]))
    return 0


if __name__ == '__main__':
    sys.exit(main())
