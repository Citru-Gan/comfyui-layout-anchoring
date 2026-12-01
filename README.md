# COUPLE Layout Anchoring

ComfyUI nodes, two reusable workflows, evaluation specifications and reproducible statistical materials for studying colour binding and character layout in Illustrious-family text-to-image models.

[中文说明](README_zh-CN.md)

## Start with a workflow

- [Fixed reference colour](4_layout_anchoring/workflows/COUPLE_Layout_Anchoring_Fixed_Colour.json): no preview branch; used for the separated C1 layout.
- [Preview-estimated colour](4_layout_anchoring/workflows/COUPLE_Layout_Anchoring_Preview_Colour.json): an independent short preview supplies the reference colour.
- [Installation and workflow instructions](4_layout_anchoring/README.md).
- [Complete prompts and experiment settings](5_inputs_and_records/experiment_configuration.md).

Both workflows use one shared positive-prompt input and the same anchoring/release nodes. Select your local model, the corresponding prompt and a seed. The original Prompt Control plugin is an external dependency and is not replaced.

## Repository contents

| Directory | Material |
|---|---|
| 1_evaluation_specs | GPT evaluation prompts, response schemas and C1 shared-rule entry |
| 2_evaluation_programs | Response validators, derivation logic, questionnaire source/configuration and reference-line tools |
| 3_attention_diagnostics | Unified two-person diagnostic entry, RDP02/RDP03 implementations and 21 actual run configurations |
| 4_layout_anchoring | Two node packages and two layout-anchoring UI workflows |
| 5_inputs_and_records | Complete experiment inputs, 50 seeds, public GPT/human item judgments and Experiment B derived analysis |
| 6_statistics | Numerical reproduction of the reported comparison families and full-output descriptions |

## Public judgments and image IDs

The GPT item table contains 1,400 observations. The human table contains 176 observations for 82 images (41 pairs): 164 complete observations and 12 reference-assisted leakage supplements. These are categorical projections with the approved structured person-correspondence markers; free-text evidence and personal source metadata are omitted.

Image IDs use `IMG_{experiment}_{checkpoint}_{method}_Snnn`. S001–S050 retain the original seed-list assignment. GPT and human judgments of the same image share one image ID. Anonymous questionnaire task IDs remain distinct, preserving their display order and blinding.

The [Experiment B analysis index](5_inputs_and_records/analysis/README.md) contains derived outcomes for 600 images across twelve condition–method combinations, with 50 images per combination: 300 COUPLE and 300 Baseline images. The 300 COUPLE images reuse IDs in the existing 1,400-record GPT item table. The 300 Baseline images have derived outcomes in the index; their item-level judgments are retained by the author. The original `6_statistics/` files cover 2,050 logical image IDs; the union with this index contains 2,350 unique IDs.

See [GPT fields](5_inputs_and_records/judgments/GPT_FIELDS.md) and [human fields and coverage](5_inputs_and_records/judgments/HUMAN_FIELDS.md). The public human subset remains 41 pairs (82 images) and does not cover every human analysis in the thesis. Human observations outside the public subset and detailed agreement calculations for the fixed Experiment B human sample are retained by the author.

## Reproduce the statistics

From the repository root:

~~~text
python 6_statistics/scripts/reproduce_statistics.py
~~~

The script computes the 4-, 8-, 2- and 32-comparison families and checks the supplied expected results. Read [the statistics README](6_statistics/README.md) for denominators, sign conventions and output details. Numerical results, uncertainty states and unfavorable outcomes are retained.

## Reproduce Experiment B descriptions

From the repository root:

~~~text
python 5_inputs_and_records/analysis/reproduce_experiment_b.py
~~~

This separate program recomputes the counts, denominators and descriptive ratios in Table 15 from the 600-image derived index and checks the twelve-group summary. It performs no image assessment or significance testing. Composition-invalid, uncertain and unfavorable outcomes are retained. See [the analysis README](5_inputs_and_records/analysis/README.md) for fields, eligibility rules and counting conventions.

## Software checks and material scope

The subdirectory READMEs provide software-check commands. The unified diagnostic template has software validation; it was not the input template used to generate all 21 archived diagnostic runs. The actual run configurations and node implementations are supplied separately.

Image files, model weights, full GPT answers, original human answer sheets and per-image reference-colour records are retained by the author and are not included. Questionnaire source/configuration is supplied without the images or generated data.js assets needed to run the original study questionnaire.

Public identifiers and data files omit execution-date and evaluation-batch fields. The underlying execution records and provenance mappings are retained by the author.

Use [ENVIRONMENT.md](ENVIRONMENT.md), [PROVENANCE.json](PROVENANCE.json) and [SHA256SUMS.txt](SHA256SUMS.txt) to inspect dependencies and content integrity. Software code/workflows use GPL-3.0; original evaluation text, schemas and public data/results use CC BY 4.0. See [NOTICE.md](NOTICE.md), [LICENSE](LICENSE) and [LICENSE-DATA](LICENSE-DATA). Cite the repository and the commit used, following CITATION.cff.
