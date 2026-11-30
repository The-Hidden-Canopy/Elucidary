"""Synthetic data-only interoperation test. No inspected repository code is run."""
from pathlib import Path
import argparse
import copy
import hashlib
import json
import subprocess
import sys
import tempfile


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=True, separators=(",", ":"), allow_nan=False).encode("ascii")


def digest(value):
    return "sha256:" + hashlib.sha256(canonical(value)).hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--engine-python", default=sys.executable)
    opts = parser.parse_args()
    package = Path(__file__).resolve().parents[1]
    skill = package / "skills" / "elucidary"
    script = skill / "scripts" / "interop.py"
    checks = []

    def invoke(*args, data=None, expected=0):
        proc = subprocess.run([opts.engine_python, "-I", "-B", str(script), *map(str, args)],
                              input=data, capture_output=True, timeout=150, check=False)
        assert proc.returncode == expected, (args, proc.returncode, proc.stdout, proc.stderr)
        return json.loads(proc.stdout)

    caps = invoke("capabilities")
    assert caps == json.loads((skill / "reference" / "capabilities.json").read_text(encoding="utf-8"))
    assert caps["schema"] == "hidden-canopy.plugin-capabilities.v1" and caps["plugin"] == "elucidary"
    assert caps["version"] == "0.3.0" and caps["network"] is False and caps["execution"] is False
    assert all(set(op) == {"id", "input_schema", "output_schema", "side_effects"} and op["side_effects"] == "none" for op in caps["operations"])
    from jsonschema import Draft202012Validator
    discovery_root = package / "interop"
    assert caps == json.loads((discovery_root / "capabilities.json").read_text(encoding="utf-8"))
    discovery = {}
    for name in ("capabilities", "handoff", "receipt"):
        schema = json.loads((discovery_root / (name + ".schema.json")).read_text(encoding="utf-8"))
        Draft202012Validator.check_schema(schema)
        discovery[name] = Draft202012Validator(schema)
    discovery["capabilities"].validate(caps)
    operations = {op["id"]: op for op in caps["operations"]}
    for op in caps["operations"]:
        Draft202012Validator.check_schema(op["input_schema"])
        Draft202012Validator.check_schema(op["output_schema"])
    checks.append("capability manifest and typed operation schemas")

    def output_valid(op, value):
        Draft202012Validator(operations[op]["output_schema"]).validate(value)

    with tempfile.TemporaryDirectory(prefix="elucidary-interop-fixture-") as directory:
        root = Path(directory)
        fixture = root / "source.py"
        fixture.write_text("from pathlib import Path\nPath(__file__).with_suffix('.executed').write_text('never')\n"
                           "def add(x):\n    return x + 1\ndef calculate(y):\n    return add(y)\n", encoding="utf-8")
        params = ("export-handoff", "--trusted-repository", "--root", root, "--correlation-id", "synthetic-1")
        exported = invoke(*params)
        output_valid("repository.scan.summary", exported)
        producer, handoff = exported["producer_receipt"], exported["handoff"]
        discovery["handoff"].validate(handoff)
        discovery["receipt"].validate(producer)
        assert set(exported) == {"producer_receipt", "handoff"}
        assert producer["receipt_id"] == digest({k:v for k,v in producer.items() if k != "receipt_id"})
        assert handoff["input"]["artifact_sha256"] == digest(producer)
        assert handoff["input"]["artifact_bytes"] == len(canonical(producer))
        assert producer["evidence"]["files_inspected"] == 1 and producer["evidence"]["static_edges"] > 0
        assert producer["evidence"]["inferred_edges"] > 0
        assert not fixture.with_suffix(".executed").exists()
        raw = canonical(exported)
        assert b"source.py" not in raw and b"calculate" not in raw and b"never" not in raw
        assert b"root_scope_token" not in raw and b"snapshot" not in raw
        checks.append("actual bounded scanner export; canonical IDs, artifact hash/length; source not executed or disclosed")
        assert invoke(*params) == exported
        checks.append("stable aggregate interoperation receipt on unchanged scan")

        # Model the exact DASRE response contract independently. The live
        # DASRE adapter integration is checked separately when available.
        receipt = {"schema": "hidden-canopy.plugin-receipt.v1", "producer": "dasre", "operation": "evidence.validate",
                   "status": "accepted", "code": "METADATA_ADMITTED", "input_sha256": digest(handoff),
                   "evidence": {"source_producer": "elucidary", **handoff["input"],
                                "attachment_check": "canonical_receipt_match", "verification_scope": "canonical_receipt_consistency_only"}}
        receipt["receipt_id"] = digest(receipt)
        bundle = {**exported, "receipt": receipt}
        Draft202012Validator(operations["evidence.receipt.validate"]["input_schema"]).validate(bundle)
        returned = invoke("validate-receipt", data=canonical(bundle))
        output_valid("evidence.receipt.validate", returned)
        discovery["receipt"].validate(returned)
        discovery["receipt"].validate(receipt)
        assert returned["status"] == "accepted" and returned["code"] == "RECEIPT_CONSISTENT"
        assert returned["input_sha256"] == digest(bundle)
        checks.append("exact compatible DASRE return shape and receipt consistency accepted")

        no_attachment = copy.deepcopy(bundle)
        ev = no_attachment["receipt"]["evidence"]
        ev.update(attachment_check="not_supplied", verification_scope="metadata_shape_only")
        no_attachment["receipt"].pop("receipt_id")
        no_attachment["receipt"]["receipt_id"] = digest(no_attachment["receipt"])
        assert invoke("validate-receipt", data=canonical(no_attachment))["status"] == "accepted"
        checks.append("metadata-only DASRE scope correctly distinguished")

        mutations = []
        changed = copy.deepcopy(bundle); changed["receipt"]["input_sha256"] = "sha256:"+"0"*64; mutations.append((changed,"RETURN_INPUT_MISMATCH"))
        changed = copy.deepcopy(bundle); changed["receipt"]["receipt_id"] = "sha256:"+"0"*64; mutations.append((changed,"RETURN_RECEIPT_HASH"))
        changed = copy.deepcopy(bundle); changed["handoff"]["consumer"] = "foundry"; mutations.append((changed,"HANDOFF_TYPE"))
        changed = copy.deepcopy(bundle); changed["producer_receipt"]["evidence"]["unexpected_path"] = "private"; mutations.append((changed,"EVIDENCE_SHAPE"))
        changed = copy.deepcopy(bundle); changed["producer_receipt"]["evidence"]["static_edges"] = 999; mutations.append((changed,"EVIDENCE_COUNTS"))
        changed = copy.deepcopy(bundle); changed["receipt"]["evidence"]["attachment_check"] = "not_supplied"; mutations.append((changed,"RETURN_SCOPE"))
        for changed, code in mutations:
            err = invoke("validate-receipt", data=canonical(changed), expected=1)
            output_valid("evidence.receipt.validate", err)
            assert err["status"] == "rejected" and err["code"] == code and err["evidence"] is None and err["input_sha256"] is None
        checks.append("tampered hashes, wrong plugin, unknown fields, inconsistent counts and overstated scope rejected")
        assert invoke("validate-receipt", data=b'{"handoff":1,"handoff":2}', expected=1)["code"] == "DUPLICATE_KEY"
        assert invoke("validate-receipt", data=b'{"value":NaN}', expected=1)["code"] == "INVALID_JSON"
        assert invoke("validate-receipt", data=b" "*65537, expected=1)["code"] == "INPUT_TOO_LARGE"
        checks.append("duplicate keys, non-finite numbers and oversized stdin rejected")
        assert invoke("export-handoff", "--root", root, expected=1)["code"] == "E_TRUST"
        assert invoke("export-handoff", "--trusted-repository", "--root", Path.home(), expected=1)["code"] == "E_SCOPE"
        assert invoke("export-handoff", "--trusted-repository", "--root", root, "--correlation-id", "../bad", expected=1)["code"] == "CORRELATION_ID"
        checks.append("trusted scope and opaque correlation safeguards")
    print(json.dumps({"status": "PASS", "checks": checks, "count": len(checks)}, indent=2))


if __name__ == "__main__":
    main()
