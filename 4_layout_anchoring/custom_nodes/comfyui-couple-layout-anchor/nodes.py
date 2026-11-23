"""COUPLE Layout Anchor v2.

PC: COUPLE Layout Anchor (v2) -- like v1 'COUPLE Background Anchor', but besides the area outside every COUPLE
region it also anchors thin gutters where two regions' exclusive areas meet, so each character has to form inside
its own region. Overlaps are never anchored. With no touching regions (e.g. C1) the output equals v1 exactly.
PC: COUPLE Layout Release (v2) -- releases the anchor before the second sampler stage (same as v1 release).

Tensor operations mirror ComfyUI v0.8.0 core nodes (EmptyImage, VAEEncode, InvertMask, LatentCompositeMasked,
SetLatentNoiseMask, SolidMask) exactly as in v1.
"""
import logging

import torch
from comfy_extras.nodes_mask import composite

from .couple_regions import UnsupportedCouplePrompt, parse_couple_regions
from .layout import build_free_mask, describe_layout

log = logging.getLogger("comfyui-couple-layout-anchor")
VERSION = "2.0.0"
LATENT_SCALE = 8


class CoupleLayoutAnchorV2:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "latent": ("LATENT",),
            "vae": ("VAE",),
            "text": ("STRING", {"multiline": True, "default": "",
                                "tooltip": "The same positive prompt that goes into PC Schedule Prompt. COUPLE regions are read from it."}),
            "color": ("INT", {"default": 0xFFFFFF, "min": 0, "max": 0xFFFFFF, "step": 1, "display": "color"}),
            "gutter": ("FLOAT", {"default": 0.03, "min": 0.0, "max": 0.2, "step": 0.005,
                                 "tooltip": "Width of the anchored strip where two regions meet, as a fraction of canvas width "
                                            "(height for vertical neighbours). 0 = v1 behaviour."}),
        }}

    RETURN_TYPES = ("LATENT", "MASK")
    RETURN_NAMES = ("latent", "free_mask")
    FUNCTION = "anchor"
    CATEGORY = "promptcontrol/couple_bg_anchor"
    DESCRIPTION = "Anchors the area outside all COUPLE regions plus gutters between touching regions during the first sampler stage."

    def anchor(self, latent, vae, text, color, gutter):
        samples = latent["samples"]
        h, w = samples.shape[-2], samples.shape[-1]
        H, W = h * LATENT_SCALE, w * LATENT_SCALE
        try:
            regions, mask_size = parse_couple_regions(text)
        except UnsupportedCouplePrompt as e:
            raise ValueError(f"[COUPLE Layout Anchor v2] {e}") from e
        if not regions:
            raise ValueError("[COUPLE Layout Anchor v2] No COUPLE regions found in the prompt text.")
        free = torch.from_numpy(build_free_mask(regions, mask_size, (H, W), gutter)).unsqueeze(0)   # (1,H,W) 1=free
        anchored = 1.0 - free
        lines, frac = describe_layout(regions, mask_size, gutter)
        msg = "\n".join(lines)
        log.info("COUPLE Layout Anchor v%s\n%s", VERSION, msg)
        print(f"[COUPLE Layout Anchor v{VERSION}]\n{msg}")
        if frac == 0.0:
            print("[COUPLE Layout Anchor v2] WARNING: nothing to anchor; output equals plain two-stage sampling.")

        r = torch.full([1, H, W, 1], ((color >> 16) & 0xFF) / 0xFF)
        g = torch.full([1, H, W, 1], ((color >> 8) & 0xFF) / 0xFF)
        b = torch.full([1, H, W, 1], ((color) & 0xFF) / 0xFF)
        source = vae.encode(torch.cat((r, g, b), dim=-1))
        output = latent.copy()
        destination = samples.clone()
        output["samples"] = composite(destination, source, 0, 0, anchored, 8, False)
        output["noise_mask"] = free.reshape((-1, 1, free.shape[-2], free.shape[-1]))
        return (output, free)


class CoupleLayoutReleaseV2:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"latent": ("LATENT",)}}

    RETURN_TYPES = ("LATENT",)
    RETURN_NAMES = ("latent",)
    FUNCTION = "release"
    CATEGORY = "promptcontrol/couple_bg_anchor"

    def release(self, latent):
        s = latent.copy()
        h, w = s["samples"].shape[-2], s["samples"].shape[-1]
        ones = torch.full((1, h * LATENT_SCALE, w * LATENT_SCALE), 1.0, dtype=torch.float32, device="cpu")
        s["noise_mask"] = ones.reshape((-1, 1, ones.shape[-2], ones.shape[-1]))
        return (s,)


NODE_CLASS_MAPPINGS = {"CoupleLayoutAnchorV2": CoupleLayoutAnchorV2, "CoupleLayoutReleaseV2": CoupleLayoutReleaseV2}
NODE_DISPLAY_NAME_MAPPINGS = {"CoupleLayoutAnchorV2": "PC: COUPLE Layout Anchor (v2)", "CoupleLayoutReleaseV2": "PC: COUPLE Layout Release (v2)"}
