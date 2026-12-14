"""stretch: does elongating the detail noise along the view axis give the vertical coherence the reference has?

THE DEFICIT, from tests/refdist.py on matched 412x915 grids: in the near band the reference's water stays correlated
down the column - acf8 0.418, acf16 0.337 - and ours decorrelates inside two to four rows, acf8 0.00-0.10 and acf16
-0.09 to 0.01. The detail layer is fbm noise, and noise decorrelates in every direction at once.

The detail octaves already carry a depth stretch - dq uses vec2(p.x*.75, p.y*1.45) - but only about 1.9 to 1, and
one octave (the facet term) is stretched the other way, across the axis. This multiplies the depth coefficient of
the three depth-stretched octaves by a factor and measures the near-band autocorrelation against the reference.

Acceptance, as set by the reviewer: acf8 and acf16 in the near band move toward 0.418 and 0.337 while the percentile
spread stays where it is.

    python3 tests/stretch.py [scene ...]
"""
import base64, json, os, sys
import numpy as np
from PIL import Image
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cdp, refdist

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
REF = '/downloads/ocean-ref/docs/frames/reference-ocean-surface-412x915.png'
CW, CH = 306, 680
OUT = (412, 915)
FACTORS = [1.0, 2.0, 4.0, 6.0]
TERMS = [
    ('vec2 dq=vec2(p.x*.75,p.y*1.45)*2.2', 'vec2 dq=vec2(p.x*.75,p.y*%s)*2.2'),
    ('vec2 dq2=vec2(p.x*.45,p.y*.87)*5.5', 'vec2 dq2=vec2(p.x*.45,p.y*%s)*5.5'),
    ('vec2 dq3=vec2(p.x*1.3,p.y*2.1)*9.0', 'vec2 dq3=vec2(p.x*1.3,p.y*%s)*9.0'),
]
BASES = [1.45, 0.87, 2.1]

JS = """
(function(){
 var gl=window.__gl, VS=__VERT__;
 function mk(f){var p=gl.createProgram();
  var v=gl.createShader(gl.VERTEX_SHADER);gl.shaderSource(v,VS);gl.compileShader(v);
  var f2=gl.createShader(gl.FRAGMENT_SHADER);gl.shaderSource(f2,f);gl.compileShader(f2);
  if(!gl.getShaderParameter(f2,gl.COMPILE_STATUS))throw new Error(gl.getShaderInfoLog(f2));
  gl.attachShader(p,v);gl.attachShader(p,f2);gl.linkProgram(p);return p;}
 var p=mk(__FA__); gl.useProgram(p);
 if(gl.canvas.width!==__CW__||gl.canvas.height!==__CH__){gl.canvas.width=__CW__;gl.canvas.height=__CH__;}
 var W=__CW__,H=__CH__;
 gl.uniform2f(gl.getUniformLocation(p,'res'),W,H);
 gl.uniform3f(gl.getUniformLocation(p,'sea'),1.,1.,0.);
 gl.uniform1f(gl.getUniformLocation(p,'t'),12.0);
 gl.uniform1f(gl.getUniformLocation(p,'tg'),12.0);
 gl.uniform1f(gl.getUniformLocation(p,'scene'),__SCENE__);
 gl.viewport(0,0,W,H);gl.drawArrays(gl.TRIANGLES,0,3);
 var b=new Uint8Array(W*H*4);gl.readPixels(0,0,W,H,gl.RGBA,gl.UNSIGNED_BYTE,b);
 var s='';for(var i=0;i<b.length;i+=8192){s+=String.fromCharCode.apply(null,b.subarray(i,i+8192));}
 return btoa(s);
})()
"""

def main():
    scenes = [int(x) for x in sys.argv[1:]] or [0, 3]
    base = open(os.path.join(ROOT, 'shader.js')).read()
    fa = base.split('const fragment=`', 1)[1].split('`;', 1)[0]
    vert = base.split('const vertex=`', 1)[1].split('`;', 1)[0]
    ref = np.asarray(Image.open(REF).convert('L')).astype(np.float64)
    rf = refdist.features(ref, 224)
    print('reference near band: acf8 %.3f  acf16 %.3f  up %.3f  down %.3f  band-pass %.3f'
          % (rf['near']['ac'].get(8, 0), rf['near']['ac'].get(16, 0), rf['near']['up'], rf['near']['down'], rf['near']['bp']))
    print('factor  scene  acf8   acf16   up     down   band-pass   grid')
    for f in FACTORS:
        fs = fa
        for (old, new), b0 in zip(TERMS, BASES):
            assert fs.count(old) == 1, 'detail term not found: ' + old
            fs = fs.replace(old, new % ('%.3f' % (b0 * f)))
        for sc in scenes:
            def go(s):
                s.goto('file://' + os.path.join(ROOT, 'index.html'), 2.4)
                js = (JS.replace('__VERT__', json.dumps(vert)).replace('__FA__', json.dumps(fs))
                        .replace('__CW__', str(CW)).replace('__CH__', str(CH)).replace('__SCENE__', str(sc)))
                return s.evaluate(js)
            b64 = cdp.with_session(1024, 768, 1, go)
            arr = np.frombuffer(base64.b64decode(b64), dtype=np.uint8).reshape(CH, CW, 4)[:, :, :3]
            im = Image.fromarray(arr).convert('L').resize(OUT, Image.LANCZOS)
            x = np.asarray(im).astype(np.float64)
            fe = refdist.features(x, refdist.horizon(x))
            n = fe['near']
            print('%5.1f   %d      %5.3f  %5.3f  %5.2f  %5.2f   %8.3f   %dx%d'
                  % (f, sc, n['ac'].get(8, 0), n['ac'].get(16, 0), n['up'], n['down'], n['bp'], x.shape[1], x.shape[0]))

if __name__ == '__main__':
    main()
