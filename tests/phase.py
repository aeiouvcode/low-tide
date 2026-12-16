"""phase: does the sea travel across the frame, or does it breathe in place?

A real swell crosses the frame, so the far band's brightness peaks a fixed lag BEFORE the near band's. If the two
bands pulse together, the water is breathing rather than travelling - a tell no texture fix hides. Same capture
protocol as tests/stability.py; near band device rows 1838-2382, far band 1037-1471.
"""
import os, sys, subprocess
import numpy as np
from PIL import Image
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cdp, devicecap as DC

NEAR = (1838, 2382)
FAR = (1037, 1471)
LINE = ('canvas.width=Math.max(1,Math.floor(innerWidth*scale));'
        'canvas.height=Math.max(1,Math.floor(innerHeight*scale));')
N = 16


def main():
    src = subprocess.check_output(['git', '-C', DC.ROOT, 'show', 'rebuild-eba3df3:shader.js']).decode()
    idx = open(os.path.join(DC.ROOT, 'index.html')).read()
    rep = ('canvas.width=Math.max(1,Math.floor(innerWidth*scale*1.0));'
           'canvas.height=Math.max(1,Math.floor(innerHeight*scale*1.0));')
    src = src.replace(LINE, rep, 1)
    html = idx.replace('<script src="shader.js" defer></script>', '<script>%s</script>' % src, 1)
    html = html.replace('<head>', '<head>' + DC.NOTEXT, 1)
    pg = os.path.join(DC.ROOT, 'S-phase.html')
    open(pg, 'w').write(html)
    near, far = [], []

    def go(s, pg=pg):
        s.goto('file://' + pg, 6.0)
        for i in range(N):
            p = '/tmp/ph-%02d.png' % i
            s.screenshot(p)
            L = DC.lum(np.asarray(Image.open(p).convert('RGB'), dtype=np.float64) / 255.0)
            near.append(L[NEAR[0]:NEAR[1], :].mean())
            far.append(L[FAR[0]:FAR[1], :].mean())
            os.remove(p)

    cdp.with_session(412, 915, 2.626, go)
    os.remove(pg)
    n, f = np.array(near), np.array(far)
    print('near  mean %.3f sd %.3f   far mean %.3f sd %.3f' % (n.mean(), n.std(), f.mean(), f.std()))
    for k in range(0, 6):
        c = np.corrcoef(n[k:], f[:len(f) - k])[0, 1] if k else np.corrcoef(n, f)[0, 1]
        print('lag %d: correlation between far and near %.2f' % (k, c))
    a, b = n - n.mean(), f - f.mean()
    print('lag-0 coherence |corr| %.2f ; if this is near 1 the bands move together' % abs(np.corrcoef(a, b)[0, 1]))


if __name__ == '__main__':
    main()
