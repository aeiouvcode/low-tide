"""steps: what the raymarch step count costs, and what it does to the look.

THE QUESTION THIS ANSWERS. Render scale is a shallow lever - 2.8x from the top of the ladder to the
bottom - so the weak-device profile has to come from somewhere else. The march loop is the obvious
candidate: `march()` in shader.js runs up to 64 fixed steps of 6 units, growing 1.07x per step and capped
at 26, with a binary refinement of 8 halvings on a hit. Cutting the step budget cuts work on every ray
that has not converged yet.

WHAT IT MEASURES, per step count (64 as shipped, then 48, 32, 16):
  1. COST at two ladder sizes, 125,440 px (448x280) and 393,824 px (794x496), timed the way perfgpu
     times - draw, 1x1 readPixels sync, K passes.
  2. LOOK at phone size, 412x915 dpr 3, with the clock and the scene pinned by the same procedure for
     every variant, plus a numeric difference against the 64-step frame over the water crop.

THE VARIANTS ARE GENERATED, never committed: each one is shader.js with the march bound replaced, written
into tests/ for the run and deleted afterwards. That keeps the clean-clone rule - a fresh clone can
regenerate them from the shader that ships.

    python3 tests/steps.py [--passes K] [--counts 64,48,32,16]
"""
import json, os, re, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cdp

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SIZES = [(448, 280), (794, 496)]
PHONE = (412, 915, 3)
MARCH = 'for(int i=0;i<64;i++)'
PAGE = """<!doctype html><html><head><meta charset="utf-8"><title>P</title>
<link rel="stylesheet" href="../style.css"></head>
<body><canvas id="sea" aria-label="sea"></canvas><div class="film" aria-hidden="true"></div>
<script src="%(shader)s" defer></script></body></html>
"""

COST = """
(function(){
  try {
    var c = document.getElementById('sea');
    var gl = c.getContext('webgl2');
    if (!gl) return JSON.stringify({error: 'no-context'});
    var px = new Uint8Array(4), K = %(K)d;
    var sync = function(){ gl.readPixels(0,0,1,1,gl.RGBA,gl.UNSIGNED_BYTE,px); };
    var out = [], sizes = %(SIZES)s;
    for (var n = 0; n < sizes.length; n++) {
      c.width = sizes[n][0]; c.height = sizes[n][1];
      gl.viewport(0, 0, c.width, c.height);
      gl.drawArrays(gl.TRIANGLES, 0, 3); sync();
      var t0 = performance.now();
      for (var i = 0; i < K; i++) gl.drawArrays(gl.TRIANGLES, 0, 3);
      sync();
      out.push({w: c.width, h: c.height, px: c.width * c.height,
                ms: (performance.now() - t0) / K});
    }
    return JSON.stringify({runs: out});
  } catch (e) { return JSON.stringify({error: e.message}); }
})()
"""

# pin the clock: uT is (window.__t || 0) + elapsed + 10, and __probe exposes elapsed, so __t is set to
# land uT on the target and the loop is then stopped. Same procedure for every variant.
PIN = """
(function(){
  var el = (window.__probe && window.__probe.elapsed) || 0;
  window.__t = %(T)d - el - 10.;
  window.__scene = %(SCENE)d;
  return String(window.__t);
})()
"""


def build(count):
    src = open(os.path.join(ROOT, 'shader.js')).read()
    if count == 64:
        return os.path.join(ROOT, 'shader.js'), None
    assert src.count(MARCH) == 1, 'march bound not found exactly once'
    js = 'shader-steps%d.js' % count
    html = 'steps%d.html' % count
    # a marker only the variant can set, so the run can prove the browser loaded THIS shader and not
    # the shipped one - a precondition that reads a value nothing else can write
    open(os.path.join(HERE, js), 'w').write(
        src.replace(MARCH, 'for(int i=0;i<%d;i++)' % count) + '\nwindow.__variantSteps=%d;\n' % count)
    open(os.path.join(HERE, html), 'w').write(PAGE % {'shader': js})
    return os.path.join(HERE, js), os.path.join(HERE, html)


def cleanup(count):
    for name in ('shader-steps%d.js' % count, 'steps%d.html' % count):
        p = os.path.join(HERE, name)
        if os.path.exists(p):
            os.unlink(p)


def luminance(png):
    from PIL import Image
    import numpy as np
    a = np.asarray(Image.open(png).convert('RGB'), dtype=np.float32) / 255.0
    lin = np.where(a <= 0.04045, a / 12.92, ((a + 0.055) / 1.055) ** 2.4)
    return 0.2126 * lin[..., 0] + 0.7152 * lin[..., 1] + 0.0722 * lin[..., 2]


def main():
    argv = sys.argv[1:]
    passes = int(argv[argv.index('--passes') + 1]) if '--passes' in argv else 3
    counts = [int(x) for x in (argv[argv.index('--counts') + 1].split(',')
                               if '--counts' in argv else ['64', '48', '32', '16'])]
    made = []
    rows = {}
    frames = {}
    try:
        for count in counts:
            if count != 64:
                made.append(count)
            _, html = build(count)
            page = 'file://' + (html or os.path.join(HERE, 'perfgpu.html'))

            def go(s, page=page, count=count):
                s.goto(page, 2.6)
                seen = s.evaluate('String(window.__variantSteps || 64)')
                if str(seen) != str(count):
                    raise SystemExit('variant %d did not load: the page reports steps=%s'
                                     % (count, seen))
                m = json.loads(s.evaluate(COST % {'K': passes, 'SIZES': json.dumps(SIZES)}) or '{}')
                s.evaluate(PIN % {'T': 12, 'SCENE': 1})
                time.sleep(0.12)
                s.evaluate('window.__pauseMotion = true')
                time.sleep(0.10)
                out = '/tmp/step%d.png' % count
                s.screenshot(out)
                return m, out

            m, out = cdp.with_session(PHONE[0], PHONE[1], PHONE[2], go)
            if 'runs' not in m:
                print('REFUSED: step %d produced no cost (%s)' % (count, m.get('error')))
                return 4
            rows[count] = m['runs']
            frames[count] = out
            print('  step %2d: ' % count + '  '.join('%.1f ms at %d px' % (r['ms'], r['px'])
                                                     for r in m['runs']))

        base = frames[64]
        bl = luminance(base)
        print()
        print('  steps   ms @125k   ms @394k   us/px @125k   us/px @394k   water diff vs 64')
        for count in counts:
            r = rows[count]
            small, big = r[0], r[1]
            if count == 64:
                diff = 0.0
            else:
                l = luminance(frames[count])
                h = min(l.shape[0], bl.shape[0])
                # the water is the lower two thirds of the phone frame; the sky is untouched by the march
                crop = slice(int(h * 0.45), h)
                diff = float(abs(l[crop] - bl[crop]).mean())
            print('  %5d  %9.1f  %9.1f  %12.3f  %12.3f  %15.4f'
                  % (count, small['ms'], big['ms'],
                     small['ms'] * 1000.0 / small['px'], big['ms'] * 1000.0 / big['px'], diff))
        print()
        print('frames written to /tmp/step<count>.png - look at them before believing the last column')
        return 0
    finally:
        for count in made:
            cleanup(count)


if __name__ == '__main__':
    sys.exit(main())
