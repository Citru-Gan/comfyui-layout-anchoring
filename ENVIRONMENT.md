# Environment and dependencies

The supplied environment records identify these dependency revisions; read-only inspection of the local checkouts confirmed the same revisions during packaging:

| Component | Recorded version | Commit |
|---|---|---|
| ComfyUI | 0.8.0 | fc0cb10bcbee6e73ed3caf34c27f7bde4559a07f |
| comfyui-prompt-control | 3.0.0-beta.4 | f9c5da72103d142047eb618f8d9c71ac3b7aff63 |

The auxiliary software checks use Python 3.10.11, PyTorch 2.7.0+cu126, NumPy 1.26.4, Pillow 10.3.0 and jsonschema 4.20.0. These are the inspected software versions, not a request to replace an existing working environment.

- Statistical reproduction uses Python's standard library.
- Evaluation validation uses jsonschema. Reference-line drawing uses NumPy and Pillow.
- Diagnostic and anchoring nodes use the existing ComfyUI/PyTorch environment.
- Synthetic questionnaire-export checks use Node.js. The HTML form itself runs in a browser.
- Source-only questionnaire construction also requires its user-supplied private inputs; it is not part of the public quick start.

No package installer modifies ComfyUI or its original Prompt Control plugin automatically. Model weights are selected by the user; no weights are bundled or downloaded by these tools. See 5_inputs_and_records/experiment_configuration.md for checkpoint selection entries and sampling settings.

The two layout templates and the unified diagnostic template receive software/graph checks without image generation during packaging. The 21 diagnostic configurations identify the actual diagnostic computations; their output save prefixes are adapted for the public copy.
