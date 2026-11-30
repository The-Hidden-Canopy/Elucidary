# Elucidary for Claude Code and Codex

Version 0.3.0: a free, local repository comprehension integration for the public [Elucidary](https://github.com/The-Hidden-Canopy/Elucidary) project. The package uses a shared Agent Skill and a read-only command-line adapter to Elucidary's actual static scanner. It exposes no MCP server, account, subscription, hosted inference, or telemetry requirement. It does not bundle the scanner or proprietary software. The v0.3 plugin adds a data-only interoperation adapter while preserving the v0.2 local scan contract.

## Model-facing tooling

- `schema`: typed request/response schemas and tool discovery without a repository scan.
- `preflight`: verifies local scope and package/module prerequisites without source parsing.
- `summary`: bounded coverage and graph inventory with a deterministic evidence receipt.
- `search`: paged definition and path matches, exact identifiers, and source locations.
- `file-items`: recorded file definitions and dependencies, paginated.
- `inspect`: typed definition shape (parameters, return lines, observed features and call resolution counts).
- `references`: incoming, outgoing or all recorded relationships, with static/inferred labels.
- `path-between`: bounded exploratory graph path with explicit opt-in for inferred and organization-only edges.

Requests have a versioned JSON envelope, request ID, read-only authority, typed errors and bounded pages; successful scan results have a deterministic bounded-evidence receipt. Pass `--expect-snapshot` for consistent follow-up queries. It is not a complete repository digest or runtime proof. See [tool reference](skills/elucidary/reference/TOOLING.md) and [machine-readable contract](skills/elucidary/reference/tool-contract.json).

## Cross-plugin interoperability

`interop.py capabilities` exposes the shared versioned capability manifest. `export-handoff` creates a typed aggregate static-scan receipt and a metadata handoff for DASRE's `evidence.validate` operation; only counts, numeric version, canonical receipt digest/size and metadata-level identifiers are emitted. `validate-receipt` checks the returned receipt against that exact three-object bundle. Hashes establish internal consistency, not authenticity, trust, or authority. See [interoperation reference](skills/elucidary/reference/INTEROPERABILITY.md) and [capability manifest](skills/elucidary/reference/capabilities.json). No source, paths, credentials, model execution, automatic plugin chaining or network egress are included.

## Prerequisite and privacy

Use Python 3.12+ with the Apache-2.0 public `elucidary` distribution already installed in a dedicated environment, following the [Elucidary README](https://github.com/The-Hidden-Canopy/Elucidary#run-from-source). Optional language extras are required for corresponding non-Python parsers. Never install packages automatically. The base parser is tested here with Python only.

Each call scans only the explicitly selected trusted project directory and defaults to 200 files, 600 items and 3,000 relations. The adapter omits raw source snippets and does not execute source or create a persistent cache. It excludes common credential and metadata folders. This does not guarantee that no proprietary identifiers occur in returned metadata; standard output is visible to the AI host. Windows parser subprocesses are not a security sandbox, so scan trusted repositories only.

## Distribution

This plugin includes portable `plugin.json`, Claude Code's `.claude-plugin/plugin.json`, Codex's `.codex-plugin/plugin.json` compatibility overlay, one shared skill, its reference contract and example workflows, and synthetic tests.

For Claude Code, `claude plugin validate --strict <plugin-root>` validates a local extraction; use its supported local loading or marketplace flow if you decide to enable it. For Codex, use [OpenAI's packaging instructions](https://developers.openai.com/plugins/build/plugins) to point a personal/repository marketplace at the entire plugin directory. This skill requires a connected local executor with the Python prerequisite and permitted repository. Public submission and listing are separate review steps; this artifact is not published or installed.

## Verification

The adapter's automated synthetic test exercises the actual public scanner with a trusted Python fixture. Run from the extracted plugin root using a Python environment with `jsonschema` available for test validation and pass the Python executable containing Elucidary:

    python -I -B tests/test_contract.py --engine-python <elucidary-python>

Tested on Windows against public Elucidary source baseline `3b92052c32b26a27a2140e66f0c8938b2205c360`, using a clean isolated fixture environment. Claude CLI strict structure validation and JSON-schema validation are distinct from host session testing. Codex live invocation, Claude live invocation, non-Windows parser paths, optional language extras, and public acceptance remain unverified.

## License

Apache 2.0. Preserve the [LICENSE](LICENSE), [NOTICE](NOTICE), [Open Canopy Contract](OPEN_CANOPY_CONTRACT.md), and [third-party notices](THIRD_PARTY_NOTICES.md). The adapter requires the separately distributed public Elucidary implementation.
