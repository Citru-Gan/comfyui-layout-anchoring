# Data dictionary / 数据字典

All input judgments, pairing keys, counts, and uncertain states are retained as recorded. Computational column names identify data roles; they do not redefine the evaluation criteria. CSV values remain text, with binary outcomes represented by `0` or `1` and unavailable numeric outcomes by an empty string. JSON uses numbers and `null` where present. A missing numeric value must be interpreted together with its status and eligibility fields.

输入判定、配对键、计数与未定状态保持原值。CSV中的空数值必须结合状态与资格字段解释，不自动记为0或失败。

## Input files

| File | Unit and scope |
|---|---|
| experiment_a_pairs.json | 600 comparison–seed decisions: 12 comparisons × 50 seeds; each record contains both image outcomes |
| experiment_c1_outcomes.json | 100 images across COUPLE and MASK; each image carries attribute and person-separation outcomes |
| evaluation_master.csv | 1,400 image-level records for the 14 layout-anchoring conditions |
| method_pairs.csv | 700 same-condition, same-seed image pairs linking the two methods |
| analysis_plan.json | Fixed 32-comparison list, directions, eligibility rules, family size, and descriptive definitions |

## Experiment A

- `comparison_id`, `family`, `model`, `first` and `second` specify the comparison and its separate Holm family. COUPLE is first.
- `seed_list_item` and `seed` identify the seed position and integer seed. Seeds are stored as strings to preserve their full precision.
- `first_record` and `second_record` retain image/condition IDs, seed information, `composition_status`, and `attribute_success`.
- `included`, `cell`, and `exclusion_reasons` are retained pairing decisions to check against the program's recalculation. They are not substituted for the image outcomes when computing eligibility.
- An eligible pair requires valid composition and determinate binary attribute outcomes on both sides.

## Experiment C1

- `image_id`, `condition` and `seed_list_item` identify the image.
- `composition`, `attribute` and `spatial` retain the image's confirmed judgments. `spatial` denotes person separation, including the background criterion.
- `included` and `exclusion_reason` are retained checks. A comparison pair consists of the two outcomes of one image.
- For the four-cell order, attribute success is first and person separation success second. COUPLE and MASK each contribute one comparison to the two-comparison family.

## Image-level records for layout anchoring

| Field or family | Meaning |
|---|---|
| image_key, eval_id | Public image and evaluation identifiers |
| pair_id, condition, protocol | Pair linkage, generation condition, and evaluation task |
| side | `native` = COUPLE; `method` = COUPLE layout anchoring |
| item, seed | Seed-list item and exact integer seed |
| technical_available, structure_available | Whether a usable, structurally available record exists |
| expected_persons, observed_persons, foreign_figure | Retained composition observations |
| composition_status, composition_failure_value | Composition validity and its adverse-event value |
| matched_targets, uncertain_targets, absent_targets | Retained target-assignment counts |
| attribute_count, attribute_yes, attribute_no, attribute_uncertain, attribute_not_applicable | Counts of required attribute observations by status |
| attribute_status, attribute_value | Image-level attribute binding outcome; success is 1 |
| spatial_status, spatial_value, spatial_relationship, background_between | Person separation and its supporting observations |
| leak_xy_*, leak_yx_*, leak_any_* | Directional and any-direction leakage states and values; leakage is 1 |
| *_raw_status, *_raw_value | Leakage observations before composition eligibility is applied |
| requested_model, requested_effort | Recorded evaluator request settings |
| *_sha256 | Retained identifiers of evaluation images, responses, and protocol files |
| original_validation_status, cached_endpoints_match | Retained input-record validation metadata; the new computation is checked by results/validation_report.json |

Raw leakage observations and composition-eligible outcomes serve different purposes. Statistical inclusion is recalculated from record availability, composition, and the relevant outcome. An uncertain value remains uncertain; it is not a confirmed failure or absence.

原泄漏观察与应用构图资格后的判定分别保留。复现程序按当前指标重新计算纳入条件，未定与技术不可用不合并为失败。

## Method pairs

`native_image_key` and `method_image_key` link the two image records. Conditions, seeds, item numbers, and pair IDs must agree. The runner also joins the image table independently by condition and seed and checks the supplied linkage.

For each measure, `*_method` and `*_native` retain the two values. `*_eligible`, `*_cell` and `*_exclusion` retain the pairing decision. A cell `10` means method = 1 and native = 0. The meaning of 1 depends on the measure: success for attributes/separation, an adverse event for composition failure/leakage.

The pair table also retains directional leakage and joint-outcome eligibility as descriptive information. Their presence does not add comparisons to the 32-comparison family.

## Results and reference values

- Four-cell counts are `n11`, `n10`, `n01` and `n00`.
- `eligible_pairs` / `N_paired_eligible` and exclusion counts refer to the specific comparison, not a marginal denominator for one method.
- Fields ending in `_pp` use percentage points. Experiment A's nested `bp95.raw_interval` and `bp95.display_interval` use proportions and are multiplied by 100 for percentage-point presentation.
- The raw and displayed interval boundaries are both retained. Intervals are individual 95% intervals; statistical significance uses the applicable Holm-adjusted p-value.
- A comparison with no eligible pairs remains `not_estimable` with null estimates and p-values. Its planned family position is retained. The correction trace marks internal placeholders explicitly.
- Full-output states are `confirmed_success`, `confirmed_failure`, `uncertain` and `data_or_technical_missing`. Logical bounds are reported separately from confidence intervals.
- Native/method state transitions concern the same seed and condition. They do not introduce another significance test.

## Record identity and scope

Public image identifiers use IMG_ followed by the experiment, checkpoint, method, and seed-list item. An evaluation identifier appends _GPT to the corresponding image identifier. PAIR_ identifiers link COUPLE and layout-anchoring images with the same experiment, checkpoint, and seed-list item. The seed column retains the exact generation seed. The same logical image has the same public identifier across files. Existing hashes identify associated source materials and are not claims that those external files were reread during this numerical reproduction.

The published file manifest identifies this package's actual bytes. The runtime receipt identifies the data, reference results, and script used for the newly executed calculation.
