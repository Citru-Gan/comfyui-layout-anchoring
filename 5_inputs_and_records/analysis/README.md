# Experiment B descriptive analysis

This directory provides the derived image-level outcomes for all 600 Experiment B images: B3, B5 and B7, two checkpoints and two methods (BASELINE and COUPLE), with 50 images per condition–method group. The index and reproduction program reconstruct the 12 rows of counts, denominators and percentages corresponding to Table 15.

## Files and reproduction

| File | Contents |
|---|---|
| `experiment_b_index_600.csv` | 600 image-level derived outcomes, including composition failures, attribute failures and uncertainty states |
| `experiment_b_summary_12.csv` | Expected descriptive counts and percentages for the 12 groups |
| `reproduce_experiment_b.py` | Independent aggregation and checks using Python 3.10 or later and its standard library |
| `validation_report.json` | Deterministic check results, input-file hashes and independently aggregated rows |

From the repository root, run:

```text
python 5_inputs_and_records/analysis/reproduce_experiment_b.py
```

The program locates the repository relative to its own file, so running it from another working directory produces the same result. It reads the two CSV files in this directory, `../seeds_50.csv` and `../../6_statistics/data/evaluation_master.csv`. Keep that repository structure when copying the materials. All four input files are required. CSV input is read as UTF-8 with an optional byte-order mark; seeds remain exact decimal strings.

The program checks the schema, 600 unique image identifiers, the 12 groups with items S001–S050, the fixed generation seeds, composition consistency, attribute counts and admissible attribute states. It compares all 16 fields shared with the public master for the 300 COUPLE images and verifies their existing `native` side. It then aggregates the groups independently and compares every summary field. Exit status is `0` when all checks pass and `1` on a discrepancy or input/output error.

Optional `--index`, `--expected` and `--report` arguments select other repository-relative CSV/JSON paths. Use forward slashes and existing parent directories; absolute paths, parent-directory traversal and paths outside the repository are rejected. A report output can replace an earlier validation report. Example:

```text
python 5_inputs_and_records/analysis/reproduce_experiment_b.py --report 5_inputs_and_records/analysis/validation_report_check.json
```

The report contains `schema_version`, `status`, `files`, `checks` and `aggregate_summary`. File entries contain public relative paths, SHA-256 hashes and row counts. Checks record their status, checked count and any discrepancies. Summary values use the same string representation as the CSV. Identical input bytes and arguments produce identical report bytes; the report contains no execution dates, local absolute paths or runtime metadata. The program uses the published derived outcomes, without network access, model calls, image generation, raw-response access or additional statistical inference.

## Image-level field dictionary

| Field | Meaning |
|---|---|
| `image_key` | Public identifier `IMG_{protocol}_{checkpoint-code}_{method}_Snnn`; checkpoint codes are `ILL01` and `WAI17` |
| `condition` | Protocol and checkpoint condition, such as `B3_Illustrious` or `B3_WAI`; the method is stored separately |
| `protocol` | `B3`, `B5` or `B7` |
| `checkpoint` | `Illustrious v0.1` or `WAI v17`, corresponding to the existing public checkpoint names |
| `method` | `BASELINE` or `COUPLE` |
| `item` | Fixed seed-list position, 1–50 |
| `seed` | Exact decimal string for the generation seed in `../seeds_50.csv` |
| `expected_persons` | Required number of persons: 3, 5 or 7 |
| `observed_persons` | Confirmed non-negative person count; empty means visually indeterminate and is distinct from zero |
| `foreign_figure` | Presence of an extra figure: `yes`, `no` or `uncertain` |
| `composition_status` | `valid`, `invalid` or `uncertain` |
| `attribute_count` | Number of required attribute observations: 9, 15 or 21 |
| `attribute_yes` | Number of `yes` attribute observations |
| `attribute_no` | Number of `no` attribute observations |
| `attribute_uncertain` | Number of `uncertain` attribute observations |
| `attribute_not_applicable` | Number of `not_applicable` attribute observations |
| `attribute_status` | Conditional attribute outcome: `success`, `failure`, `uncertain` or `not_applicable` |
| `eval_jpeg_sha256` | SHA-256 of the evaluation JPEG; the image files are retained by the author |

The four attribute category counts sum to `attribute_count`. They retain the observations for every image, including images with invalid or uncertain composition. They are separate from the composition gate used to calculate conditional attribute outcomes.

Composition is invalid when a determinate person count differs from the required count or an extra figure is confirmed. It is valid when the count equals the requirement and extra figures are absent; remaining cases are uncertain. An indeterminate count stays empty even when another observation establishes invalid composition.

Attribute success requires valid composition, all targets matched and all required attributes `yes`. A `no` on a matched target establishes attribute failure. Remaining eligible cases are uncertain. Invalid composition gives `attribute_status=not_applicable`; uncertain composition gives `attribute_status=uncertain`. The index retains the confirmed derived status: the category counts omit target-assignment details and therefore cannot alone reconstruct it. The program checks necessary conditions, including all-`yes` counts for success and at least one `no` for failure, while preserving legitimate uncertain states. See [GPT_FIELDS.md](../judgments/GPT_FIELDS.md) for the existing categorical derivation rules.

## Summary fields and calculation

| Field | Definition |
|---|---|
| `condition`, `checkpoint`, `method`, `expected_persons` | Group identifiers and required number of persons |
| `N` | All images in the group; 50 |
| `V`, `I`, `U_c` | Counts of valid, invalid and uncertain composition; `V + I + U_c = N` |
| `CFR_numerator`, `CFR_denominator` | `I` and `V + I` |
| `CFR_percent` | `100 × I / (V + I)` |
| `attribute_success`, `attribute_failure`, `U_attr` | Attribute outcomes among the `V` composition-valid images only; their sum is `V` |
| `D_attr` | `attribute_success + attribute_failure`; excludes attribute uncertainty |
| `SAFR_numerator`, `SAFR_denominator` | `attribute_failure` and `D_attr` |
| `SAFR_percent` | `100 × attribute_failure / D_attr` |

Percentages are decimal strings rounded to two decimal places using half-up rounding. A zero denominator produces an empty percentage cell, meaning undefined. When `V=0`, all three valid-image attribute counts, including `U_attr`, are numeric zero in the CSV; the corresponding paper table displays a dash for `U_attr`. Invalid composition is excluded from conditional attribute counts and is not counted as an attribute failure.

## Public scope and existing records

The 300 COUPLE identifiers reuse records in the existing 1,400-record public GPT item-judgment table and in `6_statistics/data/evaluation_master.csv`. Join these materials by `image_key`; `side=native` in that master denotes COUPLE, not BASELINE. The 300 BASELINE images provide derived outcomes here; their full item-level categorical judgments are retained by the author. This directory enables reproduction of the descriptive calculation from the 600 published outcomes. The public GPT item-judgment table remains 1,400 records.

The original statistical package covers 2,050 logical image identifiers. This index overlaps it by 300 COUPLE identifiers and adds 300 BASELINE identifiers, giving 2,350 identifiers across the combined materials. These image counts differ from observation-row counts. The existing 176 human observations cover 41 pairs and 82 images and retain their existing recomputation scope. Human observations outside the public subset and detailed agreement calculations for the fixed Experiment B human sample are retained by the author. BASELINE images are not added to the existing 700 COUPLE/ANCHOR pairs.

Public identifiers and data files omit execution-date and evaluation-batch fields. The underlying execution records and provenance mappings are retained by the author. Raw answers, private source mappings, free-text observations and image files are also retained by the author. This addition leaves the existing item-judgment tables and the entire `6_statistics` package unchanged.
