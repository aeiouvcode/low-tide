"""levers: capture an arm defined by a LIST of shader patches, on the pinned clock.

WHY NOT tcap.py. tcap takes one anchor/replacement pair; the lagged-sky arm needs
four edits (declare the sky's time variable, use it inside sky(), seed it with the
true time in main, and set it back only around the reflection call). Rather than
weaken the arm to one line, this file applies a list in order, each anchored, each
asserted present and non-empty, and then uses tcap's own page construction,
pinned-clock capture and distinctness assertion so the frames stay comparable.

  python3 tests/levers.py <arm> <k_from> <k_to>
"""
import os, sys, time
sys.path.insert(0, '/downloads/lt57/tests')
import tcap, cdp

OLD_FRES = 'float fres=.02+.98*pow(1.-max(dot(-rd,n),0.),5.);'
OLD_ROUGH = 'float rough=smoothstep(40.,240.,length(hit.xz));'
OLD_REFL = 'vec3 refl=sky(r,rough)*mix(1.,.72,smoothstep(24.,7.,dist));'
SKY_DECL = ('uniform vec2 res;uniform float t;', 'uniform vec2 res;uniform float t;float tSky;')
SKY_USE = ('vec2(t*.02*windSpd,0.)', 'vec2(tSky*.02*windSpd,0.)')
SKY_SEED = ('void main(){\n  initWaves();setScene(scene);',
            'void main(){tSky=t;\n  initWaves();setScene(scene);')

def lag(L):
    return [SKY_DECL, SKY_USE, SKY_SEED,
            (OLD_REFL, 'tSky=t-%s;' % L + OLD_REFL)]

ARMS = {
    'f3':   [(OLD_FRES, 'float fres=.02+.98*pow(1.-max(dot(-rd,n),0.),3.);')],
    'f8':   [(OLD_FRES, 'float fres=.02+.98*pow(1.-max(dot(-rd,n),0.),8.);')],
    'r120': [(OLD_ROUGH, 'float rough=smoothstep(40.,120.,length(hit.xz));')],
    'r480': [(OLD_ROUGH, 'float rough=smoothstep(40.,480.,length(hit.xz));')],
    'l035': lag('.35'),
    'l070': lag('.70'),
}

def page_list(tag, patches):
    p = tcap.page(patches[0], tag)
    h = open(p).read()
    for old, new in patches[1:]:
        assert old, 'empty anchor refused'
        assert old in h, 'anchor missing: %r' % old[:60]
        h = h.replace(old, new, 1)
    open(p, 'w').write(h)
    return p

def run(s, tag, a, b):
    patches = ARMS[tag]
    d = '/downloads/lt-tclock-%s' % tag; os.makedirs(d, exist_ok=True)
    pg = page_list(tag, patches)
    # CACHE-BUSTER, AND IT IS NOT COSMETIC. On 17 Dec the two lagged-sky arms captured frames that were
    # byte-identical to the roughness arm before them: the browser never loaded the new page, so the run measured
    # the PREVIOUS arm and the within-set distinctness check passed on it. The query is the page's own hash, so a
    # page that did not change cannot be mistaken for one that did, and a page that did change cannot be cached.
    import hashlib
    s.goto('file://%s?cb=%s' % (pg, hashlib.sha256(open(pg, 'rb').read()).hexdigest()[:12]), 3.0)
    s.evaluate('window.__t = %s;' % tcap.T0)
    time.sleep(0.6)
    s.screenshot('/tmp/warmup.png'); os.remove('/tmp/warmup.png')
    for k in range(a, b):
        f = os.path.join(d, '%02d.png' % k)
        if os.path.exists(f):
            print('k=%d present, skipped' % k); continue
        t = time.time()
        s.evaluate('window.__t = %s;' % (tcap.T0 + k * tcap.DT))
        time.sleep(0.35)
        s.screenshot(f)
        print('k=%02d  declared t %.1f s  captured in %.2f s' % (k, tcap.T0 + k * tcap.DT, time.time() - t))
    tcap.assert_distinct(tag)
    os.remove(pg)

if __name__ == '__main__':
    arm, a, b = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
    cdp.with_session(412, 915, 2.626, lambda s: run(s, arm, a, b))
