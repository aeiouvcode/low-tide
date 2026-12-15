"""nearsheet: ONE arm aimed at the sheets, measured on the same twice-run instrument as the held set.

THE TARGET, FROM THE RECONCILIATION. In the shared near band the reference's whole bright area is 98 px with nothing over
20 px and a largest structure of 9 px. Ours is 2196 px, 81 per cent of it in 13 components over 20 px, the largest 711 px.
The flecks underneath are the right size in both images, so this arm leaves the specular alone and attacks the sheets.

WHERE THE SHEETS COME FROM, MEASURED BEFORE THE ARM WAS BUILT. They are not glints. Component 28, the largest in the shared
band, spans 14 rows by 114 columns with a mean colour of 143/85/50 and a peak luminance of 0.977 - it is the sun's path
region, and it is one component because the WATER AROUND the glints also sits above 0.25, welding the glints together. The
near-only band has one component of 7100 px spanning 108 rows and the full width: that is the near water itself above the
threshold, not any specular structure. So the sheets are the near field's non-specular brightness, and the arm darkens that
while leaving `sunCol*spec*bandBump` untouched.

THE ARM, ONE TERM. `col=mix(body,refl,fres);` becomes
`col=mix(body,refl,fres)*mix(1.,0.45,smoothstep(45.,6.,dist));`
- a 55 per cent cut to the near field's body and reflection, ramping back to full at 45 m so the far field is untouched by
construction. One anchor, one replacement, no other change.

THE PREDICTION, WRITTEN BEFORE THE RENDER, because a falsified prediction is a result of equal standing:

  shared near band      share 0.0508 -> 0.008 to 0.014 (the flecks alone, about 417 px of 43260)
                        components over 20 px: 13 -> 0 to 2
                        largest component: 711 px -> under 60 px, the specular core on its own
                        kept component count: 145 -> 130 to 200 (flecks welded into sheets separate, so it may rise)
                        median area: 1 px -> 1 px
  far band, 0-6 deg     unchanged, because the ramp reads 1.000 above 45 m
  THE COMPOSITE SCORE WILL PROBABLY NOT IMPROVE. The score is |ln(count/ref)| + |ln(median/ref)| and the count stays
  roughly 3 times the reference while the sheets vanish, so I predict a score of 0.96 to 1.40 against shipped's 1.08 -
  that is, this arm may fail the score while fixing the defect the score does not measure. If that happens the finding is
  about the score, and the sheet statistic is the one to trust.

    python3 tests/nearsheet.py
"""
import os, sys

import numpy as np
from PIL import Image
from scipy import ndimage

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import nearfield as NF
import patchlib as P

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
COL = 'col=mix(body,refl,fres);'
ARM = ('col=mix(body,refl,fres)*mix(1.,.45,smoothstep(45.,6.,dist));', 'near-body 0.45')
BANDS = {'near 12-19.6 deg': (549, 654), 'far 0-6 deg': (400, 485), 'near-only 19.6-35 deg': (654, 907)}


def sheets(L, a, b, thr=0.25):
    band = L[a:b]
    m = band > thr
    lab, n = ndimage.label(m)
    areas = ndimage.sum(m, lab, range(1, n + 1)) if n else np.array([])
    if not n:
        return dict(n=0, share=0.0, big=0, bigshare=0.0, mx=0.0, med=0.0)
    big = areas[areas > 20]
    # the same edge rule as the published table, so the score is comparable with the 1.08 it is judged against
    touch = np.zeros(n + 1, dtype=bool)
    for sl in (np.s_[0, :], np.s_[-1, :], np.s_[:, 0], np.s_[:, -1]):
        for k in np.unique(lab[sl]):
            if k:
                touch[k] = True
    kept = areas[~touch[1:]]
    return dict(n=int(n), share=float(m.mean()), big=int(len(big)),
                bigshare=float(big.sum() / areas.sum()), mx=float(areas.max()),
                med=float(np.median(areas)),
                n_kept=int(len(kept)), med_kept=float(np.median(kept)) if len(kept) else float('nan'))


def main():
    src = open(os.path.join(ROOT, 'shader.js')).read()
    vert = src.split('const vertex=`', 1)[1].split('`;', 1)[0]
    base = src.split('const fragment=`', 1)[1].split('`;', 1)[0]
    P.keep(base, COL, 'the body/reflection mix')
    arm = P.sub(base, COL, ARM[0], ARM[1])
    _, held = NF.shader_builds()
    builds = [('ship', base, None)] + [('arm', arm, None)] + [(k, fa, (f, s)) for k, fa, f, s in held if k != 'ship']
    hashes = P.distinct({k: fa for k, fa, _ in builds}, 'shipped, the arm and the held set')
    print('POSITIVE CONTROL: %d builds, %d distinct shaders; shipped %s' % (len(builds), len(set(hashes.values())),
                                                                           hashes['ship']))
    assert hashes['ship'] == NF.SHIP_HASH, 'the shipped fragment is not the one the held pairs were rendered from'

    quads = [(k, fa, '', '') for k, fa, _ in builds]   # render_session wants 4-tuples; the pair file is unused here
    R1 = NF.render_session(vert, quads)
    R2 = NF.render_session(vert, quads)
    L1 = {k: NF.lum(R1[k][:, :, :3]) for k, _, _ in builds}
    L2 = {k: NF.lum(R2[k][:, :, :3]) for k, _, _ in builds}
    ref = NF.lum(NF.reference_linear())
    L1['reference'] = ref
    L2['reference'] = ref

    d = {k: float(np.abs(R1[k][:, :, :3] - R2[k][:, :, :3]).max()) for k, _, _ in builds}
    print('SPREAD, two sessions: worst single-pixel difference across the %d builds is %.6f; the reference is the same'
          % (len(builds), max(d.values())))
    print('object in both sessions, so the measurement path is the control.')

    print('\nTHE SHARED NEAR BAND, 12.0-19.6 degrees below the horizon, rows 549-654, one mask at 0.25 linear.')
    print('\n  row                       share   comps  kept  median  max   >20px  area>20px  score')
    rows = ['reference', 'ship', 'arm'] + [k for k, _, _ in builds if k not in ('ship', 'arm')]
    st = {}
    for k in rows:
        st[k] = sheets(L1[k], 549, 654)
    for k in rows:
        s = st[k]
        sc = NF.score(s, st['reference']) if k != 'reference' else 0.0
        print('  %-24s %.4f  %5d  %4d  %5.1f  %5.0f  %5d    %5.0f%%   %5.2f'
              % (k, s['share'], s['n'], s['n_kept'], s['med'], s['mx'], s['big'], 100 * s['bigshare'], sc))

    print('\nTHE FAR BAND, 0-6 degrees below the horizon, rows 400-485 - where the arm is supposed to read 1.000:')
    print('\n  row                       share   comps  median  max   >20px  area>20px')
    for k in ('reference', 'ship', 'arm'):
        s = sheets(L1[k], 400, 485)
        print('  %-24s %.4f  %5d  %5.1f  %5.0f  %5d    %5.0f%%'
              % (k, s['share'], s['n'], s['med'], s['mx'], s['big'], 100 * s['bigshare']))

    print('\nTHE NEAR FIELD BELOW THE PHOTOGRAPH, rows 654-907, no reference row:')
    print('\n  row                       share   comps  median  max   >20px  area>20px')
    for k, _, _ in builds:
        s = sheets(L1[k], 654, 907)
        print('  %-24s %.4f  %5d  %5.1f  %5.0f  %5d    %5.0f%%'
              % (k, s['share'], s['n'], s['med'], s['mx'], s['big'], 100 * s['bigshare']))
    return 0


if __name__ == '__main__':
    sys.exit(main())
