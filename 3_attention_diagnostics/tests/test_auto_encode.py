"""Mocked adapter-contract tests; do not import ComfyUI, torch, or run sampling."""

import copy
import hashlib
import importlib.util
import json
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import Mock, patch


ROOT = Path(__file__).resolve().parents[1]
PACKAGE_PATH = ROOT / "custom_nodes/comfyui-rdp03-unified-input"
PACKAGE_NAME = "_rdp03_unified_adapter_contract_tests"
package = types.ModuleType(PACKAGE_NAME)
package.__path__ = [str(PACKAGE_PATH)]
sys.modules[PACKAGE_NAME] = package
SPEC = importlib.util.spec_from_file_location(
    PACKAGE_NAME + ".nodes", PACKAGE_PATH / "nodes.py"
)
ADAPTER = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = ADAPTER
SPEC.loader.exec_module(ADAPTER)
AutoEncode = ADAPTER.RDP03UnifiedAutoEncode


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


class AutoEncodeTests(unittest.TestCase):
    def fake_registry(self, positive=None, context=None):
        if positive is None:
            positive = [["native-embedding", {"strength": 1.0, "mask": "native-mask"}]]
        if context is None:
            context = {
                "version": "0.3.0",
                "positive_ref": positive,
                "mode": "COUPLE",
                "text": "original encoder record",
                "branches": [{"name": "X", "queries": [{"token_indices": [4, 5]}]}],
                "evidence": {"pc_encoder": {"sha256": "unchanged-source-evidence"}},
            }
        delegated = Mock(return_value=(positive, context))
        module_name = PACKAGE_NAME + ".fake_original_rdp03"
        original_module = types.ModuleType(module_name)
        # A real file supplies provenance bytes, without importing RDP03.
        original_module.__file__ = __file__

        class FakeOriginalEncoder:
            def encode(self, **kwargs):
                return delegated(**kwargs)

        FakeOriginalEncoder.__module__ = module_name
        comfy_nodes = types.ModuleType("nodes")
        comfy_nodes.NODE_CLASS_MAPPINGS = {"RDP03Encode": FakeOriginalEncoder}
        return (
            {"nodes": comfy_nodes, module_name: original_module},
            delegated,
            positive,
            context,
        )

    def test_all_historical_cases_delegate_exact_original_text_and_queries(self):
        cases = json.loads(
            (ROOT / "tests/historical_prompt_cases.json").read_text(encoding="utf-8")
        )["cases"]
        self.assertEqual(len(cases), 12)
        for case in cases:
            with self.subTest(case=case.get("case_id", case.get("id"))):
                modules, delegated, positive, context = self.fake_registry()
                clip = object()
                expected = case["expected"]
                with patch.dict(sys.modules, modules):
                    returned = AutoEncode().encode(clip, case["text"])
                delegated.assert_called_once_with(
                    clip=clip,
                    text=case["text"],
                    global_terms=", ".join(expected["global_terms"]),
                    x_terms=", ".join(expected["x_terms"]),
                    y_terms=", ".join(expected["y_terms"]),
                    mode=expected["mode"],
                )
                self.assertIs(returned[0], positive)
                self.assertIs(returned[1], context)
                self.assertIs(context["positive_ref"], returned[0])
                self.assertIs(returned[2], case["text"])
                self.assertEqual(returned[2].encode("utf-8"), case["text"].encode("utf-8"))

    def test_metadata_is_additive_and_does_not_change_native_algorithm_fields(self):
        source = "\n  " + ADAPTER.DEFAULT_PROMPT + "\r\n"
        modules, delegated, positive, context = self.fake_registry()
        positive_before = copy.deepcopy(positive)
        context_before = copy.deepcopy(context)
        original_field_objects = dict(context)
        with patch.dict(sys.modules, modules):
            returned_positive, returned_context, returned_text = AutoEncode().encode(
                object(), source
            )
        self.assertIs(returned_positive, positive)
        self.assertIs(returned_context, context)
        self.assertIs(returned_text, source)
        self.assertEqual(positive, positive_before)
        self.assertEqual(set(context) - set(context_before), {"unified_input"})
        self.assertEqual(set(context_before) - set(context), set())
        for key, value in original_field_objects.items():
            self.assertIs(context[key], value)
            self.assertEqual(context[key], context_before[key])
        metadata = context["unified_input"]
        self.assertEqual(metadata["adapter_version"], ADAPTER.ADAPTER_VERSION)
        self.assertFalse(metadata["prompt_rewritten"])
        self.assertIs(metadata["configuration"]["positive_text"], source)
        self.assertEqual(
            metadata["positive_text_sha256"],
            hashlib.sha256(source.encode("utf-8")).hexdigest(),
        )
        self.assertEqual(
            metadata["source_sha256"],
            {
                "adapter_nodes": sha256(PACKAGE_PATH / "nodes.py"),
                "prompt_setup": sha256(PACKAGE_PATH / "prompt_setup.py"),
                "rdp03_nodes": sha256(__file__),
            },
        )
        delegated.assert_called_once()

    def test_parse_failure_happens_before_any_original_encoder_call(self):
        modules, delegated, _, _ = self.fake_registry()
        invalid = "3girls, white background, red hair"
        with patch.dict(sys.modules, modules):
            with self.assertRaises(ADAPTER.PromptSetupError):
                AutoEncode().encode(object(), invalid)
        delegated.assert_not_called()
        message = AutoEncode.VALIDATE_INPUTS(invalid)
        self.assertIsInstance(message, str)
        self.assertIn("two people", message)
        self.assertIn("Supported format", message)

    def test_missing_registered_rdp03_reports_dependency_before_encoding(self):
        comfy_nodes = types.ModuleType("nodes")
        comfy_nodes.NODE_CLASS_MAPPINGS = {}
        with patch.dict(sys.modules, {"nodes": comfy_nodes}):
            with self.assertRaisesRegex(RuntimeError, "RDP03Encode is not loaded"):
                AutoEncode().encode(object(), ADAPTER.DEFAULT_PROMPT)

    def test_original_context_identity_contract_is_enforced(self):
        for version, correct_reference in [("0.2.0", True), ("0.3.0", False)]:
            with self.subTest(version=version, correct_reference=correct_reference):
                positive = [["native-embedding", {}]]
                context = {
                    "version": version,
                    "positive_ref": positive if correct_reference else list(positive),
                }
                modules, delegated, _, _ = self.fake_registry(positive, context)
                with patch.dict(sys.modules, modules):
                    with self.assertRaisesRegex(RuntimeError, "Unexpected RDP03 encoder contract"):
                        AutoEncode().encode(object(), ADAPTER.DEFAULT_PROMPT)
                delegated.assert_called_once()
                self.assertNotIn("unified_input", context)

    def test_valid_input_validation_needs_no_comfyui_or_encoder_call(self):
        self.assertIs(AutoEncode.VALIDATE_INPUTS(ADAPTER.DEFAULT_PROMPT), True)


if __name__ == "__main__":
    unittest.main()
