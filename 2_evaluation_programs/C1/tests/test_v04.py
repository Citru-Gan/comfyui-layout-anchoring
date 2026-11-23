import csv
import itertools
import json
from copy import deepcopy
from pathlib import Path
import socket
import tempfile
import unittest
from c1eval.common import ROOT, SPEC, PROMPT, HUMAN, SCHEMA, RULES, bindings, sha, read_json, no_network, verify_spec
from c1eval.validate import validate, evaluate_raw, ATTRS
from c1eval.derive import derive
from c1eval.analysis import analyze, export, csv_text
from c1eval.human import to_observation
from c1eval.compare import compare
from tests.fixtures import response, observation, identity, cases, dataset

no_network()


class ProtocolTests(unittest.TestCase):
    def test_approved_rules_hash(self):
        self.assertEqual(sha(RULES.read_bytes()),"152A5B3FDCD57A0BA4021A341643BD57C9282819BFF2A018BA7DA3F33BF63A2F")

    def test_all_spec_hashes(self):
        self.assertGreaterEqual(verify_spec(),10)

    def test_same_observer_rules_byte_for_byte(self):
        def extract(path):
            return path.read_text(encoding="utf-8").split("<!-- SHARED_OBSERVER_RULES_BEGIN -->\n")[1].split("<!-- SHARED_OBSERVER_RULES_END -->")[0]
        self.assertEqual(extract(PROMPT),extract(HUMAN))
        self.assertEqual(extract(PROMPT),(SPEC/"observer_rules_v0.4.md").read_text(encoding="utf-8"))

    def test_no_mask_coordinates_or_results_in_observer_core(self):
        core=(SPEC/"observer_rules_v0.4.md").read_text(encoding="utf-8")
        self.assertNotIn("x=[0.10",core)
        self.assertNotIn("44.90",core)
        self.assertNotIn("24.00%",core)

    def test_schema_mapping_and_no_defaults(self):
        s=read_json(SCHEMA);m=read_json(SPEC/"human/field_mapping_v0.4.json")
        self.assertEqual(len(s["required"]),14)
        self.assertEqual(set(s["required"]),set(m["fields"]))
        self.assertNotIn('"default":',json.dumps(s))

    def test_all_23_document_cases(self):
        items=cases();self.assertEqual(len(items),23)
        for item in items:
            with self.subTest(case=item["id"]):
                o=item["response"];status,_=validate(o);d=derive(o,status);exp=item["expected"]
                self.assertEqual(status,exp["record_status"])
                self.assertEqual(d["attribute_endpoint_status"],exp["A"])
                self.assertEqual(d["spatial_endpoint_status"],exp["S"])


class LogicTests(unittest.TestCase):
    def test_no_overrides_other_identity_unknown_both_directions(self):
        for target,other in (("X","Y"),("Y","X")):
            for part in ("Hair","eyes","scarf","sweater"):
                o=identity(response(),other,"uncertain");o[f"Set_{target}_{part}_Correct"]["value"]="no"
                self.assertEqual(derive(o)["attribute_endpoint_value"],0)
                self.assertTrue(derive(o)["in_D"])

    def test_unknown_identity_cannot_supply_no(self):
        o=identity(response(),"X","uncertain");o[ATTRS[0]]["value"]="no"
        self.assertEqual(validate(o)[0],"needs_review")
        self.assertFalse(derive(o,"usable")["in_D"])

    def test_attribute_priority_matrix(self):
        for values in itertools.product(("yes","no","uncertain"),repeat=4):
            o=response()
            for k,v in zip((ATTRS[0],ATTRS[2],ATTRS[5],ATTRS[7]),values):o[k]["value"]=v
            expected="failure" if "no" in values else "uncertain" if "uncertain" in values else "success"
            self.assertEqual(derive(o)["attribute_endpoint_status"],expected)

    def test_spatial_priority_matrix(self):
        for rel,bg in itertools.product(("separated","adjacent","merged","uncertain"),("yes","no","uncertain")):
            o=response();o["Spatial_Relationship"]["value"]=rel;o["Background_Between"]["value"]=bg
            expected="failure" if rel in {"adjacent","merged"} or bg=="no" else "success" if (rel,bg)==("separated","yes") else "uncertain"
            self.assertEqual(derive(o)["spatial_endpoint_status"],expected)

    def test_background_yes_is_not_isolation(self):
        o=response();o["Spatial_Relationship"]["value"]="adjacent"
        self.assertEqual(validate(o)[0],"usable");self.assertEqual(derive(o)["spatial_endpoint_value"],0)

    def test_zero_people_conflicts_precede_composition_gate(self):
        o=deepcopy(cases()[17]["response"])
        for k,v in (("Spatial_Relationship","separated"),("Background_Between","yes")):o[k]["value"]=v
        self.assertEqual(validate(o)[0],"needs_review")
        self.assertEqual(derive(o,"usable")["composition_status"],"needs_review")

    def test_zero_people_identity_must_be_na(self):
        o=deepcopy(cases()[17]["response"]);identity(o,"X","uncertain")
        self.assertEqual(validate(o)[0],"needs_review")

    def test_single_person_identity_patterns(self):
        for item in cases()[15:17]:self.assertEqual(validate(item["response"])[0],"usable")
        o=deepcopy(cases()[16]["response"]);identity(o,"X","not_applicable")
        self.assertEqual(validate(o)[0],"needs_review")

    def test_fusion_not_forced_na_by_count_one(self):
        o=deepcopy(cases()[18]["response"]);o["Character_Count"]["value"]=1;o["Visible_Persons"]=[{"person_id":"P1","location":"fused visible structure"}]
        self.assertEqual(validate(o)[0],"usable")
        self.assertEqual(derive(o)["spatial_endpoint_status"],"not_applicable")
        self.assertEqual(o["Spatial_Relationship"]["value"],"merged")

    def test_fusion_unknown_count_remains_unknown_endpoint(self):
        o=cases()[18]["response"];self.assertEqual(derive(o)["spatial_endpoint_status"],"uncertain")

    def test_observed_people_cannot_be_spatial_na_even_count_unknown(self):
        o=response();o["Character_Count"]["value"]=None
        for k in ("Spatial_Relationship","Background_Between"):o[k]["value"]="not_applicable"
        self.assertEqual(validate(o)[0],"needs_review")

    def test_multi_pair_ambiguity_and_foreign(self):
        o=cases()[19]["response"];self.assertEqual(validate(o)[0],"usable")
        o["Character_Count"]["value"]=None;o["Spatial_Relationship"]["value"]="separated"
        self.assertEqual(validate(o)[0],"needs_review")
        o=cases()[19]["response"];o["Foreign_Figure_Present"]["value"]="no"
        self.assertEqual(validate(o)[0],"needs_review")

    def test_no_repair_or_mutation(self):
        for item in cases():
            o=item["response"];before=deepcopy(o);validate(o);derive(o);self.assertEqual(o,before)

    def test_schema_types_extra_fields_and_empty_evidence(self):
        edits=[lambda o:o.pop(ATTRS[0]),lambda o:o.update(score=100),lambda o:o[ATTRS[0]].update(value=True),
               lambda o:o["Character_Count"].update(value=True),lambda o:o["Character_Count"].update(value=-1),
               lambda o:o["Character_Count"].update(value=1.5),lambda o:o[ATTRS[0]].update(evidence=""),
               lambda o:o["Target_Assignment"]["X"].update(person_id=None)]
        for edit in edits:
            o=response();edit(o);self.assertEqual(validate(o)[0],"schema_error")
        o=response();o[ATTRS[0]]["evidence"]=" \t ";self.assertEqual(validate(o)[0],"needs_review")

    def test_duplicate_json_keys_nonfinite_and_fences(self):
        for raw in ('{','{"a":1,"a":2}','{"a":NaN}','{"a":Infinity}','```json\n{}\n```'):
            self.assertEqual(evaluate_raw(raw)[1],"parse_error")
        self.assertEqual(evaluate_raw('[]')[1],"schema_error")

    def test_identity_conflicts(self):
        for mutation in (lambda o:o["Target_Assignment"]["Y"].update(person_id="P1"),
                         lambda o:o["Target_Assignment"]["X"].update(person_id="P9"),
                         lambda o:o["Visible_Persons"][1].update(person_id="P1")):
            o=response();mutation(o);self.assertEqual(validate(o)[0],"needs_review")


class AnalysisTests(unittest.TestCase):
    def test_fixed_V_sensitivity_example(self):
        objects=[response() for _ in range(5)]
        objects[1]["Spatial_Relationship"]["value"]="adjacent"
        objects[2][ATTRS[0]]["value"]="no"
        objects[3][ATTRS[0]]["value"]="uncertain";objects[3]["Spatial_Relationship"]["value"]="adjacent"
        objects[4]["Spatial_Relationship"]["value"]="uncertain"
        result=analyze(dataset(objects));s=result["summary"][0];b=result["sensitivity"][0]
        self.assertEqual((s["V"],s["D"]),(5,3));self.assertEqual([b[k] for k in ("n11","n10","n01","n00")],[1,1,1,0])
        self.assertAlmostEqual(s["attribute_success_rate_D"],2/3);self.assertAlmostEqual(s["spatial_success_rate_D"],2/3)
        self.assertEqual((b["difference_lower_pp_V"],b["difference_upper_pp_V"]),(0,40))

    def test_empty_V_and_D_are_null(self):
        s=analyze(dataset([cases()[15]["response"]]))["summary"][0]
        self.assertEqual(s["V"],0);self.assertIsNone(s["attribute_success_rate_D"])
        o=response();o[ATTRS[0]]["value"]="uncertain"
        s=analyze(dataset([o]))["summary"][0];self.assertEqual((s["V"],s["D"]),(1,0));self.assertIsNone(s["difference_pp_D"])

    def test_technical_states_and_schema_errors_accounted(self):
        d=dataset([response() for _ in range(9)])
        for r,status in zip(d["records"],("not_attempted","refused","timeout","transport_error","image_unavailable")):
            r.update(transport_status=status,raw_response=None)
        d["records"][5]["raw_response"]="{"
        d["records"][6]["raw_response"]="{}"
        o=response();o[ATTRS[0]]["value"]="not_applicable";d["records"][7]["raw_response"]=json.dumps(o)
        s=analyze(d)["summary"][0]
        self.assertEqual((s["N_total"],s["N_usable"],s["N_returned_images"]),(9,1,4))
        self.assertEqual(s["publication_status"],"provisional")
        for k in ("not_attempted","refused","timeout","transport_error","image_unavailable","parse_error","schema_error","needs_review"):
            self.assertEqual(s["N_"+k],1)

    def test_wrong_protocol_hash_version_and_instruction_rejected(self):
        for key,value in (("protocol_version","common-rules-v0.3"),("protocol_sha256","0"*64),("schema_sha256","0"*64),("instruction_sha256","0"*64)):
            d=dataset([response()]);d[key]=value
            with self.assertRaises(ValueError):analyze(d)

    def test_duplicate_and_missing_ids_rejected(self):
        d=dataset([response(),response()]);d["records"][1]["image_id"]=d["records"][0]["image_id"]
        with self.assertRaisesRegex(ValueError,"DUPLICATE"):analyze(d)
        d=dataset([response(),response()]);d["records"].pop()
        with self.assertRaisesRegex(ValueError,"INCOMPLETE"):analyze(d)

    def test_data_kind_cannot_mislabel_synthetic(self):
        d=dataset([response()]);d["data_kind"]="REAL"
        with self.assertRaisesRegex(ValueError,"DATA_KIND"):analyze(d)

    def test_human_vlm_use_identical_endpoint_engine(self):
        mapping=read_json(SPEC/"human/field_mapping_v0.4.json")
        for item in cases():
            original=item["response"];answers=deepcopy(original)
            for field,rule in mapping["fields"].items():
                if rule["options"] is not None:
                    rev={v:k for k,v in rule["options"].items()};answers[field]["value"]=rev[answers[field]["value"]]
            rev={v:k for k,v in mapping["assignment_options"].items()}
            for t in "XY":answers["Target_Assignment"][t]["status"]=rev[answers["Target_Assignment"][t]["status"]]
            if answers["Character_Count"]["value"] is None:answers["Character_Count"]["value"]="无法确定"
            converted=to_observation(answers);self.assertEqual(converted,original)
            human=analyze(dataset([converted],"HUMAN"))["rows"][0];vlm=analyze(dataset([original]))["rows"][0]
            for key in ("composition_status","attribute_endpoint_status","spatial_endpoint_status","in_V","in_D"):
                self.assertEqual(human[key],vlm[key])

    def test_human_blank_is_not_unknown(self):
        with self.assertRaises(ValueError):to_observation({})
        o=response();o[ATTRS[0]]["value"]=""
        with self.assertRaises(ValueError):to_observation(o)

    def test_human_count_requires_explicit_answer(self):
        mapping=read_json(SPEC/"human/field_mapping_v0.4.json")
        o=response()
        for field,rule in mapping["fields"].items():
            if rule["options"] is not None:
                o[field]["value"]={v:k for k,v in rule["options"].items()}[o[field]["value"]]
        for t in "XY":o["Target_Assignment"][t]["status"]="匹配明确"
        for value in (None,"",True,-1,"2"):
            o["Character_Count"]["value"]=value
            with self.assertRaisesRegex(ValueError,"HUMAN_COUNT"):to_observation(o)
        o["Character_Count"]["value"]="无法确定"
        self.assertIsNone(to_observation(o)["Character_Count"]["value"])

    def test_export_json_csv_consistency_and_no_overwrite(self):
        with tempfile.TemporaryDirectory(dir=ROOT/"tmp") as temp:
            dest=Path(temp)/"export";d=dataset([x["response"] for x in cases()]);result=export(d,dest)
            self.assertEqual(read_json(dest/"input_dataset.json"),d)
            self.assertEqual(read_json(dest/"analysis.json"),result)
            for name in ("rows","summary","sensitivity","issues"):
                with (dest/(name+".csv")).open(encoding="utf-8-sig",newline="") as f:rows=list(csv.DictReader(f))
                self.assertEqual(len(rows),len(result[name]))
                for csvrow,jsonrow in zip(rows,result[name]):
                    for key,value in jsonrow.items():self.assertEqual(csvrow[key],"" if value is None else str(value))
            for name,digest in read_json(dest/"SHA256.json").items():self.assertEqual(sha((dest/name).read_bytes()),digest)
            with self.assertRaises(FileExistsError):export(d,dest)

    def test_csv_formula_protection(self):
        self.assertIn("'=CMD",csv_text([{"image_id":"=CMD"}]))

    def test_paired_comparison_separate_coverage_and_values(self):
        v=dataset([response(),response(),response()])
        o=response();o[ATTRS[0]]["value"]="no"
        h=dataset([response(),o],"HUMAN")
        result=compare(v,h);group=result["by_condition"][0]
        self.assertEqual(result["paired_images"],2)
        self.assertEqual(result["vlm_only_ids"],["SYNTHETIC_003"])
        hair=next(f for f in group["fields"] if f["field"]==ATTRS[0])
        self.assertEqual(hair["agreement_rate"],0.5)
        self.assertEqual(group["endpoints"]["attribute"]["n_agree"],1)

    def test_comparison_rejects_other_image_or_condition(self):
        for key,value in (("image_sha256","0"*64),("condition","MASK")):
            v=dataset([response()]);h=dataset([response()],"HUMAN");h["records"][0][key]=value
            with self.assertRaises(ValueError):compare(v,h)

    def test_comparison_unknown_not_dropped(self):
        o=response();o[ATTRS[0]]["value"]="uncertain"
        result=compare(dataset([response()]),dataset([o],"HUMAN"))["by_condition"][0]
        field=result["fields"][0]
        self.assertEqual(field["n_human_uncertain"],1)
        self.assertEqual(field["n_yes_no_pair"],0)
        self.assertEqual(result["endpoints"]["attribute"]["n_paired_binary"],0)
        self.assertEqual(len(result["endpoints"]["attribute"]["excluded"]),1)

    def test_local_person_ids_not_compared_across_raters(self):
        o=response();o["Visible_Persons"][0]["person_id"]="P9";o["Target_Assignment"]["X"]["person_id"]="P9"
        result=compare(dataset([response()]),dataset([o],"HUMAN"))
        self.assertTrue(all(f["agreement_rate"]==1 for f in result["by_condition"][0]["fields"]))

    def test_network_guard(self):
        with self.assertRaisesRegex(RuntimeError,"NETWORK_DISABLED"):socket.create_connection(("127.0.0.1",80))
        with self.assertRaisesRegex(RuntimeError,"NETWORK_DISABLED"):socket.getaddrinfo("example.com",443)


if __name__ == "__main__":
    unittest.main()
