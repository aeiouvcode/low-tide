"""chooseone: the decision in a single piece - the shipped build and the three candidate arms, same frame, same crop.

THE ONE HE OPENS FIRST. The eight pieces are the archive: each compares one state against the baseline, which is right for
studying a change and wrong for choosing between four. This is four panels of the same crop at the same size with their
promises beside them, so the choice is one look rather than seven flips.

WHY 2x2 AND NOT FOUR ACROSS. Four across at this width puts each panel at 100 CSS px on his phone, which is a swatch, not a
picture - the glitter these arms differ in would be invisible. Two by two keeps each panel at 200 CSS px, which is the
smallest size at which the near water reads as water.

THE PANELS ARE ALL THE SAME RENDER, same probe, same clock, and each is the right-hand panel of its held pair, so the sheet
arm shown here is the same frame as held-5-sheet-arm.png. The crop is rows 250 to 915 of 915: the sky's gradient and all of
the water.

    python3 tests/chooseone.py
"""
import os, sys

from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = '/downloads/review-choose-one.png'
W, M, GUT = 780, 12, 12
CELL = (W - 2 * M - GUT) // 2
ROW_TOP, ROW_BOT = 250, 915
PANEL_H = int(round(CELL * (ROW_BOT - ROW_TOP) / 412.0))
FONT_B = '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'
FONT_R = '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'

# (pair file, side, name, numbers, the promise in one line)
PANELS = [
    ('held-1-hue.png', 'L', 'SHIPPED - what is in the tree now',
     'band 1 1.79x  band 2 1.73x',
     'The baseline. Both bands are over the reference and the near water is bright.'),
    ('held-1-hue.png', 'R', 'SKY HUE',
     'band 1 1.40x  band 2 0.93x  far/sky 0.404',
     'Bands 1 and 2 at once, closest to the reference on far/sky. The water goes cooler and greener.'),
    ('held-2-weight.png', 'R', 'REFLECTION WEIGHT 0.75',
     'band 1 1.44x  band 2 1.07x',
     'The smallest change: darker, the same hue, band 2 lands.'),
    ('held-5-sheet-arm.png', 'R', 'SHEET ARM - REFLECTION 0.30 UNDER 22 m',
     'largest bright structure 711 -> 23 px',
     'The near field\'s sheets gone, the glitter kept. Costs 20 per cent of the near water\'s light.'),
]


def panel(f, side, w, h):
    im = Image.open('/downloads/' + f).convert('RGB')
    ww, hh = im.size
    x0, x1 = (6, ww // 2 - 6) if side == 'L' else (ww // 2 + 6, ww - 6)
    return im.crop((x0, int(ROW_TOP * hh / 915.0), x1, int(ROW_BOT * hh / 915.0))).resize((w, h), Image.LANCZOS)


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
    for f, _, _, _, _ in PANELS:
        assert os.path.exists('/downloads/' + f), f
    print('POSITIVE CONTROL: %d panels, %d distinct source pairs, one crop, one size'
          % (len(PANELS), len(set(p[0] for p in PANELS))))

    f_title, f_sub = ImageFont.truetype(FONT_B, 44), ImageFont.truetype(FONT_R, 25)
    f_name, f_num, f_line = (ImageFont.truetype(FONT_B, 24), ImageFont.truetype(FONT_B, 21),
                             ImageFont.truetype(FONT_R, 22))
    probe = ImageDraw.Draw(Image.new('RGB', (10, 10)))
    caps = [44 + 27 * len(wrap(probe, n, f_num, CELL)) + 27 * len(wrap(probe, l, f_line, CELL))
            for _, _, _, n, l in PANELS]
    cap_h = max(caps)
    h = 150 + 2 * (cap_h + PANEL_H + 18) + 70
    sheet = Image.new('RGB', (W, h), (16, 16, 16))
    d = ImageDraw.Draw(sheet)

    d.text((M, 20), 'LOW TIDE - the water: pick one',
           font=fit(d, 'LOW TIDE - the water: pick one', f_title, W - 2 * M), fill=(240, 240, 240))
    for j, ln in enumerate(['Four states, one frame, one crop. The eight other pieces are the archive; this is the decision.',
                            'Numbers are against the reference photograph: 1.00x would match. None of the three closes the '
                            'near field.']):
        d.text((M, 76 + 30 * j), ln, font=fit(d, ln, f_sub, W - 2 * M), fill=(190, 190, 190))

    for i, (f, side, name, nums, line) in enumerate(PANELS):
        x = M + (i % 2) * (CELL + GUT)
        y = 150 + (i // 2) * (cap_h + PANEL_H + 18)
        hot = i > 0
        d.text((x, y), name, font=fit(d, name, f_name, CELL), fill=(247, 247, 247) if hot else (205, 205, 205))
        ty = y + 32
        for nl in wrap(d, nums, f_num, CELL):
            d.text((x, ty), nl, font=f_num, fill=(238, 238, 238) if hot else (170, 170, 170))
            ty += 27
        for ll in wrap(d, line, f_line, CELL):
            d.text((x, ty), ll, font=f_line, fill=(175, 175, 175))
            ty += 27
        sheet.paste(panel(f, side, CELL, PANEL_H), (x, y + cap_h))

    foot = 'The water is unchanged at 05bfc26a. Nothing is deployed, and the choice is his.'
    d.text((M, h - 52), foot, font=fit(d, foot, ImageFont.truetype(FONT_R, 23), W - 2 * M), fill=(150, 150, 150))
    sheet.save(OUT)
    print('written %s %s' % (OUT, sheet.size))
    return 0


def fit(d, text, f, width):
    size = f.size
    while size > 12 and d.textlength(text, font=ImageFont.truetype(FONT_B, size)) > width:
        size -= 1
    return ImageFont.truetype(FONT_B, size)


if __name__ == '__main__':
    sys.exit(main())
