"""wavescale: the dominant spatial frequency of each image in CYCLES PER DEGREE of viewing angle.

WHY THIS AND NOT A WIDTH IN PIXELS. Three differences are visible at a glance between our frame and the reference -
texture scale, the glitter path, contrast - and the first of them is upstream of every ratio this lane has measured.
A wavelength in metres or a width in pixels cannot compare two images taken with different lenses from different
heights; cycles per degree can, because it is what the eye receives. It is the same move that made the angular axis
work when the row axis did not.

THE MEASUREMENT, identical on both images. Horizontal cuts only: our horizontal angular scale is constant in the
shader (uv.x = (2x-W)/H with rd.z = -1.6, so 2/(H*1.6) radians per pixel = 0.0783 degrees), and the reference's is
constant from its focal plane (1/3941.5 radians per pixel = 0.01454 degrees). No resampling, no interpolation, no
assumption about either camera's height or field of view. Each row in a band is detrended, Hann-windowed and FFT'd,
and the power spectra are averaged over the band's rows. Both images are cut to the same angular width - 32 degrees,
which is all our frame has - so the two spectra have the same frequency resolution and the same lowest frequency.

    python3 tests/wavescale.py
"""
import glob
import sys
import numpy as np
from PIL import Image

H, W = 915, 412
CAM, FZ = -0.14, 1.6
OUR_DPP = np.degrees(2.0 / (H * FZ))          # degrees per pixel, horizontal, constant
REF_DPP = np.degrees(1.0 / 3941.5)
REF_HZ = 1257
SPAN = W * OUR_DPP                             # the common angular width, 32.3 degrees
EDGES = [400] + [400 + int(round((907 - 400) * i / 10.0)) for i in range(1, 11)]
REF_ROWS = [(int(1257 + 3941.5 * np.tan(np.radians(0.51 + 3.99 * i))),
             int(1257 + 3941.5 * np.tan(np.radians(0.51 + 3.99 * (i + 1))))) for i in range(5)]
# the same five bands on the reference, in angle: our bands are 0.51-4.50, 4.50-8.36, ... so reuse our own angles
OUR_ANG = []
for i in range(5):
    def ang(r):
        return np.degrees(np.arctan(-((1 - 2 * r / H) + CAM) / FZ))
    OUR_ANG.append((float(ang(EDGES[i])), float(ang(EDGES[i + 1]))))


def lum(p):
    a = np.asarray(Image.open(p).convert('RGB'), dtype=np.float64) / 255.0
    c = np.where(a <= 0.04045, a / 12.92, ((a + 0.055) / 1.055) ** 2.4)
    return 0.2126 * c[..., 0] + 0.7152 * c[..., 1] + 0.0722 * c[..., 2]


def spectrum(rows, dpp):
    """mean power spectrum over the rows, in cycles per degree, for a common angular width."""
    n = rows[0].size
    win = np.hanning(n)
    P = None
    for r in rows:
        x = r - r.mean()
        X = np.fft.rfft(x * win)
        p = (X.real ** 2 + X.imag ** 2)
        P = p if P is None else P + p
    P /= len(rows)
    f = np.fft.rfftfreq(n, d=dpp)          # cycles per degree
    return f, P


def peak_and_centroid(f, P, lo=0.06, hi=6.0):
    """f50 and f90: the frequencies below which half and nine tenths of the power lies.

    THE PEAK IS USELESS HERE and the first run of this file proved it: both images peaked at 0.124 cycles per degree,
    which is simply the lowest frequency a 32-degree window can resolve, because a natural image's power spectrum
    falls with frequency and its maximum is always at the bottom. A cumulative measure does not care where the
    maximum is, only how the power is distributed.
    """
    m = (f >= lo) & (f <= hi)
    ff, pp = f[m], P[m]
    if ff.size < 4:
        return float('nan'), float('nan'), float('nan')
    c = np.cumsum(pp) / np.sum(pp)
    f50 = float(ff[int(np.searchsorted(c, 0.50))])
    f90 = float(ff[int(np.searchsorted(c, 0.90))])
    lx = np.log10(ff); ly = np.log10(pp + 1e-30)
    slope = float(np.polyfit(lx, ly, 1)[0])
    return f50, f90, slope


def main():
    ref = lum('/downloads/ref-original.jpg')
    RW = ref.shape[1]
    half = int(round(SPAN / REF_DPP / 2))
    c0, c1 = RW // 2 - half, RW // 2 + half
    frames = sorted(glob.glob((sys.argv[1] if len(sys.argv) > 1 else '/tmp/cap-body16') + '/f-*.png'))
    print('common angular width %.1f degrees; our scale %.5f deg/px, the reference %.5f deg/px' % (SPAN, OUR_DPP, REF_DPP))
    print('our frames: %d phases of the shipped 0.16 build' % len(frames))
    print('\n  band   angle              ours f50  ours f90   ref f50   ref f90   ratio f50  ratio f90   slope ours/ref')
    for i in range(5):
        a0, a1 = OUR_ANG[i]
        # ours: average the spectra of every phase
        acc = None
        for p in frames:
            g = lum(p)
            rows = [g[r, :] for r in range(EDGES[i], EDGES[i + 1])]
            f, P = spectrum(rows, OUR_DPP)
            acc = P if acc is None else acc + P
        f, Po = f, acc / len(frames)
        opk, ocen, opro = peak_and_centroid(f, Po)
        r0 = int(REF_HZ + 3941.5 * np.tan(np.radians(a0)))
        r1 = int(REF_HZ + 3941.5 * np.tan(np.radians(a1)))
        rows = [ref[r, c0:c1] for r in range(r0, r1)]
        fr, Pr = spectrum(rows, REF_DPP)
        rpk, rcen, rpro = peak_and_centroid(fr, Pr)
        print('  %2d    %5.2f-%5.2f deg  %7.3f   %7.3f    %6.3f    %6.3f     %5.2f      %5.2f      %5.2f / %5.2f'
              % (i + 1, a0, a1, opk, ocen, rpk, rcen, opk / rpk, ocen / rcen, opro, rpro))
    return 0


if __name__ == '__main__':
    main()
