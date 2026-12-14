"""surface: what the surface's own detail costs, once the march is ruled out.

WHY THIS EXISTS. steps.py showed that cutting the raymarch from 64 steps to 16 changes neither the cost
(within 3 per cent at 125k and 394k px) nor the look (max 1.7 per cent luminance, one band at the far
horizon). So the march is not where the frame's time goes and not a weak-device lever. The remaining
per-pixel work is the surface itself: fbm's octave count, the facet octave, the near cap, and the
refinement loop that polishes a hit. This measures the two that are cheapest to vary.

WHAT IT VARIES, one at a time, everything else shipped:
  fbm       the noise octaves inside fbm(), 5 as shipped, then 4 and 3
  refine    the halvings that polish a hit, 8 as shipped, then 4 and 2

AND WHAT IT REPORTS: cost at 125,440 px and 393,824 px, and the mean absolute luminance difference from
the shipped frame over the water crop, so a cheap variant is never called cheap without its look beside
it. The look is the parent's axis - this measures, it does not choose.

    python3 tests/surface.py [--passes K]
"""
import json, os, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cdp, steps

HERE = os.path.dirname(os.path.abspath(__file__))
SIZES = steps.SIZES
PHONE = steps.PHONE

FBM = 'for(int i=0;i<5;i++)'
REFINE = 'for(int j=0;j<8;j++)'

VARIANTS = [
    ('fbm', 4, FBM, 'for(int i=0;i<4;i++)'),
    ('fbm', 3, FBM, 'for(int i=0;i<3;i++)'),
    ('refine', 4, REFINE, 'for(int j=0;j<4;j++)'),
    ('refine', 2, REFINE, 'for(int j=0;j<2;j++)'),
]


def build(kind, value, pattern, replacement):
    src = open(os.path.join(os.path.dirname(HERE), 'shader.js')).read()
    assert src.count(pattern) == 1, '%s appears %d times' % (pattern, src.count(pattern))
    js = 'shader-%s%d.js' % (kind, value)
    html = '%s%d.html' % (kind, value)
    open(os.path.join(HERE, js), 'w').write(
        src.replace(pattern, replacement)
        + '\nwindow.__variant=%s;\n' % json.dumps('%s%d' % (kind, value)))
    open(os.path.join(HERE, html), 'w').write(steps.PAGE % {'shader': js})
    return js, html


def drop(js, html):
    for p in (os.path.join(HERE, js), os.path.join(HERE, html)):
        if os.path.exists(p):
            os.unlink(p)


def main():
    argv = sys.argv[1:]
    passes = int(argv[argv.index('--passes') + 1]) if '--passes' in argv else 2
    rows = {}
    frames = {}
    made = []
    try:
        # the shipped build first, as the reference frame
        def go0(s):
            s.goto('file://' + os.path.join(HERE, 'perfgpu.html'), 2.6)
            m = json.loads(s.evaluate(steps.COST % {'K': passes, 'SIZES': json.dumps(SIZES)}) or '{}')
            s.evaluate(steps.PIN % {'T': 12, 'SCENE': 1})
            time.sleep(0.12)
            s.evaluate('window.__pauseMotion = true')
            time.sleep(0.10)
            out = '/tmp/surface-shipped.png'
            s.screenshot(out)
            return m, out
        m, out = cdp.with_session(PHONE[0], PHONE[1], PHONE[2], go0)
        rows['shipped'] = m['runs']
        frames['shipped'] = out
        print('  shipped: %.1f ms at %d px, %.1f ms at %d px'
              % (m['runs'][0]['ms'], m['runs'][0]['px'], m['runs'][1]['ms'], m['runs'][1]['px']))

        for kind, value, pattern, replacement in VARIANTS:
            name = '%s%d' % (kind, value)
            js, html = build(kind, value, pattern, replacement)
            made.append((js, html))

            def go(s, html=html, name=name):
                s.goto('file://' + os.path.join(HERE, html), 2.6)
                seen = s.evaluate('String(window.__variant || "")')
                if seen != name:
                    raise SystemExit('variant %s did not load: page reports %r' % (name, seen))
                m = json.loads(s.evaluate(steps.COST % {'K': passes,
                                                        'SIZES': json.dumps(SIZES)}) or '{}')
                s.evaluate(steps.PIN % {'T': 12, 'SCENE': 1})
                time.sleep(0.12)
                s.evaluate('window.__pauseMotion = true')
                time.sleep(0.10)
                out = '/tmp/surface-%s.png' % name
                s.screenshot(out)
                return m, out

            m, out = cdp.with_session(PHONE[0], PHONE[1], PHONE[2], go)
            rows[name] = m['runs']
            frames[name] = out
            print('  %-8s %.1f ms at %d px, %.1f ms at %d px'
                  % (name, m['runs'][0]['ms'], m['runs'][0]['px'],
                     m['runs'][1]['ms'], m['runs'][1]['px']))

        base = steps.luminance(frames['shipped'])
        print()
        print('  variant    ms @125k   ms @394k   cost vs shipped   water diff vs shipped')
        for name, r in rows.items():
            if name == 'shipped':
                d = 0.0
                ratio = 1.0
            else:
                l = steps.luminance(frames[name])
                h = min(l.shape[0], base.shape[0])
                crop = slice(int(h * 0.45), h)
                d = float(abs(l[crop] - base[crop]).mean())
                ratio = r[0]['ms'] / rows['shipped'][0]['ms']
            print('  %-9s %9.1f  %9.1f  %14.2fx  %18.4f'
                  % (name, r[0]['ms'], r[1]['ms'], ratio, d))
        print()
        print('frames in /tmp/surface-<variant>.png - the diff column is not a verdict on the look')
        return 0
    finally:
        for js, html in made:
            drop(js, html)


if __name__ == '__main__':
    sys.exit(main())
