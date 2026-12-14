"""perfgpu: what a sea pass costs, as a PASS CONDITION rather than a printed number.

WHAT THE COST ACTUALLY LOOKS LIKE. The record says "about 2.2 microseconds per canvas pixel, flat across
a 7.5x range of sizes". Neither half survives measurement on this build:

    canvas            pixels    ms per pass    us per pixel
     64 x  40          2,560       8.7          3.40
    396 x 248         98,208     339.2          3.45
    450 x 300        135,000     403.3          2.99
    640 x 400        256,000     641.6          2.51

Cost is LINEAR in pixels at about 3.4 us/px up to roughly 100k px, and then grows SUBLINEARLY - the
per-pixel figure falls to 2.5 us/px at 256k. It is not flat, and it is not affine with a fixed per-pass
term either: a straight-line fit over the three large sizes predicts a 147 ms intercept, and the tiny
canvas pays 8.7 ms, so that intercept is an artefact of a curve that bends downward at the top end rather
than a cost paid before the shader draws anything.

WHAT IS ASSERTED, given that shape:
  1. SHAPE      absolute cost rises with pixels, and the per-pixel figure at the largest size stays
                within 0.6x to 1.5x of the smallest size's. That is a bound on the bend, not a law.
  2. EXTRAPOLATION  the tiny canvas's per-pixel figure agrees with the smallest fitted size within 20
                per cent, so the linear region is real and the bend is confined to the large sizes.
  3. CONTROL    the trivial page (one WebGL clear, same canvas size, same sync) is at least 100x cheaper
                per pixel. Without it a broken page and a slow page read the same, which is how the
                08:41 numbers were found. The trivial page writes to document.title and uses id="c".
  4. DRAW COUNT  cost per draw at one fixed size, least squares through the origin over 1, 2, 4 and 8
                draws, agrees with the per-pass figure within 10 per cent.

PLANT: --plant multiplies the largest canvas's pixel count by four. Its per-pixel figure then falls to
0.18x the smallest size's, the shape bound refuses, and the run exits 2. A plant that passes means the
assertion cannot fail and is worth nothing.

NOTE ON THE PLANT'S MARGIN, for whoever tightens the shape bound: the plant lands at 0.18x against a
0.6x floor, so the margin is wide here. If the canvas sizes change, re-run --plant FIRST and confirm it
still refuses before trusting a pass.

NO LADDER IS PROJECTED FROM A FIT. The old table multiplied a single per-pixel constant across four
scales; on this build that under-predicts the cheap end and the curve beyond 256k is unmeasured. The
ladder needs its own measurement at 394k and 740k px before any of its numbers are quoted again.

TIMING METHOD, both corrections kept: the synchronisation point is a 1x1 readPixels because gl.finish()
is a no-op in this chrome, and the context is the shader's own live one, not window.__probe.gl (which is
a version string).

    python3 tests/perfgpu.py [--plant] [--passes N] [--tol F]
"""
import json, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cdp

HERE = os.path.dirname(os.path.abspath(__file__))
SIZES = [(396, 248), (450, 300), (640, 400)]
TINY = (64, 40)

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
      var w0 = c.width, h0 = c.height;
      gl.drawArrays(gl.TRIANGLES, 0, 3); sync();
      var t0 = performance.now();
      for (var i = 0; i < K; i++) gl.drawArrays(gl.TRIANGLES, 0, 3);
      sync();
      out.push({w: c.width, h: c.height, px: c.width * c.height,
                ms: (performance.now() - t0) / K,
                w0: w0, h0: h0, s0: (window.__renderScale === undefined ? null : window.__renderScale),
                s1: (window.__renderScale === undefined ? null : window.__renderScale)});
    }
    return JSON.stringify({runs: out});
  } catch (e) { return JSON.stringify({error: e.message}); }
})()
"""

ONE = """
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

DRAWS = """
(function(){
  try {
    var c = document.getElementById('sea');
    var gl = c.getContext('webgl2');
    if (!gl) return JSON.stringify({error: 'no-context'});
    var px = new Uint8Array(4), w = %(W)d, h = %(H)d;
    var sync = function(){ gl.readPixels(0,0,1,1,gl.RGBA,gl.UNSIGNED_BYTE,px); };
    var out = [], plan = [1, 2, 4, 8];
    for (var n = 0; n < plan.length; n++) {
      var K = plan[n];
      c.width = w; c.height = h; gl.viewport(0, 0, w, h);
      gl.drawArrays(gl.TRIANGLES, 0, 3); sync();
      var t0 = performance.now();
      for (var i = 0; i < K; i++) gl.drawArrays(gl.TRIANGLES, 0, 3);
      sync();
      out.push({K: K, ms: performance.now() - t0});
    }
    return JSON.stringify({runs: out, px: w * h});
  } catch (e) { return JSON.stringify({error: e.message}); }
})()
"""


LADDER = [(448, 280), (640, 400), (794, 496), (800, 750)]


def url(page):
    return 'file://' + os.path.join(HERE, page)


def ladder(passes):
    """The render-scale ladder, MEASURED at the sizes a 1280x800 viewport would actually render.

    No fit and no extrapolation: every number below is a pass timed at that canvas. The sizes are the
    four the ladder names (scales 0.35, 0.50, 0.62 and 0.85 of a 1280x800 viewport), and the top of the
    curve is bracketed by measuring it rather than left to a line.
    """
    def go(s):
        s.goto(url('perfgpu.html'), 3.0)
        return json.loads(s.evaluate(SEA % {'K': passes, 'SIZES': json.dumps(LADDER)}) or '{}')

    m = cdp.with_session(1280, 800, 1, go)
    if 'error' in m or 'runs' not in m:
        print('REFUSED: no measurement (%s)' % m.get('error', 'no value'))
        return 4
    print('ladder, %d passes per size, 1x1 readPixels sync, measured not projected:' % passes)
    prev = None
    for r in m['runs']:
        us = r['ms'] * 1000.0 / r['px']
        note = ''
        if prev:
            note = '   %+.0f per cent vs the size below' % (100 * (r['ms'] / prev - 1))
        print('  %3d x %3d  %7d px  %8.1f ms/pass  %6.3f us/px  canvas held %s  renderScale %s%s'
              % (r['w'], r['h'], r['px'], r['ms'], us,
                 'yes' if (r['w'] == r['w0'] and r['h'] == r['h0']) else
                 'NO (%dx%d -> %dx%d)' % (r['w0'], r['h0'], r['w'], r['h']),
                 'n/a' if r['s0'] is None else '%s -> %s' % (r['s0'], r['s1']), note))
        prev = r['ms']
    print('the page draws one pass per frame (shader.js:270), so ms per pass is ms per frame')
    return 0


def run():
    argv = sys.argv[1:]
    plant = '--plant' in argv
    passes = int(argv[argv.index('--passes') + 1]) if '--passes' in argv else 8
    tol = float(argv[argv.index('--tol') + 1]) if '--tol' in argv else 0.20

    if '--ladder' in argv:
        return ladder(passes)

    def go(s):
        s.goto(url('perfgpu.html'), 3.0)
        m = json.loads(s.evaluate(SEA % {'K': passes, 'SIZES': json.dumps(SIZES)}) or '{}')
        w, h = TINY
        f = json.loads(s.evaluate(ONE % {'K': passes, 'W': w, 'H': h}) or '{}')
        w, h = SIZES[0]
        r = json.loads(s.evaluate(ONE % {'K': passes * 2, 'W': w, 'H': h}) or '{}')
        d = json.loads(s.evaluate(DRAWS % {'W': w, 'H': h}) or '{}')
        s.goto(url('perfgpu-trivial.html'), 2.0)
        t = s.evaluate('document.title') or ''
        return m, f, r, d, t

    m, tiny, rep, draws, title = cdp.with_session(1280, 800, 1, go)
    if 'error' in m or 'runs' not in m:
        print('REFUSED: no measurement (%s) - a page that never timed is not a fast page'
              % m.get('error', 'no value'))
        return 4

    runs = m['runs']
    if plant:
        runs[-1]['px'] *= 4
        print('PLANT: the largest canvas reports four times the pixels it drew')

    rows = ([tiny] if 'ms' in tiny else []) + runs
    for r in rows:
        print('  %7d px  %8.1f ms/pass  %6.3f us/px'
              % (r['px'], r['ms'], r['ms'] * 1000.0 / r['px']))

    us = [r['ms'] * 1000.0 / r['px'] for r in rows]
    small_us, big_us = us[-3], us[-1]
    print('shape: %.3f us/px at the smallest fitted size, %.3f at the largest (%.2fx)'
          % (small_us, big_us, big_us / small_us))
    if 'ms' in tiny:
        print('extrapolation: %.3f us/px at %d px, %.1f per cent from the smallest fitted size'
              % (us[0], tiny['px'], 100 * abs(us[0] / small_us - 1)))

    monotone = all(rows[i]['ms'] < rows[i + 1]['ms'] for i in range(len(rows) - 1))
    print('absolute cost rises with pixels: %s' % ('yes' if monotone else 'NO'))

    drift = abs(rep.get('ms', 0) / runs[0]['ms'] - 1) if 'ms' in rep else None
    if drift is not None:
        print('per-pass stability: %d passes %.1f ms against %d passes %.1f ms at the same size '
              '(%.1f per cent)' % (passes, runs[0]['ms'], passes * 2, rep['ms'], 100 * drift))

    draw_slope = None
    if 'runs' in draws:
        ks = [r['K'] for r in draws['runs']]
        ts = [r['ms'] for r in draws['runs']]
        draw_slope = sum(k * t for k, t in zip(ks, ts)) / sum(k * k for k in ks)
        print('draw count: %s draws at %d px give %.1f ms per draw against %.1f ms per pass measured '
              'directly (%.1f per cent)'
              % (ks, draws['px'], draw_slope, runs[0]['ms'],
                 100 * abs(draw_slope / runs[0]['ms'] - 1)))

    mt = re.search(r'ms_per_pass=([0-9.]+).*px=(\d+)', title)
    if not mt:
        print('REFUSED: the trivial control produced no number (title was %r), so nothing here is '
              'calibrated' % title[:60])
        return 3
    t_us = float(mt.group(1)) * 1000.0 / float(mt.group(2))
    factor = small_us / t_us
    print('control: trivial clear %.5f us/px, the sea at the smallest fitted size is %.0fx it'
          % (t_us, factor))

    bad = []
    if not monotone:
        bad.append('a larger canvas reads cheaper in absolute terms, so the timer is not seeing the '
                   'canvas it reports')
    if not (0.6 <= big_us / small_us <= 1.5):
        bad.append('the per-pixel figure at the largest size is %.2fx the smallest size\'s, outside '
                   'the 0.6x to 1.5x bend this build shows' % (big_us / small_us))
    if 'ms' in tiny and abs(us[0] / small_us - 1) > tol:
        bad.append('the tiny canvas does not match the linear region (%.1f per cent against %.0f)'
                   % (100 * abs(us[0] / small_us - 1), 100 * tol))
    if drift is not None and drift > 0.10:
        bad.append('per-pass cost depends on how many passes are timed (%.1f per cent), so this is '
                   'not a per-pass cost' % (100 * drift))
    if draw_slope is not None and abs(draw_slope / runs[0]['ms'] - 1) > 0.10:
        bad.append('cost per draw does not match the per-pass figure (%.1f ms against %.1f)'
                   % (draw_slope, runs[0]['ms']))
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
    print('OK: cost is linear at about %.2f us/px up to roughly 100k px and bends to %.2f us/px at '
          '256k; the control separates a slow page from a broken one' % (small_us, big_us))
    return 0


if __name__ == '__main__':
    sys.exit(run())
