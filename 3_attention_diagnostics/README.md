# Attention diagnostics

This directory contains the two-character attention observers and one unified input workflow. The observer records projected queries and keys while the original attention computation supplies the generated image. The heatmaps are diagnostic observations, not a measure of improvement by themselves.

## Install and open the unified workflow

Use an existing compatible ComfyUI installation with `comfyui-prompt-control`. Copy `custom_nodes/comfyui-regional-attention-pair-v03` into that installation's `custom_nodes` directory only if the destination is absent. Keep an existing installation rather than overwriting it.

The installer, checked with PowerShell 7, adds only `comfyui-rdp03-unified-input`. It requires both Prompt Control and RDP03 to be present, refuses links or conflicting files, and does not replace existing files:

```powershell
$ComfyRoot = Read-Host 'Existing ComfyUI directory'
.\3_attention_diagnostics\Install.ps1 -ComfyRoot $ComfyRoot
```

Alternatively, manually copy `comfyui-rdp03-unified-input` into an absent destination. Restart ComfyUI, then open `workflows/RDP03_Unified_TwoCharacter_v1.json`. Select a local checkpoint and paste the complete positive prompt into the shared input. The corresponding `_api.json` is an API representation of the same graph.

The adapter accepts supported static two-character Baseline, COUPLE, MASK and AREA prompts. It preserves their text and regional coordinates and derives the phrase queries. It does not support the three-, five- or seven-person experiment prompts. Ambiguous or unsupported input is rejected before sampling.

An ordinary execution of this workflow performs both a diagnostic sample and a native control sample. It saves the generated images and the phrase heatmaps. Nothing is queued merely by opening the JSON.

## Actual diagnostic configurations

`archive/run_configs_21/` contains 21 API graphs corresponding to the diagnostic results:

- F01–F12: experiment A, four methods, seed-list items 1, 25 and 50.
- F13–F18: experiment C1, Baseline and COUPLE, with RDP02.
- F19–F21: experiment C1, MASK, with RDP03.

The unified adapter was not used to produce those 21 diagnostic outputs. Its checks concern software operation; they do not establish image equivalence with those runs.

Each archived graph was extracted from the source PNG's `prompt` field. The public copy changes only the SaveImage output directory prefixes to `RDPair_v02` or `RDPair_v03`. The observer implementations use those same neutral directories for reports and raw heatmap arrays. Model selection, prompts, seeds, graph connections, sampler settings and attention queries remain unchanged. Original and public hashes are recorded in the repository provenance.

RDP02 is retained to represent the implementation used by F13–F18. For these graphs, install `comfyui-regional-attention-pair-v02` in an absent destination. The unified input workflow uses RDP03.

The historical prompt fixtures contain neutral source identifiers. Their prompts and expected query strings remain unchanged. Original images, reports, and the private identifier-to-path map are not included.

## Checks without image generation

From the repository root, use a Python environment with the dependencies listed in `ENVIRONMENT.md`. The adapter tests use mocks:

```text
python -B -m unittest discover -s 3_attention_diagnostics/tests -p "test_*.py"
python -B -m unittest discover -s 3_attention_diagnostics/custom_nodes/comfyui-regional-attention-pair-v02/tests -p "test_*.py"
python -B -m unittest discover -s 3_attention_diagnostics/custom_nodes/comfyui-regional-attention-pair-v03/tests -p "test_*.py"
```

The ComfyUI preflight requires an existing ComfyUI directory and the checkpoint filename selected by the template. It validates graph inputs without loading weights or executing the graph:

```powershell
python -B 3_attention_diagnostics/tests/validate_comfy_no_generation.py --comfy-root $ComfyRoot
```

It redirects import-time directories to an isolated temporary base, blocks writes outside that base except an explicitly requested new report, and blocks network connections, checkpoint loading and graph execution. By default the report goes to stdout. `--report` may name a new file outside this repository. `--checkpoint-root` can add an existing read-only checkpoint search directory. The script does not download models or change the ComfyUI installation.

`tools/compare_rgb.py` compares two existing images. It does not generate an image. A successful software check or a nonzero pixel difference does not establish better colour binding.

## License

Code is distributed under the repository's GPL-3.0 license. The included license notices are preserved. Model weights and ComfyUI/Prompt Control are external dependencies.
