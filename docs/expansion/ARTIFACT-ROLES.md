# Role-separated artifact identity manifests

`altra artifact-roles /absolute/manifest.json` is explicit read-only
inspection. It does not import, copy, download, bundle, map, execute or
automatically activate weights. The user owns the separate files and
manifest; successful inspection does not grant redistribution rights.

Manifest schema 1 JSON (at most 64 KiB, 64 records and 64 GiB aggregate
artifact size) requires one base first. Every other record must bind to
that exact base digest. IDs, paths and artifact SHA identities must be
distinct. Each entry carries expected artifact SHA-256 and byte count,
format, declared source/revision/license, and exact parent SHA. Use an
empty parent for the base. This is a schema example, not a valid digest
or successful sample:

```json
{
  "schema": 1,
  "artifacts": [
    {
      "id": "base",
      "role": "base",
      "format": "gguf",
      "path": "/local/model.gguf",
      "sha256": "<exact 64-character lowercase trusted SHA>",
      "bytes": 123,
      "parent_sha256": "",
      "source": "owner-declared repo",
      "revision": "owner-declared revision",
      "license": "unknown"
    }
  ]
}
```

Seven distinct roles are supported: base, lora, adapter, draft-head,
vision-projector, audio-projector and auxiliary-table. GGUF and
Safetensors tensor containers undergo strict bounded structural
inspection and a streamed full digest on a retained descriptor, with
path/FD checks. Role checks use compatible GGUF header markers and/or
conservative tensor-name signals: paired exact LoRA names, adapter and
draft-head markers, and vision/audio projector markers. These signals
**are not evidence of actual mathematical or runtime compatibility**.
Unrecognized conventions and mixed ordinary/non-base tensor containers
fail closed under this conservative separate-artifact inspection profile.
The opaque-table format, limited to 64 MiB, is an exact bytes/identity
declaration; no code or table contents are parsed.

Receipts include artifact SHA/bytes, role/format, parent identity binding,
declared provenance/license and any available GGUF header claims. A known
pinned base's local bytes can match the exact built-in catalog ID/repo/
revision/file; catalog license evidence is separate from the owner's
claim. Contradictory owner provenance remains explicit. This operation
does not independently establish author identity, provenance or rights;
license text from a manifest or model header cannot authorize
redistribution. Every record reports runtime_admitted:false,
runtime_compatibility_verified:false and redistribution_authorized:false.
Artifact path fields are omitted; owner/header declarations are echoed
and may themselves contain sensitive text.

Run `python3 tests/verify_artifact_roles.py /absolute/altra /exact/stories15M-q8_0.gguf`
for actual pinned-base qualification plus disposable synthetic role
containers and negative identity/role/format/manifest checks. Synthetic
non-base artifacts exercise inspection only, not real adapter/projector
inference. Large artifact content is read in chunks for SHA; only bounded
headers are parsed. Evidence is a verified read-time artifact snapshot,
not an OS-sealed shared-file guarantee or subsequent runtime admission.
