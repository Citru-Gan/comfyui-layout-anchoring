"""Behavior tests; no ComfyUI, torch, GPU, or generation imports."""

import importlib.util
import json
from pathlib import Path
import sys
import unittest


MODULE_PATH = (
    Path(__file__).resolve().parents[1]
    / "custom_nodes/comfyui-rdp03-unified-input/prompt_setup.py"
)
SPEC = importlib.util.spec_from_file_location("rdp03_prompt_setup", MODULE_PATH)
MODULE = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = MODULE
SPEC.loader.exec_module(MODULE)
prepare_prompt = MODULE.prepare_prompt
PromptSetupError = MODULE.PromptSetupError

GLOBAL = "2girls, simple background, white background, looking at viewer, "
X = "((girlA:1.1), red hair, green eyes, brown scarf, blue sweater)"
Y = "((girlB:1.1), blue hair, brown eyes, green scarf, red sweater)"


def regional(mode):
    if mode == "COUPLE":
        return GLOBAL + "COUPLE(0.10 0.35, 0.20 0.80, 1.00) " + X + ", COUPLE(0.65 0.90, 0.20 0.80, 1.00) " + Y
    return GLOBAL + "AND " + X + f" {mode}(0.00 0.50, 0.00 1.00, 1.00) AND " + Y + f" {mode}(0.50 1.00, 0.00 1.00, 1.00)"


class PreparePromptTests(unittest.TestCase):
    def test_baseline_exact_queries(self):
        result = prepare_prompt(GLOBAL + X + ", " + Y)
        self.assertEqual(result["mode"], "BASELINE")
        self.assertEqual(result["global_terms"], ["white background"])
        self.assertEqual(result["x_terms"], ["red hair", "green eyes", "brown scarf", "blue sweater"])
        self.assertEqual(result["y_terms"], ["blue hair", "brown eyes", "green scarf", "red sweater"])
        self.assertEqual(result["resolution_report"]["query_count"], 9)

    def test_regional_modes_and_geometry_not_rewritten(self):
        for mode in ("COUPLE", "MASK", "AREA"):
            with self.subTest(mode=mode):
                source = regional(mode)
                result = prepare_prompt(source)
                self.assertEqual(result["mode"], mode)
                self.assertEqual(result["positive_text"], source)
                self.assertEqual(result["x_terms"][0], "red hair")
                self.assertEqual(result["y_terms"][-1], "red sweater")
                if mode == "AREA":
                    self.assertIn("AREA(0.50 1.00", result["positive_text"])

    def test_original_text_bytes_and_whitespace_preserved(self):
        source = "\n  " + GLOBAL + X + ",\r\n  " + Y + " \n"
        result = prepare_prompt(source)
        self.assertEqual(result["positive_text"].encode("utf-8"), source.encode("utf-8"))

    def test_named_s2_people_and_different_clothes(self):
        x = "((hatsune miku:1.1), (standing on the left:1.2), aqua hair, aqua eyes, grey shirt, blue skirt)"
        y = "((hakurei reimu:1.1), (standing on the right:1.2), brown hair, brown eyes, white shirt, red skirt)"
        for source in (GLOBAL + x + ", " + y, GLOBAL + "COUPLE(0 .5,0 1,1) " + x + ", COUPLE(.5 1,0 1,1) " + y):
            with self.subTest(source=source):
                result = prepare_prompt(source)
                self.assertEqual(result["x_terms"], ["aqua hair", "aqua eyes", "grey shirt", "blue skirt"])
                self.assertEqual(result["y_terms"], ["brown hair", "brown eyes", "white shirt", "red skirt"])

    def test_qualifiers_and_arbitrary_color_words_are_retained(self):
        x = "((girlA:1.1), long ice-blue hair, chartreuse eyes, burnt sienna scarf, very dark teal sweater)"
        y = "((girlB:1.1), silver hair, violet eyes, ivory scarf, magenta sweater)"
        result = prepare_prompt(GLOBAL + x + ", " + y)
        self.assertEqual(result["x_terms"], ["long ice-blue hair", "chartreuse eyes", "burnt sienna scarf", "very dark teal sweater"])

    def test_weighted_attribute_queries_keep_phrase_words(self):
        source = GLOBAL + X.replace("red hair", "(dark red hair:1.2)") + ", " + Y
        self.assertEqual(prepare_prompt(source)["x_terms"][0], "dark red hair")
        self.assertEqual(prepare_prompt(source)["positive_text"], source)

    def test_explicit_flat_person_markers(self):
        source = GLOBAL + "girlA, red hair, green eyes, girlB, blue hair, brown eyes"
        result = prepare_prompt(source)
        self.assertEqual(result["x_terms"], ["red hair", "green eyes"])
        self.assertEqual(result["y_terms"], ["blue hair", "brown eyes"])

    def test_regional_same_phrase_in_distinct_branches_is_allowed(self):
        source = regional("COUPLE").replace("blue hair", "red hair")
        result = prepare_prompt(source)
        self.assertEqual(result["x_terms"][0], "red hair")
        self.assertEqual(result["y_terms"][0], "red hair")

    def test_baseline_repeated_phrase_is_rejected(self):
        source = (GLOBAL + X + ", " + Y).replace("blue hair", "red hair")
        with self.assertRaisesRegex(PromptSetupError, "unique occurrence"):
            prepare_prompt(source)

    def test_baseline_subphrase_ambiguity_is_rejected(self):
        source = (GLOBAL + X + ", " + Y).replace("blue hair", "dark red hair")
        with self.assertRaisesRegex(PromptSetupError, "not unique"):
            prepare_prompt(source)

    def test_three_people_are_rejected(self):
        for source in (
            (GLOBAL + X + ", " + Y).replace("2girls", "3girls"),
            GLOBAL + X + ", " + Y + ", ((girlC:1.1), pink hair, gold eyes)",
            GLOBAL + "girlA, red hair, girlB, blue hair, girlC, pink hair",
            (GLOBAL + X + ", " + Y).replace("2girls", "three girls"),
            (GLOBAL + X + ", " + Y).replace("2girls", "2girls, 1boy"),
        ):
            with self.subTest(source=source), self.assertRaises(PromptSetupError):
                prepare_prompt(source)

    def test_mixed_modes_and_wrong_number_of_regions_rejected(self):
        for source in (
            regional("COUPLE").replace("COUPLE", "MASK", 1),
            regional("COUPLE") + " COUPLE(0 .1,0 1,1) ((girlC:1), pink hair)",
            GLOBAL + "COUPLE(0 .5,0 1,1) " + X,
            GLOBAL + "AND " + X + " MASK(0 .5,0 1,1)",
        ):
            with self.subTest(source=source), self.assertRaises(PromptSetupError):
                prepare_prompt(source)

    def test_dynamic_syntax_and_unknown_functions_rejected(self):
        baseline = GLOBAL + X + ", " + Y
        for suffix in (" [red:blue:0.5]", " <lora:test:1>", " {red|blue}", " __hair__", " BREAK", " AVG(red,blue)", " FOO(1)"):
            with self.subTest(suffix=suffix), self.assertRaises(PromptSetupError):
                prepare_prompt(baseline + suffix)

    def test_ambiguous_person_or_attribute_structure_rejected(self):
        invalid = (
            GLOBAL + "red hair, green eyes, blue hair, brown eyes",
            GLOBAL + "((girlA:1.1), red hair and blue eyes), " + Y,
            GLOBAL + "((girlA:1.1), hair, green eyes), " + Y,
            GLOBAL + "((girlA:1.1), long hair), " + Y,
            GLOBAL + "((girlA:1.1), red hair, blonde hair), " + Y,
            GLOBAL + "((girlA:1.1), red hair, blue wings), " + Y,
            GLOBAL + X + ", mysterious extra words, " + Y,
            GLOBAL + X + ", " + Y + ", extra scene text",
        )
        for source in invalid:
            with self.subTest(source=source), self.assertRaises(PromptSetupError):
                prepare_prompt(source)

    def test_background_selection_and_missing_global_scene(self):
        source = GLOBAL.replace("white background", "warm beige background") + X + ", " + Y
        self.assertEqual(prepare_prompt(source)["global_terms"], ["warm beige background"])
        with self.assertRaises(PromptSetupError):
            prepare_prompt(X + ", " + Y)
        with self.assertRaises(PromptSetupError):
            prepare_prompt(GLOBAL.replace("simple background", "black background") + X + ", " + Y)

    def test_no_silent_fixed_nine_phrase_fallback(self):
        result = prepare_prompt(GLOBAL + "((girlA:1.1), copper hair), ((girlB:1.1), platinum hair)")
        self.assertEqual(result["x_terms"], ["copper hair"])
        self.assertEqual(result["y_terms"], ["platinum hair"])
        self.assertEqual(result["resolution_report"]["query_count"], 3)

    def test_errors_explain_supported_format(self):
        with self.assertRaisesRegex(PromptSetupError, "Supported format: two people"):
            prepare_prompt("an arbitrary natural-language paragraph")

    def test_module_has_no_generation_dependencies(self):
        # The parser imports only these standard-library modules.
        import ast
        tree = ast.parse(MODULE_PATH.read_text(encoding="utf-8"))
        imports = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imports.extend(item.name.split(".")[0] for item in node.names)
            elif isinstance(node, ast.ImportFrom):
                imports.append(node.module.split(".")[0])
        self.assertLessEqual(set(imports), {"__future__", "re", "typing"})

    def test_historical_prompt_cases(self):
        fixture = Path(__file__).with_name("historical_prompt_cases.json")
        cases = json.loads(fixture.read_text(encoding="utf-8"))["cases"]
        self.assertEqual(len(cases), 12)
        for case in cases:
            with self.subTest(case=case.get("case_id", case.get("id"))):
                result = prepare_prompt(case["text"])
                for key in ("mode", "global_terms", "x_terms", "y_terms", "positive_text"):
                    self.assertEqual(result[key], case["expected"][key])
                self.assertEqual(result["positive_text"].encode("utf-8"), case["text"].encode("utf-8"))


if __name__ == "__main__":
    unittest.main()
