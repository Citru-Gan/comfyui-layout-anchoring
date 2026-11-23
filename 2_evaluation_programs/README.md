# Evaluation programs

These offline programs validate structured observations and derive the recorded evaluation outcomes. They do not call a VLM. Use the [task specifications](../1_evaluation_specs/README.md) that match the input format.

| Directory | Purpose |
|---|---|
| base_validator | A/S1/S2-style schema and observation validation |
| B | Three-, five- and seven-person validation and summaries |
| C1 | Shared two-person specification, validation, derivation, comparisons and tests |
| C2 | Two-person attribute and exclusive-region leakage validation |
| human/C1_choice | Choice-only human record validation and derivation |
| human/review70 | Human form logic and task-specific schemas |
| human/review_form | Paired-review form source, task configurations and export validation |
| human/reference_lines | C2 reference-line geometry, style and rendering utility |

Python dependencies are listed at the repository root; C1 also includes its requirements file. Human-form checks use Node.js. Reference-line rendering uses Pillow and NumPy. The optional private material builders additionally require Markdown.

## C1 specification and tests

From the repository root, create the temporary test directory before running the existing test suite:

    python -c "from pathlib import Path; Path('2_evaluation_programs/C1/tmp').mkdir(parents=True, exist_ok=True)"
    cd 2_evaluation_programs/C1
    python -B -m c1eval verify-spec
    python -B -m unittest discover -v

The specification check verifies all 11 registered files. Tests use synthetic observations; they do not evaluate experiment images. The temporary directory is created locally and is not a repository file.

The command-line analyzer accepts the C1 dataset envelope described by its schema:

    python -B -m c1eval analyze --input INPUT_DATASET.json --output NEW_OUTPUT_DIRECTORY

Outputs must use a new directory. Existing output directories are rejected. The comparison command likewise creates a new output file:

    python -B -m c1eval compare --vlm VLM_DATASET.json --human HUMAN_DATASET.json --output NEW_COMPARISON.json

The release permits any writable filesystem location; it retains protocol/hash checks, offline operation and exclusive output creation.

## Human forms

See [the paired-review form guide](human/review_form/README.md). The source and task configurations are provided without experiment images, populated answer sheets, data.js or generated rule pages. They are not a ready-to-administer copy of the study questionnaire.

The C1 choice validator imports a matching copy of the C1 module from its reference directory. That copy is an import dependency; its Python files match the main C1 module.

## Private-input utilities

B/b_report.py expects its structured execution inputs. The scripts in human/review_form/build_history likewise require private source images, records or provenance. They are source utilities rather than public quick-start commands for recreating the original questionnaires. Explicit input arguments replace workstation paths.

Generated provenance, populated forms and execution receipts may contain private inputs. They remain separate from the public structured judgment tables.

## Reference lines and numerical reproduction

The reference-line tool draws the registered C2 boundaries on a supplied image copy. It preserves the source image and requires the expected source-image hash. The lines support human leakage observations; composition, identity and attributes are judged on the unlined image first.

Formal numerical reproduction is provided by [6_statistics](../6_statistics/README.md). Its input tables, formulas and comparison families have their own documented scope.
