"""Tests for the v2.1 background colour estimate. Needs Python 3.10+ and numpy only (Pillow for the optional image check).
Run: python tests/test_bgcolour.py [folder_with_native_A_images (optional)]"""
import glob
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from bgcolour import estimate_bg_rgb, int_to_rgb, rgb_to_int  # noqa: E402

res = []


def check(name, ok):
    res.append(bool(ok))
    print(("PASS " if ok else "FAIL ") + name)


def canvas(rgb, hw=(1024, 1024)):
    return np.tile(np.array(rgb, np.uint8), (*hw, 1))


# 1 plain grey background with two figures (saturated hair touching the top band, skin, sweaters)
im = canvas((200, 198, 195))
im[30:1024, 150:450] = (200, 40, 40)      # red hair / sweater reaching into the top band
im[30:1024, 600:900] = (40, 60, 210)      # blue
im[300:400, 250:350] = (250, 220, 200)    # skin (chroma 50 -> excluded)
rgb, frac, fb = estimate_bg_rgb(im)
check("grey background with figures -> background colour, figures ignored", rgb == (200, 198, 195) and not fb)
# 2 white background -> white (v2 behaviour)
check("white background -> pure white", estimate_bg_rgb(canvas((255, 255, 255)))[0] == (255, 255, 255))
# 3 figure covers the whole top band; side bands still give the colour
im = canvas((210, 210, 210)); im[:200, 60:964] = (30, 30, 30)
check("top band covered -> estimated from side bands", estimate_bg_rgb(im)[0] == (210, 210, 210))
# 4 dark or saturated background -> white fallback (flagged)
r = estimate_bg_rgb(canvas((80, 80, 80)))
check("dark background -> white fallback, flagged", r[0] == (255, 255, 255) and r[2])
r = estimate_bg_rgb(canvas((190, 215, 250)))
check("clearly coloured background -> white fallback, flagged", r[0] == (255, 255, 255) and r[2])
# 5 float input (ComfyUI IMAGE) gives the same result as the PNG SaveImage would write
rng = np.random.default_rng(0)
f = np.clip(0.8 + 0.03 * rng.standard_normal((1024, 1024, 3)), 0, 1).astype(np.float32)
png = np.clip(255.0 * f, 0, 255).astype(np.uint8)
check("float IMAGE estimate == estimate from the saved 8-bit PNG", estimate_bg_rgb(f)[0] == estimate_bg_rgb(png)[0])
# 6 colour int round trip in the anchor nodes' 0xRRGGBB order
check("rgb_to_int / int_to_rgb round trip, 0xRRGGBB order",
      rgb_to_int((1, 2, 3)) == 0x010203 and int_to_rgb(0x010203) == (1, 2, 3) and rgb_to_int((255, 255, 255)) == 0xFFFFFF
      and all(int_to_rgb(rgb_to_int(tuple(c))) == tuple(c) for c in rng.integers(0, 256, (200, 3)).tolist()))
# 7 non-square canvas
im = canvas((220, 220, 218), (1216, 832)); im[100:, 200:600] = (200, 30, 30)
check("non-square canvas", estimate_bg_rgb(im)[0] == (220, 220, 218))
# optional: real images (e.g. the original experiment A PNGs) -> light neutral grey, no fallback
if len(sys.argv) > 1:
    from PIL import Image
    files = sorted(glob.glob(os.path.join(sys.argv[1], "*.png")))[:10]
    out = [estimate_bg_rgb(np.asarray(Image.open(p).convert("RGB"))) for p in files]
    for p, (c, fr, fb) in zip(files, out):
        print(f"     {os.path.basename(p)}: RGB {c}, {100 * fr:.0f}% border pixels used{' (fallback)' if fb else ''}")
    check("real images: no fallback, neutral light background estimated",
          bool(files) and all(not fb and min(c) >= 150 and max(c) - min(c) < 25 for c, _, fb in out))
print(f"\n{sum(res)}/{len(res)} passed")
sys.exit(0 if all(res) else 1)
