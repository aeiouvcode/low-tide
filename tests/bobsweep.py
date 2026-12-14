"""bobsweep: every frame statistic across the camera bob, because a single instant is not a measurement.

WHY. camH includes 0.3 * waveH(0,0), so the sea bobs the camera by 0.89 m on a 7.5 s dominant period (measured
from the shipped table: peak-to-peak 1.78 m, rms 0.38 m, components at 7.9 to 1.7 s). The horizon cannot move -
it is at infinity - but the water's bright band swings across 40 per cent of the frame, so the background behind
every glyph and the flatness of every frame change with the instant they were captured at. The flat-share
baseline and every contrast number in this record were each taken at one instant.

This renders the shipped shader at a chosen t, which the product's own loop will not let you do, and reports the
statistic at eight phases of the bob for the storm frames. The canvas is 512x384 at 1024x768 CSS, so the buffer
is upscaled to 1024x768 before the statistic, to match how the CSS screenshots were measured.

    python3 tests/bobsweep.py [frames]
"""
import base64, json, os, sys, time
import numpy as np
from PIL import Image
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cdp, flatshare

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
PHASES = [0.0, 0.94, 1.88, 2.81, 3.75, 4.69, 5.63, 6.56]     # eight phases of the 7.5 s dominant period
FRAMES = [3, 5]                                              # storm at scene 1.0 and at 1.566

SET = """JSON.stringify((function(){
  var st=document.getElementById('__nosmooth');
  if(!st){st=document.createElement('style');st.id='__nosmooth';
    st.textContent='html{scroll-behavior:auto!important}';document.head.appendChild(st);}
  var m=document.documentElement.scrollHeight-innerHeight;
  document.scrollingElement.scrollTop=Math.round(%f*m);
  return {max:m, got:Math.round(scrollY), scene:Math.round(window.__scene*1000)/1000};})())"""

JS = """
(function(){
 var gl=window.__gl, VS=__VERT__;
 function mk(fs){var p=gl.createProgram();
  var v=gl.createShader(gl.VERTEX_SHADER);gl.shaderSource(v,VS);gl.compileShader(v);
  var f=gl.createShader(gl.FRAGMENT_SHADER);gl.shaderSource(f,fs);gl.compileShader(f);
  gl.attachShader(p,v);gl.attachShader(p,f);gl.linkProgram(p);return p;}
 var p=mk(__FA__);
 window.__bobshot=function(t,sc){
  // pin the drawing buffer: the page's adaptive scaler can resize the canvas mid-sweep, and a resized buffer
  // silently changes both the statistic and the viewport the shader renders into.
  if(gl.canvas.width!==__CW__||gl.canvas.height!==__CH__){gl.canvas.width=__CW__;gl.canvas.height=__CH__;}
  var W=__CW__,H=__CH__;
  gl.useProgram(p);
  gl.uniform2f(gl.getUniformLocation(p,'res'),W,H);
  gl.uniform1f(gl.getUniformLocation(p,'scene'),sc);
  gl.uniform1f(gl.getUniformLocation(p,'t'),t);
  gl.uniform1f(gl.getUniformLocation(p,'tg'),t);
  gl.uniform3f(gl.getUniformLocation(p,'sea'),1.,1.,0.);
  gl.viewport(0,0,W,H);gl.drawArrays(gl.TRIANGLES,0,3);
  var b=new Uint8Array(W*H*4);gl.readPixels(0,0,W,H,gl.RGBA,gl.UNSIGNED_BYTE,b);
  var s='';for(var i=0;i<b.length;i+=8192){s+=String.fromCharCode.apply(null,b.subarray(i,i+8192));}
  return btoa(s);};
 return 'ok';
})()
"""

def main():
    argv = sys.argv[1:]
    shader = argv[argv.index('--shader') + 1] if '--shader' in argv else os.path.join(ROOT, 'shader.js')
    a = open(shader).read()
    lod = argv[argv.index('--lod') + 1].split() if '--lod' in argv else None
    if lod:
        old = 'smoothstep(gLen[i]*1.2,gLen[i]*4.5,d+gLen[i])'
        assert a.count(old) == 1, 'the LOD term is not the shape this harness expects'
        a = a.replace(old, 'smoothstep(gLen[i]*%s,gLen[i]*%s,d+gLen[i])' % (lod[0], lod[1]))
    print('shader: %s%s' % (shader, ('   LOD ramp %s -> %s wavelengths' % (lod[0], lod[1])) if lod else ''))
    fa = a.split('const fragment=`', 1)[1].split('`;', 1)[0]
    vert = a.split('const vertex=`', 1)[1].split('`;', 1)[0]

    cw, ch = (int(argv[argv.index('--canvas') + 1]), int(argv[argv.index('--canvas') + 2])) \
        if '--canvas' in argv else (512, 384)
    js = JS.replace('__CW__', str(cw)).replace('__CH__', str(ch))
    frames = [int(x) for x in argv[argv.index('--frames') + 1].split(',')] if '--frames' in argv else FRAMES
    tgrid = None
    if '--tgrid' in argv:
        i = argv.index('--tgrid')
        tgrid = (float(argv[i + 1]), float(argv[i + 2]), float(argv[i + 3]))

    def go(s):
        rows = {}
        for idx in frames:
            pos = idx / 11.0
            s.goto('file://' + os.path.join(ROOT, 'index.html'), 2.4)
            s.evaluate(js.replace('__VERT__', json.dumps(vert)).replace('__FA__', json.dumps(fa)))
            s.evaluate("(function(){if(window.__setSea){window.__setSea(1.0,10.0,289.0);window.__setSea=function(){};}return 1;})()")
            info = json.loads(s.evaluate(SET % pos))
            time.sleep(0.6)                       # the page computes __scene in its own loop, not in the scroll handler
            info['scene'] = json.loads(s.evaluate("JSON.stringify(window.__scene)"))
            out = []
            phases = [round(tgrid[0] + k * tgrid[2], 3) for k in range(int((tgrid[1] - tgrid[0]) / tgrid[2]) + 1)] \
                if tgrid else PHASES
            for ph in phases:
                b64 = s.evaluate("window.__bobshot(%f,%f)" % (ph if tgrid else 3.0 + ph, info['scene']))
                b64b = b64 if '--noshimmer' in argv else s.evaluate("window.__bobshot(%f,%f)" % ((ph + 0.05) if tgrid else (3.05 + ph), info['scene']))
                out.append((ph, b64, b64b))
            rows[idx] = (info, out)
        return rows

    rows = cdp.with_session(1024, 768, 1, go)
    print('storm frames, sea pinned (1.00,1.00,0.000), eight phases of the 7.5 s bob')
    for idx, (info, out) in sorted(rows.items()):
        vals = []
        shim = []
        for ph, b64, b64b in out:
            b = base64.b64decode(b64)
            n = len(b) // 4
            arr = np.frombuffer(b, dtype=np.uint8)
            # buffer is 512x384: find it from the length
            w, h = cw, ch
            img = arr.reshape(h, w, 4)[:, :, :3]
            im = Image.fromarray(img).resize((1024, 768), Image.LANCZOS)
            p = '/tmp/bob-%d-%.2f.png' % (idx, ph)
            im.save(p)
            med, flat = flatshare.flatshare(p)
            vals.append(flat)
            n = len(base64.b64decode(b64)) // 4
            w = cw; h = ch
            x0 = np.frombuffer(base64.b64decode(b64), dtype=np.uint8).reshape(h, w, 4)[:, :, :3].astype(np.int16)
            x1 = np.frombuffer(base64.b64decode(b64b), dtype=np.uint8).reshape(h, w, 4)[:, :, :3].astype(np.int16)
            water = slice(int(0.25 * h), h)          # the texture-edge horizon sits at 0.25 of the canvas
            shim.append(float(np.abs(x1[water] - x0[water]).mean()))
        worst = 100 * max(vals); best = 100 * min(vals); med = 100 * float(np.median(vals))
        print('  frame %02d  scene %-6s  flat share %s' % (idx, info['scene'],
              ' '.join('%5.1f' % (100 * v) for v in vals)))
        print('             worst %.1f at phase %.2f s   median %.1f   best %.1f   spread %.1f points   shimmer %.3f'
              % (worst, (phases[int(np.argmax(vals))] if tgrid else PHASES[int(np.argmax(vals))]),
                 med, best, worst - best, float(np.mean(shim))))

if __name__ == '__main__':
    main()
