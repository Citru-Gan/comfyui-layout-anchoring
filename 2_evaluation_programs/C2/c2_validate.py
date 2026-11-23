"""C2 round2-v0.1 runtime checks and descriptive statistics. No model calls.

validate(response, frozen_schema) -> list[str]
derive(response, frozen_schema) -> endpoints (raises on unresolved structure).
aggregate(records, schemas_by_condition) -> condition reports.

Each aggregate record is {image_id, condition, status, response?}.
status is 'ok', 'pending', or a nonempty explicit technical-failure category.
'ok' requires a valid response; failed/pending rows cannot supply a response.
Use one record per planned image; no records are silently discarded.
Ratios are fractions, not percentages. Undefined rates/bounds are JSON null.
"""
from __future__ import annotations

import argparse
import copy
import json
from collections import Counter
from pathlib import Path

from jsonschema import Draft7Validator
from jsonschema.exceptions import SchemaError

import xy_base_validator as base

ResponseValidationError = base.ResponseValidationError
ATTRS = tuple(f"Set_{t}_{a}_Correct" for t in ("X", "Y")
              for a in ("Hair", "eyes", "scarf", "sweater"))
DIRECTIONS = {
    "X_to_Y": tuple(f"X_{a}_In_Y_Exclusive" for a in ("Hair", "eyes", "scarf", "sweater")),
    "Y_to_X": tuple(f"Y_{a}_In_X_Exclusive" for a in ("Hair", "eyes", "scarf", "sweater")),
}
LEAKAGE = tuple(k for keys in DIRECTIONS.values() for k in keys)
XY_KEYS = tuple(base.BASE_FIELDS) + ATTRS
EXPECTED = set(XY_KEYS + LEAKAGE)
BASE_SCHEMA = base._read_json(Path(__file__).with_name("xy_base_schema.json"))


def _strict_schema():
    schema = copy.deepcopy(BASE_SCHEMA)
    for key in LEAKAGE:
        schema["properties"][key] = base._observation(["yes", "no", "uncertain"])
    schema["required"] = list(XY_KEYS + LEAKAGE)
    return schema


def validate(response, schema):
    """Structural validation, fixed C2 field contract, then XY cross-field checks."""
    if not isinstance(schema, dict):
        return ["schema: expected a JSON object"]
    errors = base._external_refs(schema)
    if errors:
        return errors
    try:
        Draft7Validator.check_schema(schema)
    except SchemaError as exc:
        return [f"schema: {exc.message}"]
    if (set(schema.get("properties", {})) != EXPECTED
            or set(schema.get("required", [])) != EXPECTED
            or schema.get("additionalProperties") is not False):
        return ["contract: C2 schema must require exactly the 20 frozen fields"]
    for label, current in (("schema", schema), ("contract", _strict_schema())):
        errors = [
            f"{label} {base._path(e.absolute_path)}: {e.message}"
            for e in Draft7Validator(current).iter_errors(response)
        ]
        if errors:
            return errors
    projected = {key: response[key] for key in XY_KEYS}
    errors = base.validate(projected, BASE_SCHEMA)
    errors.extend(base._blank_text({key: response[key] for key in LEAKAGE}))
    return errors


def _or(values):
    """Three-state OR with positive precedence; rejects every other value."""
    values = list(values)
    if not values or any(v not in ("yes", "no", "uncertain") for v in values):
        raise ValueError("OR requires nonempty yes/no/uncertain observations")
    return 1 if "yes" in values else 0 if all(v == "no" for v in values) else "uncertain"


def derive(response, schema):
    errors = validate(response, schema)
    if errors:
        raise ResponseValidationError(errors)
    out = base.derive({key: response[key] for key in XY_KEYS})
    raw = {name: _or(response[key]["value"] for key in keys)
           for name, keys in DIRECTIONS.items()}
    raw["overall"] = (
        1 if 1 in raw.values() else 0 if all(v == 0 for v in raw.values()) else "uncertain"
    )
    comp = out["composition_status"]
    conditional = {
        name: ("not_applicable" if comp == "invalid" else
               "uncertain" if comp == "uncertain" else value)
        for name, value in raw.items()
    }
    out["leakage_raw"] = raw
    out["leakage_conditional"] = conditional
    return out


def _rate(n, d):
    return n / d if d else None


def _endpoint(values, fixed_v):
    counts = Counter(values)
    if set(counts) - {0, 1, "uncertain"} or sum(counts.values()) != fixed_v:
        raise ValueError("Endpoint summary must contain exactly the valid-composition set")
    d = counts[0] + counts[1]
    return {
        "V": fixed_v, "D": d, "event_1": counts[1], "event_0": counts[0],
        "uncertain": counts["uncertain"], "event_rate": _rate(counts[1], d),
        "determinate_coverage_within_V": _rate(d, fixed_v),
        "fixed_V_bounds_not_CI": [
            _rate(counts[1], fixed_v),
            _rate(counts[1] + counts["uncertain"], fixed_v),
        ],
    }


def aggregate(records, schemas_by_condition):
    """Aggregate full planned records, never impute technical failures.

    Four-cell keys mean A_attr first, overall leakage L second; L=1 is leakage,
    NOT spatial success. Table uses only jointly determinate valid images.
    """
    records = list(records)
    ids = []
    grouped = {}
    for row in records:
        if not isinstance(row, dict):
            raise ValueError("Record must be an object")
        image_id, condition, status = (
            row.get("image_id"), row.get("condition"), row.get("status"))
        if not isinstance(image_id, str) or not image_id.strip():
            raise ValueError("Each planned row requires a nonempty image_id")
        if condition not in schemas_by_condition:
            raise ValueError(f"Unknown condition: {condition}")
        if not isinstance(status, str) or not status.strip():
            raise ValueError("Missing explicit technical status")
        if status != "ok" and row.get("response") is not None:
            raise ValueError("Non-ok row cannot contribute a response")
        ids.append(image_id)
        grouped.setdefault(condition, []).append(row)
    if len(ids) != len(set(ids)):
        raise ValueError("Duplicate image_id in planned records")

    reports = {}
    for condition, rows in grouped.items():
        status_counts = Counter(row["status"] for row in rows)
        usable = []
        for row in rows:
            if row["status"] == "ok":
                response = row.get("response")
                derived = derive(response, schemas_by_condition[condition])
                usable.append((row["image_id"], response, derived))
        comp = Counter(d["composition_status"] for _, _, d in usable)
        valid = [(i, r, d) for i, r, d in usable if d["composition_status"] == "valid"]
        v, n = len(valid), len(usable)
        attributes = _endpoint((d["attribute_success"] for _, _, d in valid), v)
        attributes["SAFR"] = _rate(attributes["event_0"], attributes["D"])
        leak = {
            direction: _endpoint(
                (d["leakage_conditional"][direction] for _, _, d in valid), v)
            for direction in ("X_to_Y", "Y_to_X", "overall")
        }
        fields = {}
        for key in ATTRS + LEAKAGE:
            count = Counter(response[key]["value"] for _, response, _ in valid)
            denominator = count["yes"] + count["no"]
            fields[key] = {
                "V": v, "yes": count["yes"], "no": count["no"],
                "uncertain": count["uncertain"], "not_applicable": count["not_applicable"],
                "D": denominator, "yes_rate": _rate(count["yes"], denominator),
            }
        cells = {f"A{a}_L{l}": 0 for a in (0, 1) for l in (0, 1)}
        paired_ids = []
        for image_id, _, d in valid:
            a, l = d["attribute_success"], d["leakage_conditional"]["overall"]
            if a in (0, 1) and l in (0, 1):
                cells[f"A{a}_L{l}"] += 1
                paired_ids.append(image_id)
        joint_d = len(paired_ids)
        determinate_comp = comp["valid"] + comp["invalid"]
        reports[condition] = {
            "N_planned": len(rows),
            "N_attempted": len(rows) - status_counts["pending"],
            "N_usable": n,
            "N_pending": status_counts["pending"],
            "technical_status_counts": dict(sorted(status_counts.items())),
            "technical_missing_attempted": len(rows) - status_counts["pending"] - n,
            "composition": {
                "valid": comp["valid"], "invalid": comp["invalid"],
                "uncertain": comp["uncertain"], "D": determinate_comp,
                "CFR": _rate(comp["invalid"], determinate_comp),
                "determinate_coverage_within_usable": _rate(determinate_comp, n),
                "usable_bounds_not_CI": [
                    _rate(comp["invalid"], n),
                    _rate(comp["invalid"] + comp["uncertain"], n)],
            },
            "attribute": attributes,
            "leakage": leak,
            "paired_attribute_leakage": {
                "D": joint_d, "cells": cells, "image_ids": paired_ids,
                "attribute_success_rate": _rate(cells["A1_L0"] + cells["A1_L1"], joint_d),
                "leakage_rate": _rate(cells["A0_L1"] + cells["A1_L1"], joint_d),
                "interpretation": "A=attribute success; L=leakage (not spatial success)",
            },
            "field_level_valid_composition_only": fields,
        }
    return reports


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--schema", type=Path, required=True)
    parser.add_argument("--response", type=Path, required=True)
    args = parser.parse_args()
    try:
        schema, response = base._read_json(args.schema), base._read_json(args.response)
        errors = validate(response, schema)
        report = {"valid": not errors, "errors": errors}
        if not errors:
            report["derived"] = derive(response, schema)
        print(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False))
        return 0 if not errors else 2
    except (OSError, ValueError) as exc:
        print(json.dumps({"valid": False, "errors": [str(exc)]}, ensure_ascii=False))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
