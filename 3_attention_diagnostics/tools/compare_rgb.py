"""Compare two locally generated images, read-only; exit 0 equal, 1 different."""
from __future__ import annotations

import argparse
import hashlib
import json

import numpy as np
from PIL import Image


def compare(first, second):
    with Image.open(first) as image:
        a = np.asarray(image.convert("RGB"))
    with Image.open(second) as image:
        b = np.asarray(image.convert("RGB"))
    result = {"first_shape": list(a.shape), "second_shape": list(b.shape),
              "first_rgb_sha256": hashlib.sha256(a.tobytes()).hexdigest(),
              "second_rgb_sha256": hashlib.sha256(b.tobytes()).hexdigest(),
              "pixel_exact": False}
    if a.shape == b.shape:
        delta = np.abs(a.astype(np.int16) - b.astype(np.int16))
        result.update(pixel_exact=bool(np.array_equal(a, b)),
                      different_pixels=int(np.any(delta != 0, axis=2).sum()),
                      max_channel_absolute_difference=int(delta.max()),
                      mean_channel_absolute_difference=float(delta.mean()))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("original")
    parser.add_argument("control")
    args = parser.parse_args()
    result = compare(args.original, args.control)
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result["pixel_exact"] else 1)
