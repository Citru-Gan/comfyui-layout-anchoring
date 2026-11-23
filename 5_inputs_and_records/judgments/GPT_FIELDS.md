# GPT item-judgment fields

This file describes gpt_item_judgments.json. Its top-level schema_version is 1.0 and its records array contains 1,400 observations. Each observation retains the categorical choices from the accepted GPT answer. Free-text evidence, location descriptions and private execution metadata are omitted.

This is a public projection, not the complete-response schema expected by the original answer validators. The evaluation meanings and categorical derivation rules are unchanged.

## Record fields

| Field | Type and meaning |
|---|---|
| record_id, eval_id | string; the public image ID followed by _GPT |
| image_key | unique public image ID, IMG_{experiment}_{checkpoint}_{method}_Snnn |
| pair_id | same-seed COUPLE/ANCHOR pair ID |
| rater | GPT |
| scope | full |
| condition, protocol | experimental condition and task; not evaluation-batch labels |
| method | COUPLE or ANCHOR; corresponds to native or method in the statistical tables |
| seed_item | integer 1–50, the existing seed-list position |
| seed | string containing the exact integer supplied to the sampler |
| eval_jpeg_sha256 | hash of the unlined evaluation JPEG |
| display | presentation used for composition/identity/attributes, C1 spatial fields, and C2 leakage |
| observation | the projected original fields described below |
| person_correspondence | approved cross-observer correspondence for the 82 human-review images; null for other images |

Checkpoint codes: ILL01=Illustrious XL v0.1; WAI17=WAI illustrious SDXL v17.0; HASSAKU34=Hassaku XL Illustrious v3.4; JANKU777=JANKU Illustrious XL v7.77. S001–S050 and actual seeds are unchanged.

## Observation fields

- Visible_Persons: array of objects containing person_id only. Its length gives the listed-person count; do not replace an uncertain Character_Count with this length.
- Character_Count.value: non-negative integer or null. Null means visually indeterminate, not zero.
- Foreign_Figure_Present.value: yes, no or uncertain.
- Target_Assignment: each target has status (matched, uncertain or not_applicable) and person_id (a local person ID or null). Uncertain identity and confirmed absence are different states.
- Set_*_Correct.value: yes, no, uncertain or not_applicable. A/C1/C2 have X/Y and eight attributes; B3/B5/B7 use A–C/A–E/A–G and 9/15/21 attributes.
- C1 additionally has Spatial_Relationship.value (separated, adjacent, merged or uncertain) and Background_Between.value (yes, no or uncertain).
- C2 additionally has eight *_In_*_Exclusive.value fields, each yes, no or uncertain. The original leakage fields do not use not_applicable.

A matched person confirmed to lack a required garment is no; not_applicable is reserved for a confirmed absent target. Retain all uncertainty states.

## Categorical outcome derivation

Composition is invalid if the determinate person count differs from the required count or an extra figure is confirmed. It is valid when the count equals the requirement and extra figures are absent. Otherwise it is uncertain.

Conditional attribute success requires valid composition, all targets matched and all required attributes yes. A no on an attribute of a matched target establishes failure. Otherwise the attribute result is uncertain. Invalid composition makes the conditional attribute result not_applicable; uncertain composition makes it uncertain.

C1 separation succeeds only when composition is valid, the persons are separated and background is visible between them. Adjacent/merged persons or no intervening background establish failure. Remaining visually indeterminate cases remain uncertain.

For each C2 direction, any yes establishes leakage; all four no establishes absence; otherwise the direction is uncertain. Any-direction leakage is yes if either direction leaks, no if both are absent, and uncertain otherwise. The raw leakage result is retained independently of the composition gate. Conditional leakage is not_applicable for invalid composition and uncertain for uncertain composition.

## Person correspondence and joining

Join GPT and human records by image_key, not their record IDs. A person_id such as P1 belongs only to one observation. It is not a global person identity.

For the 82 reviewed images, person_correspondence includes correspondence_group, person_count, ordering_basis, all_persons_mapped and person entries. Each entry contains person_id, canonical_person_key (possibly null), normalized_rank and mapping_status. These are preserved structured mappings, not new identity judgments. Outside the reviewed subset, null correspondence means no cross-observer mapping was provided; it does not change the target-assignment status.

See HUMAN_FIELDS.md for identity eligibility and the paired human leakage series. For statistics, join image_key/eval_id/pair_id to the tables in 6_statistics. The scientific counts and categorical outcomes are unchanged by the public IDs.
