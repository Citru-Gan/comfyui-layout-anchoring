"""PC: Background Colour Estimate (v2.1) -- turns a quick preview image into the anchor colour for
PC: COUPLE Layout Anchor (v2). mode 'fixed' passes fixed_color through unchanged (for acceptance tests)."""
import numpy as np
import torch

from .bgcolour import estimate_bg_rgb, int_to_rgb, rgb_to_int

VERSION = "2.1.0"


class BackgroundColourEstimateV21:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "image": ("IMAGE",),
            "mode": (["estimate", "fixed"], {"default": "estimate"}),
            "fixed_color": ("INT", {"default": 0xFFFFFF, "min": 0, "max": 0xFFFFFF, "step": 1, "display": "color"}),
        }}

    RETURN_TYPES = ("INT", "IMAGE")
    RETURN_NAMES = ("color", "swatch")
    FUNCTION = "estimate"
    CATEGORY = "promptcontrol/couple_bg_anchor"
    DESCRIPTION = "Estimates the plain background colour from the border of a preview image (median of bright, low-saturation pixels)."

    def estimate(self, image, mode, fixed_color):
        if mode == "fixed":
            rgb = int_to_rgb(fixed_color)
            info = "fixed"
        else:
            rgb, frac, fallback = estimate_bg_rgb(image[0].detach().cpu().float().numpy())
            info = f"estimated from {100 * frac:.1f}% of border pixels" + (" (too few -> white fallback)" if fallback else "")
        color = rgb_to_int(rgb)
        print(f"[Background Colour Estimate v{VERSION}] {mode}: RGB {rgb} = #{color:06X} ({info})")
        swatch = torch.tensor(np.array(rgb, dtype=np.float32) / 255.0).view(1, 1, 1, 3).expand(1, 64, 64, 3).contiguous()
        return (color, swatch)


NODE_CLASS_MAPPINGS = {"BackgroundColourEstimateV21": BackgroundColourEstimateV21}
NODE_DISPLAY_NAME_MAPPINGS = {"BackgroundColourEstimateV21": "PC: Background Colour Estimate (v2.1)"}
