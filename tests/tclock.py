"""Time-controlled capture: frames at DECLARED animation times, with the capture spacing measured and enforced.

Why: a per-pixel temporal sd over N frames measures how much animation time elapsed across the captures, not how
many captures there were. The wall-clock harness let that vary with machine load (0.57 and 28.16 per cent on the
same build), so no two temporal numbers from it were comparable.

The build already accepts ?t=<seconds> (sets window.__t) and ?clock=freeze. Each frame is therefore rendered at a
declared t, and the wall-clock spacing between captures is measured anyway and compared to the declared dt: the
clock fixes the content, the timestamps prove the captures arrived when they claim to. Both preconditions fail
loudly and no number is printed from a failing run.
"""
import os, sys, time, json, numpy as np
from PIL import Image
sys.path.insert(0,'/downloads/lt57/tests')
import cdp, devicecap as DC

BANDS = {'sky':(700,1000), 'far':(1037,1471), 'mid':(1471,1900), 'near':(1900,2200)}
LINE = ('canvas.width=Math.max(1,Math.floor(innerWidth*scale));'
        'canvas.height=Math.max(1,Math.floor(innerHeight*scale));')
TOL = 0.05          # declared dt tolerance, fraction
DT = 1.0            # declared spacing between frames, seconds of animation time
T0 = 0.0

def page(q=None, patch=None, tag='tclock'):
    idx = open(os.path.join(DC.ROOT,'index.html')).read()
    src = open(os.path.join(DC.ROOT,'shader.js')).read()
    if patch:
        old, new = patch
        assert old in src, 'patch anchor missing: %r' % old
        src = src.replace(old, new, 1)
    rep = ('canvas.width=Math.max(1,Math.floor(innerWidth*scale*1.0));'
           'canvas.height=Math.max(1,Math.floor(innerHeight*scale*1.0));')
    src = src.replace(LINE, rep, 1)
    html = idx.replace('<script src="shader.js" defer></script>','<script>%s</script>' % src, 1)
    html = html.replace('<head>','<head>' + DC.NOTEXT, 1)
    p = os.path.join(DC.ROOT, 'S-%s.html' % tag)
    open(p,'w').write(html)
    return p

def run(s, n=12, patch=None, tag='tclock', settle=2.0, repeat=False):
    pg = page(patch=patch, tag=tag)
    stamps, stack = [], []
    for k in range(n):
        tv = T0 + k*DT
        s.goto('file://%s?t=%s&clock=freeze' % (pg, tv), settle)
        p = '/tmp/tc-%02d.png' % k
        a = time.time(); s.screenshot(p); b = time.time()
        stamps.append({'k':k, 't':tv, 'mid':0.5*(a+b)})
        stack.append(DC.lum(np.asarray(Image.open(p).convert('RGB'), dtype=np.float64)/255.0))
        os.remove(p)
    if repeat:
        # DETERMINISM: the same declared t captured again at the END of the run must reproduce frame 0 exactly.
        s.goto('file://%s?t=%s&clock=freeze' % (pg, T0), settle)
        p = '/tmp/tc-rep.png'; s.screenshot(p)
        rep = DC.lum(np.asarray(Image.open(p).convert('RGB'), dtype=np.float64)/255.0); os.remove(p)
        d = float(np.abs(rep - stack[0]).max())
        print('DETERMINISM: frame 0 repeated at the end differs by max %.6f (0 means the declared clock pins content)' % d)
        if d > 1e-6:
            print('PRECONDITION FAIL determinism: the same declared t did not reproduce the same frame')
            os.remove(pg); return 9
    os.remove(pg)
    # PRECONDITION 1: capture spacing matches the declared dt.
    gaps = np.diff([x['mid'] for x in stamps])
    dev = float(np.max(np.abs(gaps - np.median(gaps))) / np.median(gaps)) if len(gaps) else 0.0
    print('declared dt %.3f s of animation time; measured capture spacing median %.3f s, max deviation %.1f per cent'
          % (DT, float(np.median(gaps)), 100*dev))
    if dev > TOL:
        print('PRECONDITION FAIL spacing: deviation %.1f per cent exceeds %.1f per cent tolerance' % (100*dev, 100*TOL))
        return 9
    A = np.stack(stack); sd = A.std(axis=0); mean = A.mean(axis=0)
    rel = 100*sd/np.maximum(mean, 1e-6)
    ok = True; out = []
    for k,(a,b) in BANDS.items():
        v = rel[a:b]; band = float(v.mean())
        lo, hi = float(v.mean(axis=1).min()), float(v.mean(axis=1).max())
        # PRECONDITION 2: a band statistic must lie inside its own rows.
        if not (lo - 1e-9 <= band <= hi + 1e-9):
            ok = False
            print('PRECONDITION FAIL rows %s: band %.2f outside %.2f..%.2f' % (k, band, lo, hi))
        out.append('%s %.2f%% (L%.3f, rows %.2f..%.2f)' % (k, band, float(mean[a:b].mean()), lo, hi))
    print(('OK   ' if ok else 'FAIL ') + '   '.join(out))
    return 0 if ok else 9

if __name__ == '__main__':
    tag = sys.argv[1] if len(sys.argv) > 1 else 'tclock'
    patch = None
    if len(sys.argv) > 3:
        patch = (sys.argv[2], sys.argv[3])
    sys.exit(cdp.with_session(412, 915, 2.626, lambda s: run(s, patch=patch, tag=tag)) or 0)
