from pathlib import Path
import hashlib
import json
import socket
import sys

ROOT = Path(__file__).resolve().parents[1]
SPEC = ROOT / "spec"
RULES_VERSION = "common-rules-v0.4"
RULES = SPEC / "COMMON_RULES_v0.4.md"
PROMPT = SPEC / "VLM/c1_prompt_v0.4.txt"
HUMAN = SPEC / "human/C1_人工说明_v0.4.md"
SCHEMA = SPEC / "VLM/c1_response_schema_v0.4.json"
_guard = False


def sha(data):
    return hashlib.sha256(data).hexdigest().upper()


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def write_json(path, obj):
    Path(path).write_text(json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def no_network():
    global _guard
    if _guard:
        return
    def deny(*args, **kwargs):
        raise RuntimeError("NETWORK_DISABLED: offline validation and tests")
    def audit(event, args):
        if event in {"socket.connect", "socket.getaddrinfo", "socket.gethostbyname", "socket.gethostbyaddr", "socket.bind", "socket.sendto"}:
            deny()
    sys.addaudithook(audit)
    socket.create_connection = deny
    socket.getaddrinfo = deny
    _guard = True


def bindings(source):
    if source not in {"VLM", "HUMAN"}:
        raise ValueError("UNKNOWN_SOURCE")
    return {"protocol_version": RULES_VERSION, "protocol_sha256": sha(RULES.read_bytes()),
            "instruction_sha256": sha((PROMPT if source == "VLM" else HUMAN).read_bytes()),
            "schema_sha256": sha(SCHEMA.read_bytes())}


def verify_spec():
    manifest = read_json(SPEC / "MANIFEST_SHA256.json")
    actual = {p.relative_to(SPEC).as_posix() for p in SPEC.rglob("*") if p.is_file() and p.name != "MANIFEST_SHA256.json"}
    expected = set(manifest["files"])
    if actual != expected:
        raise ValueError("SPEC_FILE_SET_CHANGED")
    for rel, digest in manifest["files"].items():
        path = (SPEC / rel).resolve()
        if not path.is_relative_to(SPEC.resolve()) or sha(path.read_bytes()) != digest:
            raise ValueError("SPEC_HASH_MISMATCH: " + rel)
    return len(expected)
