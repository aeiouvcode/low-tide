"""compare7: each sky level twice - the renderer's buffer and the device composite - one session, labelled.

Left column: the renderer's 412x915 buffer (what every number in this lane is measured on).
Right column: the same level captured through the page at dpr 2.626 and brought back to 412x915 (what the
owner actually sees). Labels carry the measured fine-energy ratio per level.
    python3 tests/compare7.py -> /downloads/compare-device-vs-buffer-2026-12-16.png
"""
import os, sys
import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import nearfield as NF
import patchlib as P
import devicecap as DC

GRAD = DC.GRAD
LEVELS = DC.LEVELS
W, H = 240, int(round(915 * 240 / 412.0))
OUT = '/downloads/compare-device-vs-buffer-2026-12-16.png'


def main():
    vert, b = NF.shader_builds()
    base = b[0][1]
    frags = {lv: (base if lv >= 0.999 else P.sub(base, GRAD, '  return mix(zn,hz*glowAz,g)*%.2f;' % lv, 'lvl %g' % lv)) for lv in LEVELS}
    R = NF.render_session(vert, [('%.2f' % lv, frags[lv], None, None) for lv in LEVELS])

    rows = []
    for lv in LEVELS:
        Lb = NF.lum(R['%.2f' % lv][:, :, :3])
        eb = DC.energy(Lb)
        dev = Image.open('/tmp/dev-sky-%03d.png' % int(round(lv * 100))).convert('RGB')
        ds = np.asarray(dev.resize((412, 915), Image.BOX), dtype=np.float64) / 255.0
        ed = DC.energy(DC.lum(ds))
        rows.append((lv, R['%.2f' % lv][:, :, :3], ds, eb, ed))

    pad, head = 6, 34
    canvas = Image.new('RGB', (2 * W + 3 * pad, len(rows) * (H + head) + pad), (16, 16, 18))
    d = ImageDraw.Draw(canvas)
    for i, (lv, buf, dev, eb, ed) in enumerate(rows):
        y = pad + i * (H + head)
        for j, (im, t, lb) in enumerate((
                (buf, 'SKY %.2f  buffer' % lv, 'fine energy %.4f' % eb),
                (dev, 'SKY %.2f  device dpr 2.626' % lv, 'fine energy %.4f  (%.0f%% of buffer)' % (ed, 100 * ed / eb)))):
            x = pad + j * (W + pad)
            canvas.paste(Image.fromarray((np.clip(im, 0, 1) * 255).astype(np.uint8)).resize((W, H), Image.LANCZOS), (x, y + head))
            d.text((x, y + 2), t, fill=(255, 255, 255))
            d.text((x, y + 15), lb, fill=(205, 205, 205))
            d.text((x, y + 26), 'same level, same frame', fill=(110, 110, 110))
    canvas.save(OUT)
    print('wrote %s (%d x %d)' % (OUT, canvas.size[0], canvas.size[1]))
    for lv, _, _, eb, ed in rows:
        print('  level %.2f  buffer %.4f  device %.4f  ratio %.3f' % (lv, eb, ed, ed / eb))


main()
