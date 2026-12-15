"""nearfield: the four parked variants against the reference photograph in the NEAR FIELD, on glitter statistics.

WHAT THIS IS FOR. Choosing between the four held variants is the owner's look call. This does not make that call; it makes
it cheap by ranking the four on the one thing the lane has measured hardest - the near field, where the reference breaks
into small flecks and ours runs to sheets. The recommendation at the end is mine and it is separable from the numbers.

THE MASK, ONE FOR ALL SIX ROWS. Luminance above 0.25 in linear light, the lane's standing threshold. The reference is
linearised from its JPEG, the renders are already linear. The same threshold, the same band, the same code path for every
row, so no row is measured on a mask of its own.

THE BAND IS THE DEEPEST ONE THE PHOTOGRAPH CAN SPEAK TO, AND THAT IS A LIMIT, NOT A CHOICE. The reference photograph ends
19.6 degrees below the horizon. Our near field runs to 35 degrees. So the comparison is made in 12.0 to 19.6 degrees below
the horizon - render rows 549 to 654 - which is the deepest band both images cover, and the render's own water below that
is reported separately with no reference row beside it.

THE MASK IS CHECKED FOR TRUNCATION RATHER THAN ASSUMED. Three tone-based masks in this fleet clipped a distribution today,
so every row is measured at 0.20, 0.25 and 0.30 and the share's local slope is printed beside it; and every row reports
how many components touch the band's own edges, because a component cut by an edge has an area that is not its own. The
statistics that are quoted exclude edge-touching components and the excluded count is printed.

PROVENANCE. The five builds are rebuilt from the patches in tests/heldset.py and their shader hashes are printed; each
rendered frame is then compared against the panel in the held pair he is being shown, so the frames measured here are the
frames in the pictures. That comparison is the positive control: a mean absolute difference near the LANCZOS round-trip
floor is the claim, not an assertion of identity.

    python3 tests/nearfield.py
"""
import base64, json, os, sys

import numpy as np
from PIL import Image
from scipy import ndimage

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cdp, capture, fogshare as F, patchlib as P, seaderive as SD

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
W, H = F.W, F.H
THR = 0.25
THRS = (0.20, 0.25, 0.30)
REF_FPX, REF_HZ, REF_DPP = 3941.5, 1257, 0.01454
OUR_PITCH, OUR_F = -0.14, 1.6
BAND_DEG = (12.0, 19.6)          # the deepest band the photograph covers; render rows 549..654
SHIP_HASH = 'fc6737d19f'

REFL = 'vec3 refl=sky(r,rough)*mix(1.,.72,smoothstep(24.,7.,dist));'
GRAD = '  return mix(zn,hz*glowAz,g);'
TINT = 3.881 / 16.648


def our_angle(rows):
    uv_y = 1.0 - 2.0 * np.asarray(rows, dtype=np.float64) / 915.0
    return np.degrees(np.arctan(-(uv_y + OUR_PITCH) / OUR_F))


def rows_for(deg):
    """The render row at which the view is `deg` degrees below the horizon."""
    r = np.arange(915, dtype=np.float64)
    return r, our_angle(r)


def row_at(deg):
    r, a = rows_for(deg)
    return int(np.argmin(np.abs(a - deg)))


def render_full(s, vert, fa):
    js = (F.JS.replace('__VERT__', json.dumps(vert)).replace('__FS__', json.dumps(fa))
            .replace('__RW__', str(W)).replace('__RH__', str(H)).replace('__R0__', '0')
            .replace("gl.uniform3f(L('sea'),1.,1.,0.);", "gl.uniform3f(L('sea'),1.472,0.6897,0.1222);"))
    b64 = s.evaluate('(function(){try{return (' + js + ')}catch(e){return "ERR "+(e&&e.message||e)}})()')
    if b64 is None or str(b64).startswith('ERR '):
        raise SystemExit('nearfield: %s' % b64)
    return np.frombuffer(base64.b64decode(b64), dtype=np.uint8).reshape(H, W, 4)[::-1].astype(np.float64) / 255.0


def reference_linear():
    """The photograph as a 412x915 frame in the render's angular space, in linear light."""
    ref = np.asarray(Image.open('/downloads/ref-original.jpg').convert('RGB'), dtype=np.float64) / 255.0
    lin = np.where(ref <= 0.04045, ref / 12.92, ((ref + 0.055) / 1.055) ** 2.4)
    h, w = lin.shape[0], lin.shape[1]
    halfw = int(round(32.2 / REF_DPP / 2))
    c0, c1 = w // 2 - halfw, w // 2 + halfw
    out = np.full((915, 412, 3), np.nan)
    r, a = rows_for(0)
    rref = np.rint(REF_HZ + REF_FPX * np.tan(np.radians(a))).astype(int)
    for i in range(915):
        j = int(rref[i])
        if 0 <= j < h - 1:
            for c in range(3):
                # the row MUST go in as a (1, N) array: PIL reads a 1-D float array as a column of width 1, and
                # resizing that to (412, 1) returns the frame's own noise instead of the frame. That bug made the
                # reference read zero bright pixels in every band, which is impossible for a photograph with a glitter
                # path in it - the truncation check is what surfaced it.
                row = Image.fromarray(lin[j:j + 1, c0:c1, c].astype(np.float32), mode='F')
                out[i, :, c] = np.asarray(row.resize((412, 1), Image.LANCZOS), dtype=np.float64)[0]
    return out


def lum(rgb):
    return rgb[..., 0] * 0.2126 + rgb[..., 1] * 0.7152 + rgb[..., 2] * 0.0722


def stats(L, r0, r1, thr, edges=('top', 'bottom', 'left', 'right')):
    band = L[r0:r1]
    if np.isnan(band).any():
        return None
    m = band > thr
    lab, n = ndimage.label(m)
    areas = ndimage.sum(m, lab, range(1, n + 1))
    # a component that touches an edge has an area that is not its own
    touch = np.zeros(n + 1, dtype=bool)
    for sl, ax in ((np.s_[0, :], 'top'), (np.s_[-1, :], 'bottom'),
                   (np.s_[:, 0], 'left'), (np.s_[:, -1], 'right')):
        if ax in edges:
            for k in np.unique(lab[sl]):
                if k:
                    touch[k] = True
    keep = areas[~touch[1:]] if n else np.array([])
    return dict(share=float(m.mean()), n=int(n), n_kept=int(len(keep)),
                med=float(np.median(keep)) if len(keep) else float('nan'),
                p90=float(np.percentile(keep, 90)) if len(keep) else float('nan'),
                edge=int(touch.sum()), area=float(areas.sum()) if n else 0.0,
                edge_area=float(areas[touch[1:]].sum()) if n else 0.0)


def main():
    src = open(os.path.join(ROOT, 'shader.js')).read()
    vert = src.split('const vertex=`', 1)[1].split('`;', 1)[0]
    base = src.split('const fragment=`', 1)[1].split('`;', 1)[0]
    hue = P.sub(base, REFL, 'vec3 refl=(skyGrad(r)*vec3(%.4f,1.,1.)+(sky(r,rough)-skyGrad(r)))'
                            '*mix(1.,.72,smoothstep(24.,7.,dist));' % TINT, 'hue tint')
    weight = P.sub(base, REFL, 'vec3 refl=(skyGrad(r)*0.750+(sky(r,rough)-skyGrad(r)))'
                               '*mix(1.,.72,smoothstep(24.,7.,dist));', 'weight 0.75')
    lvl_est = P.sub(base, GRAD, '  return mix(zn,hz*glowAz,g)*0.960;', 'level 0.96')
    lvl_meas = P.sub(base, GRAD, '  return mix(zn,hz*glowAz,g)*0.850;', 'level 0.85')
    builds = [('shipped', 'ship', base, 'held-1-hue.png', 'L'),
              ('sky hue', 'hue', hue, 'held-1-hue.png', 'R'),
              ('reflection weight 0.75', 'weight', weight, 'held-2-weight.png', 'R'),
              ('sky level x0.96 (estimate)', 'level 0.96', lvl_est, 'held-3-level-estimate.png', 'R'),
              ('sky level x0.85 (measured)', 'level 0.85', lvl_meas, 'held-4-level-measured.png', 'R')]
    hashes = P.distinct({k: fa for _, k, fa, _, _ in builds}, 'the held set')
    print('POSITIVE CONTROL: %d builds, %d distinct shaders' % (len(builds), len(set(hashes.values()))))
    assert hashes['ship'] == SHIP_HASH, 'the shipped fragment is not the one the held pairs were rendered from'

    def go(s):
        s.goto('file://' + os.path.join(ROOT, 'index.html'), 2.6)
        s.evaluate(capture.STRIP_JS % {'CELL': capture.CELL, 'NCELL': capture.NCELL,
                                       'BITS': json.dumps([0] * capture.NCELL)})
        return {k: render_full(s, vert, fa) for _, k, fa, _, _ in builds}

    R = cdp.with_session(W, H, 3, go)

    # the frames measured here must be the frames in the pictures he is being shown
    print('\nPROVENANCE: each render against the panel in its held pair, downscaled from 2x (mean abs difference)')
    for name, k, _, f, side in builds:
        pair = np.asarray(Image.open('/downloads/' + f).convert('RGB'), dtype=np.float64) / 255.0
        hh, ww = pair.shape[0], pair.shape[1]
        x0, x1 = (6, ww // 2 - 6) if side == 'L' else (ww // 2 + 6, ww - 6)
        panel = pair[58:58 + 915 * 2, x0:x1]
        panel = np.asarray(Image.fromarray((panel * 255).astype(np.uint8)).resize((412, 915), Image.LANCZOS),
                           dtype=np.float64) / 255.0
        d = float(np.abs(panel - R[k][:, :, :3]).mean())
        ps = stats(lum(panel), 549, 654, THR)
        rs = stats(lum(R[k][:, :, :3]), 549, 654, THR)
        print('  %-30s %.4f   near band: share %.4f vs %.4f   comps %d vs %d   median %.1f vs %.1f'
              % (name, d, ps['share'], rs['share'], ps['n_kept'], rs['n_kept'], ps['med'], rs['med']))

    Ls = {k: lum(R[k][:, :, :3]) for _, k, _, _, _ in builds}
    Ls['reference'] = lum(reference_linear())

    r0, r1 = row_at(BAND_DEG[0]), row_at(BAND_DEG[1])
    print('\nBAND: %.1f to %.1f degrees below the horizon = render rows %d to %d (%d rows). The photograph ends at %.1f.'
          % (BAND_DEG[0], BAND_DEG[1], r0, r1, r1 - r0, BAND_DEG[1]))

    order = ['reference', 'ship', 'hue', 'weight', 'level 0.96', 'level 0.85']
    print('\nTHE MASK AT 0.25 LINEAR, ONE MASK FOR ALL SIX ROWS. Components are 4-connected in the 412 px frame;')
    print('areas are px; edge-touching components are excluded from the area statistics and counted in the edge column.')
    print('\n  row                          share   comps  kept   median  p90   edge  edge-area-share')
    base_stats = {}
    for k in order:
        s = stats(Ls[k], r0, r1, THR)
        if s is None:
            print('  %-28s no photograph in this band' % k)
            continue
        base_stats[k] = s
        eash = s['edge_area'] / s['area'] if s['area'] else 0.0
        print('  %-28s %.4f  %5d  %4d   %5.1f  %5.1f  %4d   %.2f'
              % (k, s['share'], s['n'], s['n_kept'], s['med'], s['p90'], s['edge'], eash))

    print('\nTHE TRUNCATION CHECK: the same rows at three thresholds. A mask that is clipping the population it measures')
    print('moves the share fast with the threshold; the last column is the share change per 0.01 of threshold between')
    print('0.20 and 0.30, and the ordering column says whether the ranking below survives all three.')
    print('\n  row                          share@0.20  share@0.25  share@0.30   d(share)/d(thr)')
    slopes = {}
    for k in order:
        if k not in base_stats:
            continue
        sh = [stats(Ls[k], r0, r1, t)['share'] for t in THRS]
        slopes[k] = sh
        print('  %-28s %.4f      %.4f      %.4f       %+.4f' % (k, sh[0], sh[1], sh[2], (sh[2] - sh[0]) / 0.10))

    # ranking: distance to the reference on the two glitter statistics, log-scale so a 4x and a 1/4 are equal errors
    ref = base_stats['reference']
    print('\nRANKING BY DISTANCE TO THE REFERENCE ON THE NEAR-FIELD GLITTER PAIR (count and median area), the two')
    print('statistics the lane has measured the near field with. Score = |ln(count/ref)| + |ln(median/ref)|; 0 = identical.')
    print('\n  variant                        count/ref   median/ref   score   share/ref  rank')
    rows = []
    for name, k, _, _, _ in builds:
        if k == 'ship':
            continue
        s = base_stats[k]
        rc = s['n_kept'] / ref['n_kept']
        ra = s['med'] / ref['med']
        rs = s['share'] / ref['share']
        rows.append((abs(np.log(rc)) + abs(np.log(ra)), name, k, rc, ra, rs))
    rows.sort()
    for i, (score, name, k, rc, ra, rs) in enumerate(rows, 1):
        print('  %-30s %6.2f       %6.2f      %5.2f     %5.1f     %d' % (name, rc, ra, score, rs, i))
    ship = base_stats['ship']
    print('\n  shipped, for reference         %6.2f       %6.2f      %5.2f     %5.1f     -'
          % (ship['n_kept'] / ref['n_kept'], ship['med'] / ref['med'],
             abs(np.log(ship['n_kept'] / ref['n_kept'])) + abs(np.log(ship['med'] / ref['med'])),
             ship['share'] / ref['share']))
    print('\nIS THE RANKING THRESHOLD-STABLE? The share ordering at the three thresholds:')
    for t_i, t in enumerate(THRS):
        order_t = sorted([k for k in order if k != 'reference'], key=lambda k: -slopes[k][t_i])
        print('  %.2f  %s' % (t, ' > '.join(order_t)))
    print('  So the population ratio against the reference is a RANGE, not a number: shipped is %.1f times the'
          % (slopes['ship'][0] / slopes['reference'][0]))
    print('  reference at 0.20, %.1f at 0.25 and %.1f at 0.30.'
          % (slopes['ship'][1] / slopes['reference'][1], slopes['ship'][2] / slopes['reference'][2]))

    print('\nTHE RENDER-ONLY NEAR FIELD, rows %d to 907 (below the photograph, so no reference row).' % (r1,))
    print('\n  row                          share   comps  kept   median  p90   edge')
    for k in order:
        if k == 'reference':
            continue
        s = stats(Ls[k], r1, 907, THR)
        print('  %-28s %.4f  %5d  %4d   %5.1f  %5.1f  %4d'
              % (k, s['share'], s['n'], s['n_kept'], s['med'], s['p90'], s['edge']))
    return 0


if __name__ == '__main__':
    sys.exit(main())
