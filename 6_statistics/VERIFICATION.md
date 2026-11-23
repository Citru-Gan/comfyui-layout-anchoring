# Statistical reproduction verification

The public package was executed using Python 3.10.11 on Windows, from a working directory outside the package. The script located its inputs relative to the package.

All four comparison families were calculated from the supplied image-level outcomes and pairing inputs before the reference outputs were read.

| Result | Verification |
|---|---|
| Experiment A | 12 comparisons in separate families of 4 and 8; 600 pair-eligibility decisions |
| Experiment C1 | 2 within-image comparisons from 100 image records |
| Layout anchoring | 32 comparisons from 1,400 image records and 700 same-seed pairs |
| Non-estimable comparisons | Both retained as null statistics and included in the family of 32 |
| All-output descriptions | 1,400 image states, 700 paired states, 28 side summaries, and 14 transition tables |
| Public reference comparison | 127,095 scalar checks; 0 discrepancies |
| Independent comparison with the source results | All 29 result files agreed in every field other than public identifiers and omitted acquisition metadata |
| Input and reference integrity | All checked files unchanged during execution |

The 32-comparison family retains four significant improvements, one significant deterioration, 25 comparisons without a statistically significant difference, and two non-estimable comparisons. No outcomes or eligibility rules were changed.

The machine-readable receipt is [results/validation_report.json](results/validation_report.json). It records input, reference, script, and output hashes; numerical tolerances; comparison counts; and discrepancies. Repeating the command in the README creates a new receipt.

This verification concerns the statistical calculation from the supplied confirmed outcomes. Image generation and visual judgments are separate research procedures.
