"""anglematch: the reference and our frame binned by the angle each pixel is actually seen at, with the sky
normalisation measured over the SAME angular band on both sides.

WHY THIS FILE EXISTS. Two instrument faults were found while checking the transfer function, and both change the
numbers rather than the story:

1. THE SKY WINDOW. The recorded reference sky of 0.3115 is the median of rows 1217-1247, which is 0.15 to 0.58 degrees
   above the horizon. A wider window (60 to 20 rows above, 0.29 to 0.87 degrees) reads 0.2675. Our side used rows
   370-395, and under the shader's own ray construction those rows run from 1.84 degrees ABOVE the geometric horizon
   to 0.12 degrees BELOW it - the window straddles the horizon. So the two skies were measured over different angular
   bands, and the reference's band was the tighter one, which raises the reference's normaliser and therefore raises
   every ratio against it.

2. THE ROW-TO-ANGLE MAPPING FOR OUR FRAME. The shader is
       vec2 uv=(gl_FragCoord.xy*2.-res)/res.y;      vec3 rd=normalize(vec3(...,uv.y+camPitch,-1.6));
   so with camPitch = -0.14 (the last-light chapter) rd.y = 0 at uv.y = 0.14, which is row 393.45 of 915 - the
   formula the lane already cross-checks the detected horizon against. Working outward from that anchor:
       row 404 (band 1's first row)   0.83 deg below the horizon
       row 455 (band 1's last row)    4.81 deg
       row 907 (band 10's last row)  35.05 deg
   The record's "our angular span 6.42 to 56.6 degrees" is not this construction, and the pairing drawn from it - our
   band 1 against the reference's band 4 - does not hold. Our water starts AT the horizon, as the reference's does.

WHAT THIS MEASURES. One-degree bins below each image's own horizon, both images measured by this file, sky taken from
0.35 to 2.0 degrees above the horizon on both, plus a sensitivity run on the recorded tighter band.

    python3 tests/anglematch.py
"""
import sys
import numpy as np
from PIL import Image

REF = '/downloads/ref-original.jpg'
OURS = '/tmp/cap-ship/f-00.png'
REF_HZ, REF_FPX = 1257, 3941.5
OUR_HZ, OUR_CAM_PITCH, OUR_F = 393.45, -0.14, 1.6


def lum(path, mode='lin'):
    a = np.asarray(Image.open(path).convert('RGB'), dtype=np.float64) / 255.0
    if mode == 'lin':
        c = np.where(a <= 0.04045, a / 12.92, ((a + 0.055) / 1.055) ** 2.4)
    else:
        c = a
    return 0.2126 * c[..., 0] + 0.7152 * c[..., 1] + 0.0722 * c[..., 2]


def ref_angle(rows):
    return np.degrees(np.arctan((rows - REF_HZ) / REF_FPX))


def our_rows_for(a):
    """the row at which our frame is a degrees ABOVE the geometric horizon: rd.y = F*tan(a) = uv.y + camPitch."""
    uv_y = OUR_F * np.tan(np.radians(a)) - OUR_CAM_PITCH
    return (1.0 - uv_y) / 2.0 * 915.0


def our_angle(rows):
    uv_y = 1.0 - 2.0 * rows / 915.0
    return np.degrees(np.arctan(-(uv_y + OUR_CAM_PITCH) / OUR_F))


def bins(g, angf, lo=0, hi=20, hz=None):
    H, W = g.shape
    ang = angf(np.arange(H, dtype=np.float64))
    out = {}
    for b in range(lo, hi):
        rows = np.where((ang >= b) & (ang < b + 1))[0]
        rows = rows[rows >= 400] if hz is None else rows
        if rows.size < 2:
            continue
        c = g[rows]
        out[b] = (float(c.mean()), float((c > 0.25).mean()), int(rows.size), int(rows[0]), int(rows[-1]))
    return out


def skywin_ref(a0, a1):
    return int(round(REF_HZ - REF_FPX * np.tan(np.radians(a1)))), int(round(REF_HZ - REF_FPX * np.tan(np.radians(a0))))


def skywin_ours(a0, a1):
    return int(round(our_rows_for(a1))), int(round(our_rows_for(a0)))



def fresnel(a_deg):
    """the shader's own reflection term on flat water, a degrees below the horizon."""
    return 0.02 + 0.98 * (1.0 - np.sin(np.radians(a_deg))) ** 5


def bands_table(o, r, os_, rs, camh):
    print('\nOUR BANDS IN ANGLE AND METRES (camH %.1f m, dist = camH/tan(angle)), against the reference at the same angle'
          % camh)
    H = o.shape[0]
    edges = [400] + [400 + int(round((907 - 400) * i / 10.0)) for i in range(1, 11)]
    print('  band  rows      angle from-to      metres        ours/sky  ref/sky  ratio  fresnel  ours/R')
    for i in range(10):
        a0, a1 = int(edges[i]), int(edges[i + 1])
        if a1 <= a0:
            continue
        ang0 = float(our_angle(np.array([float(a0)]))[0])
        ang1 = float(our_angle(np.array([float(a1)]))[0])
        d0 = camh / np.tan(np.radians(max(ang0, 0.01)))
        d1 = camh / np.tan(np.radians(max(ang1, 0.01)))
        ov = float(o[a0:a1].mean()) / os_
        rows = np.arange(a0, a1, dtype=np.float64)
        ang = our_angle(rows)
        rr = r[np.clip((REF_HZ + REF_FPX * np.tan(np.radians(ang))).astype(int), 0, r.shape[0] - 1)]
        rv = float(rr.mean()) / rs
        F = float(np.mean(fresnel(ang)))
        print('  %2d   %3d-%-3d  %5.2f - %5.2f deg   %6.1f-%-6.1f  %7.3f   %6.3f  %5.2f   %5.3f   %5.2f'
              % (i + 1, a0, a1, ang0, ang1, d0, d1, ov, rv, ov / rv, F, ov / F))


def main():
    r = lum(REF)
    o = lum(OURS)
    print('ANGLE MATCHED. One instrument, one transfer function (piecewise sRGB inverse), one sky band.')
    print('ours: camPitch %.2f, horizon row %.2f, bottom row 914 = %.2f deg below'
          % (OUR_CAM_PITCH, OUR_HZ, our_angle(np.array([914.0]))[0]))
    print('reference: horizon row %d, F_PX %.1f, bottom row 2663 = %.2f deg below'
          % (REF_HZ, REF_FPX, ref_angle(np.array([2663.0]))[0]))

    for tag, (a0, a1) in (('matched 0.35-2.0 deg', (0.35, 2.0)),
                          ('tight 0.15-0.58 deg (the recorded reference window)', (0.15, 0.58))):
        rr0, rr1 = skywin_ref(a0, a1)
        oo0, oo1 = skywin_ours(a0, a1)
        rs = float(np.median(r[rr0:rr1]))
        os_ = float(np.median(o[oo0:oo1]))
        print('\nSKY BAND %s' % tag)
        print('  reference rows %d-%d  sky %.4f' % (rr0, rr1, rs))
        print('  ours      rows %d-%d  sky %.4f' % (oo0, oo1, os_))
        br = bins(r, ref_angle)
        bo = bins(o, our_angle)
        print('  bin    ours/sky  ref/sky  ratio   ours>0.25  ref>0.25   ours rows      ref rows')
        for b in range(0, 20):
            if b not in bo or b not in br:
                continue
            ov, op, on, o0, o1 = bo[b]
            rv, rp, rn, q0, q1 = br[b]
            print('  %2d-%-2d   %6.3f    %6.3f   %5.2f     %7.4f   %7.4f   %3d-%-3d (%3d)  %4d-%-4d (%3d)'
                  % (b, b + 1, ov / os_, rv / rs, (ov / os_) / (rv / rs), op, rp, o0, o1, on, q0, q1, rn))
        lo = [b for b in range(0, 20) if b in bo and b in br]
        fo = (bo[lo[-1]][0] / os_) / (bo[lo[0]][0] / os_)
        fr = (br[lo[-1]][0] / rs) / (br[lo[0]][0] / rs)
        print('  falloff over %d-%d deg:  ours %.2fx   reference %.2fx' % (lo[0], lo[-1] + 1, fo, fr))
        print('  ratio at the first bin %.2f, at the last %.2f'
              % ((bo[lo[0]][0] / os_) / (br[lo[0]][0] / rs), (bo[lo[-1]][0] / os_) / (br[lo[-1]][0] / rs)))
        bands_table(o, r, os_, rs, 2.2)
    return 0


if __name__ == '__main__':
    sys.exit(main())
