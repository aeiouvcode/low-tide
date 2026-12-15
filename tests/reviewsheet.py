"""reviewsheet: his review, as phone-shaped pieces plus one archive sheet.

NOT A RENDER, NOT A MEASUREMENT. Every frame here was rendered and measured earlier today; this script only crops, scales
and labels them, so it cannot change a number. The figures burned beside each panel are copied from tests/held-set.txt and
tests/pair-far-field.txt, and the script prints the panel list so the pictures and the records can be checked against
each other.

TWO OUTPUTS, one code path so they cannot drift.

  THE PIECES are what he is sent: /downloads/review-1-reference.png and so on, 780 px wide and about 1300 tall, one
  comparison each, in reading order - reference, hue, weight, the two levels, then the record behind them. A tall strip
  gets downscaled by the messaging app to fit its long edge, and a downscaled strip is the same as not sending it; a
  piece this shape arrives legible at full width with nothing to zoom.

  THE ARCHIVE SHEET is /downloads/review-water-2026-12-15.png, 780 by about 8000, the same content in one file for the
  record. It is not what he is sent.

WHICH HALF OF A PAIR. Every held pair is SHIPPED on the left and the variant on the right, burned into the frame. The
baseline column is therefore the LEFT half, and the first version of this script took the right half for it, which put the
hue variant in every row's baseline column. Proved by measurement rather than by eye: the left half of all four pairs
reads R/B 1.71 and mean RGB 48/34/28, identical in each, while the right half of the hue pair reads R/B 1.35. The
assertion below keeps it from coming back.

The reference panel is mapped into the RENDER's angular space - the same mapping tests/banddist.py measures with, 412 px
over 32.2 degrees - so it lines up with the renders row for row. The photograph covers 17.7 degrees above the horizon to
19.6 below, so the parts of the panel it does not reach are flat grey and labelled, not filled in.

    python3 tests/reviewsheet.py
"""
import os, sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_SHEET = '/downloads/review-water-2026-12-15.png'
OUT_PIECE = '/downloads/review-%d-%s.png'

# probe geometry, the same constants tests/banddist.py measures with
OUR_PITCH, OUR_F, REF_FPX, REF_HZ, REF_DPP = -0.14, 1.6, 3941.5, 1257, 0.01454
ROW_TOP, ROW_BOT = 250, 915          # the full panel: enough sky to judge the gradient, all of the water
DET_TOP, DET_BOT = 620, 915          # the near-water detail strip under every comparison

FONT_B = '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'
FONT_R = '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'
W, M, GUT = 780, 12, 12
COL = (W - 2 * M - GUT) // 2
FULL = W - 2 * M
PANEL_H = int(round(COL * (ROW_BOT - ROW_TOP) / 412.0))
DET_H = int(round(COL * (DET_BOT - DET_TOP) / 412.0))

F_TITLE, F_SUB = ImageFont.truetype(FONT_B, 46), ImageFont.truetype(FONT_R, 27)
F_KICK, F_NAME = ImageFont.truetype(FONT_B, 25), ImageFont.truetype(FONT_B, 33)
F_NUM, F_LINE = ImageFont.truetype(FONT_B, 26), ImageFont.truetype(FONT_R, 26)
LH_NUM, LH_LINE = 33, 31

# every figure below is copied from a record, with the record named. None is recomputed here.
SHIPPED_NUMS = ['band 1  1.79x / 1.41x', 'b2 1.73x    far/sky 0.466']
VARIANTS = [
    ('hue', 'held-1-hue.png', 'SKY HUE',
     ['band 1  1.40x / 1.22x', 'b2 0.93x    far/sky 0.404'],
     'The reflection stops being orange-biased: the water reads cooler and greener, and nothing else in the frame '
     'moves.'),
    ('weight', 'held-2-weight.png', 'REFLECTION WEIGHT 0.75',
     ['band 1  1.44x / 1.27x', 'b2 1.07x    far/sky 0.420'],
     'A quarter less sky in the water: darker overall, the same hue, and the gradient quieter.'),
    ('level-estimate', 'held-3-level-estimate.png', 'SKY LEVEL x0.96  (ESTIMATE)',
     ['no measured figure:', 'the arms are 1.00x and 0.85x'],
     'A 4 per cent cut in the sky gradient: the interpolated match, not a result, and it should read as almost no '
     'change at all.'),
    ('sheet-arm', 'held-5-sheet-arm.png', 'SHEET ARM: REFLECTION 0.30 UNDER 22 m',
     ['largest bright structure 711 -> 23 px', 'sheets 13 -> 1   far band unmoved'],
     'A 70 per cent cut to the near field sky reflection alone, ramping to nothing by 22 m: the body and the glitter are '
     'untouched. The sheets live in the reflection, so this removes them and keeps more of the water light than cutting '
     'both terms did. It is a look change, not a repair.'),
    ('level-measured', 'held-4-level-measured.png', 'SKY LEVEL x0.85  (MEASURED)',
     ['band 1  0.51x / 1.11x', 'b2 1.10x    far/sky 0.470'],
     'The measured arm, and it overshoots: the sky dims visibly, the water it lights dims with it, and band 1 falls to '
     'half the reference.'),
]
RECORD = [
    ('pair-sky-2026-12-15.png', 'THE SKY ARM',
     "The same water under a fully grey sky of equal luminance. Our sky is 4.3 times too red-saturated at the same "
     "elevation, so this is the test of whether the bright excess is the sky's hue."),
    ('pair-far-2026-12-15.png', 'THE FAR-FIELD PAIR',
     "Reflection 0.70, body 0.45 - the best measured build. Bands 1 and 2 land inside 1.3 on the share and 0.95 to "
     "1.23 on the level at once, and the glitter goes from a continuous sheen to discrete specks. The sky is "
     "identical in both panels."),
    ('pair-encode-2026-12-15.png', 'THE OUTPUT ENCODE, TRIED AND REVERTED',
     "The sRGB encode: the water's mean went 44.08 to 109.25 against a reference of 51.32, every band about twenty "
     "times out, deep orange sunset to pale blue-white. This is the regression the commit gate now refuses."),
]
NPIECE = 1 + len(VARIANTS) + 2


def our_angle(rows):
    uv_y = 1.0 - 2.0 * np.asarray(rows, dtype=np.float64) / 915.0
    return np.degrees(np.arctan(-(uv_y + OUR_PITCH) / OUR_F))


def fitfont(d, text, path, size, width):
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


def half(path, side, r0, r1, width, height):
    """One half of a pair - 'L' is the shipped baseline, 'R' the variant - cropped to rows r0..r1 and scaled."""
    im = Image.open(path).convert('RGB')
    w, h = im.size
    x0, x1 = (6, w // 2 - 6) if side == 'L' else (w // 2 + 6, w - 6)
    return im.crop((x0, int(r0 * h / 915.0), x1, int(r1 * h / 915.0))).resize((width, height), Image.LANCZOS)


def reference_panel():
    """The photograph in the render's angular space, grey where the photograph does not reach."""
    ref = Image.open('/downloads/ref-original.jpg').convert('RGB')
    w, h = ref.size
    halfw = int(round(32.2 / REF_DPP / 2))
    c0, c1 = w // 2 - halfw, w // 2 + halfw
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
    return panel.crop((0, ROW_TOP, 412, 915))


def caption(d, sheet, x, y, name, nums, desc, width, hot):
    d.text((x, y), name, font=fitfont(d, name, FONT_B, 33, width), fill=(247, 247, 247) if hot else (198, 198, 198))
    ty = y + 44
    for nl in nums:
        d.text((x, ty), nl, font=fitfont(d, nl, FONT_B, 26, width),
               fill=(238, 238, 238) if hot else (168, 168, 168))
        ty += LH_NUM
    for dl in (wrap(d, desc, F_LINE, width) if desc else []):
        d.text((x, ty), dl, font=F_LINE, fill=(172, 172, 172))
        ty += LH_LINE
    return ty


def kicker(d, sheet, idx):
    d.text((M, 20), 'LOW TIDE  -  the water', font=F_KICK, fill=(150, 150, 150))
    tag = '%d of %d' % (idx, NPIECE)
    d.text((W - M - d.textlength(tag, font=F_KICK), 20), tag, font=F_KICK, fill=(150, 150, 150))


def comparison_piece(idx, name, nums, desc, left, right):
    """One variant, one image: the baseline and the state side by side, then the near water under both."""
    probe = ImageDraw.Draw(Image.new('RGB', (10, 10)))
    cap = max(46 + LH_NUM * len(nums) + LH_LINE * len(wrap(probe, desc, F_LINE, COL)) + 10, 150)
    h = 66 + 40 + cap + PANEL_H + 46 + DET_H + 62
    sheet = Image.new('RGB', (W, h), (16, 16, 16))
    d = ImageDraw.Draw(sheet)
    kicker(d, sheet, idx)
    sub = 'Shipped baseline on the left, the state being offered on the right.'
    d.text((M, 56), sub, font=fitfont(d, sub, FONT_R, 24, FULL), fill=(190, 190, 190))
    y = 96
    caption(d, sheet, M, y, 'SHIPPED BASELINE', SHIPPED_NUMS, None, COL, False)
    caption(d, sheet, M + COL + GUT, y, name, nums, desc, COL, True)
    sheet.paste(left[0], (M, y + cap))
    sheet.paste(right[0], (M + COL + GUT, y + cap))
    y += cap + PANEL_H + 20
    lab = 'THE SAME TWO, NEAR WATER - the bottom third of the frame'
    d.text((M, y), lab, font=fitfont(d, lab, FONT_B, 22, FULL), fill=(150, 150, 150))
    sheet.paste(left[1], (M, y + 30))
    sheet.paste(right[1], (M + COL + GUT, y + 30))
    d.text((M, y + 30 + DET_H + 12), 'The water is unchanged. Nothing here is deployed.', font=F_LINE,
           fill=(140, 140, 140))
    return sheet


def main():
    srcs = ['/downloads/ref-original.jpg'] + ['/downloads/' + v[1] for v in VARIANTS] + \
           ['/downloads/' + r[0] for r in RECORD]
    for f in srcs:
        assert os.path.exists(f), 'missing source frame: %s' % f
    print('POSITIVE CONTROL: %d source frames; pairs are shipped LEFT, variant RIGHT' % len(srcs))

    # the halves are what the pictures rest on, so they are checked, not assumed
    for v in VARIANTS:
        p = '/downloads/' + v[1]
        arr = np.asarray(Image.open(p).convert('RGB'), dtype=float)
        hh, ww = arr.shape[0], arr.shape[1]
        band = slice(int(hh * 0.55), int(hh * 0.95))
        lm = arr[band, 10:ww // 2 - 10].reshape(-1, 3).mean(0)
        rm = arr[band, ww // 2 + 10:ww - 10].reshape(-1, 3).mean(0)
        assert abs(lm[0] / lm[2] - 1.71) < 0.06, '%s: left half is not the shipped baseline (R/B %.2f)' % (p, lm[0] / lm[2])
        print('  %-28s left R/B %.2f (baseline)   right R/B %.2f (variant)' % (v[1], lm[0] / lm[2], rm[0] / rm[2]))

    ship_full = ('/downloads/held-1-hue.png')
    ship = (half(ship_full, 'L', ROW_TOP, ROW_BOT, COL, PANEL_H),
            half(ship_full, 'L', DET_TOP, DET_BOT, COL, DET_H))
    ref = reference_panel().resize((COL, PANEL_H), Image.LANCZOS)

    # ---- the pieces he is sent, in reading order
    idx = 1
    probe = ImageDraw.Draw(Image.new('RGB', (10, 10)))
    rdesc = "CC BY-SA 4.0, in the render's angular space: its horizon sits on the same row as the renders'."
    cap = max(46 + LH_NUM * 2 + LH_LINE * len(wrap(probe, rdesc, F_LINE, COL)) + 10, 150)
    foot = 'The photograph ends 19.6 degrees below the horizon, so it has no near-water strip.'
    sheet = Image.new('RGB', (W, 96 + cap + PANEL_H + 60), (16, 16, 16))
    d = ImageDraw.Draw(sheet)
    kicker(d, sheet, idx)
    sub = 'What the water is being asked to match, and what ships now.'
    d.text((M, 56), sub, font=fitfont(d, sub, FONT_R, 24, FULL), fill=(190, 190, 190))
    caption(d, sheet, M, 96, 'REFERENCE PHOTOGRAPH', ['the target: every figure', 'here is a ratio to this frame'],
            rdesc, COL, False)
    caption(d, sheet, M + COL + GUT, 96, 'SHIPPED BASELINE', SHIPPED_NUMS, None, COL, True)
    sheet.paste(ref, (M, 96 + cap))
    sheet.paste(ship[0], (M + COL + GUT, 96 + cap))
    d.text((M, 96 + cap + PANEL_H + 16), foot, font=fitfont(d, foot, FONT_R, 24, FULL), fill=(140, 140, 140))
    sheet.save(OUT_PIECE % (idx, 'reference'))
    print('  piece %d %-10s %s' % (idx, 'reference', sheet.size))
    idx += 1

    for key, src, name, nums, desc in VARIANTS:
        p = '/downloads/' + src
        right = (half(p, 'R', ROW_TOP, ROW_BOT, COL, PANEL_H), half(p, 'R', DET_TOP, DET_BOT, COL, DET_H))
        piece = comparison_piece(idx, name, nums, desc, ship, right)
        piece.save(OUT_PIECE % (idx, key))
        print('  piece %d %-10s %s' % (idx, key, piece.size))
        idx += 1

    # the record behind them: two arms side by side, then the reverted encode on its own
    caps = [wrap(ImageDraw.Draw(Image.new('RGB', (10, 10))), t, F_LINE, COL) for _, _, t in RECORD[:2]]
    img_h = int(COL * 1888 / 1660)
    h = 66 + 40 + 60 + img_h + 60 + max(len(c) for c in caps) * LH_LINE + 34
    sheet = Image.new('RGB', (W, h), (16, 16, 16))
    d = ImageDraw.Draw(sheet)
    kicker(d, sheet, idx)
    sub = 'The arms behind the numbers, for the record.'
    d.text((M, 56), sub, font=fitfont(d, sub, FONT_R, 24, FULL), fill=(190, 190, 190))
    y = 100
    for j, (src, name, text) in enumerate(RECORD[:2]):
        x = M + j * (COL + GUT)
        d.text((x, y), name, font=fitfont(d, name, FONT_B, 28, COL), fill=(235, 235, 235))
        im = Image.open('/downloads/' + src).convert('RGB').resize((COL, img_h), Image.LANCZOS)
        sheet.paste(im, (x, y + 44))
        ty = y + 44 + img_h + 14
        for ln in caps[j]:
            d.text((x, ty), ln, font=F_LINE, fill=(178, 178, 178))
            ty += LH_LINE
    sheet.save(OUT_PIECE % (idx, 'record-arms'))
    print('  piece %d %-10s %s' % (idx, 'record', sheet.size))
    idx += 1

    src, name, text = RECORD[2]
    im = Image.open('/downloads/' + src).convert('RGB')
    ph = int(FULL * im.size[1] / im.size[0])
    cap = wrap(ImageDraw.Draw(Image.new('RGB', (10, 10))), text, F_LINE, FULL)
    h = 66 + 40 + 60 + ph + 20 + len(cap) * LH_LINE + 46
    sheet = Image.new('RGB', (W, h), (16, 16, 16))
    d = ImageDraw.Draw(sheet)
    kicker(d, sheet, idx)
    sub = 'The change that was tried and reverted, and why the gate exists.'
    d.text((M, 56), sub, font=fitfont(d, sub, FONT_R, 24, FULL), fill=(190, 190, 190))
    d.text((M, 100), name, font=fitfont(d, name, FONT_B, 30, FULL), fill=(235, 235, 235))
    sheet.paste(im.resize((FULL, ph), Image.LANCZOS), (M, 144))
    ty = 144 + ph + 16
    for ln in cap:
        d.text((M, ty), ln, font=F_LINE, fill=(178, 178, 178))
        ty += LH_LINE
    sheet.save(OUT_PIECE % (idx, 'record-encode'))
    print('  piece %d %-10s %s' % (idx, 'record', sheet.size))

    # ---- the archive sheet: the same content in one file, for the record, NOT what he is sent
    rows = [(('REFERENCE PHOTOGRAPH', ['the target: every figure', 'here is a ratio to this frame'],
              "Photograph, CC BY-SA 4.0, mapped into the render's angular space.", ref),
             ('SHIPPED BASELINE', SHIPPED_NUMS, None, ship[0]))]
    for key, src, name, nums, desc in VARIANTS:
        rows.append((('SHIPPED BASELINE', SHIPPED_NUMS, None, ship[0]),
                     (name, nums, desc, half('/downloads/' + src, 'R', ROW_TOP, ROW_BOT, COL, PANEL_H))))
    probe = ImageDraw.Draw(Image.new('RGB', (10, 10)))
    caps = []
    for left, right in rows:
        caps.append(max(46 + LH_NUM * max(len(left[1]), len(right[1]))
                        + LH_LINE * max(len(wrap(probe, left[2], F_LINE, COL)) if left[2] else 0,
                                        len(wrap(probe, right[2], F_LINE, COL)) if right[2] else 0) + 10, 150))
    b_caps = [wrap(probe, t, F_LINE, FULL) for _, _, t in RECORD]
    b_h = [int(FULL * Image.open('/downloads/' + s).size[1] / Image.open('/downloads/' + s).size[0])
           for s, _, _ in RECORD]
    total = 200 + sum(c + PANEL_H + 20 for c in caps) + 130 + sum(h + 90 + LH_LINE * len(c) + 30
                                                                 for h, c in zip(b_h, b_caps)) + 30
    sheet = Image.new('RGB', (W, total), (16, 16, 16))
    d = ImageDraw.Draw(sheet)
    d.text((M, 22), 'LOW TIDE - the water, one look',
           font=fitfont(d, 'LOW TIDE - the water, one look', FONT_B, 46, FULL), fill=(240, 240, 240))
    for j, ln in enumerate(['ARCHIVE VERSION of the pieces he is sent: each row is the shipped baseline on the left and '
                            'the state on the right.',
                            'Numbers are band 1 bright share / band mean against the reference photograph, then band 2 '
                            'and the far-water-to-sky ratio.',
                            '1.00x would match the reference. The water is unchanged and nothing here is deployed.']):
        d.text((M, 82 + 33 * j), ln, font=fitfont(d, ln, FONT_R, 24, FULL), fill=(190, 190, 190))
    y = 200
    for (left, right), cap in zip(rows, caps):
        for col, (nm, nums, desc, img) in enumerate((left, right)):
            caption(d, sheet, M + col * (COL + GUT), y, nm, nums, desc, COL, col == 1)
            sheet.paste(img, (M + col * (COL + GUT), y + cap))
        y += cap + PANEL_H + 20
    d.line((M, y + 26, W - M, y + 26), fill=(70, 70, 70), width=2)
    d.text((M, y + 44), 'THE RECORD BEHIND THEM', font=ImageFont.truetype(FONT_B, 34), fill=(230, 230, 230))
    d.text((M, y + 86), 'what the arms showed, and the change that was tried and reverted', font=F_SUB,
           fill=(190, 190, 190))
    y += 130
    for (src, name, _), ph, cap in zip(RECORD, b_h, b_caps):
        im = Image.open('/downloads/' + src).convert('RGB')
        sheet.paste(im.resize((FULL, ph), Image.LANCZOS), (M, y))
        d.text((M, y + ph + 16), name, font=F_NAME, fill=(240, 240, 240))
        ty = y + ph + 60
        for ln in cap:
            d.text((M, ty), ln, font=F_LINE, fill=(185, 185, 185))
            ty += LH_LINE
        y += ph + 90 + LH_LINE * len(cap) + 30
    sheet.save(OUT_SHEET)
    print('archive sheet: %s %s (not what he is sent)' % (OUT_SHEET, sheet.size))
    return 0


if __name__ == '__main__':
    sys.exit(main())
