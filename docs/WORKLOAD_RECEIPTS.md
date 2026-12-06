# Workload receipt inspection

Choose Adult review and open **Inspect workload receipt** on the learning panel. This is a local measurement-reading tool, not a profiler or a runner. It accepts JSON with schema `elucidary.workload.v1` and rows containing run, revision, operation, input_id, output_id, context and duration_ns. Identity fields are nonempty printable strings, duration is a nonnegative integer in nanoseconds. Each row is a measurement, not a claim of correctness. The receipt is hashed. Matched identities are grouped by revision, operation, input and context, and repeated observations are categorized as same-run repetition, repeat measurements across runs or differing reported outputs.

For coursework, compare two runs of a thumbnail generation exercise. Ask why a repeated operation happened, whether outputs are truly equivalent, and whether the context is comparable. A label match is not proof, and elapsed time cannot be obtained by summing possibly overlapping durations. Different revisions or contexts are not pooled. No repository code, profiler, automated optimization, or external service is invoked.

Example: `examples/workload_receipt.json`.
