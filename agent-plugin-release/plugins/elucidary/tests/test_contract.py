"""Synthetic adapter integration tests; never execute fixture repository source."""
from pathlib import Path
import argparse
import json
import subprocess
import sys
import tempfile


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--engine-python", default=sys.executable)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    skill = root / "skills" / "elucidary"
    script = skill / "scripts" / "scan.py"
    contract = json.loads((skill / "reference" / "tool-contract.json").read_text(encoding="utf-8"))
    from jsonschema import Draft202012Validator
    Draft202012Validator.check_schema(contract["response_schema"])
    Draft202012Validator.check_schema(contract["request_schema"])
    validator = Draft202012Validator(contract["response_schema"])
    request_validator = Draft202012Validator(contract["request_schema"])
    assert request_validator.is_valid({"action": "summary", "root": "synthetic", "trusted_repository": True, "limit": 40})
    assert not request_validator.is_valid({"action": "summary", "root": "synthetic", "trusted_repository": False})
    assert not request_validator.is_valid({"action": "search", "root": "synthetic", "trusted_repository": True})
    assert not request_validator.is_valid({"action": "summary", "root": "synthetic", "trusted_repository": True, "limit": 41})
    checks = []

    def request(*values, expected_exit=0):
        process = subprocess.run([args.engine_python, "-I", "-B", str(script), *map(str, values)],
                                 text=True, capture_output=True, timeout=150, check=False)
        assert process.returncode == expected_exit, (values, process.returncode, process.stdout, process.stderr)
        response = json.loads(process.stdout)
        validator.validate(response)
        return response

    with tempfile.TemporaryDirectory(prefix="elucidary-plugin-fixture-") as directory:
        fixture = Path(directory)
        sample = fixture / "sample.py"
        sample.write_text("from pathlib import Path\nPath(__file__).with_suffix('.executed').write_text('unexpected')\n"
                          "def alpha(x):\n    return x + 2\n\ndef beta(n):\n    return alpha(n)\n", encoding="utf-8")
        (fixture / "credentials").mkdir()
        (fixture / "credentials" / "secret.py").write_text("def excluded(): pass\n", encoding="utf-8")
        (fixture / "unsupported.txt").write_text("arbitrary unsupported input", encoding="utf-8")
        base = ("--trusted-repository", "--root", fixture)
        schema = request("schema")
        assert schema["result"] == contract
        checks.append("typed request and all result envelopes validated against Draft 2020-12 schema")
        preflight = request(*base, "preflight")["result"]
        assert preflight["ready_for_attempt"] and preflight["source_scan_performed"] is False
        checks.append("preflight checks dependencies without scanning source")
        report = request(*base, "--request-id", "test-1", "summary")
        assert report["request_id"] == "test-1"
        summary = report["result"]
        receipt = summary["receipt"]
        assert receipt["files_inspected"] == 1 and summary["node_counts"]["function"] == 2
        assert receipt["coverage"]["unsupported_files"] == 1 and receipt["coverage"]["skipped"]
        checks.append("bounded coverage, unsupported files and excluded directory reported")
        snap = receipt["snapshot"]
        assert request(*base, "summary")["result"]["receipt"]["snapshot"] == snap
        checks.append("stable evidence fingerprint across unchanged scans")
        stable = (*base, "--expect-snapshot", snap)
        found = request(*stable, "search", "alpha")["result"]["matches"]
        assert any(x["id"] == "function:sample.py:alpha" for x in found["items"])
        checks.append("definition search returns actual source identifiers")
        listing = request(*stable, "--limit", 1, "file-items", "sample.py")["result"]["definitions"]
        assert listing["total"] >= 2 and listing["next_offset"] == 1 and listing["truncated"]
        page2 = request(*stable, "--limit", 1, "--offset", 1, "file-items", "sample.py")["result"]["definitions"]
        assert page2["items"] != listing["items"]
        checks.append("file-items and pagination")
        inspect = request(*stable, "inspect", "function:sample.py:alpha")["result"]
        assert inspect["node"]["sha256"] and inspect["shape"]["parameters"][0]["name"] == "x" and inspect["shape"]["return_lines"]
        checks.append("inspect returns actual typed shape and source digest")
        incoming = request(*stable, "references", "function:sample.py:alpha", "--direction", "incoming")["result"]["references"]
        assert any(x["source"] == "function:sample.py:beta" and x["evidence"] == "inferred" for x in incoming["items"])
        checks.append("incoming inferred references retain evidence classification")
        path = request(*stable, "path-between", "function:sample.py:beta", "function:sample.py:alpha", "--include-inferred")["result"]
        assert path["status"] == "ready" and path["steps"][-1]["via"]["evidence"] == "inferred"
        blocked = request(*stable, "path-between", "function:sample.py:beta", "function:sample.py:alpha")["result"]
        assert blocked["status"] == "unavailable"
        checks.append("path exploration requires explicit inclusion of inferred edges")
        absent = request(*stable, "search", "excluded")["result"]["matches"]
        assert absent["total"] == 0 and not sample.with_suffix(".executed").exists()
        assert "unexpected" not in json.dumps(summary) and "unexpected" not in json.dumps(inspect)
        checks.append("fixture never executed, excluded directory absent, no raw source snippets")
        assert request("--root", fixture, "summary", expected_exit=2)["error"]["code"] == "E_TRUST"
        assert request("--root", Path.home(), "--trusted-repository", "summary", expected_exit=1)["error"]["code"] == "E_SCOPE"
        assert request(*base, "file-items", "../outside.py", expected_exit=1)["error"]["code"] == "E_SCOPE"
        assert request(*base, "inspect", "unknown", expected_exit=1)["error"]["code"] == "E_NOT_FOUND"
        assert request(*base, "--limit", 41, "summary", expected_exit=2)["error"]["code"] == "E_USAGE"
        checks.append("typed errors: missing trust, forbidden root, traversal key, missing node, invalid limit")
        sample.write_text(sample.read_text(encoding="utf-8").replace("x + 2", "x + 3"), encoding="utf-8")
        assert request(*stable, "inspect", "function:sample.py:alpha", expected_exit=1)["error"]["code"] == "E_SNAPSHOT_MISMATCH"
        assert request(*base, "summary")["result"]["receipt"]["snapshot"] != snap
        checks.append("changed source invalidates prior evidence receipt")
    print(json.dumps({"status": "PASS", "checks": checks, "count": len(checks)}, indent=2))


if __name__ == "__main__":
    main()
