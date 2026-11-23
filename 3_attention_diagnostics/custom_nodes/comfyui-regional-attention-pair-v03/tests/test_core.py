"""CPU-only observer tests. No ComfyUI imports, checkpoint loads or sampling."""

import importlib.util
from pathlib import Path
import unittest
import uuid

import torch


SPEC = importlib.util.spec_from_file_location("rdpair_v03_core", Path(__file__).resolve().parents[1] / "core.py")
core = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(core)


class PromptTests(unittest.TestCase):
    def test_mask_and_area_accept_native_three_branches(self):
        for mode in ("MASK", "AREA"):
            core.require_regional_prompt(
                f"2girls, white background, AND ((girlA:1.1), red hair) {mode}(0 .5, 0 1, 1) "
                f"AND ((girlB:1.1), blue hair) {mode}(.5 1, 0 1, 1)", mode)

    def test_regional_rejects_wrong_structure_or_macro(self):
        examples = [
            ("white AND red MASK()", "MASK"),
            ("white AND red MASK() AND blue AREA()", "MASK"),
            ("white AND red MASK() AND blue MASK() AND green MASK()", "MASK"),
            ("white MASK() AND red MASK() AND blue MASK()", "MASK"),
            ("white AND [red:blue:0.5] MASK() AND blue MASK()", "MASK"),
            ("white AND red MASK() <lora:x:1> AND blue MASK()", "MASK"),
            ("white AND red MASK() AND blue MASK()", "COUPLE"),
            ("white AND red MASK() CAT other AND blue MASK()", "MASK"),
        ]
        for text, mode in examples:
            with self.subTest(text=text, mode=mode), self.assertRaises(ValueError):
                core.require_regional_prompt(text, mode)


class NativeRowTests(unittest.TestCase):
    def setUp(self):
        self.ids = [uuid.uuid4() for _ in range(3)]
        self.registry = dict(zip(self.ids, core.BRANCHES))

    def test_reversed_batch_order(self):
        result = core.uuid_branch_rows([0, 1, 0, 0],
                                      [self.ids[2], uuid.uuid4(), self.ids[0], self.ids[1]],
                                      4, self.registry)
        self.assertEqual(result, ["Y", None, "GLOBAL", "X"])

    def test_area_negative_copy_can_reuse_positive_uuid(self):
        self.assertEqual(core.uuid_branch_rows([1, 0], [self.ids[1], self.ids[1]], 2, self.registry),
                         [None, "X"])

    def test_two_negative_crop_mirrors_in_reordered_mixed_batch(self):
        self.assertEqual(core.uuid_branch_rows(
            [1, 0, 1, 0], [self.ids[2], self.ids[1], self.ids[1], self.ids[2]], 4, self.registry),
            [None, "X", None, "Y"])

    def test_known_negative_does_not_consume_positive_identity(self):
        self.assertEqual(core.uuid_branch_rows(
            [1, 1, 0], [self.ids[0], self.ids[0], self.ids[0]], 3, self.registry),
            [None, None, "GLOBAL"])

    def test_negative_only_needs_no_registered_ids(self):
        self.assertEqual(core.uuid_branch_rows([1, 1], [uuid.uuid4(), uuid.uuid4()], 2, {}), [None, None])

    def test_unknown_positive_uuid_fails(self):
        with self.assertRaises(ValueError):
            core.uuid_branch_rows([0], [uuid.uuid4()], 1, self.registry)

    def test_layout_mismatch_fails(self):
        for flags, identifiers, rows in [([], [], 0), ([0], self.ids, 1), ([0], [self.ids[0]], 2),
                                         ([2], [self.ids[0]], 1)]:
            with self.subTest(flags=flags, rows=rows), self.assertRaises(ValueError):
                core.uuid_branch_rows(flags, identifiers, rows, self.registry)

    def test_duplicate_positive_branch_fails(self):
        with self.assertRaises(ValueError):
            core.uuid_branch_rows([0, 0], [self.ids[0], self.ids[0]], 2, self.registry)

    def test_old_baseline_and_couple_rows_are_unchanged(self):
        self.assertEqual(core.branch_rows([1, 0], None, 2, "BASELINE"), [None, "BASELINE"])
        self.assertEqual(core.branch_rows([1, 0], [1, 0, 0, 0], 4), [None, "GLOBAL", "X", "Y"])
        with self.assertRaises(ValueError):
            core.branch_rows([0, 1], [0, 1, 0, 0], 4)


class AreaTests(unittest.TestCase):
    def test_actual_area_clips_historical_right_area(self):
        # Native AREA(.5 1, 0 1) requests a full-width crop starting halfway.
        self.assertEqual(core.resolve_actual_area((128, 128, 0, 64), 128, 128), (128, 64, 0, 64))
        self.assertEqual(core.resolve_actual_area((128, 64, 0, 0), 128, 128), (128, 64, 0, 0))

    def test_none_area_is_full_canvas(self):
        self.assertEqual(core.resolve_actual_area(None, 128, 96), (128, 96, 0, 0))

    def test_area_rejects_unresolved_or_invalid_bounds(self):
        for area in [("percentage", 1, .5, 0, .5), (0, 1, 0, 0), (10, 10, -1, 0),
                     (10, 10, 128, 0), (10, 10, 0, 128), (10., 10, 0, 0)]:
            with self.subTest(area=area), self.assertRaises(ValueError):
                core.resolve_actual_area(area, 128, 128)

    def test_local_placement_leaves_unobserved_nan(self):
        values = torch.ones((64, 64)) * 2.5
        canvas, support = core.map_local_to_canvas(values, (6, 3, 1, 4), 10, 9)
        self.assertEqual(tuple(canvas.shape), (10, 9))
        self.assertEqual(int(support.sum()), 18)
        self.assertTrue(torch.isnan(canvas[~support]).all())
        self.assertTrue(torch.allclose(canvas[support], torch.full((18,), 2.5), atol=1e-6))
        self.assertTrue(support[1:7, 4:7].all())

    def test_multiple_phrase_local_maps(self):
        values = torch.stack((torch.zeros((64, 64)), torch.ones((64, 64))))
        canvas, support = core.map_local_to_canvas(values, (8, 4, 0, 4), 8, 8)
        self.assertEqual(tuple(canvas.shape), (2, 8, 8))
        self.assertTrue(torch.isnan(canvas[:, ~support]).all())
        self.assertTrue(torch.equal(canvas[0, support], torch.zeros(32)))
        self.assertTrue(torch.allclose(canvas[1, support], torch.ones(32)))

    def test_map_does_not_silently_clip_or_accept_nan(self):
        with self.assertRaises(ValueError):
            core.map_local_to_canvas(torch.ones((64, 64)), (8, 8, 0, 4), 8, 8)
        with self.assertRaises(ValueError):
            core.map_local_to_canvas(torch.full((64, 64), float("nan")), None, 8, 8)


class TokenAndObservationTests(unittest.TestCase):
    @staticmethod
    def chunk(content):
        return [101] + content + [102] * (76 - len(content))

    def test_phrase_in_second_actual_chunk(self):
        actual = self.chunk([3, 4]) + self.chunk([6, 7, 8])
        self.assertEqual(core.phrase_indices(actual, [7, 8], 102), [79, 80])

    def test_phrase_duplicate_in_two_chunks_fails(self):
        with self.assertRaises(ValueError):
            core.phrase_indices(self.chunk([3, 4]) * 2, [3, 4], 102)

    def test_no_match_through_padding_or_chunk_boundaries(self):
        actual = self.chunk([3, 4]) + self.chunk([5, 6])
        for query in ([4, 102], [102, 101], [102], []):
            with self.subTest(query=query), self.assertRaises(ValueError):
                core.phrase_indices(actual, query, 102)

    def test_one_chunk_indices_preserved(self):
        self.assertEqual(core.phrase_indices(self.chunk([5, 6, 7]), [6, 7], 102), [2, 3])

    def test_observe_multiple_chunks_with_actual_softmax_denominator(self):
        q, k = torch.zeros((6, 8)), torch.zeros((154, 8))
        maps = core.observe_phrases(q, k, 2, [[79, 80]], 2, 3, query_chunk=2)
        self.assertEqual(tuple(maps.shape), (1, 64, 64))
        self.assertTrue(torch.allclose(maps, torch.full_like(maps, 1 / 154), atol=1e-7))

    def test_observe_rejects_out_of_bounds_and_incomplete_chunk(self):
        q = torch.zeros((6, 8))
        for length, indices, height, width in [(154, [[154]], 2, 3), (154, [[-1]], 2, 3),
                                                (100, [[3]], 2, 3), (77, [[3]], 3, 3)]:
            with self.subTest(length=length, indices=indices), self.assertRaises(ValueError):
                core.observe_phrases(q, torch.zeros((length, 8)), 2, indices, height, width)

    def test_query_chunking_does_not_change_aggregation(self):
        generator = torch.Generator().manual_seed(4)
        q = torch.randn((12, 8), generator=generator)
        k = torch.randn((77, 8), generator=generator)
        a = core.observe_phrases(q, k, 2, [[2, 3], [7]], 3, 4, query_chunk=2)
        b = core.observe_phrases(q, k, 2, [[2, 3], [7]], 3, 4, query_chunk=256)
        self.assertTrue(torch.allclose(a, b, atol=1e-7))

    def test_native_repeated_context_requires_sum_over_copies(self):
        generator = torch.Generator().manual_seed(19)
        q = torch.randn((12, 8), generator=generator)
        k = torch.randn((77, 8), generator=generator)
        original = core.observe_phrases(q, k, 2, [[2, 3]], 3, 4)
        repeated = core.observe_phrases(q, k.repeat(2, 1), 2, [[2, 3, 79, 80]], 3, 4)
        # The observer sums copies, while still averaging original phrase pieces.
        self.assertTrue(torch.allclose(original, repeated * 2, atol=1e-7))


class AccumulatorTests(unittest.TestCase):
    blocks = [("input", 1, 0), ("middle", 0, 0)]

    def test_complete_regions_average_each_scale_then_each_step(self):
        acc = core.StepAccumulator(self.blocks, {name: 1 for name in core.BRANCHES})
        for step in range(2):
            for branch_index, branch in enumerate(core.BRANCHES):
                for block_index, block in enumerate(self.blocks):
                    value = branch_index + step * 2 + block_index * 4
                    acc.add(branch, block, (64, 32) if block_index == 0 else (32, 16),
                            torch.full((1, 64, 64), float(value)))
            acc.finish_step(step)
        results = acc.finalize(2)
        for branch_index, branch in enumerate(core.BRANCHES):
            self.assertTrue(torch.equal(results[branch], torch.full((1, 64, 64), float(branch_index + 3))))

    def test_duplicate_block_fails(self):
        acc = core.StepAccumulator(self.blocks, {"BASELINE": 1})
        acc.add("BASELINE", self.blocks[0], (64, 64), torch.zeros((1, 64, 64)))
        with self.assertRaises(ValueError):
            acc.add("BASELINE", self.blocks[0], (64, 64), torch.zeros((1, 64, 64)))

    def test_incomplete_step_or_wrong_step_fails(self):
        acc = core.StepAccumulator(self.blocks, {"BASELINE": 1})
        with self.assertRaises(ValueError):
            acc.finish_step(0)
        with self.assertRaises(ValueError):
            acc.finish_step(1)
        with self.assertRaises(ValueError):
            acc.finalize(1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
