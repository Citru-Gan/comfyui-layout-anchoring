import argparse
import json
from pathlib import Path
from .common import no_network, verify_spec
from .analysis import load_dataset, export


def main():
    no_network()
    parser = argparse.ArgumentParser(description="C1 v0.4 offline record analysis; no model or API caller")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("verify-spec")
    analyze = sub.add_parser("analyze")
    analyze.add_argument("--input", required=True)
    analyze.add_argument("--output", required=True)
    compare = sub.add_parser("compare")
    compare.add_argument("--vlm",required=True)
    compare.add_argument("--human",required=True)
    compare.add_argument("--output",required=True)
    args = parser.parse_args()
    try:
        if args.command == "verify-spec":
            print(json.dumps({"verified_spec_files":verify_spec()}))
        elif args.command == "analyze":
            result = export(load_dataset(args.input), args.output)
            print(json.dumps({"records":len(result["rows"]), "issues":len(result["issues"]),
                              "data_kind":result["metadata"]["data_kind"]}))
        else:
            from .compare import compare
            result=compare(load_dataset(args.vlm),load_dataset(args.human))
            out=Path(args.output).resolve()
            with out.open("x",encoding="utf-8") as f:
                json.dump(result,f,ensure_ascii=False,indent=2,allow_nan=False)
            print(json.dumps({"paired_images":result["paired_images"]}))
        return 0
    except (ValueError, OSError, RuntimeError) as error:
        print(type(error).__name__ + ": " + str(error))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
