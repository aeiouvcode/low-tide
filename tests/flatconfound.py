"""flatconfound: does flat share track texture or brightness?

Flat share is the share of pixels within 10 per cent of the frame's median luminance. That band is relative to the
median, so a darker frame passes more pixels through a narrower absolute band whatever its texture does. This
renders one storm frame at the device canvas across 41 instants and records three numbers per instant:

    flat share            the statistic under test
    median brightness     what it might be tracking instead
    hp std / median       relative high-pass energy - dimensionless, and unmoved by brightening a frame

and reports the correlation of flat share with each. Whichever is larger says what the gate has been measuring.

    python3 tests/flatconfound.py
"""
import base64, json, os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cdp

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
CW, CH = 306, 680
SCENE = 1.5675243906196417
TIMES = [round(k * 0.5, 1) for k in range(41)]

JS = """
(function(){
 var gl=window.__gl, VS=__VERT__;
 function mk(f){var p=gl.createProgram();
  var v=gl.createShader(gl.VERTEX_SHADER);gl.shaderSource(v,VS);gl.compileShader(v);
  var f2=gl.createShader(gl.FRAGMENT_SHADER);gl.shaderSource(f2,f);gl.compileShader(f2);
  gl.attachShader(p,v);gl.attachShader(p,f2);gl.linkProgram(p);return p;}
 var p=mk(__FA__); gl.useProgram(p);
 if(gl.canvas.width!==__CW__||gl.canvas.height!==__CH__){gl.canvas.width=__CW__;gl.canvas.height=__CH__;}
 var W=__CW__,H=__CH__;
 gl.uniform2f(gl.getUniformLocation(p,'res'),W,H);
 gl.uniform1f(gl.getUniformLocation(p,'scene'),__SCENE__);
 gl.uniform3f(gl.getUniformLocation(p,'sea'),1.,1.,0.);
 var out={};
 __TIMES__.forEach(function(t){
  gl.uniform1f(gl.getUniformLocation(p,'t'),t);gl.uniform1f(gl.getUniformLocation(p,'tg'),t);
  gl.viewport(0,0,W,H);gl.drawArrays(gl.TRIANGLES,0,3);
  var b=new Uint8Array(W*H*4);gl.readPixels(0,0,W,H,gl.RGBA,gl.UNSIGNED_BYTE,b);
  var s='';for(var i=0;i<b.length;i+=8192){s+=String.fromCharCode.apply(null,b.subarray(i,i+8192));}
  out[t]=btoa(s);});
 return JSON.stringify(out);
})()
"""

def main():
    a = open(os.path.join(ROOT, 'shader.js')).read()
    fa = a.split('const fragment=`', 1)[1].split('`;', 1)[0]
    vert = a.split('const vertex=`', 1)[1].split('`;', 1)[0]
    js = (JS.replace('__VERT__', json.dumps(vert)).replace('__FA__', json.dumps(fa))
            .replace('__CW__', str(CW)).replace('__CH__', str(CH)).replace('__SCENE__', repr(SCENE))
            .replace('__TIMES__', json.dumps(TIMES)))

    def go(s):
        s.goto('file://' + os.path.join(ROOT, 'index.html'), 2.4)
        return json.loads(s.evaluate(js))

    raw = cdp.with_session(1024, 768, 1, go)
    rows = []
    for t, b64 in sorted(raw.items(), key=lambda kv: float(kv[0])):
        arr = np.frombuffer(base64.b64decode(b64), dtype=np.uint8).reshape(CH, CW, 4)[:, :, :3].astype(np.float64)
        lum = 0.2126 * arr[..., 0] + 0.7152 * arr[..., 1] + 0.0722 * arr[..., 2]
        c = lum[int(0.25 * CH):, :]
        med = float(np.median(c))
        flat = float((np.abs(c - med) <= 0.10 * med + 0.5).mean())
        k = 5
        pad = np.pad(c, k // 2, mode='edge')
        hp = c - np.lib.stride_tricks.sliding_window_view(pad, (k, k)).mean(axis=(2, 3))
        rows.append((float(t), flat, med, float(hp.std() / max(med, 1e-6))))
    print('t      flat share   median   hp/median')
    for t, f, m, r in rows:
        print('%5.1f   %8.1f%%   %6.1f   %7.4f' % (t, 100 * f, m, r))
    F = np.array([r[1] for r in rows]); M = np.array([r[2] for r in rows]); R = np.array([r[3] for r in rows])
    print()
    print('correlation of flat share with median brightness      %+.3f' % float(np.corrcoef(F, M)[0, 1]))
    print('correlation of flat share with relative high-pass     %+.3f' % float(np.corrcoef(F, R)[0, 1]))
    print('correlation of median brightness with relative high-pass %+.3f' % float(np.corrcoef(M, R)[0, 1]))

if __name__ == '__main__':
    main()
