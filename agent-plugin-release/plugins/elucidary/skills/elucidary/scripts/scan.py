"""Versioned, bounded local adapter for read-only source comprehension."""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
from importlib import metadata, util
import json
import os
from pathlib import Path, PurePosixPath
import re
import sys
import time

VERSION = "0.2.0"
SCHEMA = "elucidary-tool-response/2"
AUTHORITY = "read-only-static-repository-comprehension"
MAX_PAGE, MAX_ITEMS, MAX_EDGES = 40, 600, 3000
EXCLUDED = {".git", ".hg", ".svn", ".ssh", ".aws", ".gnupg", ".codex", ".claude", ".env", "secrets", "credentials"}
NODE_FIELDS = ("id", "kind", "name", "path", "line", "end_line", "language", "sha256", "evidence", "parse_status")
EDGE_FIELDS = ("source", "target", "kind", "path", "line", "evidence", "basis", "sha256")


class ToolError(Exception):
    def __init__(self, code, message, exit_code=1):
        self.code, self.message, self.exit_code = code, message, exit_code


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def digest(value):
    return hashlib.sha256(canonical(value).encode("ascii")).hexdigest()


def select(record, fields):
    return {field: record[field] for field in fields if field in record}


def envelope(request_id, action, *, payload=None, error=None):
    return {"schema": SCHEMA, "adapter_version": VERSION, "request_id": request_id,
            "action": action, "authority": AUTHORITY, "ok": error is None,
            "result": payload if error is None else None,
            "error": None if error is None else {"code": error.code, "message": error.message}}


class JsonParser(argparse.ArgumentParser):
    def error(self, message):
        raise ToolError("E_USAGE", "Invalid command arguments. See --help or schema.", 2)


def existing_root(value):
    if value.startswith(("\\\\", "//")):
        raise ToolError("E_SCOPE", "Network paths are outside the scan scope.")
    try:
        candidate = Path(value).expanduser().absolute()
        root = candidate.resolve(strict=True)
    except (OSError, RuntimeError, ValueError):
        raise ToolError("E_SCOPE", "Select an existing, trusted local project directory.") from None
    if candidate != root or not root.is_dir() or root == root.parent or root == Path.home().resolve():
        raise ToolError("E_SCOPE", "Do not select a drive root, home directory, link, or non-directory.")
    if any(part.casefold() in EXCLUDED for part in root.parts):
        raise ToolError("E_SCOPE", "Credential, agent-state and VCS metadata directories are outside scope.")
    if os.name == "nt":
        import ctypes
        if ctypes.windll.kernel32.GetDriveTypeW(str(root.anchor)) == 4:
            raise ToolError("E_SCOPE", "Network drives are outside the scan scope.")
        for component in (root, *root.parents):
            if getattr(component.lstat(), "st_file_attributes", 0) & 0x400:
                raise ToolError("E_SCOPE", "Reparse-point roots are outside the scan scope.")
    return root


def require_root(args):
    if not args.trusted_repository:
        raise ToolError("E_TRUST", "Explicit trusted-repository acknowledgement is required.", 2)
    if not args.root:
        raise ToolError("E_SCOPE", "An explicit local project root is required.", 2)
    return existing_root(args.root)


def tool_schema():
    schema_path = Path(__file__).resolve().parent.parent / "reference" / "tool-contract.json"
    return json.loads(schema_path.read_text(encoding="utf-8"))


def dependency_status():
    try:
        version = metadata.version("elucidary")
    except metadata.PackageNotFoundError:
        version = None
    packages = {name: util.find_spec(name) is not None for name in (
        "verifier_lab", "esprima", "tree_sitter", "tree_sitter_typescript", "tree_sitter_cpp",
        "tree_sitter_c", "tree_sitter_c_sharp", "tree_sitter_rust")}
    return {"python_version": ".".join(map(str, sys.version_info[:3])), "python_supported": sys.version_info >= (3, 12),
            "elucidary_distribution_version": version, "module_presence": packages,
            "parser_isolation": "portable" if os.name == "nt" else "required",
            "parser_executed": False, "note": "Module presence does not establish parser or OS qualification."}


def validate_preflight(status):
    if not status["python_supported"] or not status["module_presence"]["verifier_lab"] or not status["elucidary_distribution_version"]:
        raise ToolError("E_DEPENDENCY", "Use Python 3.12+ with the public Elucidary distribution installed.", 2)


def coverage_metadata(raw):
    stable = select(raw, ("supported_files_found", "supported_files_found_is_lower_bound", "files_parsed",
                          "files_listed_without_parsing", "files_not_inspected_due_to_file_limit", "by_language",
                          "unsupported_files", "unsupported_extensions", "limits"))
    stable["skipped"] = {k: v["count"] for k, v in raw.get("skipped", {}).items()}
    return stable


def page(records, args):
    count = len(records)
    return {"items": records[args.offset:args.offset+args.limit], "total": count, "offset": args.offset,
            "limit": args.limit, "next_offset": args.offset + args.limit if args.offset + args.limit < count else None,
            "truncated": args.offset + args.limit < count}


def scan(args, root, version):
    try:
        from verifier_lab.repository_map import ScanCancelled, ScanLimits, VENDOR_OR_BUILD, scan_repository
        from verifier_lab.ingestion.common import Limits
        from verifier_lab.repository_index import RepositoryIndex
    except ImportError:
        raise ToolError("E_DEPENDENCY", "The installed package does not provide the supported public scanner interface.", 2) from None
    sl = ScanLimits(max_files=200, max_nodes=MAX_ITEMS, max_directories=1000, max_file_bytes=200_000,
                    max_edges=MAX_EDGES, skip_directories=frozenset(VENDOR_OR_BUILD | EXCLUDED),
                    detect_build_trees=True, skip_generated=True, list_unparsed_files=True)
    deadline = time.monotonic() + 120
    try:
        result = scan_repository(str(root), limits=Limits(isolation="portable" if os.name == "nt" else "required", wall_seconds=15),
                                 scan_limits=sl, should_cancel=lambda: time.monotonic() > deadline)
    except ScanCancelled:
        raise ToolError("E_CANCELLED", "The bounded scan stopped before producing a result.") from None
    except Exception:
        raise ToolError("E_SCANNER", "The public scanner failed. Check parser prerequisites and trusted local scope.") from None
    nodes = sorted((select(n, NODE_FIELDS) for n in result["nodes"]), key=canonical)
    edges = sorted((select(e, EDGE_FIELDS) for e in result["edges"]), key=canonical)
    cov = coverage_metadata(result["coverage"])
    root_token = hashlib.sha256(os.fsencode(str(root))).hexdigest()
    snapshot = digest({"root_scope_token": root_token, "scanner_version": version, "nodes": [n for n in nodes if n["kind"] != "repository"],
                       "edges": edges, "coverage": cov})
    if args.expect_snapshot and args.expect_snapshot != snapshot:
        raise ToolError("E_SNAPSHOT_MISMATCH", "The bounded evidence changed. Run summary again instead of combining stale results.")
    index = RepositoryIndex(result["nodes"], result["edges"])
    receipt = {"snapshot": snapshot, "root_scope_token": root_token, "scanner_version": version,
               "parser_isolation": result["parser_isolation"], "files_inspected": result["files_inspected"],
               "coverage": cov, "warning_count": len(result["warnings"]), "node_count": len(nodes), "edge_count": len(edges),
               "scope": result["scope"], "graph_edge_cap_reached": len(edges) >= MAX_EDGES,
               "graph_item_cap_reached": len(nodes) >= MAX_ITEMS,
               "limitations": ["Bounded static source evidence, not a complete repository digest or runtime trace.",
                               "Inferred relationships are candidate name-based links; missing paths or definitions are inconclusive.",
                               "Files may change after the scan; compare snapshot values before combining results."]}
    return result, index, nodes, edges, receipt


def node_or_error(index, identifier):
    if identifier not in index.nodes:
        raise ToolError("E_NOT_FOUND", "The identifier was not recorded in this bounded scan.")
    return index.nodes[identifier]


def relative_file(value):
    path = PurePosixPath(value.replace("\\", "/"))
    if path.is_absolute() or ".." in path.parts or ":" in value or not path.parts:
        raise ToolError("E_SCOPE", "Use an exact relative file path from this scan.")
    return path.as_posix()


def parser():
    p = JsonParser(description=__doc__)
    p.add_argument("--root")
    p.add_argument("--trusted-repository", action="store_true")
    p.add_argument("--request-id")
    p.add_argument("--expect-snapshot")
    p.add_argument("--limit", type=int, default=20)
    p.add_argument("--offset", type=int, default=0)
    sub = p.add_subparsers(dest="action", required=True)
    for action in ("schema", "preflight", "summary"):
        sub.add_parser(action)
    sub.add_parser("search").add_argument("query")
    sub.add_parser("file-items").add_argument("path")
    sub.add_parser("inspect").add_argument("node_id")
    refs = sub.add_parser("references")
    refs.add_argument("node_id")
    refs.add_argument("--direction", choices=("all", "incoming", "outgoing"), default="all")
    paths = sub.add_parser("path-between")
    paths.add_argument("start_id")
    paths.add_argument("target_id")
    paths.add_argument("--include-inferred", action="store_true")
    paths.add_argument("--include-organization", action="store_true")
    return p


def execute(args):
    if args.action == "schema":
        return tool_schema()
    root = require_root(args)
    status = dependency_status()
    if args.action == "preflight":
        return {"scope_accepted": True, "ready_for_attempt": bool(status["python_supported"] and status["elucidary_distribution_version"] and status["module_presence"]["verifier_lab"]),
                "dependency_status": status, "source_scan_performed": False}
    validate_preflight(status)
    if args.action == "search" and (not args.query.strip() or len(args.query) > 200):
        raise ToolError("E_USAGE", "Use a nonempty search term of at most 200 characters.", 2)
    for field in ("path", "node_id", "start_id", "target_id"):
        value = getattr(args, field, None)
        if value is not None and (not value.strip() or len(value) > 1024):
            raise ToolError("E_USAGE", "Use a nonempty recorded identifier or path of at most 1024 characters.", 2)
    if args.action == "file-items":
        args.path = relative_file(args.path)
    raw, index, nodes, edges, receipt = scan(args, root, status["elucidary_distribution_version"])
    out = {"receipt": receipt}
    if args.action == "summary":
        out.update(node_counts=dict(Counter(n["kind"] for n in nodes)), edge_counts=dict(Counter(e["kind"] for e in edges)))
    elif args.action == "search":
        ids, _ = index.search(args.query, limit=MAX_ITEMS)
        matched = sorted((select(index.nodes[i], NODE_FIELDS) for i in ids), key=canonical)
        out["matches"] = page(matched, args)
    elif args.action == "file-items":
        path = args.path
        file = node_or_error(index, "file:" + path)
        out.update(file=select(file, NODE_FIELDS), definitions=page([select(n, NODE_FIELDS) for n in index.file_items(path)], args))
    elif args.action == "inspect":
        node = node_or_error(index, args.node_id)
        shape = node.get("shape") or {}
        out.update(node=select(node, NODE_FIELDS), shape={"available": bool(shape),
                   "parameters": [select(p, ("name", "kind", "line")) for p in shape.get("parameters", [])[:30]],
                   "return_lines": shape.get("return_lines", [])[:30], "features": [select(f, ("kind", "line")) for f in shape.get("features", [])[:30]],
                   "async": shape.get("async"), "parameters_truncated": bool(shape.get("parameters_truncated")),
                   "returns_truncated": bool(shape.get("returns_truncated"))},
                   recorded_call_counts={"total": len(node.get("call_sites", [])), "truncated": bool(node.get("call_sites_truncated")),
                   "by_resolution": dict(Counter(c.get("resolution", "unknown") for c in node.get("call_sites", [])))})
    elif args.action == "references":
        node = node_or_error(index, args.node_id)
        incident = {"all": index.incident, "incoming": index.incoming, "outgoing": index.outgoing}[args.direction](args.node_id)
        out.update(node=select(node, NODE_FIELDS), direction=args.direction,
                   references=page(sorted((select(e, EDGE_FIELDS) for e in incident), key=canonical), args))
    elif args.action == "path-between":
        from verifier_lab.repository_learning import path_between_items
        node_or_error(index, args.start_id)
        node_or_error(index, args.target_id)
        path = path_between_items(index.nodes, index, args.start_id, args.target_id, "technical", args.include_inferred, args.include_organization)
        out.update(status=path["status"], steps=[{"node": select(index.nodes[s["node_id"]], NODE_FIELDS),
                   "via": select(s["via"], EDGE_FIELDS + ("direction",)) if s["via"] is not None else None} for s in path["steps"]],
                   limitation=path["limitation"], include_inferred=args.include_inferred, include_organization=args.include_organization)
    return out


def main(argv=None):
    request_id, action = "invalid-request", "invalid"
    try:
        args = parser().parse_args(argv)
        action = args.action
        if args.request_id is not None and not re.fullmatch(r"[A-Za-z0-9._-]{1,64}", args.request_id):
            raise ToolError("E_USAGE", "Request IDs must contain 1 to 64 ASCII letters, digits, dots, underscores or hyphens.", 2)
        request_id = args.request_id or digest(vars(args))[:24]
        if not 1 <= args.limit <= MAX_PAGE or not 0 <= args.offset <= MAX_EDGES:
            raise ToolError("E_USAGE", "Limit must be 1 to 40 and offset 0 to 3000.", 2)
        if args.expect_snapshot is not None and not re.fullmatch(r"[0-9a-f]{64}", args.expect_snapshot):
            raise ToolError("E_USAGE", "Expected snapshot must be a 64-character lowercase SHA-256 value.", 2)
        print(canonical(envelope(request_id, action, payload=execute(args))))
        return 0
    except ToolError as exc:
        print(canonical(envelope(request_id, action, error=exc)))
        return exc.exit_code
    except Exception:
        err = ToolError("E_INTERNAL", "The adapter could not complete this request. No successful receipt was produced.")
        print(canonical(envelope(request_id, action, error=err)))
        return err.exit_code


if __name__ == "__main__":
    raise SystemExit(main())

