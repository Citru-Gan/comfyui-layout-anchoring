"""Tests for COUPLE region parsing and the anchor mask. Needs only Python 3.10+ and numpy (no torch, no ComfyUI).

Run:  python tests/test_couple_regions.py [path/to/comfyui-prompt-control]
If the Prompt Control folder is given, the COUPLE split is also compared with the plugin's own parser.
"""
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from couple_regions import UnsupportedCouplePrompt, build_region_mask, parse_couple_regions, split_by_function  # noqa: E402

C1 = ("2girls, simple background, white background, looking at viewer, COUPLE(0.10 0.35, 0.20 0.80, 1.00) "
      "((girlA:1.1), red hair, green eyes, brown scarf, blue sweater), COUPLE(0.65 0.90, 0.20 0.80, 1.00) "
      "((girlB:1.1), blue hair, brown eyes, green scarf, red sweater)")
EXP_A = ("2girls, simple background, white background, standing side by side, looking at viewer, COUPLE(0.00 0.50, 0.00 "
         "1.00, 1.00) ((girlA:1.1), (standing on the left:1.2), red hair, green eyes, brown scarf, blue sweater), COUPLE(0.50 "
         "1.00, 0.00 1.00, 1.00) ((girlB:1.1), (standing on the right:1.2), blue hair, brown eyes, green scarf, red sweater)")
C2 = {r: ("2girls, simple background, white background, looking at viewer, COUPLE(0.00 0.50, 0.00 1.00, 1.00) ((girlA:1.1), "
          f"red hair, green eyes, brown scarf, blue sweater), COUPLE({x0} {x1}, 0.00 1.00, 1.00) ((girlB:1.1), blue "
          "hair, brown eyes, green scarf, red sweater)") for r, (x0, x1) in {"25": ("0.375", "0.875"), "50": ("0.25", "0.75"), "75": ("0.125", "0.625")}.items()}
B3_ILLUSTRATIVE = ("3girls, simple background, white background, standing side by side, looking at viewer, "
                   "COUPLE(0.00 0.333, 0.00 1.00, 1.00) ((girlA:1.1), red hair) COUPLE(0.333 0.667, 0.00 1.00, 1.00) "
                   "((girlB:1.1), blue hair) COUPLE(0.667 1.00, 0.00 1.00, 1.00) ((girlC:1.1), green hair)")

results = []


def check(name, cond):
    results.append((name, bool(cond)))
    print(("PASS " if cond else "FAIL ") + name)


# 1. C1 S001: identical to the validated core-node mask (MaskComposite boxes at 1024 px)
regs, size = parse_couple_regions(C1)
m = build_region_mask(regs, size, (1024, 1024))
ref = np.zeros((1024, 1024), np.float32)
ref[204:818, 102:358] = 1
ref[204:818, 664:920] = 1
check("C1: two regions, mask size 512x512", len(regs) == 2 and size == (512, 512))
check("C1: mask identical to validated workflow mask (pixel for pixel)", np.array_equal(m, ref) and m.dtype == np.float32)
check("C1: anchored area 70.0%", abs((m == 0).mean() - 0.700) < 0.001)

# 2. Experiment A: regions tile the canvas -> nothing to anchor
regs, size = parse_couple_regions(EXP_A)
check("Exp A: union covers whole canvas (anchor has no effect)", build_region_mask(regs, size, (1024, 1024)).min() == 1.0)

# 3. Experiment C2: only the strip right of the union is anchored
for r, (x1, frac) in {"25": (0.875, 0.125), "50": (0.75, 0.25), "75": (0.625, 0.375)}.items():
    regs, size = parse_couple_regions(C2[r])
    mm = build_region_mask(regs, size, (1024, 1024))
    check(f"C2 {r}%: anchored area = right strip {frac:.3f} of canvas", abs((mm == 0).mean() - frac) < 0.003 and mm[:, : int(1024 * x1) - 2].min() == 1)

# 4. three regions with decimal bounds tile the canvas
regs, size = parse_couple_regions(B3_ILLUSTRATIVE)
check("3 regions parsed; tiled canvas -> nothing to anchor", len(regs) == 3 and build_region_mask(regs, size, (1024, 1024)).min() == 1.0)

# 5. syntax variants
regs, _ = parse_couple_regions("base COUPLE MASK(0.1 0.3, 0.2 0.8) a COUPLE(0.6 0.9, 0.2 0.8) b")
check("COUPLE MASK(...) form equals COUPLE(...) form", [r["x"] for r in regs] == [(0.1, 0.3), (0.6, 0.9)])
regs, size = parse_couple_regions("MASK_SIZE(1024, 1024) base COUPLE(0.1 0.3, 0.2 0.8) a COUPLE(0.6 0.9, 0.2 0.8) b")
check("MASK_SIZE() override read", size == (1024, 1024))
regs, _ = parse_couple_regions("base COUPLE(0.1 0.3) a")
check("missing y range defaults to 0-1", regs[0]["y"] == (0.0, 1.0))
regs, _ = parse_couple_regions("base COUPLE a")
check("COUPLE without mask = implicit whole image", regs[0]["full"] and build_region_mask(regs, (512, 512), (64, 64)).min() == 1)
regs, _ = parse_couple_regions('base "COUPLE(0 0.5) quoted" COUPLE(0.6 0.9) b')
check("COUPLE inside quotes is ignored, like the plugin", len(regs) == 1 and regs[0]["x"] == (0.6, 0.9))
regs, _ = parse_couple_regions("base COUPLE(0.1 0.3, 0.2 0.8) a AND other COUPLE(0.6 0.9, 0.2 0.8) b")
check("regions from all AND segments are collected", len(regs) == 2 and [r["segment"] for r in regs] == [0, 1])
regs, _ = parse_couple_regions("base COUPLE(0.1 0.3) a COUPLE(0.6 0.9) b :0")
check("coupled prompt with weight 0 is skipped, like the plugin", len(regs) == 1)
regs, size = parse_couple_regions("base COUPLE(51 179, 102 409) a")
mm = build_region_mask(regs, size, (1024, 1024))
check("pixel coordinates (at mask size) supported", mm[204:818, 102:358].min() == 1 and mm.sum() == 614 * 256)
regs, size = parse_couple_regions(C1)
mm = build_region_mask(regs, size, (1216, 832))
check("non-square canvas: mask has requested shape", mm.shape == (1216, 832))
for bad, why in [("base COUPLE IMASK(0) a", "IMASK"), ("base COUPLE(0 0.5) FEATHER(5 5 5 5) a", "FEATHER"),
                 ("base COUPLE(0 0.5) MASK(0 0.3) a", "two MASKs"), ("base [COUPLE(0 0.5) a:x:0.5]", "schedule"),
                 ("base COUPLE(0 0.5, 0 2) a", "mixed pct/pixel")]:
    try:
        r, s = parse_couple_regions(bad)
        build_region_mask(r, s, (64, 64))
        ok = False
    except UnsupportedCouplePrompt:
        ok = True
    check(f"unsupported syntax rejected clearly ({why})", ok)

# 6. optional parity with the plugin's own COUPLE split
if len(sys.argv) > 1:
    sys.path.insert(0, sys.argv[1])
    try:
        from prompt_control.utils import split_by_function as pc_split  # noqa: E402
        for name, t in [("C1", C1), ("ExpA", EXP_A), ("C2_50", C2["50"]), ("B3", B3_ILLUSTRATIVE)]:
            a = split_by_function(t, "COUPLE", defaults=None, require_args=False)
            b = pc_split(t, "COUPLE", defaults=None, require_args=False)
            check(f"parity with Prompt Control split_by_function: {name}",
                  a[0] == b[0] and [(c, f.args) for c, f in a[1]] == [(c, f.args) for c, f in b[1]])
    except ImportError as e:
        print("parity check skipped:", e)

n_fail = sum(not ok for _, ok in results)
print(f"\n{len(results) - n_fail}/{len(results)} passed")
sys.exit(1 if n_fail else 0)
