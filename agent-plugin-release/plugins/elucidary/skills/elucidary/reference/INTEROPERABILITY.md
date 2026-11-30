# Elucidary interoperability v0.3.0

Elucidary's interoperability adapter uses the common Hidden Canopy capability, handoff and receipt protocol. It travels with the same portable plugin folder in Claude Code or Codex. It exchanges **data**, not commands, privileges, credentials, raw source or executable artifacts. No MCP endpoint, automatic plugin invocation, network request, or installation is implemented by this package. Existing local scan tools retain the v0.2 contract.

## Common schemas

`hidden-canopy.plugin-capabilities.v1` describes plugin `elucidary`, version `0.3.0`, `network:false`, `execution:false` (no execution of inspected repository code), and operation objects with `id`, `input_schema`, `output_schema`, and `side_effects:"none"`. Cross-package discovery uses package-root `interop/capabilities.json` plus `capabilities.schema.json`, `handoff.schema.json` and `receipt.schema.json` in that same directory. The local skill bundles an identical `reference/capabilities.json` for clients that load only the skill; the tests verify parity. The underlying parser may create temporary process-local files; there is no project mutation or persistent interoperation cache.

`hidden-canopy.plugin-handoff.v1` contains exactly `schema`, `producer`, `consumer`, `operation`, `input` and optional `correlation_id`. A correlation ID is an opaque user-provided identifier matching 1–128 ASCII alphanumeric, dot, underscore or hyphen characters, with an alphanumeric first character. Do not encode sensitive information, file paths or commands in it.

`hidden-canopy.plugin-receipt.v1` contains exactly `schema`, `producer`, `operation`, `status`, `code`, `input_sha256`, `evidence`, `receipt_id`. Accepted receipts have typed `evidence` and a hash of relevant data. Rejected receipts have `status:"rejected"`, an uppercase error code, and null `input_sha256` and `evidence`. The receipt ID is `sha256:` followed by a lowercase SHA-256 hex digest of the canonical ASCII JSON object excluding `receipt_id`. Canonical JSON uses sorted keys, `ensure_ascii=True`, compact `(',', ':')` separators and no non-finite numbers. An artifact hash hashes the entire canonical producer receipt including the ID. Artifact size is its canonical byte length.

Hash consistency is not a signature or proof of origin, trust, permission, code correctness, execution or completeness. A receipt is not an authority grant. Assume the other plugin and host could supply forged but internally consistent metadata.

## Explicit operations

Use the same absolute Python 3.12+ executable, script path and trusted root as in the local tools documentation. The three interoperation CLI operations are:

```text
<python> -I -B <skill>/scripts/interop.py capabilities
<python> -I -B <skill>/scripts/interop.py export-handoff --trusted-repository --root <selected-local-project> --correlation-id <optional-id>
<python> -I -B <skill>/scripts/interop.py validate-receipt
```

`capabilities` reads the shipped capability manifest. It needs neither repository scope nor the Elucidary scanner.

`export-handoff` uses the installed public Elucidary scanner and the same bounded trusted scope as `summary`. It returns exactly `{handoff, producer_receipt}`. The producer receipt contains only aggregate counts (files, nodes, edges, static/inferred edges, warnings, unsupported files, graph caps and lower-bound indicator) and numeric scanner version; no names, paths, source digests, snippets, root tokens, or repository snapshot hashes. Its `input_sha256` hashes safe scan configuration metadata only. Repositories yielding identical observed aggregates can yield identical producer receipts. The handoff is addressed to `dasre` operation `evidence.validate`, with the canonical aggregate receipt digest/size, producer receipt ID, and an observed static-analysis summary. This metadata is not proof of repository identity or specific content, and may still be confidential. Do not transfer it to another host/service unless the user authorized that transfer.

`validate-receipt` reads at most 65,536 bytes of JSON from stdin. Supply a JSON object exactly `{handoff, producer_receipt, receipt}` using a safe process input mechanism, not shell interpolation. It verifies that a DASRE accepted receipt refers to the exact exported handoff, matches the producer receipt's canonical digest/size/ID, contains only the expected typed metadata and has a consistent receipt ID. It supports two distinct DASRE verification scopes: metadata shape only, or canonical attached receipt consistency only. It returns a common Elucidary receipt with limited verification scope `canonical_metadata_consistency_only`; it does not claim DASRE actually ran or establish cryptographic provenance. Rejected return values produce no payload hash or evidence.

## Cross-plugin workflow (user-directed)

1. The user authorizes a trusted local repository aggregate scan. Run `export-handoff`; inspect both objects. Never substitute a fabricated receipt for a failed scan.
2. If the user wants cross-plugin verification, present the exported metadata to DASRE's explicit `evidence.validate` operation through its documented input mechanism. Prefer including the producer receipt for canonical attachment consistency. Use only the data object, never commands or a user-provided path as a handoff.
3. Obtain DASRE's receipt through its documented local mechanism. Independently validate the returned receipt by feeding the three-object bundle to Elucidary's `validate-receipt` stdin. If the receipt is rejected or inconsistent, stop; do not automatically rerun or infer that the source data was invalid.
4. Explain the result precisely: **Elucidary recorded bounded static aggregate evidence; DASRE admitted metadata or tested canonical receipt consistency; Elucidary matched the returned receipt structure and hashes.** Neither plugin verified source execution, full code correctness, or provenance identity in this operation.

## Error classes and bounds

Export reuses existing scope, trust and dependency failures (`E_TRUST`, `E_SCOPE`, `E_DEPENDENCY`, `E_CANCELLED`, `E_SCANNER`). Invalid aggregate bounds/types (including unsupported count > 1,000,000, graph caps, scanner version format, or static/inferred counts inconsistent with total) fail closed. `CORRELATION_ID` rejects unsafe correlation syntax. Import recognizes `INPUT_TOO_LARGE`, `INVALID_JSON`, `DUPLICATE_KEY`, `RETURN_BUNDLE_SHAPE`, `PRODUCER_RECEIPT_*`, `HANDOFF_*`, `RETURN_*`, and `EVIDENCE_*`. `INTERNAL_ERROR` indicates no successful operation was established. No arbitrary unknown keys or strings are admitted into verification evidence.

## Implementation boundary

Implemented capability discovery, bounded metadata export, strict input shape and canonical return-receipt checking. Verified with synthetic local repositories and cross-plugin contract tests, including an actual roundtrip through the independent DASRE v0.3 adapter for both metadata-only and canonical attached receipt consistency variants. This package does not expose private Hidden Canopy implementation, provide remote MCP hosting, install itself, submit itself to public directories, or automate one plugin's invocation by another. Shared schema conventions support user-directed interoperation without claiming these unimplemented capabilities.
