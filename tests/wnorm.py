"""Slope statistics of the normal field, read out of a wdebug capture.

    python3 tests/wnorm.py <frame.png>

The capture is a 1280x800 screenshot of a 640x400 canvas, so every canvas sample is a 2x2 block.
The page is rendered with image-rendering:pixelated and the overlays hidden, and the decode is
checked rather than trusted: recovered normals must be unit length, or the run is refused.

Reports, on water pixels only:
  slope sd            sd of n.x/n.y and n.z/n.y, the surface gradient in the two ground axes
  anisotropy          sd(along) / sd(across) about the frame's sun axis, where along is the axis the
                      sun glitter road runs on
  coherence           the lag at which the slope autocorrelation falls to 1/e, in canvas px, in
                      each axis. An incoherent field decorrelates in about a pixel.
  band shares         share of slope variance at wavelengths under 4 canvas px (the pixel
                      footprint), 4-20, and over 20. "Incoherent at the scales that matter" is
                      the claim that the first share dominates; this is the number that tests it.
"""
import sys
import numpy as np
from PIL import Image

W, H = 1280, 800
CW, CH = W // 2, H // 2


def load(path):
    a = np.asarray(Image.open(path).convert('RGBA'), dtype=np.float32)[:H, :W]
    a = a[::2, ::2]                     # one sample per canvas pixel
    rgb = a[..., :3] / 255.
    sky = a[..., 1] < 100.          # the sky flag is written as n=(0,-1,0) -> green channel 0
    n = 2. * rgb - 1.
    ln = np.linalg.norm(n, axis=2)
    return n, ln, sky


def autocorr_len(f, axis, maxlag=60):
    """1/e lag of the normalised autocorrelation along one axis, over the water region"""
    f = f - f.mean()
    v = (f * f).mean()
    if v <= 0:
        return float('nan')
    out = []
    for lag in range(0, maxlag + 1):
        if axis == 0:
            a, b = f[lag:, :], f[:f.shape[0] - lag, :]
        else:
            a, b = f[:, lag:], f[:, :f.shape[1] - lag]
        out.append(float((a * b).mean() / v))
    out = np.array(out)
    for i, c in enumerate(out):
        if c < np.exp(-1):
            return float(i)
    return float(maxlag)


def band_shares(f, edges=(4., 20.)):
    """share of variance in wavelength bands, from the radially averaged 2D power spectrum"""
    f = f - f.mean()
    win = np.outer(np.hanning(f.shape[0]), np.hanning(f.shape[1]))
    F = np.abs(np.fft.rfft2(f * win)) ** 2
    ky = np.fft.fftfreq(f.shape[0])[:, None]
    kx = np.fft.rfftfreq(f.shape[1])[None, :]
    k = np.sqrt(ky ** 2 + kx ** 2)          # cycles per canvas px
    k[0, 0] = 1e-9
    lam = 1. / k                            # canvas px per cycle
    tot = F[lam > 2].sum()
    if tot <= 0:
        return [float('nan')] * 3
    lo = F[(lam > 2) & (lam <= edges[0])].sum() / tot
    mid = F[(lam > edges[0]) & (lam <= edges[1])].sum() / tot
    hi = F[lam > edges[1]].sum() / tot
    return [float(lo), float(mid), float(hi)]


def main():
    path = sys.argv[1]
    n, ln, sky = load(path)
    water = (~sky) & (np.abs(ln - 1.) < 0.08)
    frac_ok = water.sum() / max(1, (~sky).sum())
    if frac_ok < 0.95:
        raise SystemExit('REFUSING: only %.1f%% of non-sky samples decode to a unit normal - the '
                         'pixel readback is not the normal field' % (100 * frac_ok))
    sx = (n[..., 0] / n[..., 1])[water]
    sz = (n[..., 2] / n[..., 1])[water]
    # the sun glitter road runs along the frame's vertical, so along = z (depth), across = x
    print('%s' % path)
    print('  water samples %d  (%.1f%% of non-sky decode to unit normals)'
          % (water.sum(), 100 * frac_ok))
    print('  slope sd   n.x/n.y %.4f   n.z/n.y %.4f   anisotropy (z/x) %.2f'
          % (sx.std(), sz.std(), sz.std() / max(1e-9, sx.std())))
    print('  slope sd   n.x %.4f  n.y %.4f  n.z %.4f'
          % (n[..., 0][water].std(), n[..., 1][water].std(), n[..., 2][water].std()))
    for name, comp in (('n.x/n.y', n[..., 0] / n[..., 1]), ('n.z/n.y', n[..., 2] / n[..., 1])):
        f = np.where(water, comp, 0.)
        print('  coherence  %s  1/e lag  down %d px, across %d px'
              % (name, autocorr_len(f, 0), autocorr_len(f, 1)))
        b = band_shares(f)
        print('  bands      %s  <4px %.3f   4-20px %.3f   >20px %.3f' % (name, b[0], b[1], b[2]))


if __name__ == '__main__':
    main()
