"""capture: a frame that proves which state it is, and a half-life that is fitted rather than assumed.

THE PROBLEM THIS SOLVES. Three measurement series in this lane came back non-monotonic in a way that looks
exactly like a plausible result - 0.833, 0.041, 0.716, 0.729 - and each time the cause was a screenshot
carrying a frame drawn before the clock was pinned.

THE MECHANISM. Every capture draws a binary strip into the frame: sixteen cells of eight CSS pixels in the
bottom-left corner, twelve bits of (t_ms - 10000) and four bits of checksum. A capture is accepted only when
the strip decodes back to the requested time with a valid checksum; anything else is rejected and retried,
and the rejection count is printed. `decode()` ships with this file so any archived frame can be re-checked.

THE HALF-LIFE IS FITTED, NOT READ OFF A THRESHOLD. Monotonicity is a weaker test than the thing wanted: a
series that plateaus at 0.5 and never decays passes it, and that is exactly the failure the far field had.
So the decay is fitted as corr = exp(-k t) by least squares on ln(corr) over the pre-decorrelation range,
and the report gives the half-life ln2/k plus the worst residual. A plateau shows up as a bad fit.

THE DECORRELATION THRESHOLD IS DERIVED, NOT CHOSEN. Correlations measured over a region of N_eff independent
patches have a standard error near 1/sqrt(N_eff). N_eff is taken from the region's own correlation length
measured on the frame, so the exemption threshold below which a value is noise rather than decay is
1/sqrt(N_eff) for that region, and it is printed with N_eff beside it.

    python3 tests/capture.py --validate     # the near-water control, capture soundness
    python3 tests/capture.py --measure      # glitter band and near control, fitted half-lives
"""
import json, os, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cdp

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

CELL = 8
# THE TIMESTAMP FIELD IS 13 BITS, NOT 12, AND THE REASON IS A MEASUREMENT THIS LANE NEEDED AND COULD NOT MAKE.
# At 12 bits with millisecond resolution the strip could only prove a frame between 10.000 and 14.095 s, which capped
# every gap at 4.095 s - and the far band's decorrelation half-time is beyond that, so the front-to-far ratio could
# only ever be reported as a lower bound. One more bit takes the window to 10.000-18.191 s and a 5 s gap fits.
NBITS = 13
NCELL = NBITS + 4
BASE_MS = 10000

PIN_AT = """(function(){
  Object.defineProperty(window,'__t',{configurable:true,get:function(){
    return %(T)f - 10. - ((window.__probe && window.__probe.elapsed) || 0); }});
  window.__scene = %(SCENE)d; return 'pinned'; })()"""

STRIP_JS = """
(function(){
  var id = '__capture_strip';
  var el = document.getElementById(id);
  if (!el) {
    el = document.createElement('div');
    el.id = id;
    el.style.cssText = 'position:fixed;left:0;bottom:0;z-index:99999;display:flex;height:%(CELL)dpx;';
    for (var i = 0; i < %(NCELL)d; i++) {
      var c = document.createElement('div');
      c.style.cssText = 'width:%(CELL)dpx;height:%(CELL)dpx;';
      el.appendChild(c);
    }
    document.body.appendChild(el);
  }
  var bits = %(BITS)s, cells = el.children;
  for (var i = 0; i < bits.length; i++) {
    cells[i].style.background = bits[i] ? '#ffffff' : '#000000';
  }
  return 'strip';
})()
"""


def bits_for(t):
    v = int(round(t * 1000)) - BASE_MS
    assert 0 <= v < (1 << NBITS), 't outside the encodable window %.3f-%.3f' % (
        BASE_MS / 1000.0, (BASE_MS + (1 << NBITS) - 1) / 1000.0)
    data = [(v >> (NBITS - 1 - i)) & 1 for i in range(NBITS)]
    chk = sum(data) % 16
    return data + [(chk >> (3 - i)) & 1 for i in range(4)]


def decode(png, dpr=3):
    import numpy as np
    from PIL import Image
    a = np.asarray(Image.open(png).convert('L'), dtype=np.float32)
    h, w = a.shape
    cw = CELL * dpr
    row = h - cw // 2
    if row < 0:
        return None, False
    bits = []
    for i in range(NCELL):
        cx = int((i + 0.5) * cw)
        bits.append(1 if a[row - 2:row + 3, cx - 2:cx + 3].mean() > 128 else 0)
    data, chk = bits[:NBITS], bits[NBITS:]
    v = 0
    for b in data:
        v = (v << 1) | b
    c = 0
    for b in chk:
        c = (c << 1) | b
    return v + BASE_MS, c == (sum(data) % 16)


def grab(s, t, scene, out, tries=6, band=None, dpr=3):
    """Pin the clock, prove the timestamp with the strip, and reject a frame whose sea did not render.

    THE STRIP PROVES THE TIMESTAMP, NOT THAT ANYTHING WAS DRAWN. On 2026-12-15 a frame at t = 12.95 s decoded its
    strip perfectly and was black: the canvas had not drawn, so the strip was there and the sea was not, and the
    frame passed every check this function had. A flat band is not a slow sea, and it must not reach a statistic.
    `band` is a (row0, row1) pair; when given, a frame whose band has no variance is rejected and retried.
    """
    rejected = 0
    for _ in range(tries):
        before = int(float(s.evaluate('String((window.__probe && window.__probe.frames) || 0)')))
        s.evaluate(PIN_AT % {'T': t, 'SCENE': scene})
        deadline = time.time() + 3.0
        while time.time() < deadline:
            now = int(float(s.evaluate('String((window.__probe && window.__probe.frames) || 0)')))
            if now >= before + 2:
                break
            time.sleep(0.01)
        s.evaluate(STRIP_JS % {'CELL': CELL, 'NCELL': NCELL, 'BITS': json.dumps(bits_for(t))})
        time.sleep(0.05)
        s.screenshot(out)
        got, ok = decode(out, dpr)
        if ok and got == int(round(t * 1000)):
            if band is not None:
                import numpy as np
                a = lum(out)[band[0]:band[1]]
                if float(a.std()) < 1e-4:
                    rejected += 1
                    continue
            return rejected
        rejected += 1
    raise SystemExit('capture refused after %d tries' % tries)


def lum(png):
    import numpy as np
    from PIL import Image
    a = np.asarray(Image.open(png).convert('RGB'), dtype=np.float32) / 255.0
    lin = np.where(a <= 0.04045, a / 12.92, ((a + 0.055) / 1.055) ** 2.4)
    return 0.2126 * lin[..., 0] + 0.7152 * lin[..., 1] + 0.0722 * lin[..., 2]


def corr(a, b):
    a = a - a.mean()
    b = b - b.mean()
    return float((a * b).mean() / (a.std() * b.std() + 1e-12))


def corr_len(band):
    """Correlation length of a band, down and across: the lag where its autocorrelation falls below 0.3."""
    import numpy as np
    f = band - band.mean()
    F = np.fft.rfft2(f)
    ac = np.fft.irfft2(F * np.conj(F), s=f.shape)
    ac = ac / (ac[0, 0] + 1e-12)
    def first(profile):
        for lag, v in enumerate(profile):
            if v < 0.3:
                return max(lag, 1)
        return len(profile)
    return first(ac[0, : ac.shape[1] // 2]), first(ac[: ac.shape[0] // 2, 0])


def fit_half_life(ts, cs, floor):
    """corr = exp(-k t) by least squares on ln(corr) over the pre-decorrelation range."""
    import math
    pts = [(t, c) for t, c in zip(ts, cs) if c > floor]
    if len(pts) < 2:
        return None, None
    xs = [t for t, _ in pts]
    ys = [math.log(c) for _, c in pts]
    n = len(xs)
    mx, my = sum(xs) / n, sum(ys) / n
    sxx = sum((x - mx) ** 2 for x in xs)
    if sxx == 0:
        return None, None
    k = -sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sxx
    b = my + k * mx
    res = max(abs(y - (b - k * x)) for x, y in zip(xs, ys))
    if k <= 0:
        return None, res
    return math.log(2) / k, res


def measure(s, scene, t0, dts, k, regions, tag):
    shots, rej = {}, {}
    for dt in dts:
        for j in range(k + 1):
            p = '/tmp/%s-%d-%02d.png' % (tag, int(dt * 1000), j)
            rej[(dt, j)] = grab(s, t0 + j * dt, scene, p)
            shots[(dt, j)] = p
    return shots, rej


def main():
    argv = sys.argv[1:]
    if not (set(argv) & {'--validate', '--measure'}):
        print(__doc__)
        return 0
    scene, t0 = 0, 12.0
    dts = [0.02, 0.10, 0.50]
    k = 4
    regions = {
        'glitter right, no type': (slice(1050, 1450), slice(850, 1200)),
        'near water, no type':    (slice(2400, 2600), slice(0, 1236)),
    }

    def go(s):
        s.goto('file://' + os.path.join(ROOT, 'index.html'), 2.6)
        s.evaluate(STRIP_JS % {'CELL': CELL, 'NCELL': NCELL, 'BITS': json.dumps([0] * NCELL)})
        return measure(s, scene, t0, dts, k, regions, 'cap')

    shots, rej = cdp.with_session(412, 915, 3, go)
    print('captures: %d, rejected and retried: %d' % (len(shots), sum(rej.values())))

    import numpy as np
    f0 = lum(shots[(dts[0], 0)])
    print()
    for name, (rr, cc) in regions.items():
        band = f0[rr, cc]
        cx, cy = corr_len(band)
        n_eff = max(1.0, (band.shape[1] / float(cx)) * (band.shape[0] / float(cy)))
        floor = 1.0 / n_eff ** 0.5
        print('%s  correlation length %d across, %d down -> N_eff %.1f, noise floor 1/sqrt(N_eff) = %.3f'
              % (name, cx, cy, n_eff, floor))
        for dt in dts:
            a = lum(shots[(dt, 0)])[rr, cc]
            cs = [corr(a, lum(shots[(dt, j)])[rr, cc]) for j in range(1, k + 1)]
            hl, res = fit_half_life([j * dt for j in range(1, k + 1)], cs, floor)
            print('    dt %3d ms  %s   half-life %s   worst residual %s'
                  % (int(dt * 1000), ' '.join('%.3f' % c for c in cs),
                     ('%.3f s' % hl) if hl else 'not resolvable at this spacing',
                     ('%.3f' % res) if res is not None else '-'))
    return 0


if __name__ == '__main__':
    sys.exit(main())
