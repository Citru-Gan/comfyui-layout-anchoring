"""Read COUPLE mask regions from a Prompt Control prompt and build the anchoring mask.

Pure Python + numpy (no torch), so it can be tested outside ComfyUI.

The parsing helpers below (FunctionSpec ... safe_float) are copied verbatim from
comfyui-prompt-control by asagi4 (GPL-3.0), prompt_control/utils.py, and the COUPLE / MASK handling
mirrors prompt_control/prompts.py (encode_prompt, get_mask_size, get_mask, make_mask).
COUPLE semantics are identical between v3.0.0-beta.4 (f9c5da7, used in the paper) and 71f464c.
This file is therefore distributed under GPL-3.0 as well.
"""
from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any

import numpy as np

FunctionArgs = list


# ---------------------------------------------------------------- vendored from prompt_control/utils.py
@dataclass
class FunctionSpec:
    name: str
    args: FunctionArgs
    position: int


def find_closing_paren(text: str, start: int) -> int:
    stack = 1
    for i, char in enumerate(text[start:]):
        if char == ")":
            stack -= 1
        elif char == "(":
            stack += 1
        if stack == 0:
            return start + i
    return -1


def find_function_spans(text: str, func: str, require_args: bool, defaults) -> Iterator[tuple[int, int, str, FunctionArgs]]:
    e = r"\(" if require_args else r"\b"
    rex = re.compile(rf"\b{func}{e}", re.MULTILINE)

    idx = 0
    match = rex.search(text)
    while match:
        start, at_paren = match.span()
        if require_args:
            at_paren = at_paren - 1
        funcname = text[start:at_paren]
        after_first_paren = at_paren + 1
        if text[at_paren:after_first_paren] == "(":
            end = find_closing_paren(text, after_first_paren)
            if end < 0:
                idx += match.end()
                text = text[match.end():]
                match = rex.search(text)
                continue
            args = parse_strings(text[after_first_paren:end], defaults)
            end += 1
        else:
            end = at_paren
            args = defaults or []
        yield idx + start, idx + end, funcname, args
        idx = idx + end
        text = text[end:]
        match = rex.search(text)


def get_function(text: str, func: str, defaults, processor=None, require_args: bool = True):
    spans = [x.span() for x in re.finditer(r'".+?"', text)]
    instances = []
    chunks = []
    current = 0
    skipped = 0
    for start, end, funcname, args in find_function_spans(text, func, require_args, defaults):
        if spans_include(spans, start, end):
            continue
        instances.append(FunctionSpec(funcname, args, start - skipped))
        skipped += end - start
        chunks.append(text[current:start])
        if processor:
            chunks.append(processor(*args))
        current = end
    chunks.append(text[current:])
    text = "".join(chunks)
    return text, instances


def spans_include(spans, s: int, e: int) -> bool:
    return any((s > a and e < b) for a, b in spans)


def split_quotable(text: str, regexp: str) -> Iterator[str]:
    start_from = 0
    spans = [x.span() for x in re.finditer(r'".+?"', text)]
    for x in re.finditer(regexp, text):
        s, e = x.span()
        if not spans_include(spans, s, e):
            yield text[start_from:s].strip()
            start_from = e
    yield text[start_from:].strip()


def split_by_function(text: str, func: str, defaults=None, require_args: bool = True):
    text, functions = get_function(text, func, defaults, require_args=require_args)
    chunks = []
    prev = 0
    for f in functions:
        chunks.append(text[prev:f.position])
        prev = f.position
    chunks.append(text[prev:])
    r = []
    for i, f in enumerate(functions):
        r.append((chunks[i + 1], f))
    return chunks[0], r


def parse_args(strings, arg_spec, strip: bool = True):
    args = [s[1] for s in arg_spec]
    for i, spec in list(enumerate(arg_spec))[: len(strings)]:
        try:
            if strip:
                strings[i] = strings[i].strip()
            f = spec[0]
            args[i] = f(strings[i])
        except ValueError:
            pass
    return args


def parse_floats(string: str, defaults, split_re: str = ","):
    spec = [(float, d) for d in defaults]
    return parse_args(re.split(split_re, string.strip()), spec)


def parse_strings(string: str, defaults, split_re: str = r"(?<!\\),", replace=(r"\,", ",")):
    if defaults is None:
        return [string]
    spec = [(str, d) for d in defaults]
    splits = re.split(split_re, string)
    if replace:
        f, t = replace
        splits = [s.replace(f, t) for s in splits]
    return parse_args(splits, spec, strip=False)


def safe_float(f: Any, default: float) -> float:
    if f is None:
        return default
    try:
        return round(float(f), 2)
    except ValueError:
        return default


# ---------------------------------------------------------------- COUPLE region extraction
class UnsupportedCouplePrompt(ValueError):
    pass


_WEIGHT_RE = re.compile(r":(-?\d\.?\d*)(![A-Za-z]+)?$")


def _trailing_weight(chunk: str):
    m = _WEIGHT_RE.search(chunk.strip())
    return float(m[1]) if m else None


def parse_couple_regions(text: str, default_mask_size=(512, 512)):
    """Return (regions, mask_size). Each region: dict(x=(x1,x2), y=(y1,y2), value, full, segment, args).

    Mirrors encode_prompt(): MASK_SIZE() is read once from the whole prompt, the prompt is split by AND,
    each segment is split by COUPLE, and COUPLE(args) is expanded to MASK(args) + chunk.
    """
    if re.search(r"\[[^\]]*\bCOUPLE\b", text):
        raise UnsupportedCouplePrompt("COUPLE inside a [..] prompt schedule is not supported by the anchor node.")
    text, sizes = get_function(text, "MASK_SIZE", ["512", "512"])
    try:
        mask_size = (int(sizes[0].args[0]), int(sizes[0].args[1])) if sizes else tuple(default_mask_size)
    except ValueError as e:
        raise UnsupportedCouplePrompt(f"MASK_SIZE() must be written as MASK_SIZE(width, height): {e}") from e
    regions = []
    for seg_i, seg in enumerate(split_quotable(text, r"\bAND\b")):
        base, couples = split_by_function(seg, "COUPLE", defaults=None, require_args=False)
        if couples and _trailing_weight(base.replace("FILL()", "")) == 0:
            raise UnsupportedCouplePrompt("A base prompt with weight 0 (':0') is not supported by the anchor node.")
        for chunk, f in couples:
            p = (f"MASK({f.args[0]})" if f.args else "") + chunk
            rest, masks = get_function(p, "MASK", ["0 1", "0 1", "1", "multiply"])
            rest, imasks = get_function(rest, "IMASK", ["0", "1", "multiply"])
            rest, feathers = get_function(rest, "FEATHER", ["0 0 0 0"])
            rest, maskw = get_function(rest, "MASKW", ["1.0"])
            if imasks or feathers:
                raise UnsupportedCouplePrompt("IMASK() / FEATHER() inside COUPLE is not supported by the anchor node.")
            if len(masks) > 1:
                raise UnsupportedCouplePrompt("More than one MASK() in one COUPLE prompt is not supported by the anchor node.")
            w = _trailing_weight(rest)
            if w == 0:
                continue  # Prompt Control skips prompts whose weight is 0
            total = safe_float(maskw[0].args[0], 1.0) if maskw else 1.0
            if not masks:  # Prompt Control applies an implicit MASK() = whole image
                regions.append(dict(x=(0.0, 1.0), y=(0.0, 1.0), value=total, full=True, segment=seg_i, args="(implicit)"))
                continue
            a = masks[0].args
            if "[" in a[0] or "[" in a[1]:
                raise UnsupportedCouplePrompt("Scheduled COUPLE coordinates are not supported by the anchor node.")
            x1, x2 = parse_floats(a[0], [0.0, 1.0], split_re=r"\s+")
            y1, y2 = parse_floats(a[1], [0.0, 1.0], split_re=r"\s+")
            regions.append(dict(x=(x1, x2), y=(y1, y2), value=safe_float(a[2], 1.0) * total, full=False, segment=seg_i,
                                args=f"{a[0]}, {a[1]}, {a[2]}"))
    return regions, mask_size


def _region_pixels(r, size):
    """Same pixel rounding as prompt_control make_mask()."""
    x1, x2 = r["x"]
    y1, y2 = r["y"]
    w, h = size
    is_pct = lambda f: 0.0 <= f <= 1.0
    is_pixel = lambda f: f == 0 or f > 1
    if all(is_pct(v) for v in (x1, x2, y1, y2)):
        return (int(w * x1), int(w * x2)), (int(h * y1), int(h * y2))
    if all(is_pixel(v) for v in (x1, x2, y1, y2)):
        return (int(x1), int(x2)), (int(y1), int(y2))
    raise UnsupportedCouplePrompt(f"COUPLE/MASK coordinates {x1} {x2}, {y1} {y2} mix percentages and pixels.")


def build_region_mask(regions, mask_size, out_hw) -> np.ndarray:
    """Binary union of all COUPLE regions (value > 0) at the plugin's mask size, nearest-resized to out_hw.
    Returns float32 array (H, W) with values exactly 0.0 / 1.0."""
    w, h = mask_size
    m = np.zeros((h, w), dtype=np.float32)
    for r in regions:
        if r["value"] <= 0:
            continue
        (xa, xb), (ya, yb) = _region_pixels(r, mask_size)
        m[ya:yb, xa:xb] = 1.0
    H, W = out_hw
    iy = (np.arange(H) * h) // H
    ix = (np.arange(W) * w) // W
    return np.ascontiguousarray(m[iy][:, ix])


def describe(regions, mask_size, region_mask) -> str:
    parts = [f"{len(regions)} COUPLE region(s), mask size {mask_size[0]}x{mask_size[1]}"]
    for i, r in enumerate(regions):
        parts.append(f"  #{i + 1} segment {r['segment']}: x {r['x'][0]:g}-{r['x'][1]:g}, y {r['y'][0]:g}-{r['y'][1]:g}, value {r['value']:g}"
                     + (" (implicit whole image)" if r["full"] else ""))
    parts.append(f"  anchored (outside) area: {100.0 * float((region_mask == 0).mean()):.1f}% of canvas")
    return "\n".join(parts)
