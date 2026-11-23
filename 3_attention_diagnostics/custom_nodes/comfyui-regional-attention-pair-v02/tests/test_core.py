"""CPU-only unit tests; no ComfyUI import, model loading, or generation.

Run with the ComfyUI Python interpreter using unittest discovery, or directly:
    python tests/test_core.py
"""

import importlib.util
from pathlib import Path
import unittest

import torch
import torch.nn.functional as F


_CORE_PATH = Path(__file__).resolve().parents[1] / "core.py"
_SPEC = importlib.util.spec_from_file_location("rdattnpair_v02_core_under_test", _CORE_PATH)
core = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(core)


SIMPLE_PROMPT = (
    "2girls, white background, "
    "COUPLE(0.00 0.50, 0.00 1.00, 1.00) ((girlA:1.1), red hair), "
    "COUPLE(0.50 1.00, 0.00 1.00, 1.00) ((girlB:1.1), blue hair)"
)


class SimplePromptTests(unittest.TestCase):
    def test_accepts_two_static_clauses_and_ordinary_weights(self):
        self.assertIsNone(core.require_simple_prompt(SIMPLE_PROMPT))

    def test_rejects_unsupported_syntax_and_schedules(self):
        additions = (
            " MASK(0 1, 0 1)",
            " AREA(0 1, 0 1)",
            " AND another girl",
            " BREAK another girl",
            " CAT another girl",
            " [red:blue:0.5]",
            " [red|blue]",
            " <lora:example:1>",
            " __wildcard__",
            " {red|blue}",
            " STYLE(example)",
        )
        for suffix in additions:
            with self.subTest(suffix=suffix):
                with self.assertRaises(ValueError):
                    core.require_simple_prompt(SIMPLE_PROMPT + suffix)

    def test_rejects_wrong_region_count_or_missing_global(self):
        invalid = (
            "plain prompt",
            "base COUPLE(0 1, 0 1) red hair",
            SIMPLE_PROMPT + " COUPLE(0 1, 0 1) green hair",
            SIMPLE_PROMPT[SIMPLE_PROMPT.index("COUPLE("):],
        )
        for prompt in invalid:
            with self.subTest(prompt=prompt):
                with self.assertRaises(ValueError):
                    core.require_simple_prompt(prompt)


class BranchRowsTests(unittest.TestCase):
    def test_original_order_is_preserved_when_expanding(self):
        cases = (
            ([0], [0, 0, 0], 3, ["GLOBAL", "X", "Y"]),
            ([0, 1], [0, 0, 0, 1], 4, ["GLOBAL", "X", "Y", None]),
            ([1, 0], [1, 0, 0, 0], 4, [None, "GLOBAL", "X", "Y"]),
            ([1], None, 1, [None]),
            ([1], [1], 1, [None]),
        )
        for original, expanded, rows, expected in cases:
            with self.subTest(original=original, expanded=expanded):
                original_before = original[:]
                expanded_before = None if expanded is None else expanded[:]
                self.assertEqual(core.branch_rows(original, expanded, rows), expected)
                self.assertEqual(original, original_before)
                self.assertEqual(expanded, expanded_before)

    def test_rejects_batch_greater_than_one(self):
        for original, expanded, rows in (
            ([0], [0, 0, 0], 6),
            ([0, 1], [0, 0, 0, 1], 8),
            ([1, 0], [1, 0, 0, 0], 8),
            ([1], None, 2),
        ):
            with self.subTest(original=original):
                with self.assertRaises(ValueError):
                    core.branch_rows(original, expanded, rows)

    def test_positive_requires_exact_expanded_metadata(self):
        invalid = (
            ([0], None, 3),
            ([0, 1], None, 4),
            ([1, 0], [0, 0, 0, 1], 4),
            ([0, 1], [1, 0, 0, 0], 4),
            ([0], [0, 0], 2),
            ([0], [0, 0, 0], 4),
            ([0, 0], [0] * 6, 6),
            ([1, 1], [1, 1], 2),
            ([], [], 0),
            ([2], [2], 1),
        )
        for original, expanded, rows in invalid:
            with self.subTest(original=original, expanded=expanded, rows=rows):
                with self.assertRaises(ValueError):
                    core.branch_rows(original, expanded, rows)


class PhraseIndicesTests(unittest.TestCase):
    def test_matches_only_the_actual_branch_and_preserves_inputs(self):
        # Arbitrary synthetic token IDs; no real prompt or experiment is evaluated.
        x_ids = [1000, 10, 11, 30, 999, 999]
        y_ids = [1000, 20, 11, 40, 999, 999]
        query = [10, 11]
        before = x_ids[:], y_ids[:], query[:]
        self.assertEqual(core.phrase_indices(x_ids, query, 999), [1, 2])
        self.assertEqual(core.phrase_indices(y_ids, [20, 11], 999), [1, 2])
        with self.assertRaises(ValueError):
            core.phrase_indices(y_ids, query, 999)
        self.assertEqual((x_ids, y_ids, query), before)

    def test_missing_empty_and_repeated_queries_are_rejected(self):
        invalid = (
            ([1000, 10, 11, 999], []),
            ([1000, 10, 11, 999], [20]),
            ([1000, 10, 11, 999], [10, 11, 12]),
            ([1000, 10, 11, 10, 11, 999], [10, 11]),
            ([1000, 4, 4, 4, 999], [4, 4]),
        )
        for actual, query in invalid:
            with self.subTest(actual=actual, query=query):
                with self.assertRaises(ValueError):
                    core.phrase_indices(actual, query, 999)

    def test_bos_and_post_eos_are_not_phrase_matches(self):
        self.assertEqual(core.phrase_indices([1000, 10, 999, 10], [10], 999), [1])
        with self.assertRaises(ValueError):
            core.phrase_indices([1000, 10, 999], [1000], 999)
        with self.assertRaises(ValueError):
            core.phrase_indices([1000, 10, 999, 20], [20], 999)


class FakeCLIP:
    def __init__(self, result=None):
        self.result = object() if result is None else result
        self.marker = "delegated attribute"
        self.calls = []
        self.clone_calls = []

    def clone(self, *args, **kwargs):
        self.clone_calls.append((args, kwargs))
        return FakeCLIP(self.result)

    def encode_from_tokens_scheduled(self, tokens, *args, **kwargs):
        self.calls.append((tokens, args, kwargs))
        return self.result


class CapturingCLIPTests(unittest.TestCase):
    def test_returns_original_object_and_forwards_same_arguments(self):
        result = [[torch.ones(1), {"sentinel": object()}]]
        inner = FakeCLIP(result)
        wrapped = core.CapturingCLIP(inner)
        tokens = {"l": [[(7, 1.0), (8, 0.5)]]}
        returned = wrapped.encode_from_tokens_scheduled(tokens, "argument", option=True)
        self.assertIs(returned, result)
        self.assertIs(wrapped.records[0]["result"], result)
        self.assertIs(inner.calls[0][0], tokens)
        self.assertEqual(inner.calls[0][1:], (("argument",), {"option": True}))
        self.assertEqual(wrapped.marker, inner.marker)
        self.assertEqual(wrapped.records[0]["tokens"], tokens)
        self.assertIsNot(wrapped.records[0]["tokens"], tokens)
        tokens["l"][0][0] = (999, 2.0)
        self.assertEqual(wrapped.records[0]["tokens"]["l"][0][0], (7, 1.0))

    def test_clones_share_capture_log_but_use_cloned_inner(self):
        inner = FakeCLIP()
        wrapped = core.CapturingCLIP(inner)
        cloned = wrapped.clone("clone-argument", named=3)
        self.assertIsInstance(cloned, core.CapturingCLIP)
        self.assertIsNot(cloned.inner, inner)
        self.assertIs(cloned.records, wrapped.records)
        self.assertEqual(inner.clone_calls, [(("clone-argument",), {"named": 3})])
        tokens_a = {"l": [[(1, 1.0)]]}
        tokens_b = {"l": [[(2, 1.0)]]}
        self.assertIs(wrapped.encode_from_tokens_scheduled(tokens_a), inner.result)
        self.assertIs(cloned.encode_from_tokens_scheduled(tokens_b), inner.result)
        self.assertEqual([r["tokens"] for r in wrapped.records], [tokens_a, tokens_b])
        self.assertEqual(len(inner.calls), 1)
        self.assertEqual(len(cloned.inner.calls), 1)


class ObservePhrasesTests(unittest.TestCase):
    @staticmethod
    def reference(q, k, heads, terms, height, width):
        depth = q.shape[1] // heads
        q_heads = q.float().reshape(height * width, heads, depth).permute(1, 0, 2)
        k_heads = k.float().reshape(77, heads, depth).permute(1, 2, 0)
        probabilities = torch.softmax(torch.matmul(q_heads, k_heads) / (depth ** 0.5), dim=-1)
        maps = torch.stack([
            probabilities[:, :, indices].mean(dim=(0, 2)).reshape(height, width)
            for indices in terms
        ])
        return F.interpolate(maps[:, None], size=(64, 64), mode="bicubic", align_corners=False)[:, 0]

    def test_cpu_reference_matches_multiple_chunks_without_input_changes(self):
        generator = torch.Generator(device="cpu").manual_seed(43)
        q = torch.randn(6, 12, generator=generator).requires_grad_(True)
        k = torch.randn(77, 12, generator=generator).requires_grad_(True)
        terms = [[1], [3, 4], [70, 71, 72]]
        q_before, k_before = q.detach().clone(), k.detach().clone()
        terms_before = [indices[:] for indices in terms]
        expected = self.reference(q.detach(), k.detach(), 3, terms, 2, 3)
        for chunk in (1, 2, 4, 256):
            with self.subTest(query_chunk=chunk):
                result = core.observe_phrases(q, k, 3, terms, 2, 3, query_chunk=chunk)
                self.assertEqual(tuple(result.shape), (3, 64, 64))
                self.assertEqual(result.device.type, "cpu")
                self.assertFalse(result.requires_grad)
                torch.testing.assert_close(result, expected, atol=1e-7, rtol=1e-5)
        self.assertTrue(torch.equal(q.detach(), q_before))
        self.assertTrue(torch.equal(k.detach(), k_before))
        self.assertEqual(terms, terms_before)
        self.assertIsNone(q.grad)
        self.assertIsNone(k.grad)

    def test_uniform_attention_averages_heads_and_phrase_pieces(self):
        q = torch.zeros(4, 8, dtype=torch.float16)
        k = torch.ones(77, 8, dtype=torch.float16)
        result = core.observe_phrases(q, k, 2, [[1], [2, 3, 4]], 2, 2, query_chunk=3)
        torch.testing.assert_close(result, torch.full((2, 64, 64), 1.0 / 77), atol=1e-7, rtol=1e-5)
        self.assertEqual(q.dtype, torch.float16)
        self.assertEqual(k.dtype, torch.float16)
        self.assertTrue(torch.equal(q, torch.zeros_like(q)))
        self.assertTrue(torch.equal(k, torch.ones_like(k)))

    def test_invalid_dimensions_indices_and_nonfinite_inputs_fail_closed(self):
        q, k = torch.zeros(4, 8), torch.zeros(77, 8)
        cases = (
            (q[None], k, 2, [[1]], 2, 2),
            (q, k[:, :4], 2, [[1]], 2, 2),
            (q, k, 2, [[1]], 1, 3),
            (q, k, 3, [[1]], 2, 2),
            (q, k[:76], 2, [[1]], 2, 2),
            (q, k, 2, [], 2, 2),
            (q, k, 2, [[]], 2, 2),
            (q, k, 2, [[-1]], 2, 2),
            (q, k, 2, [[77]], 2, 2),
            (torch.full_like(q, float("nan")), k, 2, [[1]], 2, 2),
        )
        for index, args in enumerate(cases):
            with self.subTest(case=index):
                with self.assertRaises(ValueError):
                    core.observe_phrases(*args)


class StepAccumulatorTests(unittest.TestCase):
    BLOCKS = (("input", 1, 0), ("input", 2, 0), ("middle", 0, 0))
    COUNTS = {"GLOBAL": 1, "X": 2, "Y": 1}
    OFFSETS = {"GLOBAL": 0.0, "X": 100.0, "Y": 200.0}

    def make_accumulator(self):
        return core.StepAccumulator(self.BLOCKS, self.COUNTS)

    def maps(self, branch, value):
        pieces = torch.arange(self.COUNTS[branch], dtype=torch.float32)[:, None, None]
        return (pieces + value + self.OFFSETS[branch]).expand(-1, 64, 64).clone()

    def populate(self, acc, grids, values):
        for branch in core.BRANCHES:
            for block, grid, value in zip(self.BLOCKS, grids, values):
                acc.add(branch, block, grid, self.maps(branch, value))

    def test_unequal_layer_counts_and_ragged_scale_sets_have_explicit_means(self):
        acc = self.make_accumulator()
        # Step 0: two layers at 64x64, one at 32x32 -> mean(mean(2,6),20)=12.
        self.populate(acc, [(64, 64), (64, 64), (32, 32)], [2, 6, 20])
        acc.finish_step(0)
        # Step 1: only one scale, with three layers -> mean(2,4,6)=4.
        # Different numbers of scales per step must not trigger ragged torch.stack.
        self.populate(acc, [(16, 16)] * 3, [2, 4, 6])
        acc.finish_step(1)
        result = acc.finalize(2)
        for branch in core.BRANCHES:
            with self.subTest(branch=branch):
                torch.testing.assert_close(result[branch], self.maps(branch, 8))
                self.assertEqual(acc.steps[0]["branches"][branch], {"32x32": 1, "64x64": 2})
                self.assertEqual(acc.steps[1]["branches"][branch], {"16x16": 3})
        self.assertEqual(acc.current_step, 2)
        self.assertEqual(acc.pending, {})

    def test_missing_block_rejected_then_can_be_completed(self):
        acc = self.make_accumulator()
        omitted = ("Y", self.BLOCKS[-1])
        for branch in core.BRANCHES:
            for block in self.BLOCKS:
                if (branch, block) != omitted:
                    acc.add(branch, block, (64, 64), self.maps(branch, 1))
        with self.assertRaisesRegex(ValueError, "Incomplete COUPLE"):
            acc.finish_step(0)
        self.assertEqual(acc.current_step, 0)
        acc.add(omitted[0], omitted[1], (64, 64), self.maps("Y", 1))
        acc.finish_step(0)
        self.assertEqual(set(acc.finalize(1)), set(core.BRANCHES))

    def test_duplicate_block_and_callbacks_are_rejected(self):
        acc = self.make_accumulator()
        acc.add("GLOBAL", self.BLOCKS[0], (64, 64), self.maps("GLOBAL", 1))
        with self.assertRaisesRegex(ValueError, "Duplicate attention"):
            acc.add("GLOBAL", self.BLOCKS[0], (32, 32), self.maps("GLOBAL", 2))
        with self.assertRaisesRegex(ValueError, "Non-sequential"):
            acc.finish_step(1)
        acc = self.make_accumulator()
        self.populate(acc, [(64, 64)] * 3, [1, 1, 1])
        acc.finish_step(0)
        with self.assertRaisesRegex(ValueError, "Non-sequential"):
            acc.finish_step(0)

    def test_finalize_detects_empty_pending_and_wrong_step_count(self):
        acc = self.make_accumulator()
        with self.assertRaises(ValueError):
            acc.finalize(0)
        acc.add("GLOBAL", self.BLOCKS[0], (64, 64), self.maps("GLOBAL", 1))
        with self.assertRaises(ValueError):
            acc.finalize(0)
        acc = self.make_accumulator()
        self.populate(acc, [(64, 64)] * 3, [1, 1, 1])
        acc.finish_step(0)
        with self.assertRaises(ValueError):
            acc.finalize(2)
        acc.add("GLOBAL", self.BLOCKS[0], (64, 64), self.maps("GLOBAL", 1))
        with self.assertRaises(ValueError):
            acc.finalize(1)

    def test_invalid_metadata_and_nonfinite_maps_are_rejected(self):
        with self.assertRaises(ValueError):
            core.StepAccumulator([], self.COUNTS)
        with self.assertRaises(ValueError):
            core.StepAccumulator(self.BLOCKS, {"GLOBAL": 1})
        acc = self.make_accumulator()
        cases = (
            ("UNKNOWN", self.BLOCKS[0], torch.zeros(1, 64, 64)),
            ("GLOBAL", ("output", 9, 0), torch.zeros(1, 64, 64)),
            ("GLOBAL", self.BLOCKS[0], torch.zeros(2, 64, 64)),
            ("X", self.BLOCKS[0], torch.zeros(2, 32, 32)),
            ("Y", self.BLOCKS[0], torch.full((1, 64, 64), float("inf"))),
        )
        for branch, block, maps in cases:
            with self.subTest(branch=branch, block=block, shape=maps.shape):
                with self.assertRaises(ValueError):
                    acc.add(branch, block, (64, 64), maps)
        self.assertEqual(acc.pending, {})



class BaselinePromptTests(unittest.TestCase):
    def test_accepts_static_plain_text_and_ordinary_weights(self):
        prompts = (
            "2girls, white background, red hair, blue hair",
            "2girls, ((girlA:1.1), red hair), ((girlB:1.1), blue hair)",
            "(red hair:0.8), ((green eyes)), girl",
        )
        for prompt in prompts:
            with self.subTest(prompt=prompt):
                self.assertIsNone(core.require_baseline_prompt(prompt))

    def test_rejects_empty_or_punctuation_only(self):
        for prompt in ("", " ", " , ,\t\r\n"):
            with self.subTest(prompt=prompt):
                with self.assertRaises(ValueError):
                    core.require_baseline_prompt(prompt)

    def test_rejects_all_regional_and_function_controls(self):
        controls = (
            "COUPLE(0 1, 0 1) girl",
            "MASK(0 1, 0 1)",
            "AREA(0 1, 0 1)",
            "STYLE(comfy)",
            "FILL()",
            "DEF(A=red hair)",
            "SEG(character) red hair",
            "CLIP(1)",
            "NOISE(1, 0.2)",
        )
        for control in controls:
            with self.subTest(control=control):
                with self.assertRaises(ValueError):
                    core.require_baseline_prompt("2girls, " + control)

    def test_rejects_condition_concatenation(self):
        for control in ("AND", "BREAK", "CAT"):
            with self.subTest(control=control):
                with self.assertRaises(ValueError):
                    core.require_baseline_prompt("red hair " + control + " blue hair")

    def test_rejects_scheduling_loras_wildcards_and_macros(self):
        controls = ("[red:blue:0.5]", "[red|blue]", "<lora:one:1>", "__style__",
                    "{red|blue}", "$character", "red|blue")
        for control in controls:
            with self.subTest(control=control):
                with self.assertRaises(ValueError):
                    core.require_baseline_prompt("2girls, " + control)


class BaselineBranchRowsTests(unittest.TestCase):
    def test_all_positive_negative_orders_without_expansion(self):
        cases = (
            ([0], ["BASELINE"]),
            ([1], [None]),
            ([0, 1], ["BASELINE", None]),
            ([1, 0], [None, "BASELINE"]),
        )
        for original, expected in cases:
            for expanded in (None, []):
                with self.subTest(original=original, expanded=expanded):
                    before = original[:]
                    self.assertEqual(
                        core.branch_rows(original, expanded, len(original), mode="BASELINE"),
                        expected,
                    )
                    self.assertEqual(original, before)
                    self.assertIn(expanded, (None, []))

    def test_rejects_nonempty_expansion_even_for_negative(self):
        for original, expanded, rows in (
            ([0], [0], 1),
            ([0], [0, 0, 0], 3),
            ([1], [1], 1),
            ([0, 1], [0, 0, 0, 1], 4),
            ([1, 0], [1, 0, 0, 0], 4),
        ):
            with self.subTest(original=original, expanded=expanded):
                with self.assertRaisesRegex(ValueError, "COUPLE"):
                    core.branch_rows(original, expanded, rows, mode="BASELINE")

    def test_rejects_image_batches_and_repeated_conditions(self):
        for original, rows in (
            ([0], 2), ([1], 2), ([0, 1], 4), ([1, 0], 4),
            ([0, 0], 2), ([1, 1], 2), ([0, 1, 0], 3), ([], 0), ([2], 1),
        ):
            with self.subTest(original=original, rows=rows):
                with self.assertRaises(ValueError):
                    core.branch_rows(original, None, rows, mode="BASELINE")

    def test_wrong_mode_or_cross_mode_routes_fail_closed(self):
        self.assertEqual(core.VERSION, "0.2.0")
        self.assertEqual(core.BRANCHES, ("GLOBAL", "X", "Y"))
        for mode in ("baseline", "MASK", "AREA", "", None):
            for original in ([0], [1]):
                with self.subTest(mode=mode, original=original):
                    with self.assertRaises(ValueError):
                        core.branch_rows(original, None, 1, mode=mode)
        with self.assertRaises(ValueError):
            core.branch_rows([0], None, 1, mode="COUPLE")
        with self.assertRaises(ValueError):
            core.branch_rows([0], [0, 0, 0], 3, mode="BASELINE")


class BaselineAccumulatorTests(unittest.TestCase):
    BLOCKS = (("input", 1, 0), ("input", 2, 0), ("middle", 0, 0))

    @staticmethod
    def maps(value):
        return torch.stack((torch.full((64, 64), float(value)),
                            torch.full((64, 64), float(value) + 1)))

    def populate(self, acc, values=(2, 6, 20), grids=None):
        if grids is None:
            grids = ((64, 64), (64, 64), (32, 32))
        for block, grid, value in zip(self.BLOCKS, grids, values):
            acc.add("BASELINE", block, grid, self.maps(value))

    def test_ragged_scales_equal_mean_each_scale_then_each_step(self):
        acc = core.StepAccumulator(self.BLOCKS, {"BASELINE": 2})
        self.populate(acc)
        acc.finish_step(0)  # ((2 + 6)/2 + 20)/2 == 12.
        self.populate(acc, (2, 4, 6), ((16, 16),) * 3)
        acc.finish_step(1)  # (2 + 4 + 6)/3 == 4.
        result = acc.finalize(2)
        self.assertEqual(set(result), {"BASELINE"})
        torch.testing.assert_close(result["BASELINE"], self.maps(8))
        self.assertEqual(acc.steps[0]["branches"], {"BASELINE": {"32x32": 1, "64x64": 2}})
        self.assertEqual(acc.steps[1]["branches"], {"BASELINE": {"16x16": 3}})

    def test_rejects_mixed_or_partial_branch_families(self):
        for counts in (
            {}, {"GLOBAL": 1}, {"X": 1, "Y": 1},
            {"BASELINE": 2, "GLOBAL": 1},
            {"BASELINE": 2, "GLOBAL": 1, "X": 1, "Y": 1},
            {"baseLINE": 2},
        ):
            with self.subTest(counts=counts):
                with self.assertRaises(ValueError):
                    core.StepAccumulator(self.BLOCKS, counts)
        acc = core.StepAccumulator(self.BLOCKS, {"BASELINE": 2})
        with self.assertRaisesRegex(ValueError, "Unexpected branch"):
            acc.add("GLOBAL", self.BLOCKS[0], (64, 64), self.maps(2))

    def test_missing_baseline_block_and_duplicate_are_detected(self):
        acc = core.StepAccumulator(self.BLOCKS, {"BASELINE": 2})
        for block in self.BLOCKS[:-1]:
            acc.add("BASELINE", block, (64, 64), self.maps(1))
        with self.assertRaisesRegex(ValueError, "Incomplete BASELINE"):
            acc.finish_step(0)
        with self.assertRaisesRegex(ValueError, "Duplicate attention"):
            acc.add("BASELINE", self.BLOCKS[0], (64, 64), self.maps(1))
        acc.add("BASELINE", self.BLOCKS[-1], (64, 64), self.maps(1))
        acc.finish_step(0)
        torch.testing.assert_close(acc.finalize(1)["BASELINE"], self.maps(1))

    def test_baseline_callbacks_and_finalization_are_strict(self):
        acc = core.StepAccumulator(self.BLOCKS, {"BASELINE": 2})
        with self.assertRaises(ValueError):
            acc.finalize(0)
        self.populate(acc)
        with self.assertRaisesRegex(ValueError, "Non-sequential"):
            acc.finish_step(1)
        with self.assertRaises(ValueError):
            acc.finalize(1)
        acc.finish_step(0)
        with self.assertRaisesRegex(ValueError, "Non-sequential"):
            acc.finish_step(0)
        with self.assertRaises(ValueError):
            acc.finalize(2)
        acc.add("BASELINE", self.BLOCKS[0], (64, 64), self.maps(1))
        with self.assertRaises(ValueError):
            acc.finalize(1)

    def test_branch_order_and_complete_records_are_mode_specific(self):
        baseline = core.StepAccumulator(self.BLOCKS, {"BASELINE": 2})
        couple = core.StepAccumulator(self.BLOCKS, {"Y": 2, "X": 2, "GLOBAL": 2})
        self.assertEqual(baseline.branches, ("BASELINE",))
        self.assertEqual(couple.branches, core.BRANCHES)
        self.populate(baseline, (1, 1, 1))
        baseline.finish_step(0)
        self.assertEqual(set(baseline.steps[0]["branches"]), {"BASELINE"})
        self.assertEqual(set(baseline.finalize(1)), {"BASELINE"})

    def test_same_input_maps_use_identical_aggregation_in_both_modes(self):
        baseline = core.StepAccumulator(self.BLOCKS, {"BASELINE": 2})
        couple = core.StepAccumulator(self.BLOCKS, {b: 2 for b in core.BRANCHES})
        for step, (values, grids) in enumerate((
            ((2, 6, 20), ((64, 64), (64, 64), (32, 32))),
            ((3, 5, 7), ((16, 16),) * 3),
        )):
            self.populate(baseline, values, grids)
            for branch in core.BRANCHES:
                for block, grid, value in zip(self.BLOCKS, grids, values):
                    couple.add(branch, block, grid, self.maps(value))
            baseline.finish_step(step)
            couple.finish_step(step)
        bmaps, cmaps = baseline.finalize(2), couple.finalize(2)
        for branch in core.BRANCHES:
            self.assertTrue(torch.equal(bmaps["BASELINE"], cmaps[branch]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
