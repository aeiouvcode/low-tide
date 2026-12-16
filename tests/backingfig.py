"""backingfig: the near-water crop at screen scale, shipped backing against device backing.

Built from the two captures of the run that measured the ceiling change, with the numbers measured in that
same run: the shipped page backs its canvas at 350x777, the patched page at 919x2042, both captured at
1082x2403. The crop is the same device rows in both, enlarged 2.626x so a device pixel is a screen pixel.
"""
import numpy as np
from PIL import Image, ImageDraw, ImageFont

CY0, CY1, CX0, CX1 = 2000, 2320, 381, 701
OUT = '/downloads/compare-backing-1to1-2026-12-16.png'
FB = '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'
FR = '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'
PANEL = 320


def stats(p):
    a = np.asarray(Image.open(p).convert('RGB').crop((CX0, CY0, CX1, CY1)), dtype=np.float64) / 255.0
    L = 0.2126 * a[..., 0] + 0.7152 * a[..., 1] + 0.0722 * a[..., 2]
    return L.mean(), L.max(), (L > 0.5).mean() * 100.0


def main():
    rows = []
    for path, lab, sub in (('/tmp/b1-css.png', 'SHIPPED  350x777 backing', 'upscaled 3.09x to the screen'),
                           ('/tmp/b1-dev.png', 'BACKING x dpr  919x2042', 'same shader, same crop')):
        m, mx, frac = stats(path)
        rows.append((path, lab, sub, m, mx, frac))
        print('%-16s mean %.4f  max %.4f  above 0.5: %.2f per cent' % (lab.split('  ')[0], m, mx, frac))
    f_t, f_l, f_n = (ImageFont.truetype(FB, 20), ImageFont.truetype(FB, 19), ImageFont.truetype(FR, 15))
    pad, top = 14, 104
    fig = Image.new('RGB', (PANEL + 2 * pad, top + 2 * (PANEL + 74) + pad), (14, 14, 16))
    d = ImageDraw.Draw(fig)
    d.text((pad, 12), 'Ceiling kills the glitter', font=f_t, fill=(240, 240, 240))
    d.text((pad, 44), 'near water, same device crop, 1:1', font=f_n, fill=(168, 168, 172))
    d.text((pad, 66), 'fine energy 1.49x, mean light 0.43x', font=f_n, fill=(168, 168, 172))
    d.text((pad, 84), 'no pixel above 0.5 in the right panel', font=f_n, fill=(168, 168, 172))
    y = top
    for path, lab, sub, m, mx, frac in rows:
        d.text((pad, y), lab, font=f_l, fill=(235, 235, 235))
        d.text((pad, y + 24), sub, font=f_n, fill=(150, 150, 154))
        d.text((pad, y + 42), 'mean %.3f  max %.2f  >0.5: %.2f%%' % (m, mx, frac), font=f_n, fill=(150, 150, 154))
        im = Image.open(path).convert('RGB').crop((CX0, CY0, CX1, CY1)).resize((PANEL, PANEL), Image.LANCZOS)
        fig.paste(im, (pad, y + 62))
        y += PANEL + 74
    fig.save(OUT)
    print('wrote', OUT, fig.size)


if __name__ == '__main__':
    main()
