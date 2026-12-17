"""Chunked, resumable capture at DECLARED animation times, for runs too long for one command window.

Frames land in /downloads/lt-tclock-<tag>/NN.png as raw screenshots, so a run can be split across command windows
and resumed, exactly as stability.py does for the wall-clock series. t = T0 + k*DT is declared, so the frames of a
resumed run are the same frames the single run would have produced.
  python3 tests/tcap.py capture <tag> <k_from> <k_to>
  python3 tests/tcap.py measure <tag> [repeat]
"""
import os, sys, json, time, numpy as np
from PIL import Image
sys.path.insert(0,'/downloads/lt57/tests')
import cdp, devicecap as DC
BANDS = {'sky':(700,1000), 'far':(1037,1471), 'mid':(1471,1900), 'near':(1900,2200)}
LINE = ('canvas.width=Math.max(1,Math.floor(innerWidth*scale));'
        'canvas.height=Math.max(1,Math.floor(innerHeight*scale));')
DT = 1.0; T0 = 0.0; N = 16

def page(patch=None, tag='tcap'):
    idx = open(os.path.join(DC.ROOT,'index.html')).read()
    src = open(os.path.join(DC.ROOT,'shader.js')).read()
    if patch:
        old,new = patch
        # AN EMPTY ANCHOR IS NOT A PATCH. str.replace('' , x, 1) inserts at position zero and returns a page that
        # looks patched but is not, which is how eight unpatched frames were captured on 17 Dec. The membership test
        # below cannot catch it, because an empty string is always present.
        assert old, 'empty anchor refused: a patch must name the line it replaces'
        assert old in src, 'anchor missing'
        src = src.replace(old,new,1)
    src = src.replace(LINE, ('canvas.width=Math.max(1,Math.floor(innerWidth*scale*1.0));'
                             'canvas.height=Math.max(1,Math.floor(innerHeight*scale*1.0));'), 1)
    # THE CLOCK MUST BE ABSOLUTE. As shipped uT = (window.__t||0) + elapsed + 10., and elapsed is a module-local
    # that has already accumulated the settle time when we pause, so two sessions at the same __t differ by an
    # unknown offset - measured as up to 170 of 255 per pixel. With this patch __t, when set, IS the animation
    # time, and elapsed cannot leak in.
    OLD = 'gl.uniform1f(uT,(window.__t||0)+elapsed+10.)'
    assert OLD in src, 'uT anchor missing'
    src = src.replace(OLD, 'gl.uniform1f(uT,(window.__t!==undefined?window.__t:(elapsed+10.)))', 1)
    # uTg seeds the grain and is read from the WALL clock (now/1000.), so two sessions at the same declared t still
    # differ by 4 of 255. It must be derived from the ANIMATION clock, not pinned to a constant: a constant would
    # freeze the grain into a still texture - a product change - and would also blind the measurement to any defect
    # that shows only through grain variation. Same declared t, same grain; different t, different grain.
    ADAPT = 'if(fps<24&&qScale>.42){qScale*=.8;applyScale()}else if(fps>45&&qScale<1.7){qScale*=1.12;applyScale()}'
    assert ADAPT in src, 'adapt anchor missing'
    src = src.replace(ADAPT, '', 1)
    OLDG = 'gl.uniform1f(uTg,now/1000.)'
    assert OLDG in src, 'uTg anchor missing'
    src = src.replace(OLDG, 'gl.uniform1f(uTg,(window.__t!==undefined?window.__t:(now/1000.)))', 1)
    # DIAGNOSTIC ONLY, never a product change: TCLOCK_UTG pins the grain seed so the sky's variance can be split
    # into grain and structure. A constant seed freezes the grain into a still texture and must never ship.
    if os.environ.get('TCLOCK_UTG') is not None:
        src = src.replace('gl.uniform1f(uTg,(window.__t!==undefined?window.__t:(now/1000.)))',
                          'gl.uniform1f(uTg,%s)' % os.environ['TCLOCK_UTG'], 1)
    html = idx.replace('<script src="shader.js" defer></script>','<script>%s</script>'%src,1)
    html = html.replace('<head>','<head>'+DC.NOTEXT+'<script>window.__t=%s;</script>'%T0,1)
    p = os.path.join(DC.ROOT,'S-%s.html'%tag); open(p,'w').write(html); return p


def assert_distinct(tag, files=None):
    """EVERY CAPTURE ASSERTS ITS FRAMES ARE DISTINCT.

    WHY THIS LINE AND NOT A STRONGER ONE. A frozen clock produces perfectly reproducible frames, so determinism and
    stability both read as a PASS on a run that measured nothing: on 17 Dec an unpatched capture of the shipped build
    returned four identical frames because the page ran its own clock under clock=freeze. Every other check in this
    harness passes on that run. Distinctness is the cheapest test that fails on it, and it costs one hash per frame.

    repeat.png is excluded on purpose: it is the determinism control and is SUPPOSED to equal frame 00.
    """
    import hashlib
    d = '/downloads/lt-tclock-%s' % tag
    if files is None:
        files = sorted(f for f in os.listdir(d) if f.endswith('.png') and f[:2].isdigit())
    files = [f for f in files if f != 'repeat.png']
    seen = {}
    dupes = []
    for f in files:
        h = hashlib.sha256(open(os.path.join(d, f), 'rb').read()).hexdigest()
        if h in seen:
            dupes.append((seen[h], f))
        else:
            seen[h] = f
    if len(files) < 2:
        print('distinct: %d frame(s) in %s, nothing to compare' % (len(files), tag)); return 0
    if dupes:
        raise SystemExit('NON-DEGENERACY FAIL: %d of %d frames in %s are byte-identical (%s) - a frozen clock or a '
                         'dead canvas, not a measurement' % (len(dupes), len(files), tag,
                         ', '.join('%s=%s' % p for p in dupes[:6])))
    print('distinct: %d of %d frames in %s all differ' % (len(files), len(files), tag)); return 0

def capture(s, tag, a, b, patch=None):
    d = '/downloads/lt-tclock-%s' % tag; os.makedirs(d, exist_ok=True)
    pg = page(patch, tag)
    for k in range(a, b):
        f = os.path.join(d, '%02d.png' % k)
        if os.path.exists(f):
            print('k=%d present, skipped' % k); continue
        t = time.time()
        s.goto('file://%s?t=%s&clock=freeze' % (pg, T0 + k*DT), 1.5)
        s.screenshot(f)
        print('k=%02d  declared t %.1f s  captured in %.1f s' % (k, T0+k*DT, time.time()-t))
    assert_distinct(tag)
    os.remove(pg)

def capture_pinned(s, tag, a, b, patch=None):
    """One navigation, then pin the clock per frame: uT = (window.__t||0) + elapsed + 10., and elapsed stops
    accumulating when window.__pauseMotion is set, so __t alone sets the animation time exactly. No reloads - the
    repeated navigation is what detached the tab."""
    d = '/downloads/lt-tclock-%s' % tag; os.makedirs(d, exist_ok=True)
    pg = page(patch, tag)
    s.goto('file://' + pg, 3.0)
    # WARM-UP: the first frame after load is drawn before the canvas has settled (the page's own resize/scale runs
    # on load), so a screenshot taken there catches a different state - measured as 249 of 255 against a settled
    # frame at the same declared t. One discarded frame, at the first declared t, before any capture.
    s.evaluate('window.__t = %s;' % T0)
    time.sleep(0.6)
    s.screenshot('/tmp/warmup.png')
    os.remove('/tmp/warmup.png')
    for k in range(a, b):
        f = os.path.join(d, '%02d.png' % k)
        if os.path.exists(f):
            print('k=%d present, skipped' % k); continue
        t = time.time()
        s.evaluate('window.__t = %s;' % (T0 + k*DT))
        time.sleep(0.35)
        s.screenshot(f)
        print('k=%02d  declared t %.1f s  captured in %.2f s' % (k, T0+k*DT, time.time()-t))
    assert_distinct(tag)
    os.remove(pg)

def measure(tag, repeat=False):
    d = '/downloads/lt-tclock-%s' % tag
    have = sorted(int(f[:2]) for f in os.listdir(d) if f.endswith('.png') and f[:2].isdigit() and int(f[:2]) < N)
    missing = [k for k in range(N) if k not in have]
    print('frames present %d of %d; missing %s' % (len(have), N, missing if missing else 'none'))
    if missing: return 9
    A = np.stack([DC.lum(np.asarray(Image.open(os.path.join(d,'%02d.png'%k)).convert('RGB'),dtype=np.float64)/255.0) for k in range(N)])
    if repeat:
        rep = DC.lum(np.asarray(Image.open(os.path.join(d,'repeat.png')).convert('RGB'),dtype=np.float64)/255.0)
        dd = float(np.abs(rep-A[0]).max())
        print('DETERMINISM: repeated t=%.1f differs from frame 0 by max %.6f' % (T0, dd))
        if dd > 1e-6:
            print('PRECONDITION FAIL determinism'); return 9
    # PRECONDITION: NON-DEGENERACY. A frozen clock is perfectly deterministic, so stability alone proves nothing.
    # The window must MOVE: the first and last frame must differ by more than the grain floor.
    GRAIN = 0.02
    dd2 = float(np.abs(A[0]-A[N-1]).max())
    print('NON-DEGENERACY: frame 0 against frame %d differs by max %.4f (grain floor %.3f)' % (N-1, dd2, GRAIN))
    if dd2 <= GRAIN:
        print('PRECONDITION FAIL non-degeneracy: the window is flat, the clock is frozen and the run measures nothing')
        return 9
    sd = A.std(axis=0); mean = A.mean(axis=0); rel = 100*sd/np.maximum(mean,1e-6)
    ok = True; out = []
    for k,(a,b) in BANDS.items():
        v = rel[a:b]; band = float(v.mean()); lo,hi = float(v.mean(axis=1).min()), float(v.mean(axis=1).max())
        if not (lo-1e-9 <= band <= hi+1e-9):
            ok = False; print('PRECONDITION FAIL rows %s: %.2f outside %.2f..%.2f' % (k,band,lo,hi))
        out.append('%s %.2f%% (L%.3f, rows %.2f..%.2f)' % (k,band,float(mean[a:b].mean()),lo,hi))
    print(('OK   ' if ok else 'FAIL ') + 'window %.1f s, dt %.1f, N %d   ' % ((N-1)*DT, DT, N) + '   '.join(out))
    return 0 if ok else 9

if __name__ == '__main__':
    mode, tag = sys.argv[1], sys.argv[2]
    if mode == 'pin':
        a,b = int(sys.argv[3]), int(sys.argv[4])
        patch = (sys.argv[5], sys.argv[6]) if len(sys.argv) > 6 else None
        cdp.with_session(412,915,2.626, lambda s: capture_pinned(s, tag, a, b, patch))
    elif mode == 'capture':
        a,b = int(sys.argv[3]), int(sys.argv[4])
        patch = (sys.argv[5], sys.argv[6]) if len(sys.argv) > 6 else None
        cdp.with_session(412,915,2.626, lambda s: capture(s, tag, a, b, patch))
    elif mode == 'distinct':
        sys.exit(assert_distinct(tag))
    else:
        sys.exit(measure(tag, repeat=('repeat' in sys.argv)))
