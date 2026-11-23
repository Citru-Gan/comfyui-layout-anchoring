# Thesis Statistical Reproduction Materials

This package calculates the reported statistics from confirmed image-level outcomes and pairing inputs. It includes the separate families of 4 and 8 comparisons for Experiment A, 2 within-image comparisons for Experiment C1, and 32 comparisons of COUPLE layout anchoring with COUPLE. Holm adjustment is applied separately within each family. The package also reproduces the descriptions of images meeting both composition and attribute requirements among all 50 outputs.

Verified execution: all four comparison families and the all-output descriptions matched the reference results. See [VERIFICATION.md](VERIFICATION.md) and [results/validation_report.json](results/validation_report.json).

## Run

Use Python 3.10 or later. Only the standard library is required. From this directory, run:

```text
python scripts/reproduce_statistics.py
```

The program locates data and expected relative to the package, and writes newly calculated outputs to results. It requires no network access, third-party library, image-generation service, or visual evaluation service. Inputs and reference results remain unchanged.

## Scope and verification

Experiment A uses 600 same-seed pairing records. Experiment C1 uses 100 image records; each pair comprises the attribute and person-separation outcomes of the same image. The layout anchoring analysis joins 1,400 image records by condition and actual seed, checks the 700-pair index, and calculates the 32 planned comparisons. The all-output descriptions retain confirmed success, confirmed failure, uncertainty, and missing-data or technical-unavailability states separately.

The program calculates outcomes from data before reading expected for comparison. It compares eligibility, four-cell counts, denominators, paired differences, untruncated and displayed intervals, and unadjusted and Holm-adjusted p-values. Integer, identifier, and categorical values must match. Floating-point comparisons use the strict tolerances declared in the program, with maximum errors and discrepancies reported in the validation receipt. A failed check produces a nonzero exit status.

The starting point is the retained image-level judgment. This program reproduces statistical calculations; it does not regenerate images, call a visual language model, or reassess visual judgments.

## Contents

| Directory | Contents |
|---|---|
| data | Image outcomes, pairing inputs, and fixed analysis plan |
| expected | Reference per-comparison results and all-output descriptions |
| scripts | Relative-path runner and statistical calculations |
| results | Recomputed results and validation receipt |

In computational fields, native denotes COUPLE and method denotes COUPLE layout anchoring. Neither label denotes Baseline. Baseline appears only in the corresponding comparisons in Experiment A. Model and comparison identifiers retain the stable keys of the input records.

The same logical image uses the same public IMG_ identifier across the input and result files; evaluation and pair identifiers link the corresponding records. Requested evaluator model and reasoning settings are retained. DATA_DICTIONARY.md describes the identifiers, input fields, and states.

## Statistical conventions

Success differences follow the listed comparison order. Layout anchoring is first and COUPLE second; reductions in composition failure and leakage reverse the subtraction so that positive values indicate improvement. The within-image C1 comparison places attribute success first and person separation second.

Intervals use the Bonett–Price adjusted Wald method at the individual 95% level. Both untruncated and displayed intervals, the latter restricted to ±100 percentage points, are retained. Significance follows the applicable Holm-adjusted p-value. With eligible pairs but no discordance, the exact p-value is 1. Without eligible pairs, estimates remain null while the comparison remains in the planned family. Descriptive bounds for uncertain outcomes are distinct from confidence intervals.

The analysis plan retains the order in which it was fixed relative to descriptive summaries and inferential calculations, and its preregistration status.

## Method references

- McNemar, Q. (1947). Note on the sampling error of the difference between correlated proportions or percentages. https://doi.org/10.1007/BF02295996
- Bonett, D. G., & Price, R. M. (2012). Adjusted Wald confidence interval for a difference of binomial proportions based on paired data. https://doi.org/10.3102/1076998611411915
- Holm, S. (1979). A simple sequentially rejective multiple test procedure. https://www.jstor.org/stable/4615733
