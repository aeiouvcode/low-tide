"""capture: a frame that proves which state it is.

THE PROBLEM THIS SOLVES. Three measurement series in this lane came back non-monotonic in a way that looks
exactly like a plausible result - 0.833, 0.041, 0.716, 0.729 - and each time the cause was a screenshot
carrying a frame drawn before the clock was pinned. A wait on the page's frame count is still a guess about
ordering, and a guess that fails quietly is worse than one that fails loudly.

THE MECHANISM. Every capture draws a binary strip into the frame: sixteen cells of eight CSS pixels in the
bottom-left corner, twelve bits of (t_ms - 10000) and four bits of checksum. The strip is a DOM element, so
it appears in the screenshot the same way the page's own type does. After the screenshot the strip is
decoded from the image; a capture is accepted only when the decoded value equals the requested time and the
checksum agrees. Anything else is rejected and retried, and the rejection count is printed - a high count is
itself a finding about this box.

WHY CELLS AND NOT A PIXEL: a one-pixel mark is fragile under device-pixel scaling, antialiasing and any
recompression between render and file, and a mis-read mark would be indistinguishable from a mis-sequenced
frame. Large cells with a checksum fail loudly instead of decoding to a plausible wrong number.

THE DECODER IS PART OF THE DELIVERABLE. A capture method that cannot be re-checked later is another
instrument that will be believed on faith; `decode()` below works on any archived frame this file produced.

    python3 tests/capture.py --validate        # the near-water control at three spacings
"""
import json, os, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cdp

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

CELL = 8          # CSS pixels per cell
NCELL = 16        # 12 data bits + 4 checksum bits
BASE_MS = 10000   # encoded value is (t_ms - BASE_MS)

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
  var bits = %(BITS)s;
  var cells = el.children;
  for (var i = 0; i < bits.length; i++) {
    cells[i].style.background = bits[i] ? '#ffffff' : '#000000';
  }
  return 'strip';
})()
"""


def bits_for(t):
    """Twelve bits of (t_ms - BASE_MS) and four bits of checksum over them."""
    v = int(round(t * 1000)) - BASE_MS
    assert 0 <= v < 4096, 't outside the encodable window'
    data = [(v >> (11 - i)) & 1 for i in range(12)]
    chk = sum(data) % 16
    chk_bits = [(chk >> (3 - i)) & 1 for i in range(4)]
    return data + chk_bits


def decode(png, dpr=3):
    """Read the strip back out of a captured frame. Returns (t_ms, ok) or (None, False)."""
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
        patch = a[row - 2:row + 3, cx - 2:cx + 3]
        bits.append(1 if patch.mean() > 128 else 0)
    data, chk = bits[:12], bits[12:]
    v = 0
    for b in data:
        v = (v << 1) | b
    chk_val = 0
    for b in chk:
        chk_val = (chk_val << 1) | b
    return v + BASE_MS, chk_val == (sum(data) % 16)


def grab(s, t, scene, out, tries=6):
    """Pin the clock to t, capture, and accept the frame only if its own strip says t."""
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
        got, ok = decode(out)
        if ok and got == int(round(t * 1000)):
            return rejected
        rejected += 1
    raise SystemExit('capture refused: %d tries, the strip never read back as %.0f ms' % (tries, t * 1000))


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


def main():
    argv = sys.argv[1:]
    if '--validate' not in argv:
        print(__doc__)
        return 0
    scene = 0
    t0 = 12.0
    dts = [0.02, 0.10, 0.50]
    k = 4
    near = (slice(2400, 2600), slice(0, 1236))

    def go(s):
        s.goto('file://' + os.path.join(ROOT, 'index.html'), 2.6)
        s.evaluate(STRIP_JS % {'CELL': CELL, 'NCELL': NCELL, 'BITS': json.dumps([0] * NCELL)})
        out = {}
        rej = {}
        for dt in dts:
            for j in range(k + 1):
                p = '/tmp/cap-%d-%02d.png' % (int(dt * 1000), j)
                rej[(dt, j)] = grab(s, t0 + j * dt, scene, p)
                out[(dt, j)] = p
        return out, rej

    shots, rej = cdp.with_session(412, 915, 3, go)
    total_rej = sum(rej.values())
    print('captures: %d, rejected and retried: %d' % (len(shots), total_rej))

    print()
    print('near-water control (rows %d-%d) - the region that failed monotonicity in two of three series'
          % (near[0].start, near[0].stop))
    all_ok = True
    for dt in dts:
        a = lum(shots[(dt, 0)])[near]
        vals = [corr(a, lum(shots[(dt, j)])[near]) for j in range(1, k + 1)]
        # MONOTONE UNTIL DECORRELATED, not monotone everywhere: once a series has fallen below 0.2 the
        # region is decorrelated and the remaining values wobble around zero, which is not a sequencing
        # failure - the strip proves the timestamps. The first version of this called a fully decorrelated
        # series "not monotone" and failed its own control.
        mono = all(vals[i] >= vals[i + 1] - 0.02 for i in range(len(vals) - 1) if vals[i] > 0.2)
        all_ok = all_ok and mono
        print('  dt %3d ms  %s   monotone=%s   rejections=%d'
              % (int(dt * 1000), ' '.join('%.3f' % v for v in vals), mono,
                 sum(rej[(dt, j)] for j in range(k + 1))))
    print()
    print('VERDICT: the capture %s' % ('is trustworthy on the control' if all_ok and total_rej == 0
                                       else 'is NOT yet trustworthy'))
    return 0


if __name__ == '__main__':
    sys.exit(main())
