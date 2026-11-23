"""Background colour estimate (pure numpy) for COUPLE Layout Anchor v2.1.

Looks at the border of an image (top band over the full width + left/right bands over the upper 60 %),
keeps low-saturation, fairly bright pixels (typical plain backgrounds) and returns their per-channel median.
Falls back to white if too few such pixels exist."""
import numpy as np

TOP, SIDE, SIDE_H = 0.08, 0.04, 0.60
MAX_CHROMA, MIN_LUMA, MIN_FRAC = 25, 140, 0.02


def estimate_bg_rgb(img: np.ndarray):
    """img: (H, W, 3) uint8, or float in [0,1] (ComfyUI IMAGE). Returns ((r, g, b) ints, used_fraction, fallback_flag)."""
    if img.dtype == np.uint8:
        a = img.astype(np.int64)
    else:  # float image in [0,1]: quantise exactly like ComfyUI SaveImage, so a saved preview PNG gives the same estimate
        a = np.clip(255.0 * img.astype(np.float32), 0, 255).astype(np.uint8).astype(np.int64)
    H, W = a.shape[:2]
    t, s, sh = max(1, int(H * TOP)), max(1, int(W * SIDE)), max(1, int(H * SIDE_H))
    band = np.concatenate([a[:t].reshape(-1, 3), a[:sh, :s].reshape(-1, 3), a[:sh, W - s:].reshape(-1, 3)])
    ok = ((band.max(1) - band.min(1)) < MAX_CHROMA) & (band.min(1) > MIN_LUMA)
    frac = float(ok.mean())
    if frac < MIN_FRAC:
        return (255, 255, 255), frac, True
    med = np.median(band[ok], axis=0)
    return tuple(int(round(v)) for v in med), frac, False


def rgb_to_int(rgb):
    r, g, b = rgb
    return (r << 16) | (g << 8) | b


def int_to_rgb(c):
    """Same channel order as the anchor nodes' colour input (0xRRGGBB)."""
    return ((c >> 16) & 0xFF, (c >> 8) & 0xFF, c & 0xFF)
