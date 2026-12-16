"""backing1to1: run 2 of the backing-store energy pair, and a 1:1 near-water crop at screen scale.

The parent asked for a near-water crop of buffer against device at 1:1, and I owe a repeat of the 1.48x
before standing on it. One run does both: capture the shipped-backing page and the device-backing page at
1082x2403, measure native fine energy again, and build a three-panel crop where all three panels are shown
at the same screen scale - device shipped, device patched, and the 412x915 buffer enlarged 2.626x by NEAREST
so its own pixel grid stays visible and honest.
"""
import os, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cdp, devicecap as DC, nearfield as NF
import deviceback as DB

OUT = '/downloads/compare-backing-1to1-2026-12-16.png'
FONT_B = '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'
FONT_R = '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'
W, H, DPR = DC.W, DC.H, DC.DPR
PANEL = 320
CY0, CY1 = 2000, 2320          # device rows, inside the near-water band (buffer rows 700-907 -> 1838-2382)
CX0, CX1 = 381, 701            # device cols, centred on the frame


def native(path):
    im = np.asarray(Image.open(path).convert('RGB'), dtype=np.float64) / 255.0
    return DC.energy(DC.lum(im))


def main():
    vert, b = NF.shader_builds()
    Lb = NF.lum(NF.render_session(vert, [('x', b[0][1], None, None)])['x'][:, :, :3])
    paths, caps = [], []
    try:
        for patched in (False, True):
            pg = DB.page(patched); paths.append(pg)
            out = '/tmp/b1-%s.png' % ('dev' if patched else 'css')

            def go(s, pg=pg, out=out):
                s.goto('file://' + pg, 4.0)
                sh = s.evaluate(DB.PROBE)
                s.screenshot(out)
                return sh

            caps.append((patched, cdp.with_session(W, H, DPR, go), out))
        ecss = native('/tmp/b1-css.png')
        edev = native('/tmp/b1-dev.png')
        print('native 1082x2403 fine energy  shipped %.6f  device-backed %.6f  ratio %.3f'
              % (ecss, edev, edev / ecss))
        for patched, sh, _ in caps:
            print('  %-5s canvas %s' % ('DEV' if patched else 'CSS', sh))

        # buffer crop at the same screen scale, NEAREST so its pixel grid is not smoothed away
        buf = Image.fromarray((np.clip(Lb, 0, 1) * 255).astype(np.uint8)).convert('RGB')
        by0, by1 = int(round(CY0 / DPR)), int(round(CY1 / DPR))
        bx0, bx1 = int(round(CX0 / DPR)), int(round(CX1 / DPR))
        bcr = buf.crop((bx0, by0, bx1, by1)).resize((PANEL, PANEL), Image.NEAREST)

        dev = Image.open('/tmp/b1-dev.png').convert('RGB').crop((CX0, CY0, CX1, CY1)).resize((PANEL, PANEL), Image.LANCZOS)
        css = Image.open('/tmp/b1-css.png').convert('RGB').crop((CX0, CY0, CX1, CY1)).resize((PANEL, PANEL), Image.LANCZOS)

        f_t = ImageFont.truetype(FONT_B, 26)
        f_l = ImageFont.truetype(FONT_B, 22)
        f_n = ImageFont.truetype(FONT_R, 19)
        pad, top = 14, 96
        fig = Image.new('RGB', (PANEL + 2 * pad, top + 3 * (PANEL + 62) + pad), (14, 14, 16))
        d = ImageDraw.Draw(fig)
        d.text((pad, 16), 'Same water, same scale, 1:1', font=f_t, fill=(240, 240, 240))
        d.text((pad, 52), 'fine energy at 1082x2403: shipped %.6f, device-backed %.6f (%.2fx)'
               % (ecss, edev, edev / ecss), font=f_n, fill=(168, 168, 172))
        rows = [
            (css, 'SHIPPED  canvas 350x777', 'the browser upscales it 3.09x to the screen'),
            (dev, 'DEVICE BACKING  canvas 919x2042', 'same shader, backing store x devicePixelRatio'),
            (bcr, 'BUFFER 412x915, shown 2.626x NEAREST', 'what the measurements compare against'),
        ]
        y = top
        for im, lab, sub in rows:
            d.text((pad, y), lab, font=f_l, fill=(235, 235, 235))
            d.text((pad, y + 27), sub, font=f_n, fill=(150, 150, 154))
            fig.paste(im, (pad, y + 52))
            y += PANEL + 62
        fig.save(OUT)
        print('wrote', OUT, fig.size)
    finally:
        for p in paths:
            try:
                os.remove(p)
            except OSError:
                pass


main()
