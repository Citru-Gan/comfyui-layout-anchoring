# Evaluation specifications

This directory contains the prompts, output schemas and geometry used for image evaluation. The generation prompts are listed in [the experiment configuration](../5_inputs_and_records/experiment_configuration.md).

| Task | Prompt and schema |
|---|---|
| A and S1 | [A_S1](protocols_LF/A_S1/) |
| B with three people | [B3](protocols_LF/B3/) |
| B with five people | [B5](protocols_LF/B5/) |
| B with seven people | [B7](protocols_LF/B7/) |
| C1: two-person attributes and separation | [C1](protocols_LF/C1/), including observer rules |
| C2: attributes and exclusive-region feature leakage | [C2](protocols_LF/C2/), choosing the matching 25, 50 or 75 configuration |
| S2: named characters | [S2](S2/) |

Read the complete prompt and its corresponding schema together. The task-specific rules determine identity matching, required attributes, composition eligibility, uncertainty and missing-person states. C2 geometry is part of its evaluation specification.

## Byte representations

[protocols_LF](protocols_LF/) retains the LF files. [protocols_CRLF](protocols_CRLF/) retains the available CRLF counterparts for A/S1, B3/B5/B7 and C1. The directory names describe newline representation, not different evaluation criteria.

The [LF manifest](protocols_LF/protocol_manifest_subset.json) records distributed-file hashes, source-byte hashes and newline-normalized text equivalence. Its file paths are relative to its own directory. A hash of a file includes its newline bytes; it is not interchangeable with a hash of prompt text without a trailing newline.

## C1 shared rules and software

The C1 shared specification is kept beside its validator at [2_evaluation_programs/C1/spec](../2_evaluation_programs/C1/spec/). This preserves the validator's relative imports and specification hash checks. [C1_common_rules](C1_common_rules/README.md) is an entry point rather than a second copy of the specification.

The release copy of the common-rules document removes private administrative metadata and source locations. The measurement rules, prompts, schemas and observation choices are preserved. The specification manifest and its fixed-hash test identify the release copy; root provenance records the source and release hashes separately.

The [evaluation-program guide](../2_evaluation_programs/README.md) explains software validation. Public structured observations and their scope are documented in [inputs and records](../5_inputs_and_records/README.md).
