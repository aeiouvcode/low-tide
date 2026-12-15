"""camprobe: read the camera off the RUNNING page, and compare it with refdist's replica of the mix chain.

WHY. Every number in the distance table is a band-relative statistic; a band is placed by the horizon; the horizon is
placed by camPitch. refdist.cam_pitch is a PYTHON REPLICA of the three mix() lines in setScene, so the anchor's last
inferred input is the claim that the replica and the shader compute the same number. That claim had never been read
off the page. This reads it, in three parts:

    A  the UNIFORM the page actually feeds        gl.getUniform on the page's own live program
    B  the MIX CHAIN's output, and the value the ray is built from
                                                  probe spliced into the real fragment source, immediately after
                                                  initWaves();setScene(scene); - the same statement the page runs
    C  the REPLICA, refdist.cam_pitch             the thing being checked

The probe replaces the fragment output for one 1-pixel draw:

    v = (camPitch + 1) * 0.5     in [0.33, 0.43] across the whole authored range
    e = v * 65025                two 8-bit channels, so the decode resolves 3e-5 in camPitch
    frag = vec4(floor(e/255)/255, (e - floor(e/255)*255)/255, 0, 1)

CONTROLS. --control reruns B against a build whose dawn camera target is moved from -.17 to -.37, which must move the
probe by exactly that amount at scene 3 and nowhere else; an A/A run of the same source must be bit-identical. An
instrument that has not been seen to move on a build known to be different is not an instrument.

    python3 tests/camprobe.py              # A, B, C
    python3 tests/camprobe.py --control    # B against the moved-camera build, plus A/A
"""
import json, os, sys, time
import cdp, refdist

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ANCHOR = '  initWaves();setScene(scene);'
DAWN = 'camPitch=mix(camPitch,-.17,dawn)'
PROBE = ANCHOR + """
  {float v=(camPitch+1.)*.5;
   float e=v*65025.;
   float r=floor(e/255.);
   frag=vec4(r/255.,(e-r*255.)/255.,0.,1.);return;}
"""

CHAPTERS = [0.0, 1.0, 2.0, 3.0]          # dusk / storm / night / dawn, the four shipped chapters
NAMES = {0.0: 'dusk', 1.0: 'storm', 2.0: 'night', 3.0: 'dawn'}


def sources(mutate=False):
    a = open(os.path.join(ROOT, 'shader.js')).read()
    vert = a.split('const vertex=`', 1)[1].split('`;', 1)[0]
    frag = a.split('const fragment=`', 1)[1].split('`;', 1)[0]
    assert frag.count(ANCHOR) == 1, 'anchor statement moved; camprobe would be probing the wrong place'
    if mutate:
        assert frag.count(DAWN) == 1, 'dawn camera line moved; the control build would not be a control'
        frag = frag.replace(DAWN, 'camPitch=mix(camPitch,-.37,dawn)')
    return vert, frag.replace(ANCHOR, PROBE)


PROBE_JS = """
(function(){var gl=window.__gl,VS=__VERT__,FS=__FS__;
 function sh(t,src){var s=gl.createShader(t);gl.shaderSource(s,src);gl.compileShader(s);
   if(!gl.getShaderParameter(s,gl.COMPILE_STATUS))throw new Error(gl.getShaderInfoLog(s));return s;}
 var p=gl.createProgram();gl.attachShader(p,sh(gl.VERTEX_SHADER,VS));gl.attachShader(p,sh(gl.FRAGMENT_SHADER,FS));
 gl.linkProgram(p);
 if(!gl.getProgramParameter(p,gl.LINK_STATUS))throw new Error(gl.getProgramInfoLog(p));
 gl.useProgram(p);
 var c=gl.canvas;if(c.width!==8||c.height!==8){c.width=8;c.height=8;}
 gl.uniform2f(gl.getUniformLocation(p,'res'),412.,915.);
 gl.uniform1f(gl.getUniformLocation(p,'t'),12.);gl.uniform1f(gl.getUniformLocation(p,'tg'),12.);
 gl.uniform3f(gl.getUniformLocation(p,'sea'),1.,1.,0.);
 var out=[];
 __SCENES__.forEach(function(s){
  gl.uniform1f(gl.getUniformLocation(p,'scene'),s);
  gl.viewport(0,0,8,8);gl.drawArrays(gl.TRIANGLES,0,3);
  var b=new Uint8Array(4);gl.readPixels(0,0,1,1,gl.RGBA,gl.UNSIGNED_BYTE,b);
  out.push([b[0],b[1]]);});
 return JSON.stringify(out);})()
"""

READ_UNIFORM = """
(function(){var gl=window.__gl;var p=gl.getParameter(gl.CURRENT_PROGRAM);
 if(!p)return 'no-current-program';
 var l=gl.getUniformLocation(p,'scene');
 if(!l)return 'no-scene-uniform';
 return JSON.stringify({uniform:gl.getUniform(p,l),scene:window.__scene});})()
"""


def decode(rg):
    r, g = rg
    return 2.0 * ((r * 255 + g) / 65025.0) - 1.0


def probe(scenes, mutate=False):
    vert, frag = sources(mutate)
    js = (PROBE_JS.replace('__VERT__', json.dumps(vert)).replace('__FS__', json.dumps(frag))
                  .replace('__SCENES__', json.dumps(scenes)))

    def go(s):
        s.goto('file://' + os.path.join(ROOT, 'index.html'), 2.4)
        return json.loads(s.evaluate(js))
    return cdp.with_session(1024, 768, 1, go)


def uniforms(scenes):
    """The scene uniform as the PAGE set it, read off the page's own live program."""
    def go(s):
        s.goto('file://' + os.path.join(ROOT, 'index.html'), 2.4)
        out = []
        for sc in scenes:
            s.evaluate('window.__scene=%r;' % sc)
            time.sleep(0.12)
            out.append(json.loads(s.evaluate(READ_UNIFORM)))
        return out
    return cdp.with_session(1024, 768, 1, go)


def main():
    scenes = sorted(set(CHAPTERS) | set(refdist.SCENES))
    uni = uniforms(scenes)
    raw = probe(scenes)
    print('camPitch off the running page against refdist.cam_pitch')
    print('  scene    chapter   page scene uniform   camPitch (shader)   replica    difference')
    worst = 0.0
    for sc, u, rg in zip(scenes, uni, raw):
        cp = decode(rg)
        rf = refdist.cam_pitch(sc)
        worst = max(worst, abs(cp - rf))
        print('  %-6s  %-8s  %+0.5f              %+0.6f          %+0.5f    %+0.6f'
              % (sc, NAMES.get(sc, ''), u['uniform'], cp, rf, cp - rf))
    print('  worst |difference| = %.6f   (the probe resolves 0.00003; one 8-bit channel would resolve 0.0078)' % worst)

    if '--control' in sys.argv:
        print()
        moved = probe(scenes, mutate=True)
        print('  CONTROL  dawn camera target -.17 -> -.37 in the fragment source')
        print('  scene    as shipped    control build    movement')
        for sc, a, b in zip(scenes, raw, moved):
            ca, cb = decode(a), decode(b)
            print('  %-6s  %+0.6f      %+0.6f        %+0.6f' % (sc, ca, cb, cb - ca))
        print()
        again = probe(scenes)
        print('  A/A      same source twice: %s' % ('BIT-IDENTICAL' if again == raw else 'DIFFERS'))
    return worst


if __name__ == '__main__':
    main()
