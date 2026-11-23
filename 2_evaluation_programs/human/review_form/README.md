# Paired human-review form source

This directory provides the form application, its rules, two anonymous task configurations, and a structural export validator.

Each configuration contains 47 tasks: 41 full observations and six reference-assisted C2 leakage-only observations. The configurations have different task orders. They contain task definitions and image hashes, with empty answer state.

## Included files

- app contains the browser application and its record-validation logic.
- profiles_current.json and rules_current.md define the task fields and observation rules.
- Reviewer_R1/data.json and Reviewer_R2/data.json bind task IDs, display order, profile, image hashes and reference-line geometry.
- validate_export.cjs validates an export against the selected configuration.
- build_history contains optional private-input material-building utilities.

R1 and R2 in these configuration names are anonymous reviewer slots. They do not identify a person or denote VLM rounds.

The configurations retain their task IDs, ordering and image associations. Their public package identifier contains no study date; the package-binding hashes are recalculated accordingly. Source answer sheets remain separate and are not edited to match the release package identifier.

## Using the application with your own materials

Provide the images, generated data.js and complete rule pages required by the application. The experiment images and populated answers are not distributed. index.html therefore is not a complete study questionnaire by itself.

The form first records composition, identity and attributes on an unlined image. For a full C2 task, this stage is locked before the reference-line image and leakage questions are shown. The six leakage-only tasks collect only the eight leakage fields. Corrections remain separate from initial answers.

The data-binding hashes identify the configuration. New tasks or images require new bindings; reusing a label does not make two input configurations interchangeable.

## Structural export validation

With Node.js, run the validator from this directory:

    node validate_export.cjs R1 YOUR_EXPORT.json

Use R2 for the other configuration. The validator checks task correspondence, completeness, initial-answer protection and the C2 stage order. It does not judge an image, derive statistical outcomes or assess agreement.

The JSON contains package, task, profile, image and rule bindings. Date fields in the application are used for a future user's locally recorded actions; the distributed configurations contain no study execution timestamps.

## Optional private builders

These scripts require source materials that are not in this repository. Keep their configuration and generated provenance private. Use a separate material directory, not this release directory.

build_provenance.py takes:

    python -B build_history/build_provenance.py --config PRIVATE_INPUTS.json --output-root PRIVATE_MATERIALS/provenance

The private JSON must provide h70_root, c1_root, master_csv, reference_root, two h70_answers, two c1_answers, c1_proof_file, two c1_proof_markers, and source_filter with field and value. The output binds original observations to images and may contain private source records. It is not a public judgment-table exporter.

build_materials.py takes:

    python -B build_history/build_materials.py --materials-root PRIVATE_MATERIALS --h70-root PRIVATE_H70 --c1-root PRIVATE_C1 --protocol-root PROTOCOL_DIRECTORY --private-salt-file PRIVATE_SALT.txt

Prepare its app sources and provenance/task_sources.json in PRIVATE_MATERIALS first. The optional --package-id controls the form package identifier. The construction salt independently controls task order and opaque task IDs; changing it would create a different task presentation. Do not regenerate the archived tasks using a new salt.

check_materials.py takes:

    python -B build_history/check_materials.py --materials-root PRIVATE_MATERIALS

It verifies material/source mappings and hashes without starting image evaluation or formal statistics. The source scripts retain input-validation and existing-answer protections.
