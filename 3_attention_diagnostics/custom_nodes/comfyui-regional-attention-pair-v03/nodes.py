"""Independent Baseline/COUPLE/MASK/AREA observer, per cloned ModelPatcher.

No upstream edits, no global monkeypatch, no network requests or dependencies
installed. Normal ComfyUI optimized_attention supplies the generation output;
FP32 QK probabilities are observed separately for visualization.
"""

import copy
import hashlib
import importlib
import json
import logging
from pathlib import Path
import re
import sys
import uuid

import numpy as np
from PIL import Image, ImageDraw, ImageFont
import torch
import torch.nn.functional as F

from .core import (BRANCHES, VERSION, CapturingCLIP, StepAccumulator, branch_rows,
                   observe_phrases, phrase_indices, require_simple_prompt,
                   require_baseline_prompt, token_digest, require_regional_prompt,
                   uuid_branch_rows, resolve_actual_area, map_local_to_canvas)

log = logging.getLogger("regional-attention-pair-v03")


def _pc_base_module():
    # Resolve the installed plugin after ComfyUI loads custom nodes. Its root
    # module name may contain a hyphen or be assigned by a custom-node loader.
    candidates = [mod for name, mod in list(sys.modules.items())
                  if name.endswith(".prompt_control.nodes_base") and mod is not None
                  and hasattr(mod, "PCTextEncodeWithRange")]
    if len(candidates) != 1:
        raise RuntimeError("RDPair needs one loaded ComfyUI Prompt Control installation with PCTextEncodeWithRange. Restart ComfyUI after installing.")
    return candidates[0]


def _source_evidence(module):
    file = Path(module.__file__).resolve()
    return {"file": str(file), "sha256": hashlib.sha256(file.read_bytes()).hexdigest()}


def _split_terms(value):
    terms = [t.strip() for t in re.split(r"[,\n]", value) if t.strip()]
    if not terms or len(terms) != len(set(terms)) or len(terms) > 16:
        raise ValueError("Each branch needs 1-16 distinct comma-separated phrases.")
    return terms


def _actual_queries(clip, tokens, embedded, groups, branch_name):
    """Resolve every phrase against the actual encoding, including both SDXL tokenizers."""
    length = int(embedded.shape[1])
    if embedded.shape[0] != 1 or length % 77 or any(
            len(tokens.get(te, [])) * 77 != length or any(len(c) != 77 for c in tokens[te]) for te in ("l", "g")):
        raise ValueError("Expected aligned actual CLIP-L/G chunks and one image batch.")
    end_id = clip.cond_stage_model.clip_l.special_tokens["end"]
    actual = {te: [int(t[0]) for chunk in tokens[te] for t in chunk] for te in ("l", "g")}
    selected = []
    seen = set()
    for group, terms in groups.items():
        for term in terms:
            if term in seen:
                raise ValueError("A phrase must have exactly one display group within its real branch.")
            seen.add(term)
            query = clip.tokenize(term)
            indices_by_te = {}
            for te in ("l", "g"):
                if len(query.get(te, [])) != 1:
                    raise ValueError(f"Query too long or missing tokenizer: {term} / {te}")
                query_ids = [int(t[0]) for t in query[te][0]][1:]
                if end_id in query_ids:
                    query_ids = query_ids[:query_ids.index(end_id)]
                try:
                    indices_by_te[te] = phrase_indices(actual[te], query_ids, end_id)
                except ValueError as exc:
                    raise ValueError(f"{branch_name} / {term} / {te}: {exc}") from exc
            if indices_by_te["l"] != indices_by_te["g"]:
                raise ValueError(f"CLIP-L/G phrase positions differ for {term}; refusing ambiguous SDXL maps.")
            selected.append({"phrase": term, "token_indices": indices_by_te["l"], "display_group": group})
    return selected


class RDPairEncodeBaseline:
    @classmethod
    def INPUT_TYPES(cls):
        return RDPairEncodeCouple.INPUT_TYPES()

    RETURN_TYPES = ("CONDITIONING", "RDP02_CONTEXT")
    RETURN_NAMES = ("conditioning", "context")
    FUNCTION = "encode"
    CATEGORY = "Regional Attention Pair v0.2"

    def encode(self, clip, text, global_terms, x_terms, y_terms):
        require_baseline_prompt(text)
        pc = _pc_base_module()
        parser = importlib.import_module(pc.__package__ + ".parser")
        schedules = list(parser.parse_prompt_schedules(text, filters="", start=0.0, end=1.0, num_steps=0))
        if len(schedules) != 1 or schedules[0][0] != 1.0 or schedules[0][1].get("loras"):
            raise ValueError("Baseline needs one full-range static prompt without LoRAs.")
        encoded_text = schedules[0][1]["prompt"]
        require_baseline_prompt(encoded_text)
        proxy = CapturingCLIP(clip)
        positive = pc.PCTextEncodeWithRange.execute(proxy, encoded_text, 0.0, 1.0)[0]
        if len(positive) != 1 or len(proxy.records) != 1:
            raise ValueError("Baseline must have exactly one conditioning and one actual encoding record.")
        meta = positive[0][1]
        if meta.get("hooks") or any(meta.get(k) is not None for k in ("mask", "area", "control", "gligen")):
            raise ValueError("Baseline must not contain regional masks or conditioning hooks.")
        record = proxy.records[0]
        if len(record["result"]) != 1 or record["result"][0][0] is not positive[0][0]:
            raise ValueError("Could not match Baseline token record to the actual conditioning by tensor identity.")
        groups = dict(zip(BRANCHES, map(_split_terms, (global_terms, x_terms, y_terms))))
        selected = _actual_queries(clip, record["tokens"], positive[0][0], groups, "BASELINE")
        context = {
            "version": VERSION, "mode": "BASELINE", "positive_ref": positive,
            "text": text, "encoded_text": encoded_text,
            "branches": [{"name": "BASELINE", "queries": selected, "tokens": record["tokens"],
                          "token_sha256": token_digest(record["tokens"])}],
            "group_semantics": "GLOBAL/X/Y are phrase labels in ONE full positive context, not regional branches or detected characters",
            "evidence": {"pc_encoder": _source_evidence(pc),
                         "pc_prompts": _source_evidence(sys.modules[pc.__package__ + ".prompts"])},
        }
        log.info("RDPair: verified one Baseline context and %s phrase positions.", len(selected))
        return positive, context


class RDPairEncodeCouple:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "clip": ("CLIP",),
            "text": ("STRING", {"multiline": True, "dynamicPrompts": False}),
            "global_terms": ("STRING", {"default": "white background", "multiline": True}),
            "x_terms": ("STRING", {"default": "red hair, green eyes, brown scarf, blue sweater", "multiline": True}),
            "y_terms": ("STRING", {"default": "blue hair, brown eyes, green scarf, red sweater", "multiline": True}),
        }}

    RETURN_TYPES = ("CONDITIONING", "RDP02_CONTEXT")
    RETURN_NAMES = ("conditioning", "context")
    FUNCTION = "encode"
    CATEGORY = "Regional Attention Pair v0.2"

    def encode(self, clip, text, global_terms, x_terms, y_terms):
        require_simple_prompt(text)
        pc = _pc_base_module()
        parser = importlib.import_module(pc.__package__ + ".parser")
        schedules = list(parser.parse_prompt_schedules(text, filters="", start=0.0, end=1.0, num_steps=0))
        if len(schedules) != 1 or schedules[0][0] != 1.0 or schedules[0][1].get("loras"):
            raise ValueError("Only one full-range static prompt, without scheduled LoRAs, is supported.")
        encoded_text = schedules[0][1]["prompt"]
        require_simple_prompt(encoded_text)
        proxy = CapturingCLIP(clip)
        # Exactly the installed encoder path: defaults, masks and expansion are
        # not reimplemented here. The proxy records its actual token arguments.
        output = pc.PCTextEncodeWithRange.execute(proxy, encoded_text, 0.0, 1.0)
        positive = output[0]
        if len(positive) != 1 or positive[0][0].shape[0] != 1:
            raise ValueError("Only one static positive conditioning/image batch is supported.")
        hook_group = positive[0][1].get("hooks")
        hooks = list(getattr(hook_group, "hooks", []))
        if len(hooks) != 1 or type(hooks[0]).__name__ != "AttentionCoupleHook":
            raise ValueError("Expected exactly one native Prompt Control AttentionCoupleHook; no additional conditioning hooks.")
        hook = hooks[0]
        if hook.num_conds != 3 or len(hook.conds) != 3 or len(proxy.records) != 3:
            raise ValueError("Expected global + X + Y encoding records, with no scheduling/averaging/concatenation.")
        if any(key in positive[0][1] for key in ("area", "control", "gligen")):
            raise ValueError("AREA, ControlNet and GLIGEN are outside this compatibility test.")
        terms = dict(zip(BRANCHES, map(_split_terms, (global_terms, x_terms, y_terms))))
        branches = []
        used = set()
        for name, embedded in zip(BRANCHES, hook.conds):
            matches = [(i, record) for i, record in enumerate(proxy.records)
                       if len(record["result"]) == 1 and record["result"][0][0] is embedded]
            if len(matches) != 1 or matches[0][0] in used:
                raise ValueError("Could not identify actual encoder tokens for a COUPLE branch by tensor identity.")
            index, record = matches[0]
            used.add(index)
            tokens = record["tokens"]
            selected = _actual_queries(clip, tokens, embedded, {name: terms[name]}, name)
            branches.append({"name": name, "queries": selected,
                             "tokens": tokens, "token_sha256": token_digest(tokens)})
        pc_prompts = sys.modules[pc.__package__ + ".prompts"]
        couple_module = sys.modules[hook.__class__.__module__]
        context = {
            "version": VERSION, "mode": "COUPLE", "positive_ref": positive, "text": text, "encoded_text": encoded_text,
            "branches": branches,
            "evidence": {"pc_encoder": _source_evidence(pc),
                         "pc_prompts": _source_evidence(pc_prompts),
                         "pc_couple": _source_evidence(couple_module)},
            "mask_shape": list(hook.mask.shape),
            "mask_sha256": hashlib.sha256(hook.mask.detach().float().cpu().numpy().tobytes()).hexdigest(),
            "base_strength": float(hook.base_strength),
            "regional_strengths": [float(x) for x in hook.strengths],
        }
        log.info("RDPair: verified GLOBAL/X/Y actual tokens against native PC conditioning.")
        return positive, context


class RDPairEncode:
    """Use native PC encoding; add metadata only, never modify tensors/masks."""
    @classmethod
    def INPUT_TYPES(cls):
        required = {"mode": (["BASELINE", "COUPLE", "MASK", "AREA"],),
                    **RDPairEncodeCouple.INPUT_TYPES()["required"]}
        return {"required": required}

    RETURN_TYPES = ("CONDITIONING", "RDP03_CONTEXT")
    RETURN_NAMES = ("conditioning", "context")
    FUNCTION = "encode"
    CATEGORY = "Regional Attention Pair v0.3"

    def encode(self, clip, text, global_terms, x_terms, y_terms, mode):
        if mode == "BASELINE":
            return RDPairEncodeBaseline().encode(clip, text, global_terms, x_terms, y_terms)
        if mode == "COUPLE":
            return RDPairEncodeCouple().encode(clip, text, global_terms, x_terms, y_terms)
        require_regional_prompt(text, mode)
        pc = _pc_base_module()
        parser = importlib.import_module(pc.__package__ + ".parser")
        schedules = list(parser.parse_prompt_schedules(text, filters="", start=0.0, end=1.0, num_steps=0))
        if len(schedules) != 1 or schedules[0][0] != 1.0 or schedules[0][1].get("loras"):
            raise ValueError("Only static prompts without LoRAs are supported.")
        encoded_text = schedules[0][1]["prompt"]
        require_regional_prompt(encoded_text, mode)
        proxy = CapturingCLIP(clip)
        native = pc.PCTextEncodeWithRange.execute(proxy, encoded_text, 0.0, 1.0)[0]
        if len(native) != 3 or len(proxy.records) != 3:
            raise ValueError("Expected exactly GLOBAL + X + Y native conditioning records.")
        terms = dict(zip(BRANCHES, map(_split_terms, (global_terms, x_terms, y_terms))))
        positive, branches, used = [], [], set()
        for name, (embedded, meta) in zip(BRANCHES, native):
            if meta.get("hooks") or any(meta.get(k) is not None for k in ("control", "gligen")):
                raise ValueError("Extra conditioning hooks/control inputs are unsupported.")
            if name == "GLOBAL":
                if any(meta.get(k) is not None for k in ("mask", "area")):
                    raise ValueError("GLOBAL must remain the original full-canvas conditioning.")
            elif mode == "MASK":
                if meta.get("mask") is None or meta.get("area") is not None or meta.get("set_area_to_bounds"):
                    raise ValueError("MASK must predict over the full canvas, without input cropping.")
            elif meta.get("area") is None or meta.get("mask") is not None:
                raise ValueError("AREA must use native crop metadata without additional masks.")
            matches = [(i, r) for i, r in enumerate(proxy.records)
                       if len(r["result"]) == 1 and r["result"][0][0] is embedded]
            if len(matches) != 1 or matches[0][0] in used:
                raise ValueError("Actual conditioning-to-token identity is ambiguous.")
            index, record = matches[0]
            used.add(index)
            tokens = record["tokens"]
            branch = {"name": name, "queries": _actual_queries(clip, tokens, embedded, {name: terms[name]}, name),
                      "tokens": tokens, "token_sha256": token_digest(tokens),
                      "requested_area": meta.get("area"), "strength": float(meta.get("strength", 1.0))}
            if meta.get("mask") is not None:
                mask = meta["mask"].detach().float().cpu()
                branch.update(mask_shape=list(mask.shape),
                              mask_sha256=hashlib.sha256(mask.numpy().tobytes()).hexdigest(),
                              mask_strength=float(meta.get("mask_strength", 1.0)))
            branches.append(branch)
            # This marker survives Comfy's conditioning conversion. UUIDs do not,
            # so UUID registration happens inside the sampling callback below.
            positive.append([embedded, {**meta, "rdp03_branch": name}])
        context = {"version": VERSION, "mode": mode, "positive_ref": positive,
                   "text": text, "encoded_text": encoded_text, "branches": branches,
                   "evidence": {"pc_encoder": _source_evidence(pc),
                                "pc_prompts": _source_evidence(sys.modules[pc.__package__ + ".prompts"])}}
        return positive, context


def _locate_blocks(unet):
    tags = []
    for name, blocks in (("input", unet.input_blocks), ("middle", [unet.middle_block]),
                         ("output", unet.output_blocks)):
        for index, block in enumerate(blocks):
            for module in block.modules():
                if module.__class__.__name__ == "SpatialTransformer":
                    for ti, transformer in enumerate(module.transformer_blocks):
                        if transformer.attn2 is not None:
                            tags.append((name, index, ti))
    if not tags or len(tags) != len(set(tags)):
        raise ValueError("Unsupported UNet cross-attention block layout.")
    return tags


class _Observer:
    def __init__(self, context, blocks, query_chunk, attention_fn):
        self.mode = context["mode"]
        self.queries = {b["name"]: [q["token_indices"] for q in b["queries"]] for b in context["branches"]}
        self.acc = StepAccumulator(blocks, {k: len(v) for k, v in self.queries.items()})
        self.query_chunk = query_chunk
        self.attention_fn = attention_fn
        self.layouts = set()
        self.uuid_registry = {}
        self.geometry = {}
        self.repeat_factors = set()
        self.token_lengths = {b["name"]: len(b["tokens"]["l"]) * 77 for b in context["branches"]}

    def register_conditions(self, args):
        """Observe resolved native conditions; keep native batching and predictions."""
        import comfy.samplers
        self.uuid_registry.clear()
        seen = set()
        height, width = map(int, args["input"].shape[-2:])
        for cond in args["conds"][0]:
            branch = cond.get("rdp03_branch")
            if branch not in self.queries or branch in seen:
                raise ValueError("Missing/duplicate positive region marker after native preparation.")
            seen.add(branch)
            self.uuid_registry[cond["uuid"]] = branch
            actual = resolve_actual_area(cond.get("area"), height, width)
            geometry = {"latent_canvas": [height, width], "actual_area_hw_yx": list(actual),
                        "pixel_area_hw_yx": [v * 8 for v in actual],
                        "spatial_scope": "local-crop" if actual != (height, width, 0, 0) else "full-canvas"}
            if branch in self.geometry and self.geometry[branch] != geometry:
                raise ValueError("Region geometry changed during static-prompt sampling.")
            self.geometry[branch] = geometry
        if seen != set(self.queries):
            raise ValueError("Prepared positive conditions do not cover all expected branches.")
        return comfy.samplers.calc_cond_batch(args["model"], args["conds"], args["input"],
                                             args["sigma"], args["model_options"])

    def patch(self, block):
        @torch.no_grad()
        def observed(q, k, v, extra_options, mask=None):
            if mask is not None:
                raise ValueError("Additional attention-logit masks are unsupported in this initial observer.")
            # Preserve the original attention backend for the actual sample.
            out = self.attention_fn(q, k, v, extra_options["n_heads"],
                                    attn_precision=extra_options.get("attn_precision"),
                                    transformer_options=extra_options)
            original = extra_options.get("cond_or_uncond", [])
            expanded = extra_options.get("cond_or_uncond_hook_couple")
            if self.mode in ("MASK", "AREA"):
                if expanded:
                    raise ValueError("Unexpected COUPLE expansion in MASK/AREA.")
                names = uuid_branch_rows(original, extra_options.get("uuids", []), q.shape[0], self.uuid_registry)
            else:
                names = branch_rows(original, expanded, q.shape[0], mode=self.mode)
            self.layouts.add((tuple(original), tuple(expanded or []), tuple(names)))
            if any(name is not None for name in names):
                shape = extra_options.get("activations_shape")
                if shape is None or len(shape) < 4:
                    raise ValueError("Missing actual attention spatial dimensions; refusing to guess a grid.")
                height, width = map(int, shape[-2:])
                for row, name in enumerate(names):
                    if name is None:
                        continue
                    actual_length = self.token_lengths[name]
                    if k.shape[1] % actual_length:
                        raise ValueError("Attention key length cannot be mapped to the actual token stream.")
                    repeats = k.shape[1] // actual_length
                    for offset in range(actual_length, k.shape[1], actual_length):
                        if not torch.equal(k[row, :actual_length], k[row, offset:offset + actual_length]):
                            raise ValueError("Padded key stream is not an exact repetition of the actual branch.")
                    self.repeat_factors.add((name, actual_length, int(k.shape[1]), repeats))
                    # Comfy/COUPLE may repeat shorter streams to a common length.
                    indices = [[i + offset for offset in range(0, k.shape[1], actual_length) for i in ids]
                               for ids in self.queries[name]]
                    if self.mode in ("MASK", "AREA"):
                        crop_h, crop_w = self.geometry[name]["actual_area_hw_yx"][:2]
                        if crop_h * width != crop_w * height:
                            raise ValueError("Attention grid aspect ratio differs from the recorded input crop.")
                    maps = observe_phrases(q[row], k[row], extra_options["n_heads"],
                                           indices, height, width, self.query_chunk)
                    # Sum probability mass over exact padding copies, then mean
                    # the ORIGINAL phrase pieces. Otherwise runtime CFG batching
                    # changes map magnitude by the stream repetition factor.
                    maps *= repeats
                    self.acc.add(name, block, (height, width), maps)
            return out
        return observed


class RDPairSampler:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "model": ("MODEL",), "positive": ("CONDITIONING",), "negative": ("CONDITIONING",),
            "latent_image": ("LATENT",), "context": ("RDP03_CONTEXT",),
            "seed": ("INT", {"default": 50960261244645, "min": 0, "max": 0xffffffffffffffff, "control_after_generate": True}),
            "steps": ("INT", {"default": 30, "min": 1, "max": 200}),
            "cfg": ("FLOAT", {"default": 5.0, "min": 1.01, "max": 30.0, "step": 0.1}),
            "sampler_name": (["euler"],), "scheduler": (["simple"],),
            "denoise": ("FLOAT", {"default": 1.0, "min": 1.0, "max": 1.0}),
            "query_chunk": ("INT", {"default": 256, "min": 64, "max": 1024, "step": 64}),
        }}

    RETURN_TYPES = ("LATENT", "RDP03_HEATMAPS")
    RETURN_NAMES = ("latent", "regional_heatmaps")
    FUNCTION = "sample"
    CATEGORY = "Regional Attention Pair v0.3"

    def sample(self, model, positive, negative, latent_image, context, seed, steps, cfg,
               sampler_name, scheduler, denoise, query_chunk):
        import comfy.model_base
        import comfy.sample
        import comfy.utils
        import comfy.ldm.modules.attention as attention
        import latent_preview

        if not isinstance(model.model, comfy.model_base.SDXL):
            raise ValueError("RDPair v0.3 supports SDXL base-derived models only (not Flux/SD3/refiners).")
        if sampler_name != "euler" or scheduler != "simple" or denoise != 1.0 or cfg <= 1.0:
            raise ValueError("Use Euler / simple / denoise=1 / CFG>1 for this validation release.")
        if context.get("version") != VERSION or positive is not context.get("positive_ref"):
            raise ValueError("Connect conditioning and context from the SAME v0.3 encoder node.")
        if context.get("mode") not in ("BASELINE", "COUPLE", "MASK", "AREA"):
            raise ValueError("Unknown observation mode.")
        if latent_image["samples"].shape[0] != 1 or "noise_mask" in latent_image:
            raise ValueError("Only batch_size=1 full-image generation, without inpainting masks, is supported.")
        if len(negative) != 1:
            raise ValueError("Use one ordinary negative conditioning without hooks or regional controls.")
        negative_meta = negative[0][1]
        if negative_meta.get("hooks") or any(negative_meta.get(key) is not None for key in ("area", "mask", "control", "gligen")):
            raise ValueError("Use one ordinary negative conditioning without hooks or regional controls.")
        if model.model_options.get("ppm_negpip"):
            raise ValueError("NegPiP is outside the v0.2 compatibility scope.")
        transform = model.model_options.get("transformer_options", {})
        if transform.get("optimized_attention_override") or transform.get("wrappers") or any(
                model.model_options.get(key) for key in (
                    "model_function_wrapper", "sampler_cfg_function", "sampler_pre_cfg_function",
                    "sampler_post_cfg_function", "sampler_calc_cond_batch_function", "wrappers")) or any(
                bool(group) for group in getattr(model, "wrappers", {}).values()):
            raise ValueError("Additional attention/model/sampling wrappers are unsupported. Connect a fresh checkpoint model directly.")
        if any(value is not None for value in transform.get("patches_replace", {}).get("attn2", {}).values()):
            raise ValueError("Model already has an attn2 replacement. Use a fresh checkpoint model, without original KSamplerDAAM or IP-Adapter.")
        if any(transform.get("patches", {}).get(name) for name in ("attn2_patch", "attn2_output_patch")):
            raise ValueError("Additional model-level attention patches are unsupported; native PC conditioning hooks are handled separately.")
        blocks = _locate_blocks(model.model.diffusion_model)
        observer = _Observer(context, blocks, query_chunk, attention.optimized_attention)
        working = model.clone()
        saved_options = working.model_options
        # A separate top-level dict is needed because set_model_patch_replace
        # assigns transformer_options on its input dict.
        working.model_options = dict(saved_options)
        preview = latent_preview.prepare_callback(working, steps)

        def callback(step, x0, x, total_steps):
            observer.acc.finish_step(step)
            if preview is not None:
                preview(step, x0, x, total_steps)

        try:
            for tag in blocks:
                working.set_model_patch_replace(observer.patch(tag), "attn2", *tag)
            if context["mode"] in ("MASK", "AREA"):
                working.set_model_sampler_calc_cond_batch_function(observer.register_conditions)
            latent = comfy.sample.fix_empty_latent_channels(working, latent_image["samples"])
            noise = comfy.sample.prepare_noise(latent, seed, latent_image.get("batch_index"))
            samples = comfy.sample.sample(working, noise, steps, cfg, sampler_name, scheduler,
                                          positive, negative, latent, denoise=denoise,
                                          noise_mask=None, callback=callback,
                                          disable_pbar=not comfy.utils.PROGRESS_BAR_ENABLED, seed=seed)
            maps = observer.acc.finalize(steps)
        finally:
            # Even on a sampling/capture exception, remove only this clone's
            # observer references. No source model options or upstream files change.
            working.model_options = saved_options
            observer.acc.pending.clear()
        out = latent_image.copy()
        out["samples"] = samples
        metadata = copy.deepcopy({k: v for k, v in context.items() if k != "positive_ref"})
        metadata.update({
            "capture_status": "complete_with_internal_checks", "validation_status": "user_visual_and_control_comparison_required",
            "measurement": "FP32 projected-QK softmax before output projection; native regional conditioning is active; not final image contribution",
            "mask_stage": {"BASELINE": "no-regional-mask", "COUPLE": "before-attention-output-mask-fusion",
                           "MASK": "before-noise-prediction-mask-fusion", "AREA": "inside-native-latent-crop-before-reassembly"}[context["mode"]],
            "generation_attention": "ComfyUI optimized_attention, unchanged output function",
            "aggregation": "mean heads and phrase tokens; bicubic 64x64; mean layers per spatial grid, mean grids per complete Euler step, mean steps",
            "seed": seed, "steps": steps, "cfg": cfg, "sampler": sampler_name, "scheduler": scheduler,
            "denoise": denoise, "query_chunk": query_chunk,
            "width": int(latent.shape[-1]) * 8, "height": int(latent.shape[-2]) * 8,
            "blocks": [list(b) for b in blocks], "step_audit": observer.acc.steps,
            "geometry": observer.geometry,
            "token_repetitions": [{"branch": a, "actual_tokens": b, "key_tokens": c,
                                   "repeat_factor": d} for a, b, c, d in sorted(observer.repeat_factors)],
            "padding_policy": "sum exact repeated-context probability copies before averaging original phrase pieces",
            "layouts": [{"original": list(a), "expanded": list(b), "branches": list(c)}
                        for a, b, c in sorted(observer.layouts, key=repr)],
        })
        metadata["evidence"]["comfy_attention"] = _source_evidence(attention)
        import comfy.samplers
        metadata["evidence"]["comfy_samplers"] = _source_evidence(comfy.samplers)
        import comfy.sampler_helpers
        import comfy.conds
        metadata["evidence"]["comfy_sampler_helpers"] = _source_evidence(comfy.sampler_helpers)
        metadata["evidence"]["comfy_conds"] = _source_evidence(comfy.conds)
        metadata["evidence"]["compat_nodes"] = _source_evidence(sys.modules[__name__])
        metadata["evidence"]["compat_core"] = _source_evidence(sys.modules[__package__ + ".core"])
        log.info("RDPair: %s complete, %s steps, %s blocks, %s real branches.",
                 context["mode"], steps, len(blocks), len(context["branches"]))
        return out, {"maps": maps, "metadata": metadata}


def _display_map(values, height, width):
    resized = F.interpolate(values[None, None].float(), size=(height, width), mode="bicubic", align_corners=False)[0, 0]
    span = float(resized.max() - resized.min())
    if span <= 1e-12:
        raise ValueError("A queried heatmap is constant/empty; refusing to render a misleading overlay.")
    return ((resized - resized.min()) / span).numpy()


class RDPairAnalyze:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "images": ("IMAGE",), "heatmaps": ("RDP03_HEATMAPS",),
            "alpha": ("FLOAT", {"default": 0.5, "min": 0.0, "max": 1.0, "step": 0.05}),
            "save_diagnostics": ("BOOLEAN", {"default": True}),
            "output_prefix": ("STRING", {"default": "RDPair_v03"}),
        }}

    RETURN_TYPES = ("IMAGE",)
    RETURN_NAMES = ("overlays",)
    FUNCTION = "analyze"
    CATEGORY = "Regional Attention Pair v0.3"

    def analyze(self, images, heatmaps, alpha, save_diagnostics, output_prefix):
        if images.shape[0] != 1 or images.shape[-1] != 3:
            raise ValueError("Expected one RGB image.")
        metadata = heatmaps["metadata"]
        height, width = int(images.shape[1]), int(images.shape[2])
        if (height, width) != (metadata["height"], metadata["width"]):
            raise ValueError("Decoded image size does not match the captured latent canvas.")
        base = images[0].detach().float().cpu().numpy()
        outputs, arrays, panels = [], {}, []
        try:
            font = ImageFont.truetype("arial.ttf", max(14, width // 44))
        except OSError:
            font = ImageFont.load_default()
        for branch in metadata["branches"]:
            name = branch["name"]
            for index, query in enumerate(branch["queries"]):
                raw = heatmaps["maps"][name][index].detach().float().cpu()
                rect = metadata.get("geometry", {}).get(name, {}).get("pixel_area_hw_yx", [height, width, 0, 0])
                crop_h, crop_w, crop_y, crop_x = rect
                local_norm = _display_map(raw, crop_h, crop_w)
                norm = np.zeros((height, width), dtype=np.float32)
                norm[crop_y:crop_y + crop_h, crop_x:crop_x + crop_w] = local_norm
                support = np.zeros((height, width), dtype=bool)
                support[crop_y:crop_y + crop_h, crop_x:crop_x + crop_w] = True
                # Deterministic blue->cyan->yellow->red display LUT, independent
                # of matplotlib and without modifying the stored raw values.
                rgb = np.stack([np.clip(1.5 - np.abs(4 * norm - shift), 0, 1)
                                for shift in (3, 2, 1)], axis=-1)
                overlay = np.clip((1 - alpha) * base + alpha * rgb, 0, 1)
                # Outside AREA's observed crop is NOT zero attention. Keep the
                # original image visible there and store explicit NaN + support.
                overlay[~support] = base[~support]
                caption_height = max(40, width // 24)
                panel = Image.new("RGB", (width, height + caption_height), "white")
                panel.paste(Image.fromarray(np.rint(overlay * 255).astype(np.uint8)), (0, caption_height))
                if metadata["mode"] == "BASELINE":
                    caption = f"Baseline | {query['display_group']}: {query['phrase']} | no regional mask"
                elif metadata["mode"] == "AREA":
                    caption = f"AREA | {name}: {query['phrase']} | crop-local attention"
                else:
                    caption = f"{metadata['mode']} | {name}: {query['phrase']} | pre-fusion attention"
                if metadata["mode"] == "AREA" and not support.all():
                    draw = ImageDraw.Draw(panel)
                    draw.rectangle((crop_x, crop_y + caption_height, crop_x + crop_w - 1,
                                    crop_y + crop_h + caption_height - 1), outline="white", width=2)
                ImageDraw.Draw(panel).text((10, 6), caption, fill="black", font=font)
                outputs.append(torch.from_numpy(np.asarray(panel).copy()).float() / 255.0)
                key = f"{name}_{index:02}"
                arrays[key] = raw.numpy()
                if metadata["mode"] == "AREA":
                    canvas, valid = map_local_to_canvas(raw, rect, height, width)
                    arrays[key + "_canvas"] = canvas.numpy()
                    arrays[key + "_support"] = valid.numpy()
                panels.append({"array_key": key, "branch": name, **query,
                               "observed_pixel_area_hw_yx": rect,
                               "raw_min": float(raw.min()), "raw_max": float(raw.max()), "raw_mean": float(raw.mean())})
        if save_diagnostics:
            import folder_paths
            if not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", output_prefix):
                raise ValueError("output_prefix must be 1-80 ASCII letters, digits, underscores or hyphens, not a path.")
            destination = Path(folder_paths.get_output_directory()).resolve() / "RDPair_v03"
            destination.mkdir(exist_ok=True)
            stem = output_prefix + "_" + uuid.uuid4().hex[:12]
            raw_path = destination / (stem + "_raw_maps.npz")
            np.savez_compressed(raw_path, **arrays)
            report = dict(metadata)
            report.update({"panels": panels, "display": "independent min-max normalization per phrase; colors are not comparable absolute magnitudes",
                           "area_display": "unobserved canvas is original image, not zero attention; NPZ canvas uses NaN and explicit support",
                           "decoded_rgb_sha256": hashlib.sha256(np.clip(base * 255.0, 0, 255).astype(np.uint8).tobytes()).hexdigest(),
                           "raw_maps_file": raw_path.name, "raw_maps_sha256": hashlib.sha256(raw_path.read_bytes()).hexdigest()})
            report_path = destination / (stem + "_report.json")
            report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
            log.info("RDPair diagnostics saved: %s", report_path)
        return (torch.stack(outputs),)


NODE_CLASS_MAPPINGS = {
    "RDP03Encode": RDPairEncode,
    "RDP03Sampler": RDPairSampler,
    "RDP03Analyze": RDPairAnalyze,
}
NODE_DISPLAY_NAME_MAPPINGS = {
    "RDP03Encode": "RDPair v0.3: Native Conditions + Actual Tokens",
    "RDP03Sampler": "RDPair v0.3: Four-Mode Observer Sampler",
    "RDP03Analyze": "RDPair v0.3: Heatmaps + Crop Audit",
}
