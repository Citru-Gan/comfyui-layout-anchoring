#!/usr/bin/env python3
"""Validate public Experiment B outcomes and reproduce the 12 descriptive rows."""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import re
import sys
from collections import Counter
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path, PurePosixPath


ANALYSIS = "5_inputs_and_records/analysis"
INDEX_PATH = f"{ANALYSIS}/experiment_b_index_600.csv"
EXPECTED_PATH = f"{ANALYSIS}/experiment_b_summary_12.csv"
REPORT_PATH = f"{ANALYSIS}/validation_report.json"
SEEDS_PATH = "5_inputs_and_records/seeds_50.csv"
MASTER_PATH = "6_statistics/data/evaluation_master.csv"

INDEX_COLUMNS = (
    "image_key", "condition", "protocol", "checkpoint", "method", "item",
    "seed", "expected_persons", "observed_persons", "foreign_figure",
    "composition_status", "attribute_count", "attribute_yes", "attribute_no",
    "attribute_uncertain", "attribute_not_applicable", "attribute_status",
    "eval_jpeg_sha256",
)
SUMMARY_COLUMNS = (
    "condition", "checkpoint", "method", "expected_persons", "N", "V", "I",
    "U_c", "CFR_numerator", "CFR_denominator", "CFR_percent",
    "attribute_success", "attribute_failure", "U_attr", "D_attr",
    "SAFR_numerator", "SAFR_denominator", "SAFR_percent",
)
SHARED_COLUMNS = tuple(
    column for column in INDEX_COLUMNS if column not in ("checkpoint", "method")
)
CHECKPOINTS = (
    ("Illustrious v0.1", "Illustrious", "ILL01"),
    ("WAI v17", "WAI", "WAI17"),
)
METHODS = ("BASELINE", "COUPLE")
PROTOCOLS = ("B3", "B5", "B7")
GROUPS = tuple(
    (f"{protocol}_{condition_suffix}", checkpoint, method)
    for protocol in PROTOCOLS
    for checkpoint, condition_suffix, _ in CHECKPOINTS
    for method in METHODS
)


class Parser(argparse.ArgumentParser):
    """Keep invalid command-line values out of diagnostic output."""

    def error(self, message: str) -> None:
        self.exit(1, "Argument error: see --help for supported options and paths.\n")


class Audit:
    def __init__(self) -> None:
        self.files: list[dict] = []
        self.checks: list[dict] = []

    def add(self, name: str, issues: list[str], checked: int) -> bool:
        self.checks.append({
            "name": name,
            "status": "failed" if issues else "passed",
            "checked": checked,
            "issues": issues,
        })
        return not issues

    def skip(self, name: str) -> None:
        self.checks.append({
            "name": name,
            "status": "skipped",
            "checked": 0,
            "issues": ["A required preceding check failed."],
        })

    @property
    def passed(self) -> bool:
        return all(check["status"] == "passed" for check in self.checks)


def repository_path(root: Path, name: str, suffix: str) -> Path:
    """Accept portable relative paths and prevent traversal through symlinks."""
    if not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_./-]*", name):
        raise ValueError("Invalid repository-relative path.")
    relative = PurePosixPath(name)
    if any(part in (".", "..") for part in name.split("/")):
        raise ValueError("Invalid repository-relative path.")
    if relative.suffix != suffix or relative.as_posix() != name:
        raise ValueError("Invalid repository-relative path.")
    resolved = root.joinpath(*relative.parts).resolve()
    if not resolved.is_relative_to(root):
        raise ValueError("Path must remain within the repository.")
    return resolved


def read_csv(
    root: Path, name: str, columns: tuple[str, ...], audit: Audit,
    check_name: str, *, exact_header: bool = True,
) -> list[dict[str, str]] | None:
    metadata = {"path": name, "sha256": None, "rows": None}
    audit.files.append(metadata)
    try:
        payload = repository_path(root, name, ".csv").read_bytes()
        metadata["sha256"] = hashlib.sha256(payload).hexdigest()
        reader = csv.reader(io.StringIO(payload.decode("utf-8-sig"), newline=""), strict=True)
        header = next(reader, [])
        raw_rows = list(reader)
        metadata["rows"] = len(raw_rows)
    except (OSError, ValueError, UnicodeError, csv.Error):
        audit.add(check_name, ["Could not read a valid UTF-8 CSV file."], 0)
        return None
    issues = []
    if len(header) != len(set(header)):
        issues.append("The CSV header contains duplicate columns.")
    if (exact_header and tuple(header) != columns) or not set(columns).issubset(header):
        issues.append("The CSV header does not match the required columns.")
    for row_number, row in enumerate(raw_rows, 2):
        if len(row) != len(header):
            issues.append(f"Row {row_number}: column count does not match the header.")
    if not audit.add(check_name, issues, len(raw_rows)):
        return None
    return [dict(zip(header, row)) for row in raw_rows]


def nonnegative_integer(value: str) -> int | None:
    if not re.fullmatch(r"0|[1-9][0-9]*", value):
        return None
    try:
        return int(value)
    except ValueError:
        return None


def validate_index(rows: list[dict[str, str]], audit: Audit) -> bool:
    issues = []
    if len(rows) != 600:
        issues.append("Expected exactly 600 index rows.")
    if len({row["image_key"] for row in rows}) != len(rows):
        issues.append("Image identifiers must be unique.")
    checkpoint_map = {name: (suffix, code) for name, suffix, code in CHECKPOINTS}
    group_items: dict[tuple[str, str, str], list[int]] = {group: [] for group in GROUPS}
    count_columns = (
        "attribute_count", "attribute_yes", "attribute_no",
        "attribute_uncertain", "attribute_not_applicable",
    )
    for row_number, row in enumerate(rows, 2):
        def fail(detail: str) -> None:
            issues.append(f"Row {row_number}: {detail}")

        protocol = row["protocol"]
        checkpoint = row["checkpoint"]
        method = row["method"]
        item = nonnegative_integer(row["item"])
        expected = nonnegative_integer(row["expected_persons"])
        if protocol not in PROTOCOLS:
            fail("unsupported protocol.")
        if checkpoint not in checkpoint_map:
            fail("unsupported checkpoint.")
        if method not in METHODS:
            fail("unsupported method.")
        if item is None or not 1 <= item <= 50:
            fail("item must be an integer from 1 to 50.")
        if protocol in PROTOCOLS and expected != int(protocol[1:]):
            fail("expected_persons does not match the protocol.")
        if protocol in PROTOCOLS and checkpoint in checkpoint_map:
            condition_suffix, checkpoint_code = checkpoint_map[checkpoint]
            if row["condition"] != f"{protocol}_{condition_suffix}":
                fail("condition does not match protocol and checkpoint.")
            if item is not None and 1 <= item <= 50 and method in METHODS:
                wanted_id = f"IMG_{protocol}_{checkpoint_code}_{method}_S{item:03d}"
                if row["image_key"] != wanted_id:
                    fail("image_key does not match protocol, checkpoint, method and item.")
        group = (row["condition"], checkpoint, method)
        if group in group_items and item is not None:
            group_items[group].append(item)
        elif group not in group_items:
            fail("unexpected condition/checkpoint/method group.")
        if not re.fullmatch(r"0|[1-9][0-9]*", row["seed"]):
            fail("seed must be an exact non-negative decimal integer string.")
        if not re.fullmatch(r"[0-9a-f]{64}", row["eval_jpeg_sha256"]):
            fail("eval_jpeg_sha256 must contain 64 lowercase hexadecimal characters.")

        observed = nonnegative_integer(row["observed_persons"])
        if row["observed_persons"] != "" and observed is None:
            fail("observed_persons must be a non-negative integer or empty.")
        foreign = row["foreign_figure"]
        composition = row["composition_status"]
        if foreign not in ("yes", "no", "uncertain"):
            fail("unsupported foreign_figure state.")
        if composition not in ("valid", "invalid", "uncertain"):
            fail("unsupported composition_status.")
        if expected in (3, 5, 7) and foreign in ("yes", "no", "uncertain"):
            if (observed is not None and observed != expected) or foreign == "yes":
                derived = "invalid"
            elif observed == expected and foreign == "no":
                derived = "valid"
            else:
                derived = "uncertain"
            if composition != derived:
                fail("composition_status disagrees with observed_persons and foreign_figure.")

        counts = {column: nonnegative_integer(row[column]) for column in count_columns}
        for column, value in counts.items():
            if value is None:
                fail(f"{column} must be a non-negative integer.")
        if all(value is not None for value in counts.values()):
            if expected in (3, 5, 7) and counts["attribute_count"] != 3 * expected:
                fail("attribute_count must be three times expected_persons.")
            if sum(counts[column] for column in count_columns[1:]) != counts["attribute_count"]:
                fail("the four attribute category counts must sum to attribute_count.")

        status = row["attribute_status"]
        if status not in ("success", "failure", "uncertain", "not_applicable"):
            fail("unsupported attribute_status.")
        if composition == "invalid" and status != "not_applicable":
            fail("invalid composition requires attribute_status not_applicable.")
        if composition == "uncertain" and status != "uncertain":
            fail("uncertain composition requires attribute_status uncertain.")
        if composition == "valid" and status not in ("success", "failure", "uncertain"):
            fail("valid composition requires a success, failure or uncertain attribute status.")
        # These are necessary conditions. Target-assignment information is absent
        # from this index, so category counts alone cannot determine the status.
        if status == "success" and all(value is not None for value in counts.values()):
            if counts["attribute_yes"] != counts["attribute_count"] or any(
                counts[column] != 0 for column in count_columns[2:]
            ):
                fail("attribute success requires all required attributes to be yes.")
        if status == "failure" and counts["attribute_no"] is not None:
            if counts["attribute_no"] == 0:
                fail("attribute failure requires at least one no observation.")
    for group_number, group in enumerate(GROUPS, 1):
        if sorted(group_items[group]) != list(range(1, 51)):
            issues.append(f"Group {group_number}: expected exactly items 1 through 50.")
    return audit.add("index_content_and_group_coverage", issues, len(rows))


def validate_seeds(rows: list[dict[str, str]], seeds: list[dict[str, str]], audit: Audit) -> None:
    issues = []
    wanted_items = {str(item) for item in range(1, 51)}
    if len(seeds) != 50 or {row["item"] for row in seeds} != wanted_items:
        issues.append("The seed table must contain each item from 1 through 50 exactly once.")
    for row_number, row in enumerate(seeds, 2):
        if not re.fullmatch(r"0|[1-9][0-9]*", row["seed"]):
            issues.append(f"Seed-table row {row_number}: seed must be an exact decimal integer string.")
    mapping = {row["item"]: row["seed"] for row in seeds}
    for row_number, row in enumerate(rows, 2):
        if row["item"] not in mapping or row["seed"] != mapping[row["item"]]:
            issues.append(f"Index row {row_number}: seed does not match the fixed seed table.")
    audit.add("exact_generation_seeds", issues, len(rows))


def validate_public_overlap(
    rows: list[dict[str, str]], master: list[dict[str, str]], audit: Audit,
) -> None:
    issues = []
    lookup = {row["image_key"]: row for row in master}
    if len(master) != 1400 or len(lookup) != 1400:
        issues.append("The public master must contain 1,400 unique image identifiers.")
    public_b = {
        key for key in lookup
        if re.fullmatch(r"IMG_B[357]_(?:ILL01|WAI17)_COUPLE_S(?:00[1-9]|0[1-4][0-9]|050)", key)
    }
    couple = [row for row in rows if row["method"] == "COUPLE"]
    if len(couple) != 300 or {row["image_key"] for row in couple} != public_b or len(public_b) != 300:
        issues.append("Expected the same 300 Experiment B COUPLE image identifiers in both tables.")
    for row_number, row in enumerate(rows, 2):
        if row["method"] != "COUPLE":
            continue
        existing = lookup.get(row["image_key"])
        if existing is None:
            issues.append(f"Index row {row_number}: COUPLE image is absent from the public master.")
            continue
        if existing["side"] != "native":
            issues.append(f"Index row {row_number}: COUPLE image must use the existing native side.")
        for column in SHARED_COLUMNS:
            if row[column] != existing[column]:
                issues.append(f"Index row {row_number}: {column} differs from the public master.")
    audit.add("public_couple_overlap", issues, len(couple))


def percent(numerator: int, denominator: int) -> str:
    if denominator == 0:
        return ""
    value = Decimal(numerator) * 100 / Decimal(denominator)
    return str(value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def aggregate(rows: list[dict[str, str]]) -> list[dict[str, str]]:
    summaries = []
    for condition, checkpoint, method in GROUPS:
        members = [row for row in rows if (
            row["condition"], row["checkpoint"], row["method"]
        ) == (condition, checkpoint, method)]
        composition = Counter(row["composition_status"] for row in members)
        attributes = Counter(
            row["attribute_status"] for row in members if row["composition_status"] == "valid"
        )
        valid, invalid, uncertain = (composition[state] for state in ("valid", "invalid", "uncertain"))
        success, failure, attr_uncertain = (attributes[state] for state in ("success", "failure", "uncertain"))
        cfr_denominator, attr_denominator = valid + invalid, success + failure
        values = (
            condition, checkpoint, method, condition[1], len(members), valid, invalid,
            uncertain, invalid, cfr_denominator, percent(invalid, cfr_denominator),
            success, failure, attr_uncertain, attr_denominator, failure,
            attr_denominator, percent(failure, attr_denominator),
        )
        summaries.append(dict(zip(SUMMARY_COLUMNS, map(str, values))))
    return summaries


def compare_summary(
    actual: list[dict[str, str]], expected: list[dict[str, str]], audit: Audit,
) -> None:
    issues = []
    expected_by_group = {
        (row["condition"], row["checkpoint"], row["method"]): row for row in expected
    }
    if len(expected) != 12 or len(expected_by_group) != 12 or set(expected_by_group) != set(GROUPS):
        issues.append("Expected summary must contain the 12 unique condition/checkpoint/method groups.")
    for group_number, row in enumerate(actual, 1):
        supplied = expected_by_group.get((row["condition"], row["checkpoint"], row["method"]))
        if supplied is None:
            continue
        for column in SUMMARY_COLUMNS:
            if row[column] != supplied[column]:
                issues.append(f"Group {group_number}: {column} differs from the independently aggregated value.")
    audit.add("twelve_group_summary", issues, len(actual))


def main() -> int:
    parser = Parser(description=__doc__)
    parser.add_argument("--index", default=INDEX_PATH, help="index CSV path relative to repository root")
    parser.add_argument("--expected", default=EXPECTED_PATH, help="expected CSV path relative to repository root")
    parser.add_argument("--report", default=REPORT_PATH, help="output JSON path relative to repository root")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[2]
    try:
        inputs = [repository_path(root, name, ".csv") for name in (
            args.index, args.expected, SEEDS_PATH, MASTER_PATH,
        )]
        report_path = repository_path(root, args.report, ".json")
        if len(set(inputs)) != len(inputs) or report_path in inputs:
            raise ValueError("Input and output paths must be distinct.")
        # A report may replace a previous report, never a different JSON artifact.
        if report_path.exists():
            previous = json.loads(report_path.read_text(encoding="utf-8"))
            if not isinstance(previous, dict) or set(previous) != {
                "schema_version", "status", "files", "checks", "aggregate_summary",
            }:
                raise ValueError("Output file is not a validation report.")
    except (OSError, ValueError, UnicodeError):
        print("Path error: use distinct repository-relative input paths and a report JSON path.", file=sys.stderr)
        return 1

    audit = Audit()
    index = read_csv(root, args.index, INDEX_COLUMNS, audit, "index_csv")
    expected = read_csv(root, args.expected, SUMMARY_COLUMNS, audit, "expected_summary_csv")
    seeds = read_csv(root, SEEDS_PATH, ("item", "seed"), audit, "seed_csv")
    master = read_csv(root, MASTER_PATH, SHARED_COLUMNS + ("side",), audit, "public_master_csv", exact_header=False)
    content_ok = validate_index(index, audit) if index is not None else False
    if index is None:
        audit.skip("index_content_and_group_coverage")
    if index is not None and seeds is not None:
        validate_seeds(index, seeds, audit)
    else:
        audit.skip("exact_generation_seeds")
    if index is not None and master is not None:
        validate_public_overlap(index, master, audit)
    else:
        audit.skip("public_couple_overlap")
    summaries = aggregate(index) if content_ok else []
    if content_ok and expected is not None:
        compare_summary(summaries, expected, audit)
    else:
        audit.skip("twelve_group_summary")
    report = {
        "schema_version": "1.0",
        "status": "passed" if audit.passed else "failed",
        "files": audit.files,
        "checks": audit.checks,
        "aggregate_summary": summaries,
    }
    try:
        report_path.write_bytes((json.dumps(report, ensure_ascii=True, indent=2) + "\n").encode("utf-8"))
    except OSError:
        print("Report error: could not write the requested repository-relative report file.", file=sys.stderr)
        return 1
    print(f"Experiment B validation {report['status']}: {args.report}")
    return 0 if audit.passed else 1


if __name__ == "__main__":
    sys.exit(main())
