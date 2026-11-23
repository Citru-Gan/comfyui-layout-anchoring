# Human item-judgment fields and coverage

human_item_judgments.json contains 176 observations for 82 images in 41 COUPLE/ANCHOR pairs: 164 full observations and 12 reference-assisted leakage supplements. H1 and H2 each contribute 82 full observations and six supplements. These are the initial independent choices; discussion records do not replace them.

The file is a structured public projection. It is not an original questionnaire export and does not satisfy the complete-response validators that require free-text evidence/location fields. It retains the same categorical meanings.

## IDs and fields

Common fields and categorical derivation follow GPT_FIELDS.md. method=COUPLE/ANCHOR corresponds to statistical side=native/method. seed is the actual sampler integer encoded as a string; seed_item is the existing 1–50 list position.

- record_id: image ID + H1/H2 + FULL or LEAK_REF.
- image_key: the same ID used for that image in the GPT and statistical tables.
- pair_id: the same-condition, same-seed method pair.
- scope: full or leakage_only.
- rater: H1 or H2, without any author/colleague or real-name mapping.
- observation: original categorical values; no personal/free-text fields.
- display: unlined, reference_assisted or not_measured, separately for the field groups.
- eval_jpeg_sha256: unlined evaluation JPEG hash.
- reference_image_sha256, when present: hash of the reference-line image used for leakage. It is not a replacement for the unlined-image hash.
- person_correspondence: approved structured correspondence for full observations; null for supplements that inherit identity from the full observation.

Anonymous questionnaire task IDs are separate from public image IDs and preserve the blind presentation order.

## C2 presentation and main comparison

| Observation | Composition/identity/attributes | Leakage |
|---|---|---|
| COUPLE full human observation | unlined | unlined |
| COUPLE leakage_only supplement | not re-evaluated | reference-assisted |
| ANCHOR full human observation | first judged and locked on unlined image | reference-assisted |
| GPT full observation | unlined | unlined |

For the primary human method comparison, join each COUPLE supplement to the same rater and image_key full observation. Use the full observation's composition/identity/attributes and replace only its eight leakage choices for this derived view. Both human method sides then use reference-assisted leakage. Do not count the 12 joined views as additional observations.

Keep two separate analyses: the COUPLE unlined series, and the same-rater same-image unlined versus reference-assisted change. No ANCHOR unlined leakage observation is invented.

## Agreement denominators

Count and extra-figure comparisons require two determinate choices. Attribute, leakage and C1 spatial-field comparisons additionally require both observers to judge composition valid. Endpoint comparisons include an observation only when both derived outcomes are determinate. Uncertain and not_applicable values do not become failures.

For identity-status comparisons, both statuses must be matched or not_applicable. For actual-person comparisons, if both statuses are matched, require equal correspondence_group values and non-null canonical_person_key values, then compare the canonical keys. Comparing P1/P2 or normalized_rank alone is insufficient. An uncertain identity is excluded; incompatible correspondence groups or missing canonical keys are identity_correspondence_pending.

Identity comparisons use their own status and person-correspondence eligibility without adding a composition-valid gate. A zero common denominator is undefined (null), not a zero agreement rate; individual field observations are not independent image counts.

Twelve identity comparisons remain pending under the existing correspondence rules and are excluded from the relevant identity denominator. Their private location explanations and any raw text-equality flag are not public. The exclusion, pending count and valid agreement denominators can be reproduced from the structured fields. This does not promise byte-for-byte reconstruction of an internal comparison log containing private text.

## Exact coverage

| Experiment | COUPLE images | ANCHOR images | Pairs |
|---|---:|---:|---:|
| A | 8 | 8 | 8 |
| B3/B5/B7 | 12 | 12 | 12 |
| C1 | 15 | 15 | 15 |
| C2 | 6 | 6 | 6 |
| Total | 41 | 41 | 41 |

The observations support the human components of the chapter-6 41-pair comparisons and the associated GPT-versus-human analyses. The six COUPLE unlined C2 observations also support their separate unlined comparison.

For the chapter-4 C1 three-observer common set of 25 images, this table contains 14 COUPLE images and omits 11 MASK images. In the original 30-image C1 sample, all 15 MASK images are outside this release scope. For the 64-image A/B/S1/S2 human analysis, 20 images are included and 44 are outside scope (A24, B12, S1 4, S2 4). These are retained data outside the public subset, not missing observations. The full chapter-4 human analyses cannot be reconstructed solely from this table.

Execution dates, evaluation-batch membership, original answers and image files are not included. Source-to-public mappings remain private. The scientific categories, denominator rules and unfavorable observations are preserved.
