"""poscontrol: the positive control as a gate. Every build in the canonical sweep must be a DIFFERENT shader.

THIS IS WHAT THE PRE-COMMIT HOOK RUNS, beside the strip. It exists because four identical builds once produced a tidy table
showing that a term does nothing, and that table was indistinguishable in shape from a real finding. It builds the
canonical set of variants the lane measures against - the shipped shader and the one-term-off builds the bisect uses - and
refuses if any two hash the same.

No render, no network, no credential: it constructs the fragments and hashes them. Exit 0 = all distinct.

    python3 tests/poscontrol.py
"""
import os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import patchlib as P

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# every anchor here must exist exactly once in the shipped shader; the sweep is the bisect's, plus the shipped build
TERMS = {
    'reflection off': ('vec3 refl=sky(r,rough)*mix(1.,.72,smoothstep(24.,7.,dist));', 'vec3 refl=vec3(0.);'),
    'specular off': ('col+=sunCol*spec*bandBump*(1.-cloudCov*.5);', 'col+=vec3(0.);'),
    'bump off': ('float bandBump=mix(1.,4.5,smoothstep(16.,22.,dist)*smoothstep(40.,30.,dist));',
                 'float bandBump=1.;'),
    'fog off': ('float fog=1.-exp(-dist*.004*(1.+fogAmt*6.));', 'float fog=0.;'),
    'body off': ('vec3 body=mix(deep,shallow,clamp(crest*.8,0.,1.))*0.16;', 'vec3 body=vec3(0.);'),
    'sss off': ('body+=mix(sunCol,vec3(.05,.35,.3),.55)*sss*.3*(1.-nightF*.6);', 'body+=vec3(0.);'),
    'foam off': ('col=mix(col,foamCol,foam*.8);', 'col=col;'),
}


def main():
    src = open(os.path.join(ROOT, 'shader.js')).read()
    base = src.split('const fragment=`', 1)[1].split('`;', 1)[0]
    builds = {'ship': base}
    for name, (old, new) in TERMS.items():
        builds[name] = P.sub(base, old, new, name)
    try:
        hashes = P.distinct(builds, 'the canonical sweep')
    except AssertionError as e:
        print('poscontrol: FAIL - %s' % e)
        return 1
    print('poscontrol: %d builds, %d distinct shaders. PASS' % (len(builds), len(set(hashes.values()))))
    for k, h in hashes.items():
        print('  %-16s %s' % (k, h))
    return 0


if __name__ == '__main__':
    sys.exit(main())
