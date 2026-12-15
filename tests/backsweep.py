"""backsweep: does the glitter depend on the canvas backing size? A sweep, not a pair.

The pair at 350 and 919 showed mean light falling 2.4x and every pixel above half luminance going out. If that
is a smooth function of the backing, the sparkle is resolution-dependent by construction; if it is a cliff,
something switches. Same page, same dpr 2.626 capture, backing multiplied by a constant K.
"""
import os, sys
import numpy as np
from PIL import Image
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cdp, devicecap as DC, nearfield as NF

ROOT = DC.ROOT
W, H, DPR = DC.W, DC.H, DC.DPR
LINE = ('canvas.width=Math.max(1,Math.floor(innerWidth*scale));'
        'canvas.height=Math.max(1,Math.floor(innerHeight*scale));')
CY0, CY1, CX0, CX1 = 2000, 2320, 381, 701
KS = [1.0, 1.43, 2.0, 2.626]


def page(k):
    idx = open(os.path.join(ROOT, 'index.html')).read()
    src = open(os.path.join(ROOT, 'shader.js')).read()
    assert LINE in src
    rep = ('canvas.width=Math.max(1,Math.floor(innerWidth*scale*%r));'
           'canvas.height=Math.max(1,Math.floor(innerHeight*scale*%r));' % (k, k))
    src = src.replace(LINE, rep, 1)
    html = idx.replace('<script src="shader.js" defer></script>', '<script>%s</script>' % src, 1)
    html = html.replace('<head>', '<head>' + DC.NOTEXT, 1)
    p = os.path.join(ROOT, 'S-backsweep.html')
    open(p, 'w').write(html)
    return p


def main():
    print('%-8s %-12s %-10s %-8s %-8s %-8s' % ('K', 'backing', 'fine E', 'meanL', 'max', '>0.5 %'))
    for k in KS:
        pg = page(k)
        out = '/tmp/bs-%s.png' % k

        def go(s, pg=pg, out=out):
            s.goto('file://' + pg, 4.0)
            sh = s.evaluate(DB_PROBE)
            s.screenshot(out)
            return sh

        sh = cdp.with_session(W, H, DPR, go)
        a = np.asarray(Image.open(out).convert('RGB').crop((CX0, CY0, CX1, CY1)), dtype=np.float64) / 255.0
        L = 0.2126 * a[..., 0] + 0.7152 * a[..., 1] + 0.0722 * a[..., 2]
        print('%-8s %-12s %.6f   %.4f   %.4f   %.2f' % (k, sh, DC.energy(L), L.mean(), L.max(), (L > 0.5).mean() * 100))
    os.remove(pg)


DB_PROBE = ("JSON.stringify(document.querySelector('canvas').width+'x'+document.querySelector('canvas').height)")


if __name__ == '__main__':
    main()
