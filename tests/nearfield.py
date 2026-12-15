"""nearfield: the parked variants against the reference in the NEAR FIELD, on glitter statistics, measured TWICE.

THE RULE THIS FILE IS BUILT AROUND. An instrument must be run twice on the same subject before it is used to compare two
subjects, and when the two runs disagree the instrument's own spread is the first number reported. Another lane found its
headless rasteriser non-deterministic today - two renders of one build differing on 51 per cent of the frame - so this
script renders every build in TWO SEPARATE BROWSER SESSIONS and prints the spread beside every number it quotes. If the
spread is not small the ranking it prints is an ordering of noise and it says so.

WHAT IT MEASURES. Luminance above 0.25 in linear light, one mask for all six rows: the reference linearised from its JPEG,
the renders already linear. Components are 4-connected in the 412 px frame; a component touching the band's edge has an
area that is not its own, so edge-touching components are excluded from the area statistics and counted separately.

THE BAND IS A LIMIT, NOT A CHOICE. The reference photograph ends 19.6 degrees below the horizon and our near field runs to
35. The comparison is made in 12.0 to 19.6 degrees below the horizon - render rows 549 to 654 - the deepest band both
images cover. The render's own water below that is reported separately with no reference row.

THE MASK IS CHECKED FOR TRUNCATION. Every row is measured at 0.20, 0.25 and 0.30 and the share's slope printed, because
three tone-based masks in this fleet clipped a distribution today.

    python3 tests/nearfield.py
"""
import base64, json, os, sys

import numpy as np
from PIL import Image
from scipy import ndimage

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cdp, capture, fogshare as F, patchlib as P

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
W, H = F.W, F.H
THR = 0.25
THRS = (0.20, 0.25, 0.30)
REF_FPX, REF_HZ, REF_DPP = 3941.5, 1257, 0.01454
OUR_PITCH, OUR_F = -0.14, 1.6
BAND_DEG = (12.0, 19.6)
SHIP_HASH = 'fc6737d19f'

REFL = 'vec3 refl=sky(r,rough)*mix(1.,.72,smoothstep(24.,7.,dist));'
GRAD = '  return mix(zn,hz*glowAz,g);'
TINT = 3.881 / 16.648
ORDER = ['reference', 'ship', 'hue', 'weight', 'level 0.96', 'level 0.85']
LABEL = {'reference': 'reference photograph', 'ship': 'shipped', 'hue': 'sky hue',
         'weight': 'reflection weight 0.75', 'level 0.96': 'sky level x0.96 (estimate)',
         'level 0.85': 'sky level x0.85 (measured)'}


def our_angle(rows):
    uv_y = 1.0 - 2.0 * np.asarray(rows, dtype=np.float64) / 915.0
    return np.degrees(np.arctan(-(uv_y + OUR_PITCH) / OUR_F))


def row_at(deg):
    a = our_angle(np.arange(915, dtype=np.float64))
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
    a = our_angle(np.arange(915, dtype=np.float64))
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


def stats(L, r0, r1, thr):
    band = L[r0:r1]
    if np.isnan(band).any():
        return None
    m = band > thr
    lab, n = ndimage.label(m)
    areas = ndimage.sum(m, lab, range(1, n + 1)) if n else np.array([])
    touch = np.zeros(n + 1, dtype=bool)
    for sl in (np.s_[0, :], np.s_[-1, :], np.s_[:, 0], np.s_[:, -1]):
        for k in np.unique(lab[sl]):
            if k:
                touch[k] = True
    keep = areas[~touch[1:]] if n else np.array([])
    return dict(share=float(m.mean()), n=int(n), n_kept=int(len(keep)),
                med=float(np.median(keep)) if len(keep) else float('nan'),
                p90=float(np.percentile(keep, 90)) if len(keep) else float('nan'),
                mx=float(keep.max()) if len(keep) else float('nan'),
                edge=int(touch.sum()), area=float(areas.sum()) if n else 0.0,
                edge_area=float(areas[touch[1:]].sum()) if n else 0.0)


def score(s, ref):
    return abs(np.log(s['n_kept'] / ref['n_kept'])) + abs(np.log(s['med'] / ref['med']))


def shader_builds():
    src = open(os.path.join(ROOT, 'shader.js')).read()
    vert = src.split('const vertex=`', 1)[1].split('`;', 1)[0]
    base = src.split('const fragment=`', 1)[1].split('`;', 1)[0]
    hue = P.sub(base, REFL, 'vec3 refl=(skyGrad(r)*vec3(%.4f,1.,1.)+(sky(r,rough)-skyGrad(r)))'
                            '*mix(1.,.72,smoothstep(24.,7.,dist));' % TINT, 'hue tint')
    weight = P.sub(base, REFL, 'vec3 refl=(skyGrad(r)*0.750+(sky(r,rough)-skyGrad(r)))'
                               '*mix(1.,.72,smoothstep(24.,7.,dist));', 'weight 0.75')
    lvl_est = P.sub(base, GRAD, '  return mix(zn,hz*glowAz,g)*0.960;', 'level 0.96')
    lvl_meas = P.sub(base, GRAD, '  return mix(zn,hz*glowAz,g)*0.850;', 'level 0.85')
    return vert, [('ship', base, 'held-1-hue.png', 'L'), ('hue', hue, 'held-1-hue.png', 'R'),
                  ('weight', weight, 'held-2-weight.png', 'R'),
                  ('level 0.96', lvl_est, 'held-3-level-estimate.png', 'R'),
                  ('level 0.85', lvl_meas, 'held-4-level-measured.png', 'R')]


def render_session(vert, builds):
    def go(s):
        s.goto('file://' + os.path.join(ROOT, 'index.html'), 2.6)
        s.evaluate(capture.STRIP_JS % {'CELL': capture.CELL, 'NCELL': capture.NCELL,
                                       'BITS': json.dumps([0] * capture.NCELL)})
        return {k: render_full(s, vert, fa) for k, fa, _, _ in builds}
    return cdp.with_session(W, H, 3, go)


def table(Ls, r0, r1, tag):
    print('\n%s' % tag)
    print('  row                          share   comps  kept  median   p90    max   edge  score')
    out = {}
    for k in ORDER:
        s = stats(Ls[k], r0, r1, THR)
        if s is None:
            print('  %-28s no photograph in this band' % LABEL[k])
            continue
        out[k] = s
    ref = out.get('reference')
    for k in ORDER:
        if k not in out:
            continue
        s = out[k]
        sc = score(s, ref) if ref else float('nan')
        print('  %-28s %.4f  %5d  %4d  %5.1f  %5.1f  %5.1f  %4d  %5.2f'
              % (LABEL[k], s['share'], s['n'], s['n_kept'], s['med'], s['p90'], s['mx'], s['edge'], sc))
    return out


def main():
    vert, builds = shader_builds()
    hashes = P.distinct({k: fa for k, fa, _, _ in builds}, 'the held set')
    print('POSITIVE CONTROL: %d builds, %d distinct shaders' % (len(builds), len(set(hashes.values()))))
    assert hashes['ship'] == SHIP_HASH, 'the shipped fragment is not the one the held pairs were rendered from'

    r0, r1 = row_at(BAND_DEG[0]), row_at(BAND_DEG[1])
    ref_frame = reference_linear()
    print('BAND: %.1f to %.1f degrees below the horizon = render rows %d to %d (%d rows); the photograph ends at %.1f.'
          % (BAND_DEG[0], BAND_DEG[1], r0, r1, r1 - r0, BAND_DEG[1]))

    # TWO SESSIONS, the standing rule
    R1 = render_session(vert, builds)
    R2 = render_session(vert, builds)

    print('\nPROVENANCE: session 1 against the panel in the held pair (pixel difference), and the two sessions against')
    print('each other, which is the instrument\'s own repeatability on the same subject.')
    for k, _, f, side in builds:
        pair = np.asarray(Image.open('/downloads/' + f).convert('RGB'), dtype=np.float64) / 255.0
        hh, ww = pair.shape[0], pair.shape[1]
        x0, x1 = (6, ww // 2 - 6) if side == 'L' else (ww // 2 + 6, ww - 6)
        panel = pair[58:58 + 915 * 2, x0:x1]
        panel = np.asarray(Image.fromarray((panel * 255).astype(np.uint8)).resize((412, 915), Image.LANCZOS),
                           dtype=np.float64) / 255.0
        d1 = float(np.abs(panel - R1[k][:, :, :3]).mean())
        d12 = np.abs(R1[k][:, :, :3] - R2[k][:, :, :3])
        print('  %-24s vs pair %.4f   session1 vs session2: mean %.5f  max %.5f  pixels>0.02 %.3f%%'
              % (LABEL[k], d1, d12.mean(), d12.max(), 100.0 * (d12.max(axis=2) > 0.02).mean()))

    L1 = {k: lum(R1[k][:, :, :3]) for k, _, _, _ in builds}
    L1['reference'] = lum(ref_frame)
    L2 = {k: lum(R2[k][:, :, :3]) for k, _, _, _ in builds}
    L2['reference'] = lum(reference_linear())

    s1 = table(L1, r0, r1, 'SESSION 1. The mask at 0.25 linear, one mask for all six rows. Components are 4-connected in '
                            'the 412 px frame, areas in px, edge-touching components excluded and counted.')
    s2 = table(L2, r0, r1, 'SESSION 2, same builds, same arguments, a separate browser session.')

    print('\nTHE INSTRUMENT\'S OWN SPREAD - the same subject measured twice. This is the first number reported, and every')
    print('difference in the ranking has to be read against it.')
    print('\n  row                          d_share      d_comps  d_median   d_score   score s1  score s2')
    ref1, ref2 = s1['reference'], s2['reference']
    for k in ORDER:
        if k not in s1 or k not in s2:
            continue
        a, b = s1[k], s2[k]
        sa = score(a, ref1) if k != 'reference' else 0.0
        sb = score(b, ref2) if k != 'reference' else 0.0
        print('  %-28s %+.5f     %+4d      %+5.1f    %+.3f     %5.2f      %5.2f'
              % (LABEL[k], b['share'] - a['share'], b['n_kept'] - a['n_kept'], b['med'] - a['med'], sb - sa, sa, sb))

    worst_c = max(abs(s2[k]['n_kept'] - s1[k]['n_kept']) for k in ORDER if k in s1)
    worst_s = max(abs(s2[k]['share'] - s1[k]['share']) for k in ORDER if k in s1)
    gap = abs(score(s1['ship'], ref1) - score(s1['level 0.96'], ref1))
    print('\n  Worst component-count spread across the six rows: %d. Worst share spread: %.5f.' % (worst_c, worst_s))
    print('  Shipped against sky level x0.96 in session 1: score gap %.3f, which is %d components apart.'
          % (gap, abs(s1['ship']['n_kept'] - s1['level 0.96']['n_kept'])))
    if worst_c >= abs(s1['ship']['n_kept'] - s1['level 0.96']['n_kept']):
        print('  VERDICT: the spread is as large as the shipped-vs-x0.96 gap, so THAT ordering is not resolvable by this')
        print('  instrument. The ranking among the four variants is withdrawn where it turns on fewer than %d components;'
              % (2 * worst_c))
        print('  the population finding (a factor of 18 to 25) is %s times the worst share spread and stands.'
              % ('%.0f' % (s1['ship']['share'] / max(worst_s, 1e-9) / 18)))
    else:
        print('  VERDICT: the spread is smaller than the shipped-vs-x0.96 gap, so the ordering holds at the resolution')
        print('  this instrument has.')

    print('\nTHE TRUNCATION CHECK: the same rows at three thresholds. A mask that is clipping the population it measures')
    print('moves the share fast with the threshold; the last column is the change per 0.01 of threshold, 0.20 to 0.30.')
    print('\n  row                          share@0.20  share@0.25  share@0.30   d(share)/d(thr)')
    slopes = {}
    for k in ORDER:
        if k not in s1:
            continue
        sh = [stats(L1[k], r0, r1, t)['share'] for t in THRS]
        slopes[k] = sh
        print('  %-28s %.4f      %.4f      %.4f       %+.4f' % (LABEL[k], sh[0], sh[1], sh[2], (sh[2] - sh[0]) / 0.10))
    for t_i, t in enumerate(THRS):
        order_t = sorted([k for k in ORDER if k != 'reference'], key=lambda k: -slopes[k][t_i])
        print('  ordering at %.2f: %s' % (t, ' > '.join(order_t)))
    print('  Population ratio, shipped against the reference, as a RANGE: %.1f at 0.20, %.1f at 0.25, %.1f at 0.30.'
          % tuple(slopes['ship'][i] / slopes['reference'][i] for i in range(3)))

    print('\nTHE RENDER-ONLY NEAR FIELD, rows %d to 907 - below the photograph, so no reference row. Session 1.' % r1)
    print('\n  row                          share   comps  kept  median   p90    max   edge')
    for k in ORDER:
        if k == 'reference':
            continue
        s = stats(L1[k], r1, 907, THR)
        print('  %-28s %.4f  %5d  %4d  %5.1f  %5.1f  %5.1f  %4d'
              % (LABEL[k], s['share'], s['n'], s['n_kept'], s['med'], s['p90'], s['mx'], s['edge']))

    print('\nTHE SIZE DISTRIBUTION, which is what reconciles the two masks. Share of the bright AREA carried by')
    print('components above 20 px, and the largest component, for the reference and the shipped build:')
    for k in ('reference', 'ship'):
        band = L1[k][r0:r1]
        m = band > THR
        lab, n = ndimage.label(m)
        areas = ndimage.sum(m, lab, range(1, n + 1)) if n else np.array([])
        if not len(areas):
            continue
        big = areas[areas > 20]
        print('  %-12s %d components, %.0f px of bright area, %.0f%% of it in %d components over 20 px, largest %.0f px'
              % (LABEL[k], n, areas.sum(), 100.0 * big.sum() / areas.sum(), len(big), areas.max()))
    return 0


if __name__ == '__main__':
    sys.exit(main())
