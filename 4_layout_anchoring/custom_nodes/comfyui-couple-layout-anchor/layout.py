"""v2 layout anchor map (pure Python + numpy).

anchor = (area outside every COUPLE region)                          -- same as v1
       + (gutters where the EXCLUSIVE areas of two different regions meet)
Overlap areas (covered by 2+ regions) are never anchored.
With gutter = 0, or when no two regions touch (e.g. C1), the result is identical to v1.
"""
import numpy as np

try:  # inside ComfyUI (package import)
    from .couple_regions import _region_pixels
except ImportError:  # tests / tools (plain import)
    from couple_regions import _region_pixels


def _dilate_rect(m: np.ndarray, ry: int, rx: int) -> np.ndarray:
    """Binary dilation with a (2ry+1) x (2rx+1) rectangle, via an integral image (exact, numpy only)."""
    if ry <= 0 and rx <= 0:
        return m.copy()
    h, w = m.shape
    ii = np.zeros((h + 1, w + 1), dtype=np.int64)
    ii[1:, 1:] = np.cumsum(np.cumsum(m.astype(np.int64), 0), 1)
    y0 = np.clip(np.arange(h) - ry, 0, h)
    y1 = np.clip(np.arange(h) + ry + 1, 0, h)
    x0 = np.clip(np.arange(w) - rx, 0, w)
    x1 = np.clip(np.arange(w) + rx + 1, 0, w)
    s = ii[y1][:, x1] - ii[y0][:, x1] - ii[y1][:, x0] + ii[y0][:, x0]
    return s > 0


def layout_maps(regions, mask_size, gutter: float):
    """Return boolean maps at mask resolution: outside, gutter, shared (overlap)."""
    w, h = mask_size
    masks = []
    for r in regions:
        if r["value"] <= 0:
            continue
        (xa, xb), (ya, yb) = _region_pixels(r, mask_size)
        m = np.zeros((h, w), dtype=bool)
        m[ya:yb, xa:xb] = True
        masks.append(m)
    cnt = np.sum(masks, axis=0) if masks else np.zeros((h, w), dtype=int)
    outside = cnt == 0
    shared = cnt > 1
    excl = [m & (cnt == 1) for m in masks]
    rx, ry = int(round(gutter * w / 2)), int(round(gutter * h / 2))
    gut = np.zeros((h, w), dtype=bool)
    if gutter > 0 and len(excl) > 1:
        for i, e in enumerate(excl):
            others = np.zeros((h, w), dtype=bool)
            for j, f in enumerate(excl):
                if j != i:
                    others |= f
            gut |= e & _dilate_rect(others, ry, rx)
    return outside, gut, shared


def build_free_mask(regions, mask_size, out_hw, gutter: float) -> np.ndarray:
    """float32 (H, W): 1.0 = generated freely, 0.0 = anchored. Nearest-resized like v1."""
    outside, gut, _ = layout_maps(regions, mask_size, gutter)
    m = (~(outside | gut)).astype(np.float32)
    w, h = mask_size
    H, W = out_hw
    iy = (np.arange(H) * h) // H
    ix = (np.arange(W) * w) // W
    return np.ascontiguousarray(m[iy][:, ix])


def describe_layout(regions, mask_size, gutter):
    outside, gut, shared = layout_maps(regions, mask_size, gutter)
    lines = [f"{len(regions)} COUPLE region(s), mask size {mask_size[0]}x{mask_size[1]}, gutter {gutter:g} of canvas"]
    for i, r in enumerate(regions):
        lines.append(f"  #{i + 1}: x {r['x'][0]:g}-{r['x'][1]:g}, y {r['y'][0]:g}-{r['y'][1]:g}, value {r['value']:g}"
                     + (" (implicit whole image)" if r["full"] else ""))
    lines.append(f"  anchored: outside {100 * outside.mean():.1f}% + gutters {100 * gut.mean():.1f}% "
                 f"= {100 * (outside | gut).mean():.1f}% of canvas; overlap (never anchored) {100 * shared.mean():.1f}%")
    return lines, float((outside | gut).mean())
