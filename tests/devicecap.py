"""devicecap: what the compositor does to the picture, measured on ONE GRID.

The lane's numbers and review frames come from the renderer's own 412x915 buffer (gl.readPixels). The owner
sees the page composited on a dpr 2.626 phone, where a canvas rendered at 0.35-0.85 scale is upscaled. This
captures the same three sky levels through the screenshot path at deviceScaleFactor 2.626 and brings each
capture BACK DOWN to 412x915 with a named filter, so both images are the same size when compared.

WHY NOT NORMALISE ACROSS RESOLUTIONS: a Laplacian scales with the inverse square of pixel spacing, so a
2.626x capture has ~6.9x smaller Laplacian for identical content and any correction is a model of the
relationship rather than the relationship. One grid, no correction.

    python3 tests/devicecap.py
"""
import os, sys
import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import nearfield as NF
import patchlib as P
import cdp

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GRAD = '  return mix(zn,hz*glowAz,g);'
LEVELS = [1.00, 0.70, 0.45]
NEAR = (700, 907)
W, H, DPR = 412, 915, 2.626
NOTEXT = ('<style>.panel .stage h1,.panel .stage h2,.panel .stage p,.eyebrow,.period,.mast,.rail,'
          '.vertical,.opening-footer,footer{visibility:hidden!important}</style>')


def page_for(level):
    idx = open(os.path.join(ROOT, 'index.html')).read()
    src = open(os.path.join(ROOT, 'shader.js')).read()
    if level < 0.999:
        src = src.replace(GRAD, '  return mix(zn,hz*glowAz,g)*%.2f;' % level, 1)
        assert ('*%.2f;' % level) in src
    html = idx.replace('<script src="shader.js" defer></script>', '<script>%s</script>' % src, 1)
    html = html.replace('<head>', '<head>' + NOTEXT, 1)
    path = os.path.join(ROOT, 'S-sky-%03d.html' % int(round(level * 100)))
    open(path, 'w').write(html)
    return path


def lum(a):
    return a[..., 0] * 0.2126 + a[..., 1] * 0.7152 + a[..., 2] * 0.0722


def energy(L):
    k = np.array([[0, 1, 0], [1, -4, 1], [0, 1, 0]], dtype=np.float64)
    band = L[NEAR[0]:NEAR[1]]
    lap = np.zeros_like(band)
    for dy in range(-1, 2):
        for dx in range(-1, 2):
            lap[1:-1, 1:-1] += k[dy + 1, dx + 1] * band[1 + dy:band.shape[0] - 1 + dy, 1 + dx:band.shape[1] - 1 + dx]
    return float(np.abs(lap[1:-1, 1:-1]).mean())


def main():
    vert, b = NF.shader_builds()
    base = b[0][1]
    frags = {}
    for lv in LEVELS:
        frags[lv] = base if lv >= 0.999 else P.sub(base, GRAD, '  return mix(zn,hz*glowAz,g)*%.2f;' % lv, 'level %g' % lv)
    hashes = P.distinct(dict((('%.2f' % k), v) for k, v in frags.items()), 'the sky levels')
    print('positive control: %d distinct (%s)' % (len(set(hashes.values())), ', '.join(hashes.values())))

    print('\n  level   buffer energy   device box    ratio    device lanczos   ratio   box-vs-lanczos')
    paths = []
    try:
        for lv in LEVELS:
            pg = page_for(lv)
            paths.append(pg)
            out = '/tmp/dev-sky-%03d.png' % int(round(lv * 100))

            def go(s, pg=pg, out=out):
                s.goto('file://' + pg, 3.2)
                sh = s.shape()
                s.screenshot(out)
                return sh

            sh = cdp.with_session(W, H, DPR, go)
            dev = Image.open(out).convert('RGB')
            Lb = NF.lum(NF.render_session(vert, [('x', frags[lv], None, None)])['x'][:, :, :3])
            eb = energy(Lb)
            eds = {}
            for name, filt in (('box', Image.BOX), ('lanczos', Image.LANCZOS)):
                im = dev.resize((W, H), filt)
                eds[name] = energy(lum(np.asarray(im, dtype=np.float64) / 255.0))
            print('  %.2f    %.6f      %.6f    %.3f     %.6f    %.3f    %.3f'
                  % (lv, eb, eds['box'], eds['box'] / eb, eds['lanczos'], eds['lanczos'] / eb,
                     abs(eds['box'] - eds['lanczos']) / eb))
            if lv == 1.00:
                print('    device capture shape: %s ; capture size %dx%d at dpr %s'
                      % (sh, dev.size[0], dev.size[1], DPR))
                a = lum(np.asarray(dev.resize((W, H), Image.BOX), dtype=np.float64) / 255.0)
                print('    NULL: the same downsample against itself -> %.6f (must be 0.000000)'
                      % abs(energy(a) - energy(a)))
    finally:
        for p in paths:
            try:
                os.remove(p)
            except OSError:
                pass


if __name__ == '__main__':
    main()
