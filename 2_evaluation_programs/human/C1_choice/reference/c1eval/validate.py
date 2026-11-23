"""Full Draft-07 validation followed by explicit, non-repairing semantic checks."""
import json
from jsonschema import Draft7Validator
from .common import SCHEMA, read_json

ATTRS = [f"Set_{target}_{part}_Correct" for target in "XY" for part in ("Hair", "eyes", "scarf", "sweater")]


def issue(code, field="", message=None):
    return {"code": code, "field": field, "message": message or code}


def parse(raw):
    def pairs(items):
        result = {}
        for k, v in items:
            if k in result:
                raise ValueError("duplicate_json_key")
            result[k] = v
        return result
    def constant(value):
        raise ValueError("nonfinite_json_number")
    return json.loads(raw, object_pairs_hook=pairs, parse_constant=constant)


def validate(obj):
    schema = read_json(SCHEMA)
    Draft7Validator.check_schema(schema)
    errors = sorted(Draft7Validator(schema).iter_errors(obj), key=lambda e: str(list(e.path)))
    if errors:
        return "schema_error", [issue("schema_" + e.validator,
                ".".join(map(str, e.absolute_path)), "Full Draft-07 validation failed") for e in errors]
    findings = []
    def flag(code, field=""):
        findings.append(issue(code, field))
    persons = [p["person_id"] for p in obj["Visible_Persons"]]
    count = obj["Character_Count"]["value"]
    foreign = obj["Foreign_Figure_Present"]["value"]
    assignments = obj["Target_Assignment"]
    if len(set(persons)) != len(persons):
        flag("duplicate_person_id", "Visible_Persons")
    if count is not None and count != len(persons):
        flag("count_list_disagreement", "Character_Count")
    if (count is not None and count > 2 or len(persons) > 2) and foreign == "no":
        flag("count_foreign_disagreement", "Foreign_Figure_Present")
    matched = []
    for target in "XY":
        a = assignments[target]
        if a["status"] == "matched":
            matched.append(a["person_id"])
            if a["person_id"] not in persons:
                flag("unlisted_person", f"Target_Assignment.{target}")
        for key in [k for k in ATTRS if k.startswith(f"Set_{target}_")]:
            value = obj[key]["value"]
            if a["status"] == "matched" and value == "not_applicable":
                flag("matched_but_na", key)
            if a["status"] == "uncertain" and value != "uncertain":
                flag("uncertain_identity_attribute_mismatch", key)
            if a["status"] == "not_applicable" and value != "not_applicable":
                flag("missing_identity_attribute_mismatch", key)
        if count == 2 and a["status"] == "not_applicable":
            flag("two_people_but_identity_na", f"Target_Assignment.{target}")
    if len(matched) != len(set(matched)):
        flag("shared_person", "Target_Assignment")
    spatial = obj["Spatial_Relationship"]["value"]
    background = obj["Background_Between"]["value"]
    if count == 2 and (spatial == "not_applicable" or background == "not_applicable"):
        flag("two_people_but_spatial_na", "Spatial_Relationship/Background_Between")
    if count is not None and count > 2 and len(matched) < 2:
        if spatial != "uncertain" or background != "uncertain":
            flag("ambiguous_multi_person_pair", "Spatial_Relationship/Background_Between")
    if (spatial == "not_applicable") != (background == "not_applicable"):
        flag("spatial_applicability_mismatch", "Spatial_Relationship/Background_Between")
    if count == 0:
        if any(a["status"] != "not_applicable" for a in assignments.values()):
            flag("zero_people_identity_not_na", "Target_Assignment")
        if spatial != "not_applicable" or background != "not_applicable":
            flag("zero_people_spatial_not_na", "Spatial_Relationship/Background_Between")
    if spatial in {"separated", "adjacent"} and len(persons) < 2:
        flag("distinct_pair_not_listed", "Visible_Persons/Spatial_Relationship")
    if len(persons) >= 2 and (spatial == "not_applicable" or background == "not_applicable"):
        flag("observed_pair_but_spatial_na", "Spatial_Relationship/Background_Between")
    if len(persons) > 2 and len(matched) < 2 and (spatial != "uncertain" or background != "uncertain"):
        flag("observed_multiple_pair_ambiguous", "Spatial_Relationship/Background_Between")
    # NA relation identifies the explicit normal-single-person case. A count of
    # one with merged/uncertain is not forced to NA: retain fused observations.
    if count == 1 and spatial == "not_applicable":
        statuses = sorted(a["status"] for a in assignments.values())
        if statuses not in (["matched", "not_applicable"], ["uncertain", "uncertain"]):
            flag("single_person_identity_pattern", "Target_Assignment")
    # Whitespace-only evidence is a blank answer, not a completed observation.
    def check_text(value, path=""):
        if isinstance(value, dict):
            for key, item in value.items():
                check_text(item, f"{path}.{key}" if path else key)
        elif isinstance(value, list):
            for i, item in enumerate(value):
                check_text(item, f"{path}.{i}")
        elif isinstance(value, str) and not value.strip():
            flag("blank_text", path)
    check_text(obj)
    return ("needs_review" if findings else "usable"), findings


def evaluate_raw(raw):
    try:
        obj = parse(raw)
    except (ValueError, TypeError):
        return None, "parse_error", [issue("invalid_json", message="JSON syntax, duplicate key or nonfinite number")]
    status, findings = validate(obj)
    return obj, status, findings
