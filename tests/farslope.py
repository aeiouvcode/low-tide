"""farslope: the far field's surface slope spread, read from the shipped shader's own normal field.

THE QUESTION THIS ANSWERS. Every gain arm on the far field tonight (P, S, U, V2) either did nothing or brightened
a wash. "The far field needs structure, not brightness" is a statement about SLOPE VARIANCE at distance: if the
far normals have almost no spread, no gain can create relief, because there is none to brighten. That is one
number, and it decides between the two remaining structure levers instead of running both.

WHAT IS MEASURED, and it is the shader's own state rather than a proxy for it. The shipped fragment shader is
rendered with one statement inserted immediately after `vec3 n=waveN(hit.xz,.35);`, so the pixel's own world
position, its own distance, its own LOD fade and its own eps are the shipped ones - only the output changes.
Three passes:

    A  the slope components n.x/n.y and n.z/n.y, 16-bit each
    B  the distance length(hit.xz) and the eye height ro.y
    C  dot(n,hv) and the specular exponent k = mix(1200,240,rough)

From C the specular drive is reconstructed per pixel, pow(max(dot(n,hv),0),k), and its COEFFICIENT OF VARIATION
within a band is the structure number: a wash has a low one, flecks have a high one. It is the same statistic that
can be read off the reference photograph as the luminance CV of the same band, which is what makes the comparison
possible at all - the reference has no normals to read.

THE CONTROL IS BUILT IN. The fade floor is the only thing holding the far field's short waves up: mix(1.,.30,lod)
shipped as arm M2, and .12 is the floor it replaced. The probe is run on both. If the probe is reading the far
normals it must show band 1's slope spread collapsing at .12 while the near bands barely move. A probe that cannot
tell the two floors apart is not reading what it claims to read.

    python3 tests/farslope.py [--scene 0]
"""
import base64, json, os, sys
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cdp, capture

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
W, H = 412, 915
HORIZON = 400          # from the frame, by glitter_geom.horizon_from_frame, on the shipped build
OFFSET = 4
NB = 10
SCALE = 2.0            # slope encode range, +-2.0 covers the near field's steepest facets

ANCHOR_N = '  vec3 n=waveN(hit.xz,.35);'
ANCHOR_HV = '    vec3 hv=normalize(sunDir-rd);'

FS_SLOPE = ANCHOR_N + """
  {float sx=n.x/n.y,sz=n.z/n.y;
   float vx=clamp(sx/%.1f,-.999,.999)*.5+.5, vz=clamp(sz/%.1f,-.999,.999)*.5+.5;
   frag=vec4(floor(vx*255.)/255.,fract(vx*255.),floor(vz*255.)/255.,fract(vz*255.)); return;}
""" % (SCALE, SCALE)

FS_DIST = ANCHOR_N + """
  {float dd=length(hit.xz);
   float v=clamp(dd/1200.,0.,.9999), w=clamp(ro.y/10.,0.,.9999);
   frag=vec4(floor(v*255.)/255.,fract(v*255.),floor(w*255.)/255.,fract(w*255.)); return;}
"""

FS_SPEC = ANCHOR_HV + """
  {float k=mix(1200.,240.,rough);
   float v=clamp(dot(n,hv),-1.,1.)*.5+.5, w=clamp(k/1300.,0.,.9999);
   frag=vec4(floor(v*255.)/255.,fract(v*255.),floor(w*255.)/255.,fract(w*255.)); return;}
"""

JS = """
(function(){
 var gl=window.__gl; var VS=__VERT__; var cv=gl.canvas;
 cv.width=__RW__*__DPR__; cv.height=__RH__*__DPR__;
 function mk(fs){var p=gl.createProgram();
  var v=gl.createShader(gl.VERTEX_SHADER);gl.shaderSource(v,VS);gl.compileShader(v);
  var f=gl.createShader(gl.FRAGMENT_SHADER);gl.shaderSource(f,fs);gl.compileShader(f);
  if(!gl.getShaderParameter(f,gl.COMPILE_STATUS))throw new Error('frag '+gl.getShaderInfoLog(f));
  gl.attachShader(p,v);gl.attachShader(p,f);gl.linkProgram(p);
  if(!gl.getProgramParameter(p,gl.LINK_STATUS))throw new Error('link '+gl.getProgramInfoLog(p));
  return p;}
 var p=mk(__FS__); gl.useProgram(p);
 function L(n){return gl.getUniformLocation(p,n);}
 gl.uniform2f(L('res'),__RW__*__DPR__,__RH__*__DPR__);
 gl.uniform1f(L('t'),12.0); gl.uniform1f(L('tg'),12.0);
 gl.uniform3f(L('sea'),1.,1.,0.); gl.uniform1f(L('scene'),__SC__);
 while(gl.getError()!==gl.NO_ERROR){}   /* the app can leave an error pending; only OUR draw is being judged */
 gl.viewport(0,0,__RW__*__DPR__,__RH__*__DPR__); gl.drawArrays(gl.TRIANGLES,0,3);
 var ge=gl.getError(); if(ge!==gl.NO_ERROR)throw new Error('gl error after draw: '+ge);
 var bw=__RW__*__DPR__, bh=(__R1__-__R0__)*__DPR__;
 var b=new Uint8Array(bw*bh*4);
 gl.readPixels(0,__RH__*__DPR__-__R1__*__DPR__,bw,bh,gl.RGBA,gl.UNSIGNED_BYTE,b);
 var s=''; for(var i=0;i<b.length;i+=8192){s+=String.fromCharCode.apply(null,b.subarray(i,i+8192));}
 return btoa(s);
})()
"""


def frags(floor):
    src = open(os.path.join(ROOT, 'shader.js')).read()
    vert = src.split('const vertex=`', 1)[1].split('`;', 1)[0]
    fa = src.split('const fragment=`', 1)[1].split('`;', 1)[0]
    assert fa.count(ANCHOR_N) == 1 and fa.count(ANCHOR_HV) == 1, 'shader main is not the shape this harness expects'
    shipped = 'mix(1.,.30,lod)'
    assert fa.count(shipped) == 1, 'the fade floor is not the shape this harness expects'
    det = 'float det=smoothstep(150.,30.,d);'
    assert fa.count(det) == 1, 'the detail gate is not the shape this harness expects'
    if floor == 'NODET':
        # the second control: switch the detail layer off entirely. It is a diagnostic build, never shipped, and
        # it must collapse the slope spread in the mid field or the probe is not reading the normal field at all.
        fa = fa.replace(det, 'float det=0.;')
    elif floor is not None:
        fa = fa.replace(shipped, 'mix(1.,%s,lod)' % floor)
    return vert, fa


def render(s, vert, fa, probe, scene, dpr=1, r0=0, r1=H):
    anchor = ANCHOR_N if probe[1] == 'n' else ANCHOR_HV
    js = (JS.replace('__VERT__', json.dumps(vert))
            .replace('__FS__', json.dumps(fa.replace(anchor, probe[0])))
            .replace('__RW__', str(W)).replace('__RH__', str(H)).replace('__SC__', str(float(scene)))
            .replace('__DPR__', str(dpr)).replace('__R0__', str(r0)).replace('__R1__', str(r1)))
    b64 = s.evaluate('(function(){try{return (' + js + ')}catch(e){return "ERR "+(e&&e.message||e)}})()')
    if b64 is None or str(b64).startswith('ERR '):
        raise SystemExit('farslope: the probe did not run: %s' % b64)
    a = np.frombuffer(base64.b64decode(b64), dtype=np.uint8).reshape((r1 - r0) * dpr, dpr * W, 4).astype(np.float64)
    if a.max() == 0:
        raise SystemExit('farslope: the probe read back an empty buffer - the viewport is outside the drawing buffer')
    return a[::-1]


def dec(a, ch, full):
    return (a[..., ch] + a[..., ch + 1] / 255.0) / 255.0 * full


def bands():
    top = HORIZON + OFFSET
    rows = H - top
    return [(top + int(i * rows / NB), top + int((i + 1) * rows / NB)) for i in range(NB)]


def main():
    argv = sys.argv[1:]
    scene = float(argv[argv.index('--scene') + 1]) if '--scene' in argv else 0.0

    def go(s):
        s.goto('file://' + os.path.join(ROOT, 'index.html'), 2.6)
        s.evaluate(capture.STRIP_JS % {'CELL': capture.CELL, 'NCELL': capture.NCELL,
                                       'BITS': json.dumps([0] * capture.NCELL)})
        out = {}
        for tag, floor in (('ship', None), ('floor12', '.12'), ('nodet', 'NODET')):
            vert, fa = frags(floor)
            out[tag] = {'slope': render(s, vert, fa, (FS_SLOPE, 'n'), scene)}
            if tag != 'nodet':
                out[tag]['dist'] = render(s, vert, fa, (FS_DIST, 'n'), scene)
                out[tag]['spec'] = render(s, vert, fa, (FS_SPEC, 'hv'), scene)
        vert, fa = frags(None)
        out['dpr3'] = render(s, vert, fa, (FS_SLOPE, 'n'), scene, dpr=3, r0=bands()[0][0], r1=bands()[0][1])
        return out

    R = cdp.with_session(W, H, 3, go)

    sx = dec(R['ship']['slope'], 0, 2 * SCALE) - SCALE
    sz = dec(R['ship']['slope'], 2, 2 * SCALE) - SCALE
    dist = dec(R['ship']['dist'], 0, 1200.0)
    eye = float(np.median(dec(R['ship']['dist'], 2, 10.0)))
    dot = dec(R['ship']['spec'], 0, 2.0) - 1.0
    k = dec(R['ship']['spec'], 2, 1300.0)
    spec = np.power(np.clip(dot, 0, None), np.clip(k, 1, None))

    print('farslope  scene %.0f  %dx%d  horizon row %d (from the frame)  eye height %.3f m' % (scene, W, H, HORIZON, eye))
    print('  slope encode +-%.1f at 16 bit;  share of pixels at the rail %.4f'
          % (SCALE, float(np.mean(np.abs(sx) > 0.98 * SCALE))))

    print('\n  band   rows      dist m (med)   tilt sigma   rms tilt   k med   lobe half   sigma/lobe   spec CV   above half')
    print('                                     deg, x / z        deg             deg')
    for i, (r0, r1) in enumerate(bands(), 1):
        s_ = slice(r0, r1)
        sxx, szz = sx[s_], sz[s_]
        sig, sigz = float(np.degrees(sxx.std())), float(np.degrees(szz.std()))
        rms = float(np.degrees(np.arctan(np.sqrt(np.mean(sxx ** 2 + szz ** 2)))))
        km = float(np.median(k[s_]))
        hw = float(np.degrees(np.arccos(0.5 ** (1.0 / km))))
        sp = spec[s_]
        cv = float(sp.std() / sp.mean()) if sp.mean() > 0 else float('nan')
        gl = float(np.mean(sp > 0.5 * sp.max())) if sp.max() > 0 else float('nan')
        print('  %2d   %4d-%4d   %9.1f      %5.2f / %5.2f   %6.2f   %5.0f     %5.2f        %5.2f     %6.3f   %8.4f'
              % (i, r0, r1, float(np.median(dist[s_])), sig, sigz, rms, km, hw, sig / hw, cv, gl))

    b1 = bands()[0]
    d3 = dec(R['dpr3'], 0, 2 * SCALE) - SCALE
    print('\n  band 1 at the device sampling (dpr 3, %d rows x %d px): tilt sigma %.2f deg, against %.2f deg at dpr 1'
          % (d3.shape[0], d3.shape[1], float(np.degrees(d3.std())), float(np.degrees(sx[slice(*b1)].std()))))

    print('\n  THE CONTROLS, x-tilt sigma in degrees. .30 is shipped (arm M2), .12 is the floor it replaced, nodet is a')
    print('  diagnostic build with the detail layer forced off - it must collapse the mid field or this probe is blind.')
    print('  band     .30     .12  change    nodet  change')
    for i, (r0, r1) in enumerate(bands(), 1):
        a = float(np.degrees((dec(R['ship']['slope'], 0, 2 * SCALE)[r0:r1] - SCALE).std()))
        b = float(np.degrees((dec(R['floor12']['slope'], 0, 2 * SCALE)[r0:r1] - SCALE).std()))
        c = float(np.degrees((dec(R['nodet']['slope'], 0, 2 * SCALE)[r0:r1] - SCALE).std()))
        print('  %2d     %6.2f  %6.2f  %+6.1f%%   %6.2f  %+6.1f%%' % (i, a, b, 100 * (b / a - 1), c, 100 * (c / a - 1)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
