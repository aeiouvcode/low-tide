"""skyglow: the sky's azimuthal glow width, ours against the photograph, on the same angular grid.

WHY: the peak arm showed the low cut's bright mass is the MIRRORED SKY (removing the reflection takes it
31.1 -> 6.1 per cent while removing the specular or the body takes about one per cent). So the low cut is
a question about the sky, and both sides of that comparison are images. This measures brightness as a
function of horizontal angle from the sun in the SKY BAND of each, and reports the half-width of each.

    python3 tests/skyglow.py
"""
import os, sys
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import nearfield as NF

BAND = (-10.0, -2.0)    # degrees above the horizon, NEGATIVE because our_angle is negative above it:
                        # sky only, no water, no sun disc


def profile(L, r0, r1):
    band = L[r0:r1, :]
    prof = np.nanmean(band, axis=0)
    if np.isnan(prof).any():
        prof = np.where(np.isnan(prof), np.nanmin(prof), prof)
    return prof


def half_width(prof):
    # THE SKY HAS A BASELINE. Half of the raw peak is never reached inside the frame because the sky is
    # bright across the whole width, so the level is half of the EXCESS over the profile's own floor
    # (5th percentile). Without this the measurement returns 100 per cent for both images and says nothing.
    pk = int(np.argmax(prof))
    floor = float(np.percentile(prof, 5))
    half = floor + 0.5 * (prof[pk] - floor)
    lo = hi = pk
    while lo - 1 >= 0 and prof[lo - 1] >= half:
        lo -= 1
    while hi + 1 < len(prof) and prof[hi + 1] >= half:
        hi += 1
    n = len(prof)
    return dict(w=(hi - lo + 1) / float(n), pos=(lo / float(n), hi / float(n)), peak=float(prof[pk]),
                floor=floor, col=pk)


def main():
    vert, b = NF.shader_builds()
    ship = b[:1]
    hashes = NF.P.distinct({k: fa for k, fa, _, _ in ship}, 'shipped')
    assert hashes['ship'] == NF.SHIP_HASH
    r0, r1 = NF.row_at(BAND[0]), NF.row_at(BAND[1])
    print('SKY BAND: %.1f to %.1f degrees above the horizon = rows %d to %d; shipped %s'
          % (BAND[0], BAND[1], r0, r1, hashes['ship']))

    runs = []
    for _ in (1, 2):
        R = NF.render_session(vert, ship)
        L = {'ship': NF.lum(R['ship'][:, :, :3]), 'reference': NF.lum(NF.reference_linear())}
        runs.append({k: half_width(profile(L[k], r0, r1)) for k in L})

    for i in (0, 1):
        for k in ('ship', 'reference'):
            v = runs[i][k]
            print('  run%d %-10s half-width %.4f of frame   position %.3f-%.3f   peak %.4f  floor %.4f  peak column %d'
                  % (i + 1, k, v['w'], v['pos'][0], v['pos'][1], v['peak'], v['floor'], v['col']))

    print('\nSPREAD between the two sessions:')
    for k in ('ship', 'reference'):
        a, b2 = runs[0][k]['w'], runs[1][k]['w']
        print('  %-10s %.4f vs %.4f  spread %.4f' % (k, a, b2, abs(a - b2)))

    ours = 0.5 * (runs[0]['ship']['w'] + runs[1]['ship']['w'])
    ref = 0.5 * (runs[0]['reference']['w'] + runs[1]['reference']['w'])
    print('\nTHE ANSWER: our sky glow half-width %.1f%% of frame, the photograph\'s %.1f%% - ratio %.2fx'
          % (100 * ours, 100 * ref, ours / ref if ref else float('inf')))


main()
