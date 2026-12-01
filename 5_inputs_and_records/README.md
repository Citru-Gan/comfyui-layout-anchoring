# Inputs and item judgments

- experiment_configuration.md contains the 14 paired-condition inputs and the regional-method reference prompts, with duplicate prompt text stored once.
- seeds_50.csv retains the fixed item-to-seed mapping.
- judgments/gpt_item_judgments.json contains 1,400 GPT observations.
- judgments/human_item_judgments.json contains 164 full human observations and 12 leakage-only supplements for 41 pairs.
- [GPT_FIELDS.md](judgments/GPT_FIELDS.md) and [HUMAN_FIELDS.md](judgments/HUMAN_FIELDS.md) describe the projection, identity links and the exact recomputation scope.
- [analysis/experiment_b_index_600.csv](analysis/experiment_b_index_600.csv) contains derived outcomes for 600 Experiment B images across twelve condition–method combinations of 50 images each.
- [analysis/experiment_b_summary_12.csv](analysis/experiment_b_summary_12.csv) contains the twelve descriptive summaries for Table 15.
- [analysis/README.md](analysis/README.md) describes the derived fields, eligibility rules, counting conventions, reproduction program and validation report.

The original inputs in `6_statistics/` cover additional Baseline, MASK and AREA references and contain 2,050 logical image IDs under the same public naming rule. The Experiment B index contains 300 COUPLE images whose IDs link to the existing 1,400-record GPT item table and 300 Baseline images with derived outcomes only. It overlaps the original statistical files by the 300 COUPLE IDs and adds 300 Baseline IDs, giving a union of 2,350 unique IDs. The two item-judgment tables retain their existing scope.

From the repository root, run the separate Experiment B descriptive reproduction:

~~~text
python 5_inputs_and_records/analysis/reproduce_experiment_b.py
~~~

The program recomputes the counts, denominators and descriptive ratios in Table 15 from the derived index and checks the twelve-group summary. It performs no image assessment or significance testing. The public human subset remains 176 observations for 41 pairs (82 images); human observations outside that public subset and detailed agreement calculations for the fixed Experiment B human sample are retained by the author.

Public image IDs follow IMG_{experiment}_{checkpoint}_{method}_Snnn. Checkpoint codes are ILL01, WAI17, HASSAKU34 and JANKU777. Method codes are BASELINE, COUPLE, MASK, AREA and ANCHOR. Pair IDs identify the COUPLE/ANCHOR same-seed comparison. Record IDs additionally identify the observer and observation scope. Public identifiers and data files omit execution-date and evaluation-batch fields. The underlying execution records and provenance mappings are retained by the author.

The old-to-public identifier crosswalk is retained privately. Image files, full raw responses and original questionnaires are not distributed.
