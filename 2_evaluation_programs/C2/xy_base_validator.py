"""Local validation and endpoint derivation for two-target supplement responses.

No model calls, network transport, input modification, or result-file writes.
Requires jsonschema. JSON Schema validation precedes cross-field checks.
Only X/Y, four attributes each, are supported; attribute names are discovered,
so scarf/sweater and shirt/skirt protocols cannot silently share wrong keys.

validate(response, schema) -> list[str]
derive(response) -> {"composition_status": ..., "attribute_success": ...}

derive refuses structurally or logically invalid responses. It does not assess
whether the visible evidence is correct. Technical failures must remain separate
run records, not artificial observation dictionaries.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

try:
    from jsonschema import Draft7Validator
    from jsonschema.exceptions import SchemaError
except ImportError as exc:
    raise ImportError(
        "This validator requires the jsonschema package; no automatic install is performed."
    ) from exc


TARGETS = ("X", "Y")
BASE_FIELDS = (
    "Visible_Persons",
    "Character_Count",
    "Foreign_Figure_Present",
    "Target_Assignment",
)
ATTRIBUTE_KEY = re.compile(r"^Set_([XY])_([A-Za-z][A-Za-z0-9_]*)_Correct$")


class ResponseValidationError(ValueError):
    """A response must not receive an endpoint while validation is unresolved."""

    def __init__(self, errors: list[str]):
        self.errors = errors
        super().__init__("Response requires review: " + "; ".join(errors))


def _path(parts: Any) -> str:
    return "$" + "".join(
        f"[{part}]" if isinstance(part, int) else f".{part}" for part in parts
    )


def _groups(keys: Any) -> tuple[dict[str, list[str]], list[str]]:
    groups: dict[str, list[str]] = {target: [] for target in TARGETS}
    suffixes: dict[str, set[str]] = {target: set() for target in TARGETS}
    for key in keys:
        if isinstance(key, str):
            match = ATTRIBUTE_KEY.fullmatch(key)
            if match:
                target, suffix = match.groups()
                groups[target].append(key)
                suffixes[target].add(suffix)
    errors = []
    if any(len(groups[target]) != 4 for target in TARGETS):
        errors.append(
            "contract: exactly four attributes for each of X/Y (eight total) are required"
        )
    if suffixes["X"] != suffixes["Y"]:
        errors.append("contract: X and Y must have the same attribute field suffixes")
    return groups, errors


def _external_refs(node: Any, parts: tuple[Any, ...] = ()) -> list[str]:
    errors = []
    if isinstance(node, dict):
        for key, value in node.items():
            if key == "$ref" and (
                not isinstance(value, str) or not value.startswith("#")
            ):
                errors.append(
                    f"schema {_path(parts + (key,))}: only in-document references are allowed"
                )
            else:
                errors.extend(_external_refs(value, parts + (key,)))
    elif isinstance(node, list):
        for index, value in enumerate(node):
            errors.extend(_external_refs(value, parts + (index,)))
    return errors


def _blank_text(node: Any, parts: tuple[Any, ...] = ()) -> list[str]:
    errors = []
    if isinstance(node, dict):
        for key, value in node.items():
            if key in ("evidence", "location") and isinstance(value, str) and not value.strip():
                errors.append(f"cross-field {_path(parts + (key,))}: blank text is not evidence")
            errors.extend(_blank_text(value, parts + (key,)))
    elif isinstance(node, list):
        for index, value in enumerate(node):
            errors.extend(_blank_text(value, parts + (index,)))
    return errors


def validate(response: Any, schema: Any) -> list[str]:
    """Return schema/contract/cross-field errors without changing either input.

    All errors are diagnostic strings. Schema errors stop semantic checks, so
    malformed or missing observations cannot be treated as visual uncertainty.
    External schema references are rejected before the validator can resolve any.
    """
    if not isinstance(schema, dict):
        return ["schema: expected a JSON object"]
    errors = _external_refs(schema)
    if errors:
        return errors
    try:
        Draft7Validator.check_schema(schema)
    except SchemaError as exc:
        return [f"schema {_path(exc.path)}: {exc.message}"]

    properties = schema.get("properties", {})
    if not isinstance(properties, dict):
        return ["contract: top-level schema properties must be an object"]
    groups, errors = _groups(properties)
    expected = set(BASE_FIELDS) | set(groups["X"]) | set(groups["Y"])
    if set(properties) != expected:
        errors.append("contract: schema must contain only base observations and eight X/Y attributes")
    if set(schema.get("required", [])) != expected:
        errors.append("contract: every base observation and attribute must be required")
    if schema.get("additionalProperties") is not False:
        errors.append("contract: additionalProperties must be false at the top level")
    if errors:
        return errors

    try:
        structural = list(Draft7Validator(schema).iter_errors(response))
    except Exception as exc:
        return [f"schema validation failed: {type(exc).__name__}: {exc}"]
    if structural:
        return [
            f"schema {_path(error.absolute_path)}: {error.message}"
            for error in sorted(structural, key=lambda item: _path(item.absolute_path))
        ]

    # A supplied schema must not weaken the response contract. The independently
    # built local shape also fixes X/Y assignment keys, evidence types and enums.
    strict_schema = _response_schema(list(groups["X"]) + list(groups["Y"]))
    strict_errors = list(Draft7Validator(strict_schema).iter_errors(response))
    if strict_errors:
        return [
            f"contract {_path(error.absolute_path)}: {error.message}"
            for error in sorted(strict_errors, key=lambda item: _path(item.absolute_path))
        ]

    errors = _blank_text(response)
    persons = response["Visible_Persons"]
    person_ids = [person["person_id"] for person in persons]
    if len(person_ids) != len(set(person_ids)):
        errors.append("cross-field $.Visible_Persons: person_id values must be unique")
    count = response["Character_Count"]["value"]
    if count is not None and count != len(persons):
        errors.append(
            "cross-field $.Character_Count: known count must equal Visible_Persons length"
        )
    foreign = response["Foreign_Figure_Present"]["value"]
    if ((count is not None and count > 2) or len(set(person_ids)) > 2) and foreign != "yes":
        errors.append(
            "cross-field $.Foreign_Figure_Present: more than two confirmed humans requires yes"
        )

    matched_ids = []
    for target in TARGETS:
        assignment = response["Target_Assignment"][target]
        status = assignment["status"]
        person_id = assignment["person_id"]
        if status == "matched":
            matched_ids.append(person_id)
            if person_id not in person_ids:
                errors.append(
                    f"cross-field $.Target_Assignment.{target}: matched ID is not in Visible_Persons"
                )
            if count == 0:
                errors.append(
                    f"cross-field $.Target_Assignment.{target}: zero people cannot have matched identity"
                )
        if count == 2 and status == "not_applicable":
            errors.append(
                f"cross-field $.Target_Assignment.{target}: exactly two people cannot use missing-target NA"
            )
        # count=0 + uncertain can describe unresolved visible non-independent
        # structures; do not invent an automatic all-NA adjudication from count.
        for key in groups[target]:
            value = response[key]["value"]
            if status == "matched" and value == "not_applicable":
                errors.append(f"cross-field $.{key}: matched target cannot have NA attribute")
            if status in ("uncertain", "not_applicable") and value != status:
                errors.append(
                    f"cross-field $.{key}: attribute must equal identity status {status}"
                )
    if len(matched_ids) != len(set(matched_ids)):
        errors.append("cross-field $.Target_Assignment: different targets cannot share a person")
    return errors


def _observation(values: list[str]) -> dict[str, Any]:
    return {
        "type": "object",
        "additionalProperties": False,
        "required": ["value", "evidence"],
        "properties": {
            "value": {"type": "string", "enum": values},
            "evidence": {"type": "string", "minLength": 1},
        },
    }


def _response_schema(attribute_keys: list[str]) -> dict[str, Any]:
    """Create the strict local shape, using discovered attribute names only."""
    person_id = {"type": "string", "pattern": "^P[1-9][0-9]*$"}
    evidence = {"type": "string", "minLength": 1}
    assignment = {
        "type": "object",
        "additionalProperties": False,
        "required": ["status", "person_id", "evidence"],
        "properties": {
            "status": {
                "type": "string",
                "enum": ["matched", "uncertain", "not_applicable"],
            },
            "person_id": {"anyOf": [person_id, {"type": "null"}]},
            "evidence": evidence,
        },
        "allOf": [
            {
                "if": {"properties": {"status": {"const": "matched"}}},
                "then": {"properties": {"person_id": person_id}},
                "else": {"properties": {"person_id": {"type": "null"}}},
            }
        ],
    }
    properties: dict[str, Any] = {
        "Visible_Persons": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["person_id", "location"],
                "properties": {"person_id": person_id, "location": evidence},
            },
        },
        "Character_Count": {
            "type": "object",
            "additionalProperties": False,
            "required": ["value", "evidence"],
            "properties": {
                "value": {
                    "anyOf": [{"type": "integer", "minimum": 0}, {"type": "null"}]
                },
                "evidence": evidence,
            },
        },
        "Foreign_Figure_Present": _observation(["yes", "no", "uncertain"]),
        "Target_Assignment": {
            "type": "object",
            "additionalProperties": False,
            "required": list(TARGETS),
            "properties": {target: assignment for target in TARGETS},
        },
    }
    for key in attribute_keys:
        properties[key] = _observation(["yes", "no", "uncertain", "not_applicable"])
    return {
        "$schema": "http://json-schema.org/draft-07/schema#",
        "type": "object",
        "additionalProperties": False,
        "required": list(properties),
        "properties": properties,
    }


def derive(response: Any) -> dict[str, str | int]:
    """Derive composition and A_attr only after local structural/semantic checks.

    The execution caller must additionally call validate(response, frozen_schema)
    first to bind a response to S1 vs S2. No protocol/model identity can be inferred
    from a schema-free response. This function still rejects malformed records.
    """
    if not isinstance(response, dict):
        raise ResponseValidationError(["schema: response must be an object"])
    groups, errors = _groups(response)
    if errors:
        raise ResponseValidationError(errors)
    schema = _response_schema(groups["X"] + groups["Y"])
    errors = validate(response, schema)
    if errors:
        raise ResponseValidationError(errors)

    count = response["Character_Count"]["value"]
    foreign = response["Foreign_Figure_Present"]["value"]
    if (count is not None and count != 2) or foreign == "yes":
        composition = "invalid"
    elif count == 2 and foreign == "no":
        composition = "valid"
    else:
        composition = "uncertain"

    if composition == "invalid":
        endpoint: str | int = "not_applicable"
    elif composition == "uncertain":
        endpoint = "uncertain"
    else:
        assignments = response["Target_Assignment"]
        known_failure = any(
            assignments[target]["status"] == "matched"
            and any(response[key]["value"] == "no" for key in groups[target])
            for target in TARGETS
        )
        all_success = all(
            assignments[target]["status"] == "matched"
            and all(response[key]["value"] == "yes" for key in groups[target])
            for target in TARGETS
        )
        endpoint = 0 if known_failure else 1 if all_success else "uncertain"
    return {"composition_status": composition, "attribute_success": endpoint}


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON key: {key}")
        result[key] = value
    return result


def _reject_nonfinite(value: str) -> None:
    raise ValueError(f"Non-finite JSON constant is not allowed: {value}")


def _read_json(path: Path) -> Any:
    return json.loads(
        path.read_text(encoding="utf-8-sig"),
        object_pairs_hook=_unique_object,
        parse_constant=_reject_nonfinite,
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--schema", type=Path, required=True)
    parser.add_argument("--response", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        schema = _read_json(args.schema)
        response = _read_json(args.response)
        errors = validate(response, schema)
        report: dict[str, Any] = {"valid": not errors, "errors": errors}
        if not errors:
            report["derived"] = derive(response)
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0 if not errors else 2
    except (OSError, ValueError) as exc:
        print(
            json.dumps(
                {"valid": False, "errors": [str(exc)], "derived": None},
                ensure_ascii=False,
                indent=2,
            )
        )
        return 2


if __name__ == "__main__":
    sys.exit(main())
