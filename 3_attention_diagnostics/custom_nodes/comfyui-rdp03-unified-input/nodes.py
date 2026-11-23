"""Infer query inputs, then delegate to the unchanged, installed RDP03Encode.

This adapter does not compute attention, sample images or change conditioning.
The original prompt is also returned for the native-control encoding branch.
"""
import hashlib
from pathlib import Path
import sys

from .prompt_setup import prepare_prompt, PromptSetupError

ADAPTER_VERSION = "1.0.0"
DEFAULT_PROMPT = (
    "2girls, simple background, white background, looking at viewer, "
    "COUPLE(0.10 0.35, 0.20 0.80, 1.00) "
    "((girlA:1.1), red hair, green eyes, brown scarf, blue sweater), "
    "COUPLE(0.65 0.90, 0.20 0.80, 1.00) "
    "((girlB:1.1), blue hair, brown eyes, green scarf, red sweater)"
)


class RDP03UnifiedAutoEncode:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "clip": ("CLIP",),
            "positive_text": ("STRING", {
                "default": DEFAULT_PROMPT,
                "multiline": True,
                "dynamicPrompts": False,
                "tooltip": "Paste the complete two-character prompt, including COUPLE/MASK/AREA syntax when used. No manual mode or query edits.",
            }),
        }}

    RETURN_TYPES = ("CONDITIONING", "RDP03_CONTEXT", "STRING")
    RETURN_NAMES = ("diagnostic_positive", "diagnostic_context", "native_positive_text")
    FUNCTION = "encode"
    CATEGORY = "Regional Attention Pair v0.3"
    DESCRIPTION = "Prepare inputs automatically for the existing RDP03 observer. Original prompt, attention calculation and visualization are unchanged."

    @classmethod
    def VALIDATE_INPUTS(cls, positive_text):
        try:
            prepare_prompt(positive_text)
        except (PromptSetupError, ValueError) as exc:
            return str(exc)
        return True

    def encode(self, clip, positive_text):
        config = prepare_prompt(positive_text)
        # Resolve after custom-node registration; no reliance on load order or
        # module names containing a Windows path or a hyphen.
        import nodes as comfy_nodes
        encoder_class = comfy_nodes.NODE_CLASS_MAPPINGS.get("RDP03Encode")
        if encoder_class is None:
            raise RuntimeError("RDP03Encode is not loaded. Keep the existing comfyui-regional-attention-pair-v03 installed and restart ComfyUI.")
        positive, context = encoder_class().encode(
            clip=clip, text=positive_text,
            global_terms=", ".join(config["global_terms"]),
            x_terms=", ".join(config["x_terms"]),
            y_terms=", ".join(config["y_terms"]),
            mode=config["mode"],
        )
        if context.get("version") != "0.3.0" or context.get("positive_ref") is not positive:
            raise RuntimeError("Unexpected RDP03 encoder contract; use the verified RDP03 0.3.0 implementation.")
        # Metadata only: RDP03Sampler retains this in its normal JSON report.
        original_module = sys.modules[encoder_class.__module__]
        context["unified_input"] = {
            "adapter_version": ADAPTER_VERSION,
            "configuration": config,
            "source_sha256": {
                "adapter_nodes": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                "prompt_setup": hashlib.sha256(Path(__file__).with_name("prompt_setup.py").read_bytes()).hexdigest(),
                "rdp03_nodes": hashlib.sha256(Path(original_module.__file__).read_bytes()).hexdigest(),
            },
            "positive_text_sha256": hashlib.sha256(positive_text.encode("utf-8")).hexdigest(),
            "prompt_rewritten": False,
        }
        return positive, context, positive_text


NODE_CLASS_MAPPINGS = {"RDP03UnifiedAutoEncode": RDP03UnifiedAutoEncode}
NODE_DISPLAY_NAME_MAPPINGS = {"RDP03UnifiedAutoEncode": "RDP03 | Unified prompt input"}
