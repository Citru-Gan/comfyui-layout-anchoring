"""CPU-testable logic. No ComfyUI imports, model loading, or global patches."""

import copy
import hashlib
import json
import re

import torch
import torch.nn.functional as F

VERSION = "0.2.0"
BRANCHES = ("GLOBAL", "X", "Y")


def require_simple_prompt(text):
    """Fail closed: this release supports exactly two static COUPLE clauses."""
    if text.count("COUPLE(") != 2:
        raise ValueError("RDAttnPair v0.2 requires exactly two COUPLE(...) regions.")
    functions = re.findall(r"\b([A-Z][A-Z_0-9]*)\s*\(", text)
    if any(f != "COUPLE" for f in functions):
        raise ValueError("Only plain text, ordinary prompt weights, and COUPLE are supported.")
    if re.search(r"\b(AND|BREAK|CAT)\b|[\[\]<>]|__|\{", text):
        raise ValueError("No AND, MASK, AREA, schedules, LoRAs, wildcards, or prompt macros in v0.2.")
    if not text.split("COUPLE(")[0].strip(" ,"):
        raise ValueError("Provide a nonempty global prompt before the first COUPLE.")


def require_baseline_prompt(text):
    """Fail closed: one static ordinary prompt, including ordinary weights."""
    if not text.strip(" ,\t\r\n"):
        raise ValueError("Provide a nonempty Baseline prompt.")
    if re.search(r"\b([A-Z][A-Z_0-9]*)\s*\(", text):
        raise ValueError("Baseline does not accept COUPLE or other Prompt Control functions.")
    if re.search(r"\b(AND|BREAK|CAT)\b|[\[\]<>]|__|[{}$|]", text):
        raise ValueError("Baseline permits no regional syntax, schedules, LoRAs, wildcards, or macros.")


def branch_rows(original, expanded, rows, mode="COUPLE"):
    """Decode PC's branch-major layout, never a half-positive/half-negative guess."""
    original = list(original)
    if mode not in ("COUPLE", "BASELINE"):
        raise ValueError(f"Unsupported attention mode: {mode!r}")
    if mode == "BASELINE":
        if original not in ([0], [1], [0, 1], [1, 0]):
            raise ValueError(f"Unsupported Baseline condition layout: {original!r}")
        if expanded is not None and list(expanded):
            raise ValueError("Baseline attention must not carry COUPLE expanded-branch metadata.")
        if rows != len(original):
            raise ValueError("Only image batch_size=1 is supported.")
        return ["BASELINE" if flag == 0 else None for flag in original]
    if original == [1]:
        if rows != 1:
            raise ValueError("Only image batch_size=1 is supported.")
        return [None]
    if original not in ([0], [0, 1], [1, 0]):
        raise ValueError(f"Unsupported condition layout: {original!r}")
    if expanded is None:
        raise ValueError("COUPLE branch metadata missing on a positive attention call.")
    names, types = [], []
    for flag in original:
        if flag == 1:
            names.append(None)
            types.append(1)
        else:
            names.extend(BRANCHES)
            types.extend([0, 0, 0])
    if list(expanded) != types or rows != len(names):
        raise ValueError(f"Unexpected COUPLE layout: original={original}, expanded={expanded}, rows={rows}")
    return names


def token_digest(tokens):
    return hashlib.sha256(json.dumps(tokens, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()


def phrase_indices(actual_ids, query_ids, end_id):
    """Require one exact occurrence in this branch's ACTUAL encoder token stream."""
    actual_ids, query_ids = list(actual_ids), list(query_ids)
    if not query_ids:
        raise ValueError("Empty tokenized query.")
    end = actual_ids.index(end_id) if end_id in actual_ids else len(actual_ids)
    hits = [i for i in range(1, end - len(query_ids) + 1)
            if actual_ids[i:i + len(query_ids)] == query_ids]
    if len(hits) != 1:
        raise ValueError(f"Query must occur exactly once in its own branch; found {len(hits)} occurrences.")
    return list(range(hits[0], hits[0] + len(query_ids)))


class CapturingCLIP:
    """Forward every operation to PC's CLIP; capture tokens actually sent to encode."""
    def __init__(self, inner, records=None):
        self.inner = inner
        self.records = [] if records is None else records

    def __getattr__(self, name):
        return getattr(self.inner, name)

    def clone(self, *args, **kwargs):
        return CapturingCLIP(self.inner.clone(*args, **kwargs), self.records)

    def encode_from_tokens_scheduled(self, tokens, *args, **kwargs):
        frozen = copy.deepcopy(tokens)
        result = self.inner.encode_from_tokens_scheduled(tokens, *args, **kwargs)
        self.records.append({"tokens": frozen, "result": result})
        return result


@torch.no_grad()
def observe_phrases(q, k, heads, term_indices, height, width, query_chunk=256):
    """Observe FP32 softmax(QK^T / sqrt(d)); never change Q, K, V or sampler output.

    q/k are ONE region branch [queries, channels]/[77, channels].
    Average heads and token pieces, then bicubic resize to a 64x64 grid.
    Only a query chunk's probabilities are resident; no all-step tensor is kept.
    """
    if q.ndim != 2 or k.ndim != 2 or q.shape[1] != k.shape[1]:
        raise ValueError("Unexpected projected query/key dimensions.")
    if height * width != q.shape[0] or q.shape[1] % heads or k.shape[0] != 77:
        raise ValueError("Expected full-image spatial grid, valid heads, and one 77-token CLIP chunk.")
    if not term_indices or any(not idx or min(idx) < 0 or max(idx) >= 77 for idx in term_indices):
        raise ValueError("Invalid phrase token indices.")
    depth = q.shape[1] // heads
    qh = q.reshape(-1, heads, depth).permute(1, 0, 2)
    kh = k.reshape(-1, heads, depth).permute(1, 2, 0).float()
    rows = []
    for start in range(0, q.shape[0], query_chunk):
        logits = torch.matmul(qh[:, start:start + query_chunk].float(), kh) * (depth ** -0.5)
        probs = logits.softmax(dim=-1).mean(dim=0)
        values = torch.stack([probs[:, idx].mean(dim=-1) for idx in term_indices])
        rows.append(values.cpu())
    maps = torch.cat(rows, dim=1).reshape(len(term_indices), 1, height, width)
    maps = F.interpolate(maps, size=(64, 64), mode="bicubic", align_corners=False).squeeze(1)
    if not torch.isfinite(maps).all():
        raise ValueError("Non-finite attention maps; no output will be labeled valid.")
    return maps


class StepAccumulator:
    """Complete Euler step -> mean layers per spatial grid -> mean grids -> mean steps.

    Each branch/block must occur exactly once per step. Ragged or incomplete
    collections are rejected, not padded or truncated to suppress an error.
    """
    def __init__(self, blocks, term_counts):
        self.blocks = set(tuple(x) for x in blocks)
        branch_names = set(term_counts)
        if not self.blocks or branch_names not in (set(BRANCHES), {"BASELINE"}):
            raise ValueError("Expected exactly GLOBAL/X/Y or BASELINE, with nonempty blocks.")
        self.branches = ("BASELINE",) if branch_names == {"BASELINE"} else BRANCHES
        self.mode = "BASELINE" if self.branches == ("BASELINE",) else "COUPLE"
        self.term_counts = dict(term_counts)
        self.pending = {}
        self.sums = {}
        self.steps = []
        self.current_step = 0

    def add(self, branch, block, grid, maps):
        key = (branch, tuple(block))
        if branch not in self.term_counts or tuple(block) not in self.blocks:
            raise ValueError("Unexpected branch/block.")
        if key in self.pending:
            raise ValueError(f"Duplicate attention call in Euler step {self.current_step}: {key}")
        if tuple(maps.shape) != (self.term_counts[branch], 64, 64) or not torch.isfinite(maps).all():
            raise ValueError("Attention map dimensions/values do not match the branch metadata.")
        self.pending[key] = (tuple(grid), maps.detach().to(device="cpu", dtype=torch.float32))

    def finish_step(self, step):
        if step != self.current_step:
            raise ValueError(f"Non-sequential sampler callback: {step} != {self.current_step}")
        expected = {(branch, block) for branch in self.branches for block in self.blocks}
        missing = expected - self.pending.keys()
        if missing:
            example = sorted(missing)[:4]
            raise ValueError(f"Incomplete {self.mode} attention at step {step}: {len(missing)} missing calls, e.g. {example}")
        record = {"step": step, "branches": {}}
        for branch in self.branches:
            by_grid = {}
            for (name, _), (grid, tensor) in self.pending.items():
                if name == branch:
                    by_grid.setdefault(grid, []).append(tensor)
            # Do not stack groups of different lengths: average each labeled scale first.
            per_scale = [torch.stack(by_grid[g]).mean(0) for g in sorted(by_grid)]
            per_step = torch.stack(per_scale).mean(0)
            self.sums[branch] = self.sums.get(branch, torch.zeros_like(per_step)) + per_step
            record["branches"][branch] = {f"{g[0]}x{g[1]}": len(v) for g, v in sorted(by_grid.items())}
        self.steps.append(record)
        self.pending.clear()
        self.current_step += 1

    def finalize(self, requested_steps):
        if self.pending or self.current_step != requested_steps or not self.steps:
            raise ValueError(f"Incomplete sampling: observed {self.current_step}/{requested_steps} steps.")
        return {name: self.sums[name] / self.current_step for name in self.branches}
