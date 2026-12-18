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
    os.remove(pg)

def run(s, tags):
    n = int(os.environ.get('PAIRED_N', '8'))
    for t in tags:
        cap(s, t, 0, n)

if __name__ == '__main__':
    cdp.with_session(412, 915, 2.626, lambda s: run(s, sys.argv[1:]))
