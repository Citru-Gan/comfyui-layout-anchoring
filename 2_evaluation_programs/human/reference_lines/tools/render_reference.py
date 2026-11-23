"""Render one R3 reference copy from an explicitly identified R1 JPEG.

Candidate software only: no model calls, resizing, directory scans or batch jobs.
The exact source JPEG SHA-256 is required. Source and existing output files are
never overwritten. All drawing occurs on decoded RGB pixels; output is PNG.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import re
from pathlib import Path

import numpy as np
from PIL import Image, __version__ as PILLOW_VERSION

PACKAGE = Path(__file__).resolve().parents[1]


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def validate_style(style: dict) -> None:
    """Reject changes the implementation does not actually support."""
    required = {
        "version", "status", "canvas_size", "odd_rgb", "even_rgb",
        "stroke_width_px", "inset_gap_px", "dash_on_px", "dash_off_px",
        "dash_phase", "corner_rule", "draw_order", "antialias",
        "image_labels", "outside_shading",
    }
    if set(style) != required:
        raise ValueError("Style keys must match the supported drawing contract")
    if style["canvas_size"] != [512, 512]:
        raise ValueError("Only the frozen-input size of 512 x 512 is supported")
    if type(style["stroke_width_px"]) is not int or style["stroke_width_px"] != 2:
        raise ValueError("D3 requires a two-pixel stroke")
    if type(style["inset_gap_px"]) is not int or style["inset_gap_px"] != 1:
        raise ValueError("This candidate defines inset as one untouched pixel")
    for key in ("dash_on_px", "dash_off_px"):
        if type(style[key]) is not int or style[key] < 1:
            raise ValueError(f"{key} must be a positive integer")
    for key in ("odd_rgb", "even_rgb"):
        rgb = style[key]
        if not isinstance(rgb, list) or len(rgb) != 3:
            raise ValueError(f"{key} must be an RGB triple")
        if any(type(x) is not int or not 0 <= x <= 255 for x in rgb):
            raise ValueError(f"{key} channels must be integers from 0 to 255")
    if style["odd_rgb"] != [0, 255, 255] or style["even_rgb"] != [255, 0, 255]:
        raise ValueError("Candidate RGB colors are cyan and magenta exactly")
    conventions = {
        "dash_phase": "reset_each_edge_at_smaller_coordinate",
        "corner_rule": "union_of_horizontal_and_vertical_strokes",
        "draw_order": "all_odd_regions_then_all_even_regions",
        "antialias": False, "image_labels": False, "outside_shading": False,
    }
    for key, value in conventions.items():
        if style[key] != value or type(style[key]) is not type(value):
            raise ValueError(f"Unsupported drawing convention: {key}")
    if not isinstance(style["version"], str) or not style["version"].strip():
        raise ValueError("Style version must be recorded")
    if not isinstance(style["status"], str) or not style["status"].strip():
        raise ValueError("Style status must be recorded")


def validate_geometry(task: dict) -> None:
    boxes = task.get("boxes_512_x0_x1_y0_y1")
    targets = task.get("targets")
    if not isinstance(boxes, list) or not boxes:
        raise ValueError("Task must contain explicit region boxes")
    if not isinstance(targets, list) or len(targets) != len(boxes):
        raise ValueError("Region count must match target count")
    if not all(isinstance(t, str) and t for t in targets) or len(set(targets)) != len(targets):
        raise ValueError("Targets must be unique nonempty strings")
    for box in boxes:
        if not isinstance(box, (list, tuple)) or len(box) != 4:
            raise ValueError("Each region must be x0, x1, y0, y1")
        if any(type(v) is not int for v in box):
            raise ValueError("Reference coordinates must be integer pixel boundaries")
        x0, x1, y0, y1 = box
        if not (0 <= x0 < x1 <= 512 and 0 <= y0 < y1 <= 512):
            raise ValueError("Reference boxes must lie inside the 512 canvas")
        if x1-x0 < 6 or y1-y0 < 6:
            raise ValueError("Region is too narrow for the specified inset and stroke")


def outline_mask(box, style: dict, dashed: bool) -> np.ndarray:
    """Exact pixels, without library-dependent rectangle stroke placement.

    For [x0,x1) x [y0,y1), leave the outermost one-pixel row/column
    untouched. Paint the next two rows/columns. Horizontal and vertical
    strokes combine by union at corners. A dash starts at the smaller x
    (horizontal) or y (vertical) coordinate independently on every edge.
    """
    x0, x1, y0, y1 = box
    gap, width = style["inset_gap_px"], style["stroke_width_px"]
    left, right = x0 + gap, x1 - gap  # right is exclusive
    top, bottom = y0 + gap, y1 - gap  # bottom is exclusive
    mask = np.zeros((512, 512), dtype=bool)
    xs = np.arange(left, right)
    ys = np.arange(top, bottom)
    if dashed:
        period = style["dash_on_px"] + style["dash_off_px"]
        xs = xs[(xs-left) % period < style["dash_on_px"]]
        ys = ys[(ys-top) % period < style["dash_on_px"]]
    mask[top:top+width, xs] = True
    mask[bottom-width:bottom, xs] = True
    mask[ys, left:left+width] = True
    mask[ys, right-width:right] = True
    return mask


def render_pixels(image: Image.Image, task: dict, style: dict):
    """Return (RGB PNG-ready image, stroke mask, per-region description)."""
    validate_style(style)
    validate_geometry(task)
    if image.mode != "RGB" or image.size != (512, 512):
        raise ValueError("Input must already be a 512 x 512 RGB evaluation image")
    before = np.asarray(image, dtype=np.uint8)
    after = before.copy()
    coverage = np.zeros((512, 512), dtype=bool)
    boxes = task["boxes_512_x0_x1_y0_y1"]
    order = list(range(0, len(boxes), 2)) + list(range(1, len(boxes), 2))
    regions = []
    for idx in order:
        dashed = bool(idx % 2)
        mask = outline_mask(boxes[idx], style, dashed)
        rgb = style["even_rgb" if dashed else "odd_rgb"]
        after[mask] = rgb
        coverage |= mask
        regions.append({
            "region_number": idx + 1, "target": task["targets"][idx],
            "box_x0_x1_y0_y1": boxes[idx], "line_type": "dashed" if dashed else "solid",
            "rgb": rgb, "stroke_pixels_before_overdraw": int(mask.sum()),
        })
    if not np.array_equal(before[~coverage], after[~coverage]):
        raise AssertionError("Renderer changed pixels outside its stroke mask")
    return Image.fromarray(after), coverage, regions


def render_file(source, output, task_name: str, expected_sha256: str,
                geometry=None, style_path=None, report=None) -> dict:
    """Process exactly one explicit file. All destination writes are exclusive."""
    source, output = Path(source), Path(output)
    geometry = Path(geometry) if geometry else PACKAGE / "geometry.json"
    style_path = Path(style_path) if style_path else PACKAGE / "reference_style.json"
    report = Path(report) if report else output.with_suffix(output.suffix + ".json")
    if output.suffix.lower() != ".png":
        raise ValueError("Reference copies must use a .png output path")
    destinations = [output.resolve(), report.resolve()]
    protected = {source.resolve(), geometry.resolve(), style_path.resolve(), Path(__file__).resolve()}
    if len(set(destinations)) != 2 or any(p in protected for p in destinations):
        raise ValueError("Output/report must be distinct from all source inputs")
    for dest in (output, report):
        if dest.exists():
            raise FileExistsError(f"Refusing to overwrite: {dest}")
        if not dest.parent.is_dir():
            raise ValueError(f"Destination directory must already exist: {dest.parent}")
    if not isinstance(expected_sha256, str) or not re.fullmatch(r"[0-9a-fA-F]{64}", expected_sha256):
        raise ValueError("An explicit 64-character source JPEG SHA-256 is required")
    raw = source.read_bytes()
    actual_sha = sha256(raw)
    if actual_sha != expected_sha256.lower():
        raise ValueError(f"Source JPEG SHA-256 mismatch: {actual_sha}")
    geo_raw, style_raw = geometry.read_bytes(), style_path.read_bytes()
    geo, style = json.loads(geo_raw), json.loads(style_raw)
    if task_name not in geo:
        raise ValueError(f"Unknown geometry task: {task_name}")
    with Image.open(io.BytesIO(raw)) as original:
        if original.format != "JPEG":
            raise ValueError("Source must be the actual R1 JPEG, not a PNG re-encoding")
        if original.getexif().get(274, 1) != 1:
            raise ValueError("Nontrivial EXIF orientation requires input review; no rotation is applied")
        original.load()
        rendered, mask, regions = render_pixels(original, geo[task_name], style)
        input_pixels_sha = sha256(original.tobytes())
        rendered_pixels_sha = sha256(rendered.tobytes())
    buffer = io.BytesIO()
    rendered.save(buffer, format="PNG", optimize=False, compress_level=6)
    png = buffer.getvalue()
    receipt = {
        "renderer_version": "R3-reference-candidate-0.2",
        "style_status": style["status"], "task": task_name,
        "source_jpeg": str(source.resolve()), "source_jpeg_sha256": actual_sha,
        "source_decoded_rgb_sha256": input_pixels_sha,
        "output_png": str(output.resolve()), "output_png_sha256": sha256(png),
        "output_rgb_sha256": rendered_pixels_sha,
        "geometry_sha256": sha256(geo_raw), "style_sha256": sha256(style_raw),
        "renderer_sha256": sha256(Path(__file__).read_bytes()),
        "pillow_version": PILLOW_VERSION, "numpy_version": np.__version__,
        "size": [512, 512], "stroke_pixels": int(mask.sum()),
        "outside_stroke_pixels_unchanged": True, "draw_order": regions,
        "drawing_parameters": style,
        "model_evaluation_executed": False,
    }
    receipt_bytes = (json.dumps(receipt, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    # xb also protects against a destination appearing after the preflight.
    with output.open("xb") as handle:
        handle.write(png)
    with report.open("xb") as handle:
        handle.write(receipt_bytes)
    return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, help="Actual R1 512 RGB JPEG")
    parser.add_argument("--output", required=True, help="New PNG; existing files are rejected")
    parser.add_argument("--task", required=True, help="A, B3, B5, B7, C1, C2_25, C2_50 or C2_75")
    parser.add_argument("--expected-sha256", required=True, help="Archived/approved input JPEG SHA-256")
    parser.add_argument("--geometry", type=Path, default=PACKAGE / "geometry.json")
    parser.add_argument("--style", type=Path, default=PACKAGE / "reference_style.json")
    parser.add_argument("--report", type=Path, help="New JSON receipt; default: output.png.json")
    args = parser.parse_args()
    result = render_file(args.input, args.output, args.task, args.expected_sha256,
                         args.geometry, args.style, args.report)
    print(json.dumps({k: result[k] for k in ("task", "output_png", "output_png_sha256",
                                           "style_status", "outside_stroke_pixels_unchanged")},
                     ensure_ascii=False))


if __name__ == "__main__":
    main()
