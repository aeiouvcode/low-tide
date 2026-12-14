"""abfb: compare two shaders at the framebuffer, in one page, with identical uniforms.

WHY THIS EXISTS. Two measurements in this lane were wrong for instrument reasons and both looked like
findings:

1. The film grain is seeded from the wall clock - `hash(gl_FragCoord.xy+floor(tg*11.))` - so two screenshots
   of the SAME shader differ by up to 4 of 255 in the sky. Every "the far band moved" reading taken from a
   screenshot pair was that grain, and the failed bit-identity test (P4) was that grain too. Freezing the
   grain term made an A/A pair bit-identical (max delta 0), which is the only reason to believe any
   difference that survives it.

2. A CDP screenshot is a 3.53x bilinear upscale of the canvas (1236x2745 from a 350x777 framebuffer), so a
   large change in the near water bleeds into neighbouring screenshot pixels. Classifying screenshot pixels
   by a probe read from the same upscale put 7,810 far-water pixels in the "outside the gate" bucket when
   the framebuffer had 6 - all of them at the boundary, all 1 of 255.

So this file never compares screenshots. It compiles both shaders into one page, sets the same uniform
values on both (including a fixed tg), draws each to the default framebuffer and reads it back with
readPixels at native resolution.

THE PASS CONDITION. A gate that is zero at or beyond distance D must leave the far field BIT-IDENTICAL: no
pixel at dist >= D may differ at all. The A/A control runs first and must be bit-identical, otherwise the
harness refuses (exit 2) rather than reporting a difference it cannot attribute.

    python3 tests/abfb.py --arm /downloads/lt46/shader-arm.js --times 6,10.15,12
"""
import json, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cdp

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SHIPPED = os.path.join(ROOT, 'shader.js')
FOAM = "    float foamMask=fbm(hit.xz*.3+vec2(t*.1,0.))*.75+fbm(hit.xz*.09+vec2(0.,t*.05))*.6;"
MARCH = '  float dist=march(ro,rd,hit);'
PROBE = MARCH + "\n    frag=vec4(clamp(dist/256.,0.,1.), dist>0.?1.:0., 0., 1.0); return;"
GATE_M = 32          # metres: two metres clear of the 30 m gate edge, one probe step is 1 m

JS = """
(function(){
 var gl=window.__gl, W=gl.drawingBufferWidth, H=gl.drawingBufferHeight;
 var p0=gl.getParameter(gl.CURRENT_PROGRAM);
 function U(n){var l=gl.getUniformLocation(p0,n);return l?gl.getUniform(p0,l):null;}
 var res=U('res'), tt=U('t'), sc=U('scene'), sea=U('sea');
 var VS=%(vert)s;
 function mk(fs){var p=gl.createProgram();
  var v=gl.createShader(gl.VERTEX_SHADER);gl.shaderSource(v,VS);gl.compileShader(v);
  var f=gl.createShader(gl.FRAGMENT_SHADER);gl.shaderSource(f,fs);gl.compileShader(f);
  if(!gl.getShaderParameter(f,gl.COMPILE_STATUS))throw new Error('frag '+gl.getShaderInfoLog(f));
  gl.attachShader(p,v);gl.attachShader(p,f);gl.linkProgram(p);
  if(!gl.getProgramParameter(p,gl.LINK_STATUS))throw new Error('link '+gl.getProgramInfoLog(p));
  return p;}
 function run(p){gl.useProgram(p);
  gl.uniform2f(gl.getUniformLocation(p,'res'),res[0],res[1]);
  gl.uniform1f(gl.getUniformLocation(p,'t'),tt);
  gl.uniform1f(gl.getUniformLocation(p,'scene'),sc);
  gl.uniform1f(gl.getUniformLocation(p,'tg'),12.0);
  gl.uniform3f(gl.getUniformLocation(p,'sea'),sea[0],sea[1],sea[2]);
  gl.viewport(0,0,W,H);gl.drawArrays(gl.TRIANGLES,0,3);
  var b=new Uint8Array(W*H*4);gl.readPixels(0,0,W,H,gl.RGBA,gl.UNSIGNED_BYTE,b);return b;}
 var pA=mk(%(fA)s), pB=mk(%(fB)s), pD=mk(%(fD)s);
 var A1=run(pA), A2=run(pA), A=A1, B=run(pB), D=run(pD);
 gl.useProgram(p0);
 var N=W*H, out={w:W,h:H,t:tt,aa:0,aaMax:0};
 for(var i=0;i<N;i++){var k=i*4;
  var dd=Math.max(Math.abs(A1[k]-A2[k]),Math.abs(A1[k+1]-A2[k+1]),Math.abs(A1[k+2]-A2[k+2]));
  if(dd>0)out.aa++;if(dd>out.aaMax)out.aaMax=dd;}
 function fbrow(i){return H-1-Math.round(i*H/2745.0);}
 function band(iy0,iy1){var y0=Math.min(fbrow(iy1),fbrow(iy0)),y1=Math.max(fbrow(iy1),fbrow(iy0));
  var n=0,dn=0,md=0,wn=0,sa=0,sb=0,ds=[],sat=0;
  for(var y=y0;y<=y1;y++)for(var x=0;x<W;x++){var k=(y*W+x)*4;
   var r=A[k]/255,g=A[k+1]/255,b=A[k+2]/255; sa+=0.2126*r+0.7152*g+0.0722*b;
   var mx=Math.max(r,g,b),mn=Math.min(r,g,b); sat+=mx>0?(mx-mn)/mx:0;
   var r2=B[k]/255,g2=B[k+1]/255,b2=B[k+2]/255; sb+=0.2126*r2+0.7152*g2+0.0722*b2;
   n++; if(D[k+1]>200){wn++;ds.push(D[k]*256/255);}
   var dd=Math.max(Math.abs(A[k]-B[k]),Math.abs(A[k+1]-B[k+1]),Math.abs(A[k+2]-B[k+2]));
   if(dd>0)dn++; if(dd>md)md=dd;}
  ds.sort(function(p,q){return p-q;});
  var q=function(f){return ds.length?Math.round(ds[Math.min(ds.length-1,Math.floor(f*ds.length))]):-1;};
  return {rows:[y0,y1],px:n,water:wn,diff:dn,maxd:md,La:sa/n,Lb:sb/n,sat:sat/n,d10:q(.1),d50:q(.5),d90:q(.9)};}
 out.sky=band(100,400);out.far=band(1100,1400);out.mid=band(1700,1900);
 out.near=band(2350,2550);out.front=band(2510,2550);out.back=band(2350,2390);
 var g=0,gd=0,md2=0,bmin=999;
 for(var i=0;i<N;i++){var k=i*4;if(D[k+1]<200)continue;var d=D[k]*256/255;if(d<%(gate)d)continue;g++;
  if(d<bmin)bmin=d;
  var dd=Math.max(Math.abs(A[k]-B[k]),Math.abs(A[k+1]-B[k+1]),Math.abs(A[k+2]-B[k+2]));
  if(dd>0)gd++;if(dd>md2)md2=dd;}
 out.outside=[g,gd,md2,bmin];
 return JSON.stringify(out);
})()
"""


def sources(arm_path):
    a = open(SHIPPED).read()
    b = open(arm_path).read()
    fa = a.split("const fragment=`", 1)[1].split("`;", 1)[0]
    fb = b.split("const fragment=`", 1)[1].split("`;", 1)[0]
    vert = a.split("const vertex=`", 1)[1].split("`;", 1)[0]
    assert fa.count(MARCH) == 1 and fa.count(FOAM) == 1
    assert fb != fa, 'the arm is identical to the shipped shader'
    return vert, fa, fb, fa.replace(MARCH, PROBE)


def main():
    arm = None
    times = [12.0]
    for i, a in enumerate(sys.argv):
        if a == '--arm':
            arm = sys.argv[i + 1]
        if a == '--times':
            times = [float(x) for x in sys.argv[i + 1].split(',')]
    if not arm:
        raise SystemExit(__doc__)
    vert, fa, fb, fd = sources(arm)
    js = JS % {'vert': json.dumps(vert), 'fA': json.dumps(fa), 'fB': json.dumps(fb),
               'fD': json.dumps(fd), 'gate': GATE_M}
    import time

    def go(s):
        s.goto('file://' + os.path.abspath(os.path.join(ROOT, 'index.html')), 2.6)
        outs = []
        for T in times:
            s.evaluate("window.__t=%f-10.-((window.__probe&&window.__probe.elapsed)||0);window.__scene=0;'p'" % T)
            before = int(float(s.evaluate('String((window.__probe&&window.__probe.frames)||0)')))
            dl = time.time() + 5
            while time.time() < dl:
                if int(float(s.evaluate('String((window.__probe&&window.__probe.frames)||0)'))) >= before + 2:
                    break
                time.sleep(0.02)
            s.evaluate("window.__pauseMotion=true;'p'")
            outs.append(json.loads(s.evaluate(js)))
            s.evaluate("window.__pauseMotion=false;'r'")
        return outs

    outs = cdp.with_session(412, 915, 3, go)
    bad = 0
    for o in outs:
        print('--- t = %.3f   framebuffer %dx%d ---' % (o['t'], o['w'], o['h']))
        print('  A/A control: differing px %d, max delta %d' % (o['aa'], o['aaMax']))
        if o['aa']:
            print('  REFUSED: the same shader twice is not bit-identical, so no difference below can be attributed')
            bad = 2
            continue
        print('  %-6s %-10s %-6s %-6s %-5s %-16s %-8s %-8s %+8s %-6s'
              % ('band', 'fb rows', 'water', 'diff', 'maxd', 'dist p10/50/90', 'L shipped', 'L arm', 'dL', 'sat'))
        for nm in ('sky', 'far', 'mid', 'near', 'front', 'back'):
            v = o[nm]
            print('  %-6s %3d-%-6d %-6d %-6d %-5d %-16s %.4f   %.4f   %+7.1f%% %.3f'
                  % (nm, v['rows'][0], v['rows'][1], v['water'], v['diff'], v['maxd'],
                     '%d/%d/%d m' % (v['d10'], v['d50'], v['d90']), v['La'], v['Lb'],
                     100 * (v['Lb'] / v['La'] - 1) if v['La'] else 0.0, v['sat']))
        g, gd, md, bmin = o['outside']
        print('  outside the gate (dist >= %d m): water px %d, differing %d, max delta %d (nearest %d m)'
              % (GATE_M, g, gd, md, bmin))
        fr = o['front']['Lb'] / o['front']['La'] - 1
        bk = o['back']['Lb'] / o['back']['La'] - 1
        print('  front/back rise: front %+.2f%%, back %+.2f%%, ratio %.2f'
              % (100 * fr, 100 * bk, fr / bk if bk else float('inf')))
        if gd:
            print('  FAIL: %d px beyond the gate changed' % gd)
            bad = 1
    raise SystemExit(bad)


if __name__ == '__main__':
    main()
