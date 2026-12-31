# Local unsigned candidate lifecycle (Linux/POSIX development scope)

This is the owner-reviewed, offline **archive** staging and rollback mechanism—not a public release, signed update channel, OS package manager, automatic extraction, installer, or binary restart. Model files, catalog/profile/cache, and installed executables are not modified by the lifecycle commands. The independent installation witness extracts only verified regular bounded archive entries and runs actual native inference from the extracted executable.

Use absolute paths in an explicitly private mode-0700 workspace. Create a new, private state directory with:

```
altra candidate-init /private/work/candidates
altra candidate-status /private/work/candidates
```

The journal head and active archive start at a 64-zero digest. Package already-built executables with `scripts/package-portable.py`. Verify every archive member against SHA256SUMS, source manifest against exact source tree, binary against its known digest, and run installed old/new comparisons including deterministic failure checks. Keep the reviewed redacted logs and receipt private. Canonical receipt (one compact UTF-8 JSON object, fields in order, final LF; lowercase SHA256 values and positive exact byte counts):

```json
{"schema":1,"archive_sha256":"<SHA>","archive_bytes":123,"binary_sha256":"<SHA>","source_manifest_sha256":"<SHA>","qualification_log_sha256":"<SHA>","qualification_log_bytes":123,"baseline_archive_sha256":"<SHA>","installed_comparison":"passed-owner-reviewed","signed":false,"published":false}
```

Use all-zero baseline only for an initial install. The operator must inspect the actual independently generated comparison logs before supplying the trusted receipt SHA; this is an explicit local attestation, not identity authentication or a cryptographic signature. Native validation checks exact receipt canonical bytes and receipt/log/archive digests, path snapshots and bounds (archive ≤128 MiB, log ≤1 MiB), but does not infer a pass from opaque evidence or execute untrusted archives. A failed result cannot be staged. Never mark a failed test as passed.

```
altra candidate-stage /private/work/candidates <current-head-SHA> <archive.zip> <private-receipt> <log> <reviewed-receipt-SHA>
altra candidate-promote /private/work/candidates <stage-head-SHA> <reviewed-receipt-SHA>
altra candidate-status /private/work/candidates
altra candidate-rollback /private/work/candidates <current-head-SHA> <previously-promoted-receipt-SHA>
```

Each successful transition publishes one no-replace fsynced journal row; a stale head, changed artifact or evidence, failed/noncanonical receipt, wrong baseline, unreviewed/unpromoted target, or reusing active archive refuses. Staging does not activate the candidate. Promotion references the exact immutable archive previously reviewed, not a rebuild. Rollback can only select a previously promoted archive by its exact receipt digest. Blob bytes are rehashed before promotion/rollback. The active digest refers to the archive at `blobs/<active-archive-SHA>`; install the exact verified artifact through an independent installer/extractor only. Failed stages may leave private content-addressed blobs or a temp; no automatic deletion, no overwrite, and no effect on active journal. Retain them for review. Journal is bounded to 64 transitions. Store is explicitly local single-owner; root/owner with filesystem modification authority can alter bytes, so do not treat it as a signed or malicious-local-user-proof release authority.

Reproduce the installed comparison/lifecycle witness with `tests/verify_candidate_lifecycle.py --old-source <exact-tree> --new-source <exact-tree> --old-binary <verified-bin> --new-binary <verified-bin> --tiny <pinned-TinyStories>`. This test uses actual native package executions and verifies unchanged model/cache, metadata, deterministic redacted negative results and exact rollback archive bytes. It does not establish a signed public update channel or production cross-platform installer. C25-R5 remains partial (audited signing, formal SBOM, compiler rebuild reproducibility, system update/uninstall, non-POSIX support); C26-R5 local candidate workflow is qualified only against actual installed old/new artifacts, not publication.
