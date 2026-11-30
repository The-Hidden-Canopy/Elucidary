"""Elucidary metadata-only interoperation with the common Hidden Canopy contract."""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import runpy
import sys
from types import SimpleNamespace

CAPS = "hidden-canopy.plugin-capabilities.v1"
HANDOFF = "hidden-canopy.plugin-handoff.v1"
RECEIPT = "hidden-canopy.plugin-receipt.v1"
VERSION = "0.3.0"
MAX_INPUT_BYTES = 65536
HASH_PATTERN = re.compile(r"sha256:[0-9a-f]{64}")
CORRELATION_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}")
VERSION_PATTERN = re.compile(r"[0-9]{1,6}\.[0-9]{1,6}\.[0-9]{1,6}")
ARTIFACT_KIND = "elucidary-repository-receipt"
SUMMARY = {"status": "metadata_admitted", "scope": "static-repository-analysis", "contract_tier": "observed"}


class ContractError(Exception):
    def __init__(self, code):
        self.code = code


def ensure(condition, code):
    if not condition:
        raise ContractError(code)


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=True, separators=(",", ":"), allow_nan=False).encode("ascii")


def hash_json(value):
    return "sha256:" + hashlib.sha256(canonical(value)).hexdigest()


def is_hash(value):
    return type(value) is str and bool(HASH_PATTERN.fullmatch(value))


def exact(value, keys):
    return type(value) is dict and set(value) == set(keys)


def bounded_int(value, maximum):
    return type(value) is int and 0 <= value <= maximum


def make_receipt(operation, status, code, input_sha256, evidence):
    value = {"schema": RECEIPT, "producer": "elucidary", "operation": operation, "status": status,
             "code": code, "input_sha256": input_sha256, "evidence": evidence}
    return {**value, "receipt_id": hash_json(value)}


def verify_receipt_id(value):
    return is_hash(value.get("receipt_id")) and value["receipt_id"] == hash_json(
        {k: v for k, v in value.items() if k != "receipt_id"})


def validate_scan_evidence(evidence):
    maximums = {"files_inspected": 200, "node_count": 600, "edge_count": 3000, "static_edges": 3000,
                "inferred_edges": 3000, "warning_count": 400, "unsupported_files": 1_000_000}
    bools = ("coverage_lower_bound", "graph_edge_cap_reached", "graph_item_cap_reached")
    ensure(exact(evidence, ("scanner_version", *maximums, *bools)), "EVIDENCE_SHAPE")
    ensure(type(evidence["scanner_version"]) is str and VERSION_PATTERN.fullmatch(evidence["scanner_version"]), "EVIDENCE_VERSION")
    ensure(all(bounded_int(evidence[k], bound) for k, bound in maximums.items()), "EVIDENCE_BOUNDS")
    ensure(all(type(evidence[k]) is bool for k in bools), "EVIDENCE_TYPE")
    ensure(evidence["static_edges"] + evidence["inferred_edges"] == evidence["edge_count"], "EVIDENCE_COUNTS")


def validate_producer_receipt(receipt):
    fields = ("schema", "producer", "operation", "status", "code", "input_sha256", "evidence", "receipt_id")
    ensure(exact(receipt, fields), "PRODUCER_RECEIPT_SHAPE")
    ensure(receipt["schema"] == RECEIPT and receipt["producer"] == "elucidary" and
           receipt["operation"] == "repository.scan.summary" and receipt["status"] == "accepted" and
           receipt["code"] == "STATIC_EVIDENCE_RECORDED", "PRODUCER_RECEIPT_TYPE")
    ensure(is_hash(receipt["input_sha256"]), "PRODUCER_INPUT_HASH")
    validate_scan_evidence(receipt["evidence"])
    ensure(verify_receipt_id(receipt), "PRODUCER_RECEIPT_HASH")


def validate_outbound_handoff(handoff, producer_receipt):
    ensure(type(handoff) is dict and set(handoff) in (
           {"schema", "producer", "consumer", "operation", "input"},
           {"schema", "producer", "consumer", "operation", "input", "correlation_id"}), "HANDOFF_SHAPE")
    ensure(handoff["schema"] == HANDOFF and handoff["producer"] == "elucidary" and
           handoff["consumer"] == "dasre" and handoff["operation"] == "evidence.validate", "HANDOFF_TYPE")
    if "correlation_id" in handoff:
        ensure(type(handoff["correlation_id"]) is str and CORRELATION_PATTERN.fullmatch(handoff["correlation_id"]), "CORRELATION_ID")
    expected = {"artifact_kind": ARTIFACT_KIND, "artifact_sha256": hash_json(producer_receipt),
                "artifact_bytes": len(canonical(producer_receipt)), "producer_receipt_id": producer_receipt["receipt_id"], "summary": SUMMARY}
    ensure(type(handoff["input"]) is dict and handoff["input"] == expected and
           type(handoff["input"]["artifact_bytes"]) is int, "HANDOFF_RECEIPT_MISMATCH")


def export_handoff(root, trust, correlation_id=None):
    if correlation_id is not None:
        ensure(type(correlation_id) is str and CORRELATION_PATTERN.fullmatch(correlation_id), "CORRELATION_ID")
    # Explicitly load only our own bundled scanner adapter. Never import or
    # execute source from the repository selected in the request.
    scanner = runpy.run_path(str(Path(__file__).resolve().with_name("scan.py")))
    args = SimpleNamespace(root=root, trusted_repository=trust, expect_snapshot=None)
    try:
        scope = scanner["require_root"](args)
        status = scanner["dependency_status"]()
        scanner["validate_preflight"](status)
        _, _, nodes, edges, raw = scanner["scan"](args, scope, status["elucidary_distribution_version"])
    except scanner["ToolError"] as exc:
        raise ContractError(exc.code) from None
    counts = Counter(e.get("evidence") for e in edges)
    cov = raw["coverage"]
    evidence = {"scanner_version": raw["scanner_version"], "files_inspected": raw["files_inspected"],
                "node_count": len(nodes), "edge_count": len(edges), "static_edges": counts["static"],
                "inferred_edges": counts["inferred"], "warning_count": raw["warning_count"],
                "unsupported_files": cov["unsupported_files"],
                "coverage_lower_bound": cov["supported_files_found_is_lower_bound"],
                "graph_edge_cap_reached": raw["graph_edge_cap_reached"],
                "graph_item_cap_reached": raw["graph_item_cap_reached"]}
    validate_scan_evidence(evidence)
    # The shared receipt deliberately has no source paths, raw source, code
    # identifiers, root token, source digest, or repository snapshot hash.
    # This input hash binds only the metadata-level scan request.
    safe_request = {"operation": "repository.scan.summary", "scanner_version": evidence["scanner_version"],
                    "bounds": cov["limits"], "mode": "trusted-local-static"}
    receipt = make_receipt("repository.scan.summary", "accepted", "STATIC_EVIDENCE_RECORDED", hash_json(safe_request), evidence)
    handoff = {"schema": HANDOFF, "producer": "elucidary", "consumer": "dasre", "operation": "evidence.validate",
               "input": {"artifact_kind": ARTIFACT_KIND, "artifact_sha256": hash_json(receipt),
                         "artifact_bytes": len(canonical(receipt)), "producer_receipt_id": receipt["receipt_id"], "summary": SUMMARY}}
    if correlation_id is not None:
        handoff["correlation_id"] = correlation_id
    validate_producer_receipt(receipt)
    validate_outbound_handoff(handoff, receipt)
    return {"handoff": handoff, "producer_receipt": receipt}


def validate_return_value(bundle):
    ensure(exact(bundle, ("handoff", "producer_receipt", "receipt")), "RETURN_BUNDLE_SHAPE")
    producer, handoff, receipt = bundle["producer_receipt"], bundle["handoff"], bundle["receipt"]
    validate_producer_receipt(producer)
    validate_outbound_handoff(handoff, producer)
    ensure(exact(receipt, ("schema", "producer", "operation", "status", "code", "input_sha256", "evidence", "receipt_id")), "RETURN_RECEIPT_SHAPE")
    ensure(receipt["schema"] == RECEIPT and receipt["producer"] == "dasre" and receipt["operation"] == "evidence.validate", "RETURN_RECEIPT_TYPE")
    ensure(receipt["status"] == "accepted" and receipt["code"] == "METADATA_ADMITTED", "RETURN_NOT_ACCEPTED")
    ensure(receipt["input_sha256"] == hash_json(handoff), "RETURN_INPUT_MISMATCH")
    ev = receipt["evidence"]
    ensure(exact(ev, ("source_producer", "artifact_kind", "artifact_sha256", "artifact_bytes", "producer_receipt_id",
                      "summary", "attachment_check", "verification_scope")), "RETURN_EVIDENCE_SHAPE")
    expected = {"source_producer": "elucidary", **handoff["input"]}
    ensure(all(ev[k] == v for k, v in expected.items()) and type(ev["artifact_bytes"]) is int, "RETURN_EVIDENCE_MISMATCH")
    allowed_pairs = {("not_supplied", "metadata_shape_only"), ("canonical_receipt_match", "canonical_receipt_consistency_only")}
    ensure(type(ev["attachment_check"]) is str and type(ev["verification_scope"]) is str
           and (ev["attachment_check"], ev["verification_scope"]) in allowed_pairs, "RETURN_SCOPE")
    ensure(verify_receipt_id(receipt), "RETURN_RECEIPT_HASH")
    return make_receipt("evidence.receipt.validate", "accepted", "RECEIPT_CONSISTENT", hash_json(bundle),
                        {"source_producer": "dasre", "matched_producer_receipt_id": producer["receipt_id"],
                         "dasre_receipt_id": receipt["receipt_id"], "attachment_check": ev["attachment_check"],
                         "verification_scope": "canonical_metadata_consistency_only"})


def strict_pairs(items):
    out = {}
    for key, val in items:
        ensure(key not in out, "DUPLICATE_KEY")
        out[key] = val
    return out


def read_bundle():
    raw = sys.stdin.buffer.read(MAX_INPUT_BYTES + 1)
    ensure(len(raw) <= MAX_INPUT_BYTES, "INPUT_TOO_LARGE")
    try:
        return json.loads(raw.decode("utf-8"), object_pairs_hook=strict_pairs,
                          parse_constant=lambda _value: (_ for _ in ()).throw(ContractError("INVALID_JSON")))
    except (UnicodeError, ValueError, RecursionError):
        raise ContractError("INVALID_JSON") from None


def parse():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("capabilities")
    out = sub.add_parser("export-handoff")
    out.add_argument("--root", required=True)
    out.add_argument("--trusted-repository", action="store_true")
    out.add_argument("--correlation-id")
    sub.add_parser("validate-receipt", help="Validate a data-only JSON bundle from stdin, no file/path arguments")
    return parser.parse_args()


def main():
    args = parse()
    operation = {"capabilities": "capabilities.discover", "export-handoff": "repository.scan.summary",
                 "validate-receipt": "evidence.receipt.validate"}[args.action]
    try:
        if args.action == "capabilities":
            path = Path(__file__).resolve().parent.parent / "reference" / "capabilities.json"
            result = json.loads(path.read_text(encoding="utf-8"))
            ensure(result["schema"] == CAPS and result["plugin"] == "elucidary" and result["version"] == VERSION, "MANIFEST_MISMATCH")
        elif args.action == "export-handoff":
            result = export_handoff(args.root, args.trusted_repository, args.correlation_id)
        else:
            result = validate_return_value(read_bundle())
        sys.stdout.buffer.write(canonical(result) + b"\n")
        return 0
    except ContractError as exc:
        output = make_receipt(operation, "rejected", exc.code, None, None)
    except Exception:
        output = make_receipt(operation, "rejected", "INTERNAL_ERROR", None, None)
    sys.stdout.buffer.write(canonical(output) + b"\n")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

