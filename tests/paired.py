"""paired: capture SEVERAL arms inside ONE browser session, so a session-level difference cannot be
mistaken for an arm effect. The instrument compares arms captured in different sessions, and a frame at a
fixed declared time is not byte-reproducible across sessions (measured 18 Dec: amp6 t=6 read 0.897 in one
session and 0.932 in another). This script reuses levers' patch list and provenance marker and captures each
tag in turn without leaving the session.

  python3 tests/paired.py amp6 fc2 amp6b
"""
import os, sys, time, hashlib
sys.path.insert(0, '/downloads/lt57/tests')
import tcap, cdp, levers

def cap(s, tag, a, b):
    pg, mark = levers.page_list(tag, levers.ARMS[tag])
    s.goto('file://%s?cb=%s' % (pg, hashlib.sha256(open(pg, 'rb').read()).hexdigest()[:12]), 3.0)
    got = s.evaluate('window.__arm')
    if got != mark:
        raise SystemExit('PROVENANCE FAIL: asked for %s, the loaded document says %r' % (mark, got))
    # COMPILE GATE (18 Dec 13:07). The page marks a failed shader build by adding 'no-webgl' to document.body and
    # leaving the canvas holding the last frame. A build that does not compile must FAIL THE RUN, not become a
    # measurement: on 18 Dec a broken arm produced sixteen byte-identical frames that were reported as a steady floor.
    if s.evaluate("document.body.className.indexOf('no-webgl')>=0"):
        raise SystemExit('COMPILE FAIL: %s did not build (body.no-webgl) - refusing to capture' % tag)
    s.evaluate('window.__t = %s;' % tcap.T0)
    time.sleep(0.6)
    s.screenshot('/tmp/warmup.png'); os.remove('/tmp/warmup.png')
    d = '/downloads/lt-tclock-%s' % tag; os.makedirs(d, exist_ok=True)
    for k in range(a, b):
        f = os.path.join(d, '%02d.png' % k)
        if os.path.exists(f):
            print('%s k=%d present, skipped' % (tag, k)); continue
        s.evaluate('window.__t = %s;' % (tcap.T0 + k * tcap.DT))
        time.sleep(0.35)
        s.screenshot(f)
        print('%s k=%02d captured' % (tag, k))
    tcap.assert_distinct(tag)
    assert_varies(tag)
    os.remove(pg)

def assert_varies(tag):
    """IMPOSSIBILITY CHECK (18 Dec 13:07). A stochastic renderer cannot produce identical frame means; a variance of
    exactly zero is the signature of a frozen input, not of steadiness. Checked here because 'across-frames sd
    0.0000' was once reported as this lane's breakthrough when it was one frozen frame repeated."""
    import numpy as np
    from PIL import Image
    d = '/downloads/lt-tclock-%s' % tag
    vals = []
    for f in sorted(os.listdir(d)):
        if not f.endswith('.png'): continue
        a = np.asarray(Image.open(os.path.join(d, f)).convert('RGB'), dtype=float)
        vals.append(float(a.mean()))
    if len(vals) > 1 and float(np.std(vals)) == 0.0:
        raise SystemExit('IMPOSSIBILITY FAIL: %s has %d frames with identical means - a frozen input, not a result'
                         % (tag, len(vals)))
    print('%s: frame means vary, sd %.6f over %d frames' % (tag, float(np.std(vals)), len(vals)))

def run(s, tags):
    n = int(os.environ.get('PAIRED_N', '8'))
    for t in tags:
        cap(s, t, 0, n)

if __name__ == '__main__':
    cdp.with_session(412, 915, 2.626, lambda s: run(s, sys.argv[1:]))
