"""Tests for the v2 layout anchor map. Needs Python 3.10+ and numpy only.
Run: python tests/test_layout.py [path/to/comfyui-couple-bg-anchor (v1, optional: v1-equivalence check)]"""
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from couple_regions import parse_couple_regions  # noqa: E402
from layout import build_free_mask, layout_maps  # noqa: E402

C1 = ("2girls, simple background, white background, looking at viewer, COUPLE(0.10 0.35, 0.20 0.80, 1.00) ((girlA:1.1), red hair, green eyes, "
      "brown scarf, blue sweater), COUPLE(0.65 0.90, 0.20 0.80, 1.00) ((girlB:1.1), blue hair, brown eyes, green scarf, red sweater)")
A = ("2girls, simple background, white background, standing side by side, looking at viewer, COUPLE(0.00 0.50, 0.00 1.00, 1.00) ((girlA:1.1), "
     "(standing on the left:1.2), red hair, green eyes, brown scarf, blue sweater), COUPLE(0.50 1.00, 0.00 1.00, 1.00) ((girlB:1.1), (standing "
     "on the right:1.2), blue hair, brown eyes, green scarf, red sweater)")
B5 = ("5girls, simple background, white background, standing side by side, looking at viewer, COUPLE(0.00 0.20, 0.00 1.00, 1.00) ((girlA:1.1), "
      "red hair, green eyes, blue sweater), COUPLE(0.20 0.40, 0.00 1.00, 1.00) ((girlB:1.1), blue hair, brown eyes, yellow sweater), COUPLE(0.40 "
      "0.60, 0.00 1.00, 1.00) ((girlC:1.1), green hair, purple eyes, red sweater), COUPLE(0.60 0.80, 0.00 1.00, 1.00) ((girlD:1.1), yellow hair, "
      "blue eyes, purple sweater), COUPLE(0.80 1.00, 0.00 1.00, 1.00) ((girlE:1.1), purple hair, red eyes, green sweater)")
C2_50 = "x COUPLE(0.00 0.50, 0.00 1.00, 1.00) a COUPLE(0.25 0.75, 0.00 1.00, 1.00) b"
VERT = "x COUPLE(0 1, 0 0.5) top COUPLE(0 1, 0.5 1) bottom"
res = []


def check(name, ok):
    res.append(bool(ok))
    print(("PASS " if ok else "FAIL ") + name)


def fm(t, g=0.03, hw=(1024, 1024)):
    r, s = parse_couple_regions(t)
    return build_free_mask(r, s, hw, g)


# C1: no touching regions -> identical to v1 (validated mask)
ref = np.zeros((1024, 1024), np.float32); ref[204:818, 102:358] = 1; ref[204:818, 664:920] = 1
check("C1: v2 free mask identical to validated v1 mask", np.array_equal(fm(C1), ref))
# A: one vertical gutter x in [496, 528) at 1024 (8 mask px each side at 512), full height
m = fm(A)
exp = np.ones((1024, 1024), np.float32); exp[:, 496:528] = 0
check("A: single 32-px gutter centred on x=512, nothing else anchored", np.array_equal(m, exp))
check("A: anchored 3.1% of canvas", abs((m == 0).mean() - 0.03125) < 1e-6)
# B5: 4 gutters, each 32 px, centred on the 4 internal boundaries
m = fm(B5)
cols = np.where(m[0] == 0)[0]
runs = np.split(cols, np.where(np.diff(cols) > 1)[0] + 1)
check("B5: four gutters", len(runs) == 4)
check("B5: each gutter 32 px wide and centred on boundary", all(len(r) == 32 for r in runs) and
      [int((r[0] + r[-1] + 1) / 2) for r in runs] == [204, 408, 614, 818])
check("B5: full height gutters only (no row anchored elsewhere)", np.array_equal(m.min(axis=0), m[0]) and np.array_equal(m.max(axis=0), m[0]))
# C2: overlap is never anchored; only the outside strip
r, s = parse_couple_regions(C2_50)
out, gut, sh = layout_maps(r, s, 0.03)
check("C2 50%: no gutter (exclusive areas do not touch), overlap not anchored", gut.sum() == 0 and not (sh & (out | gut)).any())
check("C2 50%: anchored area = outside strip 25%", abs((fm(C2_50) == 0).mean() - 0.25) < 0.003)
# vertical neighbours -> horizontal gutter
m = fm(VERT)
check("vertical neighbours: horizontal gutter of 32 px at y=512", np.array_equal(np.where(m[:, 0] == 0)[0], np.arange(496, 528)) and m.min(axis=1).sum() == 1024 - 32)
# gutter 0 -> v1 behaviour everywhere
for name, t in [("C1", C1), ("A", A), ("B5", B5), ("C2", C2_50)]:
    r, s = parse_couple_regions(t)
    o, _, _ = layout_maps(r, s, 0.0)
    check(f"gutter=0 -> anchored area equals v1 outside area ({name})", np.array_equal(fm(t, 0.0) == 0, np.repeat(np.repeat(o, 2, 0), 2, 1)))
# optional: bit-equivalence with installed v1 mask builder
if len(sys.argv) > 1:
    sys.path.insert(0, sys.argv[1])
    import importlib.util
    spec = importlib.util.spec_from_file_location("v1regions", os.path.join(sys.argv[1], "couple_regions.py"))
    v1 = importlib.util.module_from_spec(spec); sys.modules["v1regions"] = v1; spec.loader.exec_module(v1)
    for name, t in [("C1", C1), ("A", A), ("B5", B5), ("C2", C2_50)]:
        rr, ss = v1.parse_couple_regions(t)
        check(f"gutter=0 equals v1 build_region_mask exactly ({name})", np.array_equal(fm(t, 0.0), v1.build_region_mask(rr, ss, (1024, 1024))))
print(f"\n{sum(res)}/{len(res)} passed")
sys.exit(0 if all(res) else 1)
