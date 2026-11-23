# COUPLE layout anchoring

This directory provides two node packages and two UI workflow templates. It extends an existing Prompt Control COUPLE graph; it does not replace the Prompt Control plugin.

## Install

Use an existing compatible ComfyUI installation with `comfyui-prompt-control`. Copy the two directories under `custom_nodes/` into ComfyUI's `custom_nodes` only when the destinations are absent:

- `comfyui-couple-layout-anchor`: derives the anchoring mask from COUPLE regions and applies and releases the layout anchor.
- `comfyui-couple-bgcolour`: estimates a reference colour from a preview image.

Do not overwrite an existing node installation. Restart ComfyUI after installation. Dependencies and the recorded software environment are described in the root `ENVIRONMENT.md`.

## Choose one of the two templates

| Template | Reference colour | Computation |
|---|---|---|
| `COUPLE_Layout_Anchoring_Fixed_Colour.json` | Specified colour; white in the supplied C1 example | Anchor during updates 0–10, release, then finish the 30-update main trajectory |
| `COUPLE_Layout_Anchoring_Preview_Colour.json` | Estimated from an independent short preview | Preview first; restart the main trajectory with the same seed; anchor during updates 0–10, release, then finish the 30-update main trajectory |

Open a template in ComfyUI, select a locally available checkpoint, and replace the shared positive prompt with the required complete COUPLE prompt. The shared seed can be replaced with an item from `../5_inputs_and_records/seeds_50.csv`. Exact experiment prompts, checkpoints, regions and settings are in `../5_inputs_and_records/experiment_configuration.md`. Merely selecting a different model does not establish the reported experiment result.

The preview uses the first six updates of a **30-step noise schedule**, with the final preview update forced to zero noise before decoding. It is not a separate six-step schedule. The main sample starts again from its initial state with the same seed; the six preview updates are additional to the 30 main updates. Choosing a fixed colour in an estimator node would not remove that preview branch; use the fixed-colour template when no preview is required.

Both supplied templates retain the recorded calculation graph, node IDs, links, seed coupling, sampler settings and gutter parameter. Labels, save prefixes and private preparation metadata are adapted for release. The `stage1_anchored` node title is retained because the save prefix obtains the seed through `%stage1_anchored.noise_seed%`.

For the supplied settings, the main sampler uses 30 steps, CFG 5.0, Euler, simple scheduling, an empty negative prompt, batch size 1 and a 1024 × 1024 image. The anchoring gutter is 0.03. Experiment-specific requirements take precedence over changing these values for another use.

COUPLE, MASK and AREA comparison inputs use the original Prompt Control workflow. They are not additional layout-anchoring templates. Their experiment settings are registered in the configuration document.

## Checks without image generation

From the repository root, in an existing compatible Python environment:

```text
python -B 4_layout_anchoring/custom_nodes/comfyui-couple-layout-anchor/tests/test_couple_regions.py
python -B 4_layout_anchoring/custom_nodes/comfyui-couple-layout-anchor/tests/test_layout.py
python -B 4_layout_anchoring/custom_nodes/comfyui-couple-bgcolour/tests/test_bgcolour.py
```

These tests are standalone scripts, not unittest-discovery modules. Their optional arguments require additional inputs that are not part of this repository; omit them for the self-contained synthetic checks. These are software tests, not new generation experiments. Structural validation of the templates does not establish image quality or improvement.

## Included and retained materials

Only two shared workflow templates are supplied. Per-condition copies that differ only in prompt, checkpoint or output naming are consolidated into the experiment configuration document. The per-image reference-colour records, images and original evaluation answers are retained by the author and are not included.

The public templates are release adaptations of the recorded workflows. Repository provenance retains original and public file hashes and explains the edits. The algorithm and experimental input values are unchanged.

## License

The node packages retain their GPL-3.0 license texts. ComfyUI, Prompt Control and the model weights are external dependencies.
