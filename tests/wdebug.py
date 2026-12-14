"""Build a normal-field debug shader from a real one, by three asserted edits.

    python3 tests/wdebug.py <shader.js> <out.js>

The water work's finding is a claim about the DISTRIBUTION OF SURFACE NORMALS, so the thing to
measure is the normal field itself, not a shade of it. This writes the same fragment shader with
its final output replaced by the normal at the hit point, so every other line - the wave sum, the
chop octaves, the LOD, the march - is the same code that draws the sea.

Encoding: frag.rgb = n*0.5+0.5. The canvas is created without alpha, so the sky flag cannot ride in
frag.a: it is written as n = (0,-1,0) instead, which encodes to (128,0,128) and is unmistakable
against a water normal, whose green channel is always near 255. The normal is recovered by
n = 2*rgb-1 and checked for unit length before it is used.

Nothing here touches the product shader; the output goes to /tmp.
"""
import sys, hashlib

EDITS = [
    ('  vec3 col;vec3 hit;',
     '  vec3 col;vec3 hit;vec3 nrm=vec3(0.,-1.,0.);'),
    ('    vec3 n=waveN(hit.xz,.35);',
     '    vec3 n=waveN(hit.xz,.35);nrm=n;'),
    ('  frag=vec4(col+gr,1.);',
     '  frag=vec4(nrm*0.5+0.5,1.);'),
]


def main():
    src = open(sys.argv[1]).read()
    for old, new in EDITS:
        n = src.count(old)
        assert n == 1, 'edit target appears %d times, expected 1: %r' % (n, old)
        src = src.replace(old, new)
    open(sys.argv[2], 'w').write(src)
    print('debug shader %s sha256 %s (from %s %s)'
          % (sys.argv[2], hashlib.sha256(src.encode()).hexdigest(),
             sys.argv[1], hashlib.sha256(open(sys.argv[1], 'rb').read()).hexdigest()[:16]))


if __name__ == '__main__':
    main()
