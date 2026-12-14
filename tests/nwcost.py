"""nwcost: what five more wave components cost, measured against the shipped shader in the same session.

WHY. The sea is seven Gerstner components and the spectrum is fixed, so the only way to carry a real wind sea
alongside the swell without halving the storm's height is more components. More components cost instruction
time in waveH, which is called about five times per pixel. This measures that cost directly: the shipped
fragment source and the same source with NW raised from 7 to 12, compiled into the same GL context, drawn
alternately at one canvas size with a 1x1 readPixels sync per draw.

The five added components are wind-sea wavelengths at their breaking-limited amplitude (a = 0.44 * lambda /
2pi), so the variant is not a synthetic load: it is the shape the storm chapter would actually carry.

    python3 tests/nwcost.py [passes]
"""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cdp

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
W, H = 320, 200
ADD = [(8.0, .56, 1.15), (6.5, .455, 1.25), (5.5, .385, 1.35), (4.2, .294, 1.5), (3.5, .245, 1.6)]
TAB = '  gDir[6]=normalize(vec2(-.2,-.97));gAmp[6]=.11;gLen[6]=2.2;gSpd[6]=2.25;'
EXTRA = TAB + ''.join('\n  gDir[%d]=normalize(vec2(%.3f,-.97));gAmp[%d]=%.3f;gLen[%d]=%.1f;gSpd[%d]=%.2f;'
                      % (7 + i, (-1) ** i * 0.5, 7 + i, a, 7 + i, lam, 7 + i, spd)
                      for i, (lam, a, spd) in enumerate(ADD))

JS = """
(function(){
 var gl=window.__gl, VS=__VERT__;
 function mk(fs){var p=gl.createProgram();
  var v=gl.createShader(gl.VERTEX_SHADER);gl.shaderSource(v,VS);gl.compileShader(v);
  var f=gl.createShader(gl.FRAGMENT_SHADER);gl.shaderSource(f,fs);gl.compileShader(f);
  if(!gl.getShaderParameter(f,gl.COMPILE_STATUS))throw new Error('frag '+gl.getShaderInfoLog(f));
  gl.attachShader(p,v);gl.attachShader(p,f);gl.linkProgram(p);
  if(!gl.getProgramParameter(p,gl.LINK_STATUS))throw new Error('link '+gl.getProgramInfoLog(p));
  return p;}
 var p7=mk(__F7__), p12=mk(__F12__);
 [[p7],[p12]].forEach(function(q){var p=q[0];
  gl.uniform2f(gl.getUniformLocation(p,'res'),__W__.,__H__.);
  gl.uniform1f(gl.getUniformLocation(p,'scene'),1.0);
  gl.uniform1f(gl.getUniformLocation(p,'t'),12.0);
  gl.uniform1f(gl.getUniformLocation(p,'tg'),12.0);
  gl.uniform3f(gl.getUniformLocation(p,'sea'),1.,1.,0.);});
 var px=new Uint8Array(4);
 function once(p){gl.useProgram(p);gl.viewport(0,0,__W__,__H__);gl.drawArrays(gl.TRIANGLES,0,3);
  gl.readPixels(0,0,1,1,gl.RGBA,gl.UNSIGNED_BYTE,px);}
 var out={n:__N__};
 function timeit(p,n){for(var i=0;i<2;i++)once(p);
  var t0=performance.now();for(var i=0;i<n;i++)once(p);return (performance.now()-t0)/n;}
 out.ms7=timeit(p7,out.n); out.ms12=timeit(p12,out.n);
 out.ms7b=timeit(p7,out.n); out.ms12b=timeit(p12,out.n);
 return JSON.stringify(out);
})()
"""

def main():
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 6
    a = open(os.path.join(ROOT, 'shader.js')).read()
    fa = a.split('const fragment=`', 1)[1].split('`;', 1)[0]
    vert = a.split('const vertex=`', 1)[1].split('`;', 1)[0]
    assert fa.count(TAB) == 1, 'wave table is not the shape this harness expects'
    f12 = fa.replace('const int NW=7;', 'const int NW=12;').replace(TAB, EXTRA)

    def go(s):
        s.goto('file://' + os.path.join(ROOT, 'index.html'), 2.4)
        js = (JS.replace('__VERT__', json.dumps(vert))
                .replace('__F7__', json.dumps(fa)).replace('__F12__', json.dumps(f12))
                .replace('__W__', str(W)).replace('__H__', str(H)).replace('__N__', str(n)))
        return json.loads(s.evaluate(js))

    r = cdp.with_session(1024, 768, 1, go)
    print('canvas %dx%d = %d px, %d passes per timing, 1x1 readPixels sync per draw' % (W, H, W * H, n))
    print('  NW=7   %7.1f ms   (repeat %7.1f ms)' % (r['ms7'], r['ms7b']))
    print('  NW=12  %7.1f ms   (repeat %7.1f ms)' % (r['ms12'], r['ms12b']))
    m7 = min(r['ms7'], r['ms7b']); m12 = min(r['ms12'], r['ms12b'])
    print('  five extra components cost %.1f per cent, %.2f -> %.2f ms per pass' % (100 * (m12 / m7 - 1), m7, m12))

if __name__ == '__main__':
    main()
