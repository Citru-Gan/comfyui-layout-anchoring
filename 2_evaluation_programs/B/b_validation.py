"""Deterministic B3/B5/B7 validation and descriptive statistics.

No model, image, repair, retry, or inference calls. The caller supplies the frozen
Draft-07 schema. Raw observations are never altered. Technical status must come
from the execution layer; a prose answer is not heuristically called a refusal.
"""
from collections import Counter
import json
import math

from jsonschema import Draft7Validator


STATUSES = ("parsed", "parse_error", "missing_fields", "schema_error",
            "needs_review", "refusal", "timeout", "load_error", "execution_error", "interrupted")
EXTERNAL_STATUSES = {"refusal", "timeout", "load_error", "execution_error", "interrupted"}
ATTRIBUTES = ("Hair", "eyes", "sweater")


def targets(n):
    if type(n) is not int or n not in (3, 5, 7):
        raise ValueError("n must be 3, 5, or 7")
    return "ABCDEFG"[:n]


def fields(n):
    return [f"Set_{target}_{attr}_Correct"
            for target in targets(n) for attr in ATTRIBUTES]


def _pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON key: {key}")
        result[key] = value
    return result


def _reject_constant(value):
    raise ValueError(f"Non-finite JSON number: {value}")


def _finite_float(value):
    number = float(value)
    if not math.isfinite(number):
        raise ValueError(f"Non-finite JSON number: {value}")
    return number


def strict_loads(raw_text):
    """Parse exactly one JSON value, rejecting duplicate keys and nonfinite numbers."""
    if not isinstance(raw_text, str):
        raise TypeError("raw_text must be a string")
    return json.loads(raw_text, object_pairs_hook=_pairs,
                      parse_constant=_reject_constant, parse_float=_finite_float)


def _cross_errors(data, n):
    errors = []
    ids = [person["person_id"] for person in data["Visible_Persons"]]
    count = data["Character_Count"]["value"]
    foreign = data["Foreign_Figure_Present"]["value"]
    if len(ids) != len(set(ids)):
        errors.append("Visible_Persons: person_id values must be unique")
    if count is not None and count != len(ids):
        errors.append("Character_Count: explicit count differs from Visible_Persons length")
    if count is not None and count > n and foreign == "no":
        errors.append("Foreign_Figure_Present: explicit count above target contradicts no")
    matched = []
    for target in targets(n):
        assignment = data["Target_Assignment"][target]
        status = assignment["status"]
        person_id = assignment["person_id"]
        if status == "matched":
            if person_id not in ids:
                errors.append(f"Target_Assignment.{target}: foreign person_id {person_id}")
            matched.append(person_id)
        if count == n and status == "not_applicable":
            errors.append(f"Target_Assignment.{target}: correct count contradicts structural absence")
        if count == 0 and status != "not_applicable":
            errors.append(f"Target_Assignment.{target}: zero people requires not_applicable")
        for attr in ATTRIBUTES:
            field = f"Set_{target}_{attr}_Correct"
            value = data[field]["value"]
            if status in ("uncertain", "not_applicable") and value != status:
                errors.append(f"{field}: must follow identity status {status}")
            if status == "matched" and value == "not_applicable":
                errors.append(f"{field}: matched identity cannot have not_applicable attribute")
    if len(matched) != len(set(matched)):
        errors.append("Target_Assignment: matched person_id values must be one-to-one")
    return errors


def _derive(data, n):
    count = data["Character_Count"]["value"]
    foreign = data["Foreign_Figure_Present"]["value"]
    if (count is not None and count != n) or foreign == "yes":
        return "invalid", "not_applicable"
    if count != n or foreign != "no":
        return "uncertain", "uncertain"
    # Negative evidence on a matched target takes priority over uncertainty.
    if any(data["Target_Assignment"][target]["status"] == "matched"
           and any(data[f"Set_{target}_{attr}_Correct"]["value"] == "no"
                   for attr in ATTRIBUTES) for target in targets(n)):
        return "valid", 0
    if (all(data["Target_Assignment"][target]["status"] == "matched"
            for target in targets(n))
            and all(data[field]["value"] == "yes" for field in fields(n))):
        return "valid", 1
    return "valid", "uncertain"


def validate_response(raw_text, n, schema, technical_status=None):
    """Return a wrapper; only status='parsed' is usable for visual summaries.

    Schema violations are schema_error, or missing_fields when any required
    field is absent (including nested fields). Cross-field conflicts alone are
    needs_review. Explicit execution failure bypasses JSON parsing. No defaults
    are inserted, and the caller must preserve raw_text beside this wrapper.
    """
    targets(n)
    if technical_status is not None and technical_status not in EXTERNAL_STATUSES:
        raise ValueError(f"technical_status must be one of {sorted(EXTERNAL_STATUSES)}, or None")
    result = {"n": n, "status": None, "errors": [], "parsed": None,
              "composition": None, "A_attr": None}
    if technical_status is not None:
        result.update(status=technical_status,
                      errors=[f"Execution layer reported {technical_status}"])
        return result
    Draft7Validator.check_schema(schema)
    expected = set(fields(n)) | {"Visible_Persons", "Character_Count",
                                "Foreign_Figure_Present", "Target_Assignment"}
    if set(schema.get("required", [])) != expected:
        raise ValueError("supplied schema required fields do not match n")
    try:
        data = strict_loads(raw_text)
    except (TypeError, ValueError, RecursionError) as error:
        result.update(status="parse_error", errors=[str(error)])
        return result
    result["parsed"] = data
    errors = list(Draft7Validator(schema).iter_errors(data))
    if errors:
        result["status"] = ("missing_fields" if any(error.validator == "required"
                                                  for error in errors) else "schema_error")
        result["errors"] = [f"{error.json_path}: {error.message}" for error in errors]
        return result
    result["errors"] = _cross_errors(data, n)
    if result["errors"]:
        result["status"] = "needs_review"
        return result
    result["status"] = "parsed"
    result["composition"], result["A_attr"] = _derive(data, n)
    return result


def ratio(numerator, denominator):
    return {"numerator": numerator, "denominator": denominator,
            "value": numerator / denominator if denominator else None}


def summarize(records, n, N_design, N_available, N_scheduled):
    """Summarize one B variant, preserving every denominator explicitly.

    Pending scheduled inputs have no record and are counted in N_pending, never
    fabricated as technical failures. Each received input must have one record.
    Caller is responsible for deduplication by input ID and frozen source hashes.
    Tag synthetic wrappers record_kind='SYNTHETIC'; mixed corpora are rejected.
    """
    targets(n)
    records = list(records)
    for name, value in (("N_design", N_design), ("N_available", N_available),
                        ("N_scheduled", N_scheduled)):
        if type(value) is not int or value < 0:
            raise ValueError(f"{name} must be a nonnegative integer")
    if not len(records) <= N_scheduled <= N_available <= N_design:
        raise ValueError("require N_records <= N_scheduled <= N_available <= N_design")
    synthetic = [record.get("record_kind") == "SYNTHETIC" for record in records]
    if any(synthetic) and not all(synthetic):
        raise ValueError("SYNTHETIC records cannot be mixed with real/unmarked records")
    for record in records:
        if record.get("n") != n or record.get("status") not in STATUSES:
            raise ValueError("record variant/status differs from validator interface")
        if record["status"] == "parsed":
            if _cross_errors(record["parsed"], n):
                raise ValueError("parsed record contains cross-field conflicts")
            if _derive(record["parsed"], n) != (record["composition"], record["A_attr"]):
                raise ValueError("record derived endpoints do not match observations")
    usable = [record for record in records if record["status"] == "parsed"]
    composition = {state: sum(record["composition"] == state for record in usable)
                   for state in ("valid", "invalid", "uncertain")}
    valid = [record for record in usable if record["composition"] == "valid"]
    success = sum(record["A_attr"] == 1 for record in valid)
    fail = sum(record["A_attr"] == 0 for record in valid)
    uncertain = sum(record["A_attr"] == "uncertain" for record in valid)
    d_attr = success + fail
    v, inv, unk = (composition[key] for key in ("valid", "invalid", "uncertain"))
    per_field = {}
    for field in fields(n):
        counts = Counter(record["parsed"][field]["value"] for record in valid)
        per_field[field] = {state: counts[state] for state in
                            ("yes", "no", "uncertain", "not_applicable")}
        per_field[field]["correct_rate"] = ratio(counts["yes"], counts["yes"] + counts["no"])
    return {
        "record_kind": ("SYNTHETIC" if records and all(synthetic) else
                        "REAL" if records and all(record.get("record_kind") == "REAL"
                                                  for record in records) else "UNSPECIFIED"),
        "n": n, "N_design": N_design, "N_available": N_available,
        "N_scheduled": N_scheduled, "N_records": len(records),
        "N_pending": N_scheduled - len(records), "N_usable": len(usable),
        "technical_statuses": {status: sum(record["status"] == status for record in records)
                               for status in STATUSES},
        "composition": composition, "D_attr": d_attr,
        "attribute": {"success": success, "fail": fail, "uncertain": uncertain},
        "attribute_success_rate": ratio(success, d_attr), "SAFR": ratio(fail, d_attr),
        "CFR": ratio(inv, v + inv), "composition_coverage": ratio(v + inv, len(usable)),
        "composition_unknown_bounds": {"lower": ratio(inv, len(usable)),
                                       "upper": ratio(inv + unk, len(usable))},
        "attribute_success_bounds": {"lower": ratio(success, v),
                                     "upper": ratio(success + uncertain, v)},
        "attribute_endpoint_coverage": ratio(d_attr, v),
        "technical_coverage": ratio(len(usable), N_scheduled),
        "per_field": per_field,
        "bounds_note": "Descriptive bounds, not confidence intervals; attribute bounds apply only within composition-valid inputs.",
    }
