"""fbmprof: which of the eleven fbm evaluations per pixel actually carries the cost.

WHY. waveN evaluates fbm eleven times per pixel - three for the chop gradient, three for the second
octave, two for the facet crease, three for the near cap - and at five octaves that is 55 noise
evaluations. Dropping an octave everywhere was measured and rejected: it costs the same as shipped and
softens the glints. The question this answers is whether the eleven are evenly expensive (no surgical cut
exists, stop looking) or whether a few carry most of it.

HOW. Each call site in turn is replaced by the constant 0.5 - a value fbm returns - and the frame is
timed and photographed. The cost difference from shipped is that call's share; the pixel difference is its
share of the look. Everything else is the shipped build.

WHY ONE SESSION AND MIN-OF-TWO. A first attempt measured each variant in its own browser session and the
baseline came back at 1,589 ms while the variants read 1,310 to 1,420 - the first session on a cold box is
contaminated, and the spread was larger than any single call's share. So every page is measured twice in
ONE session and the minimum is taken: contention only ever adds time, so the minimum is the honest figure,
and a shared session removes the cold-start bias.

    python3 tests/fbmprof.py [--passes K] [--size WxH]
"""
import json, os, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cdp, steps

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
PHONE = steps.PHONE

# every fbm call site in waveN, in source order, with the label of what it feeds
CALLS = [
    ('chop n0', 'fbm(dq)'),
    ('chop nx', 'fbm(dq+vec2(e,0.))'),
    ('chop nz', 'fbm(dq+vec2(0.,e))'),
    ('octave2 m0', 'fbm(dq2)'),
    ('octave2 mx', 'fbm(dq2+vec2(e,0.))'),
    ('octave2 mz', 'fbm(dq2+vec2(0.,e))'),
    ('facet f0', 'fbm(dq4)'),
    ('facet fx', 'fbm(dq4+vec2(.3*K,0.))'),
    ('nearcap q0', 'fbm(dq3)'),
    ('nearcap qx', 'fbm(dq3+vec2(.6,0.))'),
    ('nearcap qz', 'fbm(dq3+vec2(0.,.6))'),
]

COST1 = """
(function(){
  try {
    var c = document.getElementById('sea');
    var gl = c.getContext('webgl2');
    if (!gl) return JSON.stringify({error: 'no-context'});
    var px = new Uint8Array(4), K = %(K)d, w = %(W)d, h = %(H)d;
    var sync = function(){ gl.readPixels(0,0,1,1,gl.RGBA,gl.UNSIGNED_BYTE,px); };
    c.width = w; c.height = h; gl.viewport(0, 0, w, h);
    gl.drawArrays(gl.TRIANGLES, 0, 3); sync();
    var t0 = performance.now();
    for (var i = 0; i < K; i++) gl.drawArrays(gl.TRIANGLES, 0, 3);
    sync();
    return JSON.stringify({px: w * h, ms: (performance.now() - t0) / K});
  } catch (e) { return JSON.stringify({error: e.message}); }
})()
"""

PIN = """(function(){
  Object.defineProperty(window,'__t',{configurable:true,get:function(){
    return 12 - 10. - ((window.__probe && window.__probe.elapsed) || 0); }});
  window.__scene = 1; return 'pinned'; })()"""


def build_all():
    src = open(os.path.join(ROOT, 'shader.js')).read()
    pages = []
    for i, (name, pattern) in enumerate([('shipped', None)] + CALLS):
        if pattern is None:
            pages.append(('shipped', os.path.join(HERE, 'perfgpu.html'), None))
            continue
        assert src.count(pattern) == 1, '%s appears %d times' % (pattern, src.count(pattern))
        js = 'shader-fbmprof-%d.js' % i
        html = 'fbmprof-%d.html' % i
        open(os.path.join(HERE, js), 'w').write(
            src.replace(pattern, '0.5') + '\nwindow.__variant=%s;\n' % json.dumps(name))
        open(os.path.join(HERE, html), 'w').write(steps.PAGE % {'shader': js})
        pages.append((name, os.path.join(HERE, html), (js, html)))
    return pages


def main():
    argv = sys.argv[1:]
    passes = int(argv[argv.index('--passes') + 1]) if '--passes' in argv else 3
    size = argv[argv.index('--size') + 1] if '--size' in argv else '448x280'
    w, h = [int(v) for v in size.split('x')]

    only = None
    if '--only' in argv:
        only = set(argv[argv.index('--only') + 1].split(','))
    store = '/tmp/fbmprof2.json'
    prev = json.load(open(store)) if os.path.exists(store) else {}
    if '--report' in argv:
        merged = prev
        base_ms = merged['shipped']['ms']
        base = steps.luminance(merged['shipped']['png'])
        rows = []
        for name, _ in CALLS:
            if name not in merged:
                continue
            l = steps.luminance(merged[name]['png'])
            hh = min(l.shape[0], base.shape[0])
            crop = slice(int(hh * 0.45), hh)
            d = abs(l[crop] - base[crop])
            rows.append((name, merged[name]['ms'], (base_ms - merged[name]['ms']) / base_ms * 100,
                         float(d.mean()), int((d > 0.05).sum())))
        rows.sort(key=lambda r: -r[2])
        print('baseline (min of the visits): %.1f ms per pass' % base_ms)
        print('  call site      ms      share of frame   mean look diff   px >5 per cent')
        for name, ms, share, d, big in rows:
            print('  %-13s %7.1f  %12.1f %%  %14.4f  %15d' % (name, ms, share, d, big))
        print('  the eleven together account for %.1f per cent of the frame'
              % sum(r[2] for r in rows))
        return 0

    pages = [pg for pg in build_all()
             if only is None or pg[0] in only]
    if 'shipped' in prev and not (only and 'shipped' in only):
        pages = [pg for pg in pages if pg[0] != 'shipped']
    best = {}
    shots = {}
    try:
        def go(s):
            for rep in range(2):
                for name, page, _ in pages:
                    s.goto('file://' + page, 1.2)
                    m = json.loads(s.evaluate(COST1 % {'K': passes, 'W': w, 'H': h}) or '{}')
                    if 'ms' not in m:
                        raise SystemExit('%s produced no cost (%s)' % (name, m.get('error')))
                    if name not in best or m['ms'] < best[name]:
                        best[name] = m['ms']
                    if rep == 0:
                        s.evaluate(PIN)
                        time.sleep(0.25)
                        s.evaluate('window.__pauseMotion = true')
                        time.sleep(0.08)
                        out = '/tmp/fbmprof-%s.png' % name.replace(' ', '-')
                        s.screenshot(out)
                        shots[name] = out
            return best
        cdp.with_session(PHONE[0], PHONE[1], PHONE[2], go)
    finally:
        for _, _, made in pages:
            if made:
                for f in made:
                    p = os.path.join(HERE, f)
                    if os.path.exists(p):
                        os.unlink(p)

    merged = dict(prev)
    for name, ms in best.items():
        merged[name] = {'ms': ms, 'png': shots.get(name, prev.get(name, {}).get('png'))}
    json.dump(merged, open(store, 'w'))
    if only is not None:
        print('%d of %d measured; run --report when done' % (len(merged), len(CALLS) + 1))
        return 0
    best = {k: v['ms'] for k, v in merged.items()}
    shots = {k: v['png'] for k, v in merged.items() if v.get('png')}
    base_ms = best['shipped']
    base = steps.luminance(shots['shipped'])
    print('baseline (min of 2 visits): %.1f ms per pass at %d px' % (base_ms, w * h))
    rows = []
    for name, _ in CALLS:
        ms = best[name]
        l = steps.luminance(shots[name])
        hh = min(l.shape[0], base.shape[0])
        crop = slice(int(hh * 0.45), hh)
        d = abs(l[crop] - base[crop])
        rows.append((name, ms, (base_ms - ms) / base_ms * 100, float(d.mean()),
                     int((d > 0.05).sum())))
    rows.sort(key=lambda r: -r[2])
    print('  call site      ms      share of frame   mean look diff   px >5 per cent')
    for name, ms, share, d, big in rows:
        print('  %-13s %7.1f  %12.1f %%  %14.4f  %15d' % (name, ms, share, d, big))
    tot = sum(r[2] for r in rows)
    print('  the eleven together account for %.1f per cent of the frame' % tot)
    return 0


if __name__ == '__main__':
    sys.exit(main())
