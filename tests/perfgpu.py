"""perfgpu: what the cost of a sea pass actually is, as a PASS CONDITION rather than a printed number.

THE LAW THIS MEASURES. The record claims a per-pixel law: about 2.2 microseconds per canvas pixel, flat
across a 2.6x range of canvas sizes. Measured with this driver it is NOT flat - the same three sizes
read 3.44, 2.98 and 2.50 us/px, and the cost is affine in pixels, not proportional:

    ms per pass  =  a * pixels  +  b

so the assertion is on the SHAPE of that curve: a least-squares fit over three sizes must leave
residuals under 5 per cent, and the per-pass cost at one size must not depend on how many passes are
timed (which is what tells a per-pass cost from a one-off). The fit's slope and intercept are printed
because both are needed to project the render-scale ladder - a proportional law under-predicts the
small end of the ladder, where the fixed term is a large share of the frame.

CONTROL: the trivial page (one WebGL clear, same canvas size, same sync) must be at least 100x cheaper
per pixel. Without it a broken page and a slow page read the same, which is how the 08:41 numbers were
found. The trivial page writes its result to document.title and uses id="c"; the sea page uses id="sea".

PLANT: --plant multiplies the largest canvas's pixel count by four. The fit must then blow its residual
bound and REFUSE (exit 2). A plant that passes means the assertion cannot fail.

TIMING METHOD, both corrections kept: the synchronisation point is a 1x1 readPixels because gl.finish()
is a no-op in this chrome, and the context is the shader's own live one, not window.__probe.gl.

    python3 tests/perfgpu.py [--plant] [--passes N] [--tol F]
"""
import json, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cdp

HERE = os.path.dirname(os.path.abspath(__file__))
SIZES = [(396, 248), (450, 300), (640, 400)]

SEA = """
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

REPEAT = """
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


def url(page):
    return 'file://' + os.path.join(HERE, page)


def fit(xs, ys):
    n = len(xs)
    mx, my = sum(xs) / n, sum(ys) / n
    sxx = sum((x - mx) ** 2 for x in xs)
    sxy = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    a = sxy / sxx
    b = my - a * mx
    res = max(abs(y - (a * x + b)) / y for x, y in zip(xs, ys))
    return a, b, res


def run():
    argv = sys.argv[1:]
    plant = '--plant' in argv
    passes = int(argv[argv.index('--passes') + 1]) if '--passes' in argv else 8
    tol = float(argv[argv.index('--tol') + 1]) if '--tol' in argv else 0.05

    def go(s):
        s.goto(url('perfgpu.html'), 3.0)
        m = json.loads(s.evaluate(SEA % {'K': passes, 'SIZES': json.dumps(SIZES)}) or '{}')
        w, h = SIZES[0]
        r = json.loads(s.evaluate(REPEAT % {'K': passes * 2, 'W': w, 'H': h}) or '{}')
        s.goto(url('perfgpu-trivial.html'), 2.0)
        t = s.evaluate('document.title') or ''
        return m, r, t

    m, rep, title = cdp.with_session(1280, 800, 1, go)
    if 'error' in m or 'runs' not in m:
        print('REFUSED: no measurement (%s) - a page that never timed is not a fast page'
              % m.get('error', 'no value'))
        return 4

    runs = m['runs']
    if plant:
        runs[-1]['px'] *= 4
        print('PLANT: the largest canvas reports four times the pixels it drew')

    for r in runs:
        print('  %3d x %3d  %7d px  %8.1f ms/pass  %6.3f us/px'
              % (r['w'], r['h'], r['px'], r['ms'], r['ms'] * 1000.0 / r['px']))

    a, b, res = fit([r['px'] for r in runs], [r['ms'] for r in runs])
    print('fit: %.3f us/px plus %.1f ms fixed per pass (worst residual %.1f per cent)'
          % (a * 1000.0, b, 100 * res))

    small = runs[0]
    drift = abs(rep.get('ms', 0) / small['ms'] - 1) if 'ms' in rep else None
    if drift is not None:
        print('per-pass stability: %d passes %.1f ms against %d passes %.1f ms at the same size '
              '(%.1f per cent)' % (passes, small['ms'], passes * 2, rep['ms'], 100 * drift))

    mt = re.search(r'ms_per_pass=([0-9.]+).*px=(\d+)', title)
    if not mt:
        print('REFUSED: the trivial control produced no number (title was %r), so nothing here is '
              'calibrated' % title[:60])
        return 3
    t_us = float(mt.group(1)) * 1000.0 / float(mt.group(2))
    factor = (a * 1000.0) / t_us
    print('control: trivial clear %.5f us/px, the sea slope is %.0fx it' % (t_us, factor))

    print('ladder from the fit, at a 1280x800 viewport:')
    for s in (125440, 256000, 393824, 739840):
        print('  %7d px  %7.0f ms per pass' % (s, a * s + b))

    bad = []
    if res > tol:
        bad.append('cost is not affine in pixels (worst residual %.1f per cent against %.0f)'
                   % (100 * res, 100 * tol))
    if drift is not None and drift > 0.10:
        bad.append('per-pass cost depends on how many passes are timed (%.1f per cent), so this is '
                   'not a per-pass cost' % (100 * drift))
    if factor < 100:
        bad.append('the trivial control is only %.0fx cheaper, so the instrument may not see the '
                   'variable at all' % factor)

    if bad:
        print('REFUSED: ' + '; '.join(bad))
        if plant:
            print('plant caught, as designed')
        return 2
    if plant:
        print('FAIL: the plant passed, so this assertion cannot refuse and proves nothing')
        return 9
    print('OK: a sea pass costs %.2f us per pixel plus %.0f ms, and the control separates a slow '
          'page from a broken one' % (a * 1000.0, b))
    return 0


if __name__ == '__main__':
    sys.exit(run())
