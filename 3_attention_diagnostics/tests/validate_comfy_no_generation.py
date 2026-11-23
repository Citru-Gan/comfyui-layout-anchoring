"""Validate the released diagnostic graph without executing it.

The existing ComfyUI installation and its checkpoint directory are read-only
inputs. Import-time directories are redirected to an isolated temporary base.
No checkpoint loading, network connection, server, queue or sampler is allowed.
"""
import argparse
import asyncio
import copy
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile

BASE = Path(__file__).resolve().parents[1]


def arguments():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--comfy-root", default=os.environ.get("COMFYUI_ROOT"),
                        help="Existing ComfyUI directory; alternatively set COMFYUI_ROOT.")
    parser.add_argument("--checkpoint-root", type=Path,
                        help="Optional read-only checkpoint search directory.")
    parser.add_argument("--report", type=Path,
                        help="Optional new JSON report outside the released repository; otherwise stdout.")
    opts = parser.parse_args()
    if not opts.comfy_root:
        parser.error("--comfy-root or COMFYUI_ROOT is required.")
    opts.comfy_root = Path(opts.comfy_root).expanduser().resolve()
    if not (opts.comfy_root / "folder_paths.py").is_file():
        parser.error("The specified directory is not a compatible ComfyUI installation.")
    if opts.checkpoint_root:
        opts.checkpoint_root = opts.checkpoint_root.expanduser().resolve()
        if not opts.checkpoint_root.is_dir():
            parser.error("--checkpoint-root must be an existing directory.")
    if opts.report:
        opts.report = opts.report.expanduser().resolve()
        if opts.report.is_relative_to(BASE.parent):
            parser.error("--report must be outside the released repository.")
        if opts.report.exists():
            parser.error("The report already exists; no file will be overwritten.")
        opts.report.parent.mkdir(parents=True, exist_ok=True)
    return opts


def forbid_execution(*args, **kwargs):
    raise AssertionError("This preflight must not load weights, execute a graph or sample images.")


def install_write_guard(scratch, report):
    scratch = scratch.resolve()
    report = report.resolve() if report else None
    writes = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND

    def permitted(path):
        if isinstance(path, int):
            return True
        if os.fsdecode(path).casefold() == os.devnull.casefold():
            return True
        candidate = Path(os.fsdecode(path)).resolve()
        return candidate.is_relative_to(scratch) or candidate == report

    def audit(event, values):
        if event == "socket.connect":
            raise AssertionError("Network connections are disabled in this preflight.")
        if event == "open":
            path, mode, flags = values
            is_write = (isinstance(mode, str) and any(c in mode for c in "wax+")) or bool(flags & writes)
            if is_write and not permitted(path):
                raise AssertionError("Write outside the temporary preflight directory was blocked.")
        elif event in ("os.mkdir", "os.remove", "os.rmdir"):
            if not permitted(values[0]):
                raise AssertionError("Filesystem mutation outside the temporary directory was blocked.")
        elif event in ("os.rename", "os.replace"):
            if not permitted(values[0]) or not permitted(values[1]):
                raise AssertionError("Move outside the temporary directory was blocked.")

    sys.addaudithook(audit)


async def validate(opts, scratch):
    comfy_root = opts.comfy_root
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(comfy_root))
    # Parse our own options before importing ComfyUI's independent CLI parser.
    sys.argv = [sys.argv[0]]
    from comfy.cli_args import args
    args.cpu = True
    args.disable_xformers = True
    args.base_directory = str(scratch)
    args.input_directory = str(scratch / "input")
    args.output_directory = str(scratch / "output")
    args.temp_directory = str(scratch / "temp")
    args.user_directory = str(scratch / "user")

    import folder_paths
    checkpoint_root = opts.checkpoint_root or comfy_root / "models/checkpoints"
    folder_paths.add_model_folder_path("checkpoints", str(checkpoint_root))
    import nodes
    import execution
    import comfy.sd
    import comfy.sample
    import torch

    comfy.sd.load_checkpoint_guess_config = forbid_execution
    comfy.sample.sample = forbid_execution
    execution.PromptExecutor.execute = forbid_execution
    torch.load = forbid_execution
    for name in ("load_diffusion_model", "load_unet"):
        if hasattr(comfy.sd, name):
            setattr(comfy.sd, name, forbid_execution)

    modules = [
        comfy_root / "custom_nodes/comfyui-prompt-control",
        BASE / "custom_nodes/comfyui-regional-attention-pair-v03",
        BASE / "custom_nodes/comfyui-rdp03-unified-input",
        comfy_root / "comfy_extras/nodes_primitive.py",
    ]
    for module in modules:
        if not module.exists():
            raise RuntimeError("A required node module is missing: " + module.name)
        if not await nodes.load_custom_node(str(module)):
            raise RuntimeError("Cannot register required module: " + module.name)

    workflow_path = BASE / "workflows/RDP03_Unified_TwoCharacter_v1_api.json"
    prompt = json.loads(workflow_path.read_text(encoding="utf-8"))["prompt"]
    checkpoints = folder_paths.get_filename_list("checkpoints")
    requested = prompt["1"]["inputs"]["ckpt_name"]
    if requested not in checkpoints:
        raise RuntimeError("The template checkpoint is unavailable. Select a locally available model "
                           "in a working copy; this check does not download or load weights.")
    fixtures = json.loads((BASE / "tests/historical_prompt_cases.json").read_text(encoding="utf-8"))["cases"]
    cases = [{"case": "DEFAULT_C1_S001", "text": prompt["2"]["inputs"]["positive_text"]}] + fixtures
    results = []
    for case in cases:
        graph = copy.deepcopy(prompt)
        graph["2"]["inputs"]["positive_text"] = case["text"]
        valid, error, outputs, node_errors = await execution.validate_prompt(case["case"], graph, None)
        assert valid and set(outputs) == {"8", "9", "17"} and not node_errors, (case["case"], error, node_errors)
        results.append({"case": case["case"], "valid": valid, "validated_output_nodes": sorted(outputs)})
    invalid = copy.deepcopy(prompt)
    invalid["2"]["inputs"]["positive_text"] = "3girls, red hair, blue sweater"
    valid, error, outputs, node_errors = await execution.validate_prompt("REJECT_THREE_PERSONS", invalid, None)
    assert not valid and not outputs and "2" in node_errors, (valid, error, outputs, node_errors)
    return {
        "passed": True,
        "check": "ComfyUI execution.validate_prompt; CPU; graph execution disabled",
        "checkpoint_loaded": False, "server_started": False, "images_generated": 0,
        "import_writes_restricted_to_temporary_base": True,
        "loaded_node_modules": [p.name for p in modules],
        "workflow_sha256": hashlib.sha256(workflow_path.read_bytes()).hexdigest(),
        "valid_case_count": len(results), "cases": results,
        "unsupported_three_person_prompt_rejected": True,
        "limits": "No actual CLIP encoding, attention collection, GPU sampling, image equality "
                  "or frontend drag-and-drop test is performed.",
    }


def main():
    opts = arguments()
    with tempfile.TemporaryDirectory(prefix="comfy-preflight-") as location:
        scratch = Path(location)
        for sub in ("input", "output", "temp", "user"):
            (scratch / sub).mkdir()
        # Imported libraries also use this temporary base for incidental caches.
        os.environ["TMP"] = os.environ["TEMP"] = str(scratch / "temp")
        tempfile.tempdir = str(scratch / "temp")
        # Windows creates an internal loopback socketpair for the event loop.
        # Create that local wake-up mechanism before blocking network connects.
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        install_write_guard(scratch, opts.report)
        try:
            report = loop.run_until_complete(validate(opts, scratch))
        finally:
            loop.close()
            asyncio.set_event_loop(None)
        text = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
        if opts.report:
            with opts.report.open("x", encoding="utf-8", newline="\n") as stream:
                stream.write(text)
        print(text, end="")


if __name__ == "__main__":
    main()
