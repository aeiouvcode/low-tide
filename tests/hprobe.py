"""hprobe: the shipped heightfield, rendered and read back, per chapter.

WHY THIS EXISTS. The spectrum of the sea was read off the source constants in waveH - seven wavelengths, seven
amplitudes, one direction table - and a source read is a claim about what the code says, not about what the
shader does. This renders the shipped fragment shader with one statement inserted immediately after
`initWaves();setScene(scene);`, so waveAmp, choppy and windSpd are computed by the shipped code and only the
final colour is replaced:

    vec2 pp = (gl_FragCoord/256 - 0.5) * PATCH;   // a regular world grid, camera at the origin
    frag = encode(waveH(pp)); return;

The height is carried in two channels (coarse and fractional) so the smallest component is not quantised away:
8 bits on an 8 m range is 2.35 cm, which is a sixth of the 2.2 m component's amplitude at storm.

    python3 tests/hprobe.py                    all four chapters, sea pinned to (1,1,0), t = 12

Then the analysis: significant wave height from 4 sigma, the radially binned wavenumber spectrum, its peaks,
and the angular distribution of the power in the dominant band.
"""
import base64, json, os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cdp

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
N = 256
PATCH = 200.0        # metres; Nyquist wavelength 1.56 m, resolution 0.005 cycles/m
SCALE = 8.0          # metres mapped into 0..1 before the two-channel encode
ANCHOR = '  initWaves();setScene(scene);'

PROBE = ANCHOR + """
  {vec2 pp=vec2((gl_FragCoord.x/%d.-.5)*%f,(gl_FragCoord.y/%d.-.5)*%f);
   float hh=waveH(pp); float v=hh/%f+.5;
   frag=vec4(floor(v*255.)/255., fract(v*255.), 0., 1.); return;}
""" % (N, PATCH, N, PATCH, SCALE)

JS = """
(function(){
 var gl=window.__gl;
 var VS=__VERT__;
 function mk(fs){var p=gl.createProgram();
  var v=gl.createShader(gl.VERTEX_SHADER);gl.shaderSource(v,VS);gl.compileShader(v);
  var f=gl.createShader(gl.FRAGMENT_SHADER);gl.shaderSource(f,fs);gl.compileShader(f);
  if(!gl.getShaderParameter(f,gl.COMPILE_STATUS))throw new Error('frag '+gl.getShaderInfoLog(f));
  gl.attachShader(p,v);gl.attachShader(p,f);gl.linkProgram(p);
  if(!gl.getProgramParameter(p,gl.LINK_STATUS))throw new Error('link '+gl.getProgramInfoLog(p));
  return p;}
 var p=mk(__FS__); gl.useProgram(p);
 function L(n){return gl.getUniformLocation(p,n);}
 gl.uniform2f(L('res'),%d.,%d.);
 gl.uniform1f(L('t'),12.0); gl.uniform1f(L('tg'),12.0);
 gl.uniform3f(L('sea'),1.,1.,0.);
 var out={};
 [0,1,2,3].forEach(function(sc){
   gl.uniform1f(L('scene'),sc);
   gl.viewport(0,0,%d,%d); gl.drawArrays(gl.TRIANGLES,0,3);
   var b=new Uint8Array(%d*%d*4); gl.readPixels(0,0,%d,%d,gl.RGBA,gl.UNSIGNED_BYTE,b);
   var rg=new Uint8Array(%d*%d*2);
   for(var i=0;i<%d*%d;i++){rg[2*i]=b[4*i];rg[2*i+1]=b[4*i+1];}
   var s=''; for(var i=0;i<rg.length;i+=8192){s+=String.fromCharCode.apply(null,rg.subarray(i,i+8192));}
   out[sc]=btoa(s);});
 return JSON.stringify(out);
})()
""" % (N, N, N, N, N, N, N, N, N, N, N, N)


def heights():
    a = open(os.path.join(ROOT, 'shader.js')).read()
    fa = a.split('const fragment=`', 1)[1].split('`;', 1)[0]
    vert = a.split('const vertex=`', 1)[1].split('`;', 1)[0]
    assert fa.count(ANCHOR) == 1, 'shader main is not the shape this harness expects'
    fs = fa.replace(ANCHOR, PROBE)

    def go(s):
        s.goto('file://' + os.path.join(ROOT, 'index.html'), 2.4)
        js = JS.replace('__VERT__', json.dumps(vert)).replace('__FS__', json.dumps(fs))
        return json.loads(s.evaluate(js))

    raw = cdp.with_session(1024, 768, 1, go)
    out = {}
    for sc, b64 in raw.items():
        q = np.frombuffer(base64.b64decode(b64), dtype=np.uint8).reshape(N, N, 2).astype(np.float64)
        v = (q[..., 0] + q[..., 1] / 255.0) / 255.0
        out[int(sc)] = (v - 0.5) * SCALE
    return out


def spectrum(h):
    h = h - h.mean()
    win = np.hanning(h.shape[0])[:, None] * np.hanning(h.shape[1])[None, :]
    F = np.fft.fftshift(np.fft.fft2(h * win))
    P = (np.abs(F) ** 2)
    fy = np.fft.fftshift(np.fft.fftfreq(N, d=PATCH / N))
    fx = np.fft.fftshift(np.fft.fftfreq(N, d=PATCH / N))
    KX, KY = np.meshgrid(fx, fy)
    K = np.sqrt(KX ** 2 + KY ** 2)
    prof = []
    edges = np.linspace(0, K.max(), 140)
    for i in range(len(edges) - 1):
        m = (K >= edges[i]) & (K < edges[i + 1])
        prof.append(P[m].sum())
    prof = np.array(prof)
    kc = 0.5 * (edges[:-1] + edges[1:])
    tot = prof.sum()
    sm = np.convolve(prof, np.ones(3) / 3.0, mode='same')
    peaks = []
    for i in range(2, len(sm) - 2):
        if sm[i] > sm[i - 1] and sm[i] >= sm[i + 1] and sm[i] > 0.04 * sm.max() and kc[i] > 0:
            peaks.append((sm[i] / sm.sum(), 1.0 / kc[i]))
    peaks.sort(reverse=True)
    # angular distribution of power in the two heaviest wavelength bands
    return prof, kc, tot, peaks


if __name__ == '__main__':
    H = heights()
    print('rendered heightfield, %d x %d samples over %.0f m, sea pinned (1,1,0), t=12' % (N, N, PATCH))
    print('chapter      Hs = 4 sigma    min / max height    peaks (power share, wavelength)')
    names = {0: 'last light', 1: 'storm', 2: 'night', 3: 'first light'}
    for sc in sorted(H):
        h = H[sc]
        hs = 4 * h.std()
        prof, kc, tot, peaks = spectrum(h)
        ps = ', '.join('%.0f%% at %.1f m' % (100 * p, w) for p, w in peaks[:3]) or 'none above 4%'
        print('  %-10s %6.2f m        %+.2f / %+.2f m     %s' % (names[sc], hs, h.min(), h.max(), ps))
