"""ab: the two candidate reductions, judged on the look at phone size and on cost as a proxy.

WHY THE JUDGEMENT IS ON THE LOOK AND THE INSTRUCTION COUNT, NOT THE MILLISECONDS. Every performance
number in this repo is software rasterisation (SwiftShader on this box) and the product is judged on a
phone. A software rasteriser charges per iteration on one pixel; a GPU charges for divergence across a
warp, so a branch some lanes take costs the whole warp the slowest path. The ms column here is valid
within a run on this box and does not rank fragment work on a phone. What transfers is the instruction
count per pixel - fewer noise evaluations per pixel is less work on every machine - and the look.

Variants, one pattern replacement each, everything else shipped:
    fbm4         the noise octaves inside fbm(), 5 -> 4
    refine4      the hit-refinement halvings, 8 -> 4
    both         both of the above, which is the reduction worth taking if it is free
"""
import json, os, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cdp, steps

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SIZES = steps.SIZES
PHONE = steps.PHONE

FBM5 = 'for(int i=0;i<5;i++)'
REFINE8 = 'for(int j=0;j<8;j++)'

VARIANTS = [
    ('fbm4', [(FBM5, 'for(int i=0;i<4;i++)')]),
    ('refine4', [(REFINE8, 'for(int j=0;j<4;j++)')]),
    ('both', [(FBM5, 'for(int i=0;i<4;i++)'), (REFINE8, 'for(int j=0;j<4;j++)')]),
]


def build(name, subs):
    src = open(os.path.join(ROOT, 'shader.js')).read()
    for old, new in subs:
        assert src.count(old) == 1, '%s appears %d times' % (old, src.count(old))
        src = src.replace(old, new)
    js = 'shader-ab-%s.js' % name
    html = 'ab-%s.html' % name
    open(os.path.join(HERE, js), 'w').write(src + '\nwindow.__variant=%s;\n' % json.dumps(name))
    open(os.path.join(HERE, html), 'w').write(steps.PAGE % {'shader': js})
    return js, html


PIN_EXACT = """
(function(){
  // uT is (window.__t||0) + elapsed + 10 and elapsed advances every frame, so setting __t once leaves the
  // phase drifting between runs. A getter holds uT on the target for every frame instead, so a difference
  // between two frames is attributable to the variant and not to when the screenshot landed.
  Object.defineProperty(window, '__t', {configurable: true,
    get: function(){ return %(T)d - 10. - ((window.__probe && window.__probe.elapsed) || 0); }});
  window.__scene = %(SCENE)d;
  return 'pinned';
})()
"""


def shoot(page, marker, out, passes):
    def go(s):
        s.goto('file://' + page, 2.6)
        seen = s.evaluate('String(window.__variant || "shipped")')
        if seen != marker:
            raise SystemExit('%s did not load: page reports %r' % (marker, seen))
        m = json.loads(s.evaluate(steps.COST % {'K': passes, 'SIZES': json.dumps(SIZES)}) or '{}')
        s.evaluate(PIN_EXACT % {'T': 12, 'SCENE': 1})
        time.sleep(0.30)
        s.evaluate('window.__pauseMotion = true')
        time.sleep(0.10)
        s.screenshot(out)
        return m
    return cdp.with_session(PHONE[0], PHONE[1], PHONE[2], go)


def main():
    argv = sys.argv[1:]
    passes = int(argv[argv.index('--passes') + 1]) if '--passes' in argv else 2
    made = []
    shots = {}
    cost = {}
    try:
        shipped_page = os.path.join(HERE, 'perfgpu.html')
        cost['shipped'] = shoot(shipped_page, 'shipped', '/tmp/ab-shipped.png', passes)
        shots['shipped'] = '/tmp/ab-shipped.png'
        # self-control: the same build rendered twice. Any difference here is pin drift.
        cost['shipped2'] = shoot(shipped_page, 'shipped', '/tmp/ab-shipped2.png', passes)
        shots['shipped2'] = '/tmp/ab-shipped2.png'
        for name, subs in VARIANTS:
            js, html = build(name, subs)
            made.append((js, html))
            out = '/tmp/ab-%s.png' % name
            cost[name] = shoot(os.path.join(HERE, html), name, out, passes)
            shots[name] = out
            print('  %-8s %.1f ms at %d px, %.1f ms at %d px'
                  % (name, cost[name]['runs'][0]['ms'], cost[name]['runs'][0]['px'],
                     cost[name]['runs'][1]['ms'], cost[name]['runs'][1]['px']))
        base = steps.luminance(shots['shipped'])
        print()
        print('  variant    ms @125k   ms @394k   cost vs shipped   water diff   max single-pixel diff')
        for name in ['shipped', 'shipped2', 'fbm4', 'refine4', 'both']:
            r = cost[name]['runs']
            if name in ('shipped', 'shipped2'):
                d = mx = 0.0
                ratio = 1.0
            else:
                l = steps.luminance(shots[name])
                h = min(l.shape[0], base.shape[0])
                crop = slice(int(h * 0.45), h)
                diff = abs(l[crop] - base[crop])
                d = float(diff.mean())
                mx = float(diff.max())
                ratio = r[0]['ms'] / cost['shipped']['runs'][0]['ms']
            print('  %-9s %9.1f  %9.1f  %14.2fx  %11.4f  %21.4f'
                  % (name, r[0]['ms'], r[1]['ms'], ratio, d, mx))
        from PIL import Image
        w = 380
        tiles = []
        for name in ['shipped', 'fbm4', 'refine4', 'both']:
            im = Image.open(shots[name]).convert('RGB')
            tiles.append(im.resize((w, int(im.height * w / im.width)), Image.LANCZOS))
        hh = max(t.height for t in tiles)
        out = Image.new('RGB', (w * 4 + 24, hh), (18, 18, 18))
        for i, t in enumerate(tiles):
            out.paste(t, (i * (w + 8), 0))
        out.save('/downloads/ab-surface.png')
        print()
        print('montage /downloads/ab-surface.png: shipped | fbm4 | refine4 | both')
        return 0
    finally:
        for js, html in made:
            for p in (os.path.join(HERE, js), os.path.join(HERE, html)):
                if os.path.exists(p):
                    os.unlink(p)


if __name__ == '__main__':
    sys.exit(main())
