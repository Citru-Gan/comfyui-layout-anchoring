# Inputs and item judgments

- experiment_configuration.md contains the 14 paired-condition inputs and the regional-method reference prompts, with duplicate prompt text stored once.
- seeds_50.csv retains the fixed item-to-seed mapping.
- judgments/gpt_item_judgments.json contains 1,400 GPT observations.
- judgments/human_item_judgments.json contains 164 full human observations and 12 leakage-only supplements for 41 pairs.
- GPT_FIELDS.md and HUMAN_FIELDS.md describe the projection, identity links and the exact recomputation scope.

The statistical inputs cover additional Baseline, MASK and AREA references. Across the statistical files, 2,050 logical image records use the same public naming rule; this does not enlarge the two item-judgment tables.

Public image IDs follow IMG_{experiment}_{checkpoint}_{method}_Snnn. Checkpoint codes are ILL01, WAI17, HASSAKU34 and JANKU777. Method codes are BASELINE, COUPLE, MASK, AREA and ANCHOR. Pair IDs identify the COUPLE/ANCHOR same-seed comparison. Record IDs additionally identify the observer and observation scope. Neither IDs nor this package expose execution dates or evaluation-batch membership.

The old-to-public identifier crosswalk is retained privately. Image files, full raw responses and original questionnaires are not distributed.
