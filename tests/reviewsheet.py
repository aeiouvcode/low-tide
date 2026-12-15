"""reviewsheet: his review in one look. The four held variants and the three diagnostic pairs as one labelled image.

NOT A RENDER, NOT A MEASUREMENT. Every frame here was rendered and measured earlier today; this script only crops, scales
and labels them, so it cannot change a number. The figures burned beside each panel are copied from tests/held-set.txt and
tests/pair-far-field.txt, and the script prints the panel list so the sheet and the records can be checked against
each other.

LAYOUT. Every row is the identical shipped baseline on the left and the state being offered on the right, which is how the
held set was built. The first row puts the reference photograph where the baseline would be, because the first thing to
see is what the water is being asked to match. Block A is the decision: reference, shipped, three variants, the measured
overshoot. Block B is the record behind them: the sky arm, the far-field pair and the encode that was tried and reverted.

The reference panel is mapped into the RENDER's angular space - the same mapping tests/banddist.py measures with, 412 px
over 32.2 degrees - so it lines up with the renders row for row. The photograph covers 17.7 degrees above the horizon to
19.6 below, so the parts of the panel it does not reach are flat grey and labelled, not filled in.

    python3 tests/reviewsheet.py
"""
import math, os, sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = '/downloads/review-water-2026-12-15.png'

# probe geometry, the same constants tests/banddist.py measures with
OUR_PITCH, OUR_F, REF_FPX, REF_HZ, REF_DPP = -0.14, 1.6, 3941.5, 1257, 0.01454
ROW_TOP, ROW_BOT = 250, 915          # the crop: enough sky to judge the gradient, all of the water

FONT_B = '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'
FONT_R = '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'
W, M, GUT = 780, 12, 12
COL = (W - 2 * M - GUT) // 2
PANEL_H = int(round(COL * (ROW_BOT - ROW_TOP) / 412.0))
B_B_IMG = W - 2 * M

# every figure below is copied from a record, with the record named. None is recomputed here.
SHIPPED_NUMS = ['band 1  1.79x / 1.41x', 'b2 1.73x    far/sky 0.466']
VARIANTS = [
    ('held-1-hue.png', 'SKY HUE',
     ['band 1  1.40x / 1.22x', 'b2 0.93x    far/sky 0.404'],
     'The reflection stops being orange-biased: the water reads cooler and greener.'),
    ('held-2-weight.png', 'REFLECTION WEIGHT 0.75',
     ['band 1  1.44x / 1.27x', 'b2 1.07x    far/sky 0.420'],
     'A quarter less sky in the water: darker, same hue, the gradient quieter.'),
    ('held-3-level-estimate.png', 'SKY LEVEL x0.96  (ESTIMATE)',
     ['no measured figure:', 'the arms are 1.00x and 0.85x'],
     'A 4 per cent cut in the sky gradient: the interpolated match, not a result.'),
    ('held-4-level-measured.png', 'SKY LEVEL x0.85  (MEASURED)',
     ['band 1  0.51x / 1.11x', 'b2 1.10x    far/sky 0.470'],
     'The measured arm, and it overshoots: band 1 falls to half the reference.'),
]
BLOCK_B = [
    ('pair-sky-2026-12-15.png', 'THE SKY ARM',
     "The same water under a fully grey sky of equal luminance. Ours is 4.3 times too red-saturated at the same "
     "elevation - linear R/B 16.648 against the reference's 3.881 - so this pair is the test of whether the bright "
     "excess is the sky's hue. Record: tests/sky-arm.txt"),
    ('pair-far-2026-12-15.png', 'THE FAR-FIELD PAIR',
     "Reflection 0.70, body 0.45 - the best measured build. Bands 1 and 2 land inside 1.3 on the share and 0.95 to "
     "1.23 on the level at once. The glitter goes from a continuous sheen to discrete specks, which no band statistic "
     "sees, and the sky is identical in both panels. Record: tests/pair-far-field.txt"),
    ('pair-encode-2026-12-15.png', 'THE OUTPUT ENCODE (TRIED AND REVERTED)',
     "The sRGB encode: the water's mean went 44.08 to 109.25 against a reference of 51.32, every band about twenty "
     "times out, deep orange sunset to pale peach. This is the regression the commit gate now refuses. "
     "Record: tests/output-encode.txt"),
]

F_TITLE, F_SUB = ImageFont.truetype(FONT_B, 46), ImageFont.truetype(FONT_R, 27)
F_NAME, F_NUM, F_LINE = (ImageFont.truetype(FONT_B, 33), ImageFont.truetype(FONT_B, 27),
                         ImageFont.truetype(FONT_R, 26))
LH_NUM, LH_LINE = 33, 31


def our_angle(rows):
    uv_y = 1.0 - 2.0 * np.asarray(rows, dtype=np.float64) / 915.0
    return np.degrees(np.arctan(-(uv_y + OUR_PITCH) / OUR_F))


def reference_panel():
    """The photograph in the render's angular space, grey where the photograph does not reach."""
    ref = Image.open('/downloads/ref-original.jpg').convert('RGB')
    w, h = ref.size
    half = int(round(32.2 / REF_DPP / 2))
    c0, c1 = w // 2 - half, w // 2 + half
    panel = Image.new('RGB', (412, 915), (34, 34, 34))
    rows = np.arange(915)
    rref = np.rint(REF_HZ + REF_FPX * np.tan(np.radians(our_angle(rows)))).astype(int)
    covered = (rref >= 0) & (rref < h - 1)
    for r in rows[covered]:
        panel.paste(ref.crop((c0, int(rref[r]), c1, int(rref[r]) + 1)).resize((412, 1), Image.LANCZOS), (0, int(r)))
    d = ImageDraw.Draw(panel)
    f = ImageFont.truetype(FONT_R, 22)
    top, bot = rows[~covered & (rref < 0)], rows[~covered & (rref >= h - 1)]
    if len(top):
        d.text((14, int(top[0]) + 10), 'above the photograph', font=f, fill=(150, 150, 150))
    if len(bot):
        d.text((14, int(bot[0]) + 10), 'below the photograph', font=f, fill=(150, 150, 150))
        d.text((14, int(bot[0]) + 38), 'it ends at 19.6 deg', font=f, fill=(150, 150, 150))
    print('reference: covers render rows %d to %d of 915' % (top[-1] + 1 if len(top) else 0,
                                                             bot[0] - 1 if len(bot) else 914))
    return panel


def crop_panel(im):
    """The right-hand half of a pair, cropped to the sheet's rows."""
    w, h = im.size
    right = im.crop((w // 2 + 6, 0, w, h))
    return right.crop((0, int(ROW_TOP * h / 915.0), right.size[0], h))


def fit(im, width, height):
    return im.resize((width, height), Image.LANCZOS)


def fitfont(d, text, path, size, width):
    """The largest size at or below `size` at which `text` fits `width`."""
    while size > 12 and d.textlength(text, font=ImageFont.truetype(path, size)) > width:
        size -= 1
    return ImageFont.truetype(path, size)


def wrap(d, text, f, width):
    words, lines, cur = text.split(), [], ''
    for word in words:
        t = (cur + ' ' + word).strip()
        if d.textlength(t, font=f) <= width:
            cur = t
        else:
            lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    return lines


def main():
    need = ['ref-original.jpg'] + [v[0] for v in VARIANTS] + [b[0] for b in BLOCK_B]
    for f in need:
        assert os.path.exists(os.path.join('/downloads', f)), 'missing source frame: %s' % f
    print('POSITIVE CONTROL: %d distinct source frames, %d variant rows, %d record rows'
          % (len(need), len(VARIANTS), len(BLOCK_B)))

    ship_panel = fit(crop_panel(Image.open('/downloads/held-1-hue.png').convert('RGB')), COL, PANEL_H)
    ref_panel = fit(reference_panel().crop((0, ROW_TOP, 412, 915)), COL, PANEL_H)

    rows = [(('REFERENCE PHOTOGRAPH', ['the target: every figure', 'here is a ratio to this frame'],
              "Photograph, CC BY-SA 4.0, mapped into the render's angular space.", ref_panel),
             ('SHIPPED BASELINE', SHIPPED_NUMS,
              'What is in the tree now, and what every row is compared against.', ship_panel))]
    for src, name, nums, line in VARIANTS:
        rows.append((('SHIPPED BASELINE', SHIPPED_NUMS, None, ship_panel),
                     (name, nums, line, fit(crop_panel(Image.open(os.path.join('/downloads', src)).convert('RGB')),
                                            COL, PANEL_H))))

    probe = ImageDraw.Draw(Image.new('RGB', (10, 10)))
    cap_h = []
    for left, right in rows:
        h = 0
        for nm, nums, line, _ in (left, right):
            hh = 46 + LH_NUM * len(nums) + (LH_LINE * len(wrap(probe, line, F_LINE, COL)) if line else 0) + 10
            h = max(h, hh)
        cap_h.append(max(h, 150))

    b_caps = [wrap(probe, t, F_LINE, B_B_IMG) for _, _, t in BLOCK_B]
    b_h = [int(B_B_IMG * Image.open(os.path.join('/downloads', s)).size[1]
               / Image.open(os.path.join('/downloads', s)).size[0]) for s, _, _ in BLOCK_B]

    total = (200 + sum(c + PANEL_H + 20 for c in cap_h) + 130
             + sum(h + 90 + LH_LINE * len(c) + 30 for h, c in zip(b_h, b_caps)) + 30)
    sheet = Image.new('RGB', (W, total), (16, 16, 16))
    d = ImageDraw.Draw(sheet)

    d.text((M, 22), 'LOW TIDE - the water, one look',
           font=fitfont(d, 'LOW TIDE - the water, one look', FONT_B, 46, W - 2 * M), fill=(240, 240, 240))
    for j, ln in enumerate(['Each row: the shipped baseline on the left, the state being offered on the right.',
                            'Numbers are band 1 bright share / band mean against the reference photograph, then '
                            'band 2 and the far-water-to-sky ratio.',
                            '1.00x would match the reference. The water is unchanged and nothing here is deployed.']):
        d.text((M, 82 + 33 * j), ln, font=fitfont(d, ln, FONT_R, 24, W - 2 * M), fill=(190, 190, 190))
    y = 200

    for (left, right), cap in zip(rows, cap_h):
        for col, (nm, nums, line, img) in enumerate((left, right)):
            x = M + col * (COL + GUT)
            hot = col == 1
            d.text((x, y), nm, font=fitfont(d, nm, FONT_B, 33, COL),
                   fill=(247, 247, 247) if hot else (198, 198, 198))
            ty = y + 44
            for nl in nums:
                d.text((x, ty), nl, font=fitfont(d, nl, FONT_B, 26, COL),
                       fill=(238, 238, 238) if hot else (168, 168, 168))
                ty += LH_NUM
            for dl in (wrap(d, line, F_LINE, COL) if line else []):
                d.text((x, ty), dl, font=F_LINE, fill=(172, 172, 172))
                ty += LH_LINE
            sheet.paste(img, (x, y + cap))
        y += cap + PANEL_H + 20

    d.line((M, y + 26, W - M, y + 26), fill=(70, 70, 70), width=2)
    d.text((M, y + 44), 'THE RECORD BEHIND THEM', font=ImageFont.truetype(FONT_B, 34), fill=(230, 230, 230))
    d.text((M, y + 86), 'what the arms showed, and the change that was tried and reverted', font=F_SUB,
           fill=(190, 190, 190))
    y += 130

    for (src, name, _), ph, cap in zip(BLOCK_B, b_h, b_caps):
        im = Image.open(os.path.join('/downloads', src)).convert('RGB')
        sheet.paste(fit(im, B_B_IMG, ph), (M, y))
        d.text((M, y + ph + 16), name, font=F_NAME, fill=(240, 240, 240))
        ty = y + ph + 60
        for ln in cap:
            d.text((M, ty), ln, font=F_LINE, fill=(185, 185, 185))
            ty += LH_LINE
        y += ph + 90 + LH_LINE * len(cap) + 30

    sheet.save(OUT)
    sheet.resize((412, int(412 * sheet.size[1] / sheet.size[0])), Image.LANCZOS).save('/tmp/sheet-phone.png')
    print('sheet: %s %s' % (OUT, sheet.size))
    print("phone preview (412 px, the phone's own width): /tmp/sheet-phone.png")
    return 0


if __name__ == '__main__':
    sys.exit(main())
