"""abfb: compare two shaders at the framebuffer, in one page, with identical uniforms.

THE A/A CONTROL IS A REQUIRED FIRST STEP FOR ANY VISUAL A/B IN THIS PROJECT. The film grain is seeded from the
wall clock - `hash(gl_FragCoord.xy+floor(tg*11.))` - so two screenshots of the SAME shader differ by up to 4 of
255 in the sky. Every screenshot-based A/B in this project that skipped this control was measuring grain. Two
instrument faults found that way:

1. THE GRAIN. The far-band "leak" of 0.9 per cent, and the 3.8 per cent leak of the earlier 130..14 m gate,
   were the grain. Freezing that term made an A/A pair bit-identical (max delta 0). This harness sets tg to a
   constant on both programs, runs the same shader twice first, and refuses (exit 2) if that pair differs at
   all - rather than reporting a difference it cannot attribute.

2. THE UPSCALE. A CDP screenshot is a 3.53x bilinear upscale (1236x2745 from a 350x777 framebuffer), so a
   large change in the near water bleeds into neighbouring pixels. Classifying screenshot pixels by a probe
   read from the same upscale put 7,810 far-water pixels outside the gate where the framebuffer has 6.

PASS CONDITIONS, both required:
  P4  a gate that is zero at or beyond D leaves the far field BIT-IDENTICAL: no pixel at dist >= D may differ.
  P3' the near band's mean colour moves TOWARD the bed colour: the Euclidean distance in RGB between the
      near-band mean and the bed colour must FALL. The bed colour is the same shader with `col=bedCol`, so the
      reference is rendered through the identical tail (foam, fog, tonemap, vignette, grain) and the comparison
      is in one colour space. Sign-independent: it holds whether the near band gets brighter or darker.

    python3 tests/abfb.py --arm shader-arm.js --bed --times 6,7,8,9,10,11,12,13,14
"""
import json, os, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cdp

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SHIPPED = os.path.join(ROOT, 'shader.js')
FOAM = "    float foamMask=fbm(hit.xz*.3+vec2(t*.1,0.))*.75+fbm(hit.xz*.09+vec2(0.,t*.05))*.6;"
MARCH = '  float dist=march(ro,rd,hit);'
MIX = '      col=mix(col,shallow,smoothstep(30.,8.,dist));'
PROBE = MARCH + "\n    frag=vec4(clamp(dist/256.,0.,1.), dist>0.?1.:0., 0., 1.0); return;"
GATE_M = 32          # metres: two metres clear of a 30 m gate edge, one probe step is 1 m

JS = """
(function(){
 var gl=window.__gl, W=gl.drawingBufferWidth, H=gl.drawingBufferHeight;
 var p0=gl.getParameter(gl.CURRENT_PROGRAM);
 function U(n){var l=gl.getUniformLocation(p0,n);return l?gl.getUniform(p0,l):null;}
 var res=U('res'), tt=U('t'), sc=U('scene'), sea=U('sea');
 var VS=__VERT__;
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
 var pA=mk(__FA__), pB=mk(__FB__), pD=mk(__FD__), pC=mk(__FBED__);
 var A1=run(pA), A2=run(pA), A=A1, B=run(pB), D=run(pD), C=run(pC);
 gl.useProgram(p0);
 var N=W*H, out={w:W,h:H,t:tt,aa:0,aaMax:0};
 for(var i=0;i<N;i++){var k=i*4;
  var dd=Math.max(Math.abs(A1[k]-A2[k]),Math.abs(A1[k+1]-A2[k+1]),Math.abs(A1[k+2]-A2[k+2]));
  if(dd>0)out.aa++;if(dd>out.aaMax)out.aaMax=dd;}
 function fbrow(i){return H-1-Math.round(i*H/2745.0);}
 function band(iy0,iy1){var y0=Math.min(fbrow(iy1),fbrow(iy0)),y1=Math.max(fbrow(iy1),fbrow(iy0));
  var n=0,dn=0,md=0,wn=0,sa=0,sb=0,ds=[],sat=0;
  var ar=0,ag=0,ab=0,br=0,bg=0,bb=0,cr=0,cg=0,cb=0;
  for(var y=y0;y<=y1;y++)for(var x=0;x<W;x++){var k=(y*W+x)*4;
   ar+=A[k];ag+=A[k+1];ab+=A[k+2]; br+=B[k];bg+=B[k+1];bb+=B[k+2];
   cr+=C[k];cg+=C[k+1];cb+=C[k+2];
   var r=A[k]/255,g=A[k+1]/255,b=A[k+2]/255; sa+=0.2126*r+0.7152*g+0.0722*b;
   var mx=Math.max(r,g,b),mn=Math.min(r,g,b); sat+=mx>0?(mx-mn)/mx:0;
   sb+=0.2126*(B[k]/255)+0.7152*(B[k+1]/255)+0.0722*(B[k+2]/255);
   n++; if(D[k+1]>200){wn++;ds.push(D[k]*256/255);}
   var dd=Math.max(Math.abs(A[k]-B[k]),Math.abs(A[k+1]-B[k+1]),Math.abs(A[k+2]-B[k+2]));
   if(dd>0)dn++; if(dd>md)md=dd;}
  ds.sort(function(p,q){return p-q;});
  var q=function(f){return ds.length?Math.round(ds[Math.min(ds.length-1,Math.floor(f*ds.length))]):-1;};
  var mA=[ar/n,ag/n,ab/n], mB=[br/n,bg/n,bb/n], mC=[cr/n,cg/n,cb/n];
  var eu=function(u,v){return Math.sqrt(Math.pow(u[0]-v[0],2)+Math.pow(u[1]-v[1],2)+Math.pow(u[2]-v[2],2));};
  return {rows:[y0,y1],px:n,water:wn,diff:dn,maxd:md,La:sa/n,Lb:sb/n,sat:sat/n,d10:q(.1),d50:q(.5),d90:q(.9),
          mA:mA,mB:mB,mC:mC,dA:eu(mA,mC),dB:eu(mB,mC)};}
 out.sky=band(100,400);out.far=band(1100,1400);out.mid=band(1700,1900);
 out.near=band(2350,2550);out.front=band(2510,2550);out.back=band(2350,2390);
 var g=0,gd=0,md2=0,bmin=999;
 for(var i=0;i<N;i++){var k=i*4;if(D[k+1]<200)continue;var d=D[k]*256/255;if(d<__GATE__)continue;g++;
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
    assert fa.count(MARCH) == 1 and fa.count(FOAM) == 1, 'shipped shader is not the shape this harness expects'
    assert fb.count(MIX) == 1, 'the arm does not carry the transmission mix line'
    assert fb != fa, 'the arm is identical to the shipped shader'
    fbed = fb.replace(MIX, '      col=bedCol;')
    return vert, fa, fb, fa.replace(MARCH, PROBE), fbed


def main():
    arm, bed, times = None, False, [12.0]
    for i, a in enumerate(sys.argv):
        if a == '--arm':
            arm = sys.argv[i + 1]
        if a == '--times':
            times = [float(x) for x in sys.argv[i + 1].split(',')]
        if a == '--bed':
            bed = True
    if not arm:
        raise SystemExit(__doc__)
    vert, fa, fb, fd, fbed = sources(arm)
    js = (JS.replace('__VERT__', json.dumps(vert)).replace('__FA__', json.dumps(fa))
            .replace('__FBED__', json.dumps(fbed)).replace('__FB__', json.dumps(fb))
            .replace('__FD__', json.dumps(fd)).replace('__GATE__', str(GATE_M)))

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
    print('%6s %6s %8s %10s %10s  %-24s %-24s %s'
          % ('t', 'AApx', 'sky diff', 'out>=%dm' % GATE_M, 'far dL', 'near mean shipped RGB',
             'near mean arm RGB', 'd to bed  shipped -> arm'))
    for o in outs:
        if o['aa']:
            print('REFUSED: the same shader twice is not bit-identical (%d px, max delta %d), so no difference '
                  'below can be attributed' % (o['aa'], o['aaMax']))
            bad = 2
            continue
        n = o['near']
        g, gd, md, bmin = o['outside']
        f = o['far']
        verdict = 'FALLS' if n['dB'] < n['dA'] else 'RISES'
        print('%6.2f %6d %8d %10s %9.1f%%  (%3.0f,%3.0f,%3.0f)        (%3.0f,%3.0f,%3.0f)        '
              '%5.2f -> %5.2f  %s'
              % (o['t'], o['aa'], o['sky']['diff'], '%d/%d' % (gd, g), 100 * (f['Lb'] / f['La'] - 1),
                 n['mA'][0], n['mA'][1], n['mA'][2], n['mB'][0], n['mB'][1], n['mB'][2], n['dA'], n['dB'], verdict))
        print('        bed rendered mean RGB (%3.0f,%3.0f,%3.0f);  luminance shipped %.4f arm %.4f'
              % (n['mC'][0], n['mC'][1], n['mC'][2], n['La'], n['Lb']))
        if gd:
            print('   FAIL P4: %d px beyond the gate changed, max delta %d (nearest %d m)' % (gd, md, bmin))
            bad = 1
        if bed and not n['dB'] < n['dA']:
            print('   FAIL P3\': distance to the bed rose, %.2f -> %.2f' % (n['dA'], n['dB']))
            bad = 1
    raise SystemExit(bad)


if __name__ == '__main__':
    main()
