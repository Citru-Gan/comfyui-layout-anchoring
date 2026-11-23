"""Offline import, validation, derivation and export for either observation source."""
import csv
import io
import json
from pathlib import Path
from jsonschema import Draft7Validator
from .common import SPEC, bindings, read_json, write_json, sha, verify_spec
from .validate import evaluate_raw, parse
from .derive import derive
from .summarize import summarize


def analyze(dataset):
    verify_spec()
    schema = read_json(SPEC / "dataset_schema_v0.4.json")
    Draft7Validator.check_schema(schema)
    errors = list(Draft7Validator(schema).iter_errors(dataset))
    if errors:
        raise ValueError("DATASET_SCHEMA_ERROR: " + str(list(errors[0].absolute_path)))
    expected = bindings(dataset["source"])
    for key, value in expected.items():
        actual = dataset[key] if key == "protocol_version" else dataset[key].upper()
        if actual != value:
            raise ValueError("PROTOCOL_BINDING_MISMATCH: " + key)
    synthetic_id = dataset["run_id"].startswith("SYNTHETIC_")
    if synthetic_id != (dataset["data_kind"] == "SYNTHETIC"):
        raise ValueError("DATA_KIND_RUN_ID_MISMATCH")
    ids = [r["image_id"] for r in dataset["records"]]
    if len(ids) != len(set(ids)):
        raise ValueError("DUPLICATE_IMAGE_ID")
    if set(ids) != set(dataset["expected_image_ids"]):
        raise ValueError("INCOMPLETE_IMAGE_ACCOUNTING")
    rows, observations, issues = [], [], []
    for record in dataset["records"]:
        if dataset["data_kind"] == "REAL" and record["condition"] not in {"COUPLE", "MASK"}:
            raise ValueError("C1_CONDITION_REQUIRED")
        if record["transport_status"] == "returned":
            obj, status, findings = evaluate_raw(record["raw_response"])
        else:
            obj, status, findings = None, "not_available", []
        row = {key:dataset[key] for key in ("data_kind", "run_id", "source", "source_id", "protocol_version")}
        row.update({k:record[k] for k in ("image_id", "image_sha256", "condition", "transport_status")})
        row.update(record_status=status, **derive(obj, status))
        rows.append(row)
        observations.append({"image_id":record["image_id"], "observation":obj})
        for finding in findings:
            issues.append({"image_id":record["image_id"], **finding})
    summaries, bounds = summarize(rows)
    return {"metadata": {k:v for k,v in dataset.items() if k != "records"},
            "rows":rows, "observations":observations, "issues":issues,
            "summary":summaries, "sensitivity":bounds,
            "verification_scope":"structure and deterministic derivation; not visual reliability"}


def csv_text(rows):
    if not rows:
        return ""
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    for row in rows:
        # Avoid spreadsheet formula interpretation; preserve all raw strings in JSON.
        safe = {k:("'" + v if isinstance(v, str) and v.lstrip().startswith(("=", "+", "-", "@")) else v) for k,v in row.items()}
        writer.writerow(safe)
    return stream.getvalue()


def export(dataset, out_dir):
    result = analyze(dataset)  # Reject bad envelopes before creating output.
    out = Path(out_dir).resolve()
    out.mkdir(parents=True, exist_ok=False)  # Never overwrite historical results.
    write_json(out / "input_dataset.json", dataset)
    write_json(out / "analysis.json", result)
    for name in ("rows", "summary", "sensitivity", "issues"):
        (out / (name + ".csv")).write_text(csv_text(result[name]), encoding="utf-8-sig")
    write_json(out / "SHA256.json", {p.name:sha(p.read_bytes()) for p in sorted(out.iterdir()) if p.is_file()})
    return result


def load_dataset(path):
    return parse(Path(path).read_text(encoding="utf-8-sig"))
