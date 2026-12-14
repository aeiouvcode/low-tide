"""lodfloor: what the far field loses to the LOD amplitude cut, and what raising the floor costs.

WHY. waveH scales every component down with distance (`mix(1., .12, lod)`), which is an anti-aliasing measure
implemented as an amplitude cut. The effect is per component: a 47 m wave is at full amplitude to 56 m, a 4.9 m
wave is down to 12 per cent by 17 m. The far field is therefore smooth by construction.

Two programs from the shipped fragment source, differing only in the fade floor, drawn at two animation times
50 ms apart with t as a uniform so time is exact rather than waited for. Two numbers per band:

    TEXTURE   standard deviation of the high-passed luminance (image minus its 5x5 box mean) - fine detail
    SHIMMER   mean absolute frame difference between the two times - the thing the LOD exists to prevent

    python3 tests/lodfloor.py [floor]

NOT YET TRUSTWORTHY, and the reason is recorded so the next run does not repeat it. The harness verifies itself -
mean luminance by scene comes out 74.16 / 54.16 / 25.36 / 89.21 for the four chapters, so the uniforms and the
state reach the shader - but its storm frame does not match the product's storm frame at the same scene: every
water band reads texture 1.0 against the product's 8.9 to 16.9. The difference tracks the time uniform, because
the camera height includes the wave at the origin times 0.3 and the sea bobs it:

    t = 2.5 s   horizon row 232   far-water texture 2.21
    t = 4.0 s   horizon row 210   far-water texture 4.87
    t = 8.0 s   horizon row 226   far-water texture 2.72
    t = 12.0 s  horizon row 252   far-water texture 1.14
    t = 20.0 s  horizon row 285   far-water texture 1.06

So t must be pinned to the product's own capture window before any frame comparison, and the first run's numbers
(t = 12, bands placed on fractions of the whole frame rather than of the water region) are void. The 75-row
horizon drift over 16 seconds is a real property of the page, not of the instrument, and belongs in the record
on its own.
"""
import base64, json, os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cdp

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
FADE = 'mix(1.,.12,lod)'
# Bands are placed relative to the horizon FOUND IN THE FRAME, not at guessed fractions of the height: the first
# attempt used fixed fractions and they landed on cloud and fog rather than on water, which would have read as a
# measurement of the far field while measuring the sky.
# Bands are fractions of the WATER region between the horizon and the bottom of the frame, not of the whole
# frame: at the storm's camera pitch the horizon sits two thirds down, so whole-frame fractions put three of the
# four water bands inside a single row.
BAND_SPEC = [('sky above', -0.30, -0.06), ('far water', 0.00, 0.15),
             ('mid water', 0.15, 0.40), ('near water', 0.40, 0.75), ('front water', 0.75, 1.00)]

def horizon_row(x):
    rows = x.mean(axis=1)
    lo, hi = int(0.30 * len(rows)), int(0.85 * len(rows))
    g = np.abs(np.gradient(rows))[lo:hi]
    return lo + int(np.argmax(g))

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
 var A=mk(__FA__), B=mk(__FB__), W=gl.drawingBufferWidth, H=gl.drawingBufferHeight;
 function shot(p,t){gl.useProgram(p);
  gl.uniform2f(gl.getUniformLocation(p,'res'),W,H);
  gl.uniform1f(gl.getUniformLocation(p,'scene'),1.0);
  gl.uniform1f(gl.getUniformLocation(p,'t'),t);
  gl.uniform1f(gl.getUniformLocation(p,'tg'),t);
  gl.uniform3f(gl.getUniformLocation(p,'sea'),1.,1.,0.);
  gl.viewport(0,0,W,H);gl.drawArrays(gl.TRIANGLES,0,3);
  var b=new Uint8Array(W*H*4);gl.readPixels(0,0,W,H,gl.RGBA,gl.UNSIGNED_BYTE,b);
  var g=new Uint8Array(W*H);
  for(var i=0;i<W*H;i++){g[i]=Math.round(.2126*b[4*i]+.7152*b[4*i+1]+.0722*b[4*i+2]);}
  var s='';for(var i=0;i<g.length;i+=8192){s+=String.fromCharCode.apply(null,g.subarray(i,i+8192));}
  return btoa(s);}
 return JSON.stringify({w:W,h:H,a0:shot(A,12.0),a1:shot(A,12.05),b0:shot(B,12.0),b1:shot(B,12.05)});
})()
"""

def main():
    floor = float(sys.argv[1]) if len(sys.argv) > 1 else 0.4
    a = open(os.path.join(ROOT, 'shader.js')).read()
    fa = a.split('const fragment=`', 1)[1].split('`;', 1)[0]
    vert = a.split('const vertex=`', 1)[1].split('`;', 1)[0]
    assert fa.count(FADE) == 1, 'the fade term is not the shape this harness expects'
    fb = fa.replace(FADE, 'mix(1.,%.3f,lod)' % floor)

    def go(s):
        s.goto('file://' + os.path.join(ROOT, 'index.html'), 2.4)
        js = (JS.replace('__VERT__', json.dumps(vert)).replace('__FA__', json.dumps(fa))
                .replace('__FB__', json.dumps(fb)))
        return json.loads(s.evaluate(js))

    r = cdp.with_session(1024, 768, 1, go)
    W, H = r['w'], r['h']
    def img(k):
        return np.frombuffer(base64.b64decode(r[k]), dtype=np.uint8).reshape(H, W).astype(np.float64)
    A0, A1, B0, B1 = img('a0'), img('a1'), img('b0'), img('b1')
    def hp(x):
        k = 5
        pad = np.pad(x, k // 2, mode='edge')
        return x - np.lib.stride_tricks.sliding_window_view(pad, (k, k)).mean(axis=(2, 3))
    print('storm scene, sea (1,1,0), canvas %dx%d, times 12.00 and 12.05' % (W, H))
    hz = horizon_row(A0)
    print('  horizon row %d of %d (%.2f of the frame), found as the steepest row gradient' % (hz, H, hz / H))
    print('  band          shipped .12            raised %.2f' % floor)
    print('                texture   shimmer      texture   shimmer')
    water = H - hz
    for name, d0, d1 in BAND_SPEC:
        r0 = max(0, int(hz + d0 * water)) if d0 >= 0 else max(0, int(hz + d0 * H))
        r1 = min(H, int(hz + d1 * water)) if d1 > 0 else min(H, int(hz + d1 * H))
        ta = hp(A0)[r0:r1].std(); tb = hp(B0)[r0:r1].std()
        sa = np.abs(A1[r0:r1] - A0[r0:r1]).mean(); sb = np.abs(B1[r0:r1] - B0[r0:r1]).mean()
        print('  %-12s %7.2f   %7.3f       %7.2f   %7.3f' % (name, ta, sa, tb, sb))
    from PIL import Image
    Image.fromarray(A0.astype(np.uint8)).save('/downloads/lod-shipped.png')
    Image.fromarray(B0.astype(np.uint8)).save('/downloads/lod-raised.png')
    print('  frames written: /downloads/lod-shipped.png, /downloads/lod-raised.png')

if __name__ == '__main__':
    main()
