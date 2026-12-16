"""deviceback: is the shipped canvas backed at device resolution? And what happens if it is?

THE QUESTION, from the parent: the device composite kept 0.44 of the buffer's fine energy. If the canvas is
backed at CSS size the browser upscales it 2.626x and half the energy was never rendered; if it is backed at
device resolution the 0.44 is a harness artefact.

THE TEST, in two parts:
  1. report the canvas BACKING SIZE at dpr 1.0 and 2.626 for the shipped page;
  2. patch ONLY the backing-store line to multiply by devicePixelRatio (CSS size unchanged), capture again,
     and report the fine-energy ratio against the same 412x915 buffer.
Prediction, written first: if the ratio is a backing-size property it rises toward 1.0 with the patch; if it
is a compositor property it stays near 0.44.
"""
import os, sys
import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cdp, devicecap as DC, nearfield as NF

ROOT = DC.ROOT
W, H, DPR = DC.W, DC.H, DC.DPR
BACK = ('canvas.width=Math.max(1,Math.floor(innerWidth*scale));'
        'canvas.height=Math.max(1,Math.floor(innerHeight*scale));')
BACK_DEV = ('canvas.width=Math.max(1,Math.floor(innerWidth*scale*(devicePixelRatio||1)));'
            'canvas.height=Math.max(1,Math.floor(innerHeight*scale*(devicePixelRatio||1)));')
PROBE = ("JSON.stringify({dpr:devicePixelRatio,cw:document.querySelector('canvas').width,"
         "ch:document.querySelector('canvas').height,cssw:document.querySelector('canvas').clientWidth,"
         "scale:window.__renderScale})")


def page(patched):
    idx = open(os.path.join(ROOT, 'index.html')).read()
    src = open(os.path.join(ROOT, 'shader.js')).read()
    if patched:
        assert BACK in src, 'backing-store line not found'
        src = src.replace(BACK, BACK_DEV, 1)
    html = idx.replace('<script src="shader.js" defer></script>', '<script>%s</script>' % src, 1)
    html = html.replace('<head>', '<head>' + DC.NOTEXT, 1)
    p = os.path.join(ROOT, 'S-devback-%s.html' % ('dev' if patched else 'css'))
    open(p, 'w').write(html)
    return p


def main():
    vert, b = NF.shader_builds()
    base = b[0][1]
    Lb = NF.lum(NF.render_session(vert, [('x', base, None, None)])['x'][:, :, :3])
    eb = DC.energy(Lb)
    print('buffer 412x915 fine energy %.6f' % eb)
    paths = []
    try:
        for patched in (False, True):
            pg = page(patched); paths.append(pg)
            out = '/tmp/devback-%s.png' % ('dev' if patched else 'css')

            def go(s, pg=pg, out=out):
                s.goto('file://' + pg, 4.0)
                sh = s.evaluate(PROBE)
                s.screenshot(out)
                return sh

            sh = cdp.with_session(W, H, DPR, go)
            dev = Image.open(out).convert('RGB')
            im = dev.resize((W, H), Image.BOX)
            e = DC.energy(DC.lum(np.asarray(im, dtype=np.float64) / 255.0))
            print('%-4s canvas %s  capture %dx%d  fine energy %.6f  ratio %.3f'
                  % ('DEV' if patched else 'CSS', sh, dev.size[0], dev.size[1], e, e / eb))
    finally:
        for p in paths:
            try:
                os.remove(p)
            except OSError:
                pass


if __name__ == '__main__':
    main()
