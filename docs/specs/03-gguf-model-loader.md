# S03 — Validated GGUF model loader

**Source:** [Canonical plan v8](../PLAN.md), G0–G1. **Status:** planned, not implemented.

## Goal and non-goals

Open one supported GGUF model reliably on a memory-constrained laptop, expose packed weights directly from a read-only mapping, and preserve a verifiable identity shared across the runtime, caches and benchmark harness. Reject malformed, incompatible, unsupported or mutated artifacts rather than interpreting a wrong shape or quant silently. Initial scope: one model family, one model artifact/quantization set, Linux x86-64. Q4_K_M is a candidate file-level quantization label, not a uniform per-tensor storage type. Handle every confirmed storage type actually present in the selected checkpoint, including its nonquantized tensors. Q8_0 is a candidate comparison format. No custom quantization format, arbitrary model conversion, remote downloads, training, or broad GGUF architecture compatibility promised.

## Dependencies and outputs

- S01 supplies manifest and hash conventions; independently validate the file even if a manifest exists.
- S02 provides limits and topology; S05 owns the mapping/residency budget, not format parsing. An initial bounded local CPU mapping can be qualified before advanced memory policies.
- Provide S04 architecture metadata and tensor descriptors, S06/07 exact packed storage information, S08/09 weight references and S11/12 placement keys, not raw pointer lifetime promises.
- Output ModelIdentity, a validated tensor index, typed metadata and immutable, lease-aware WeightRefs.

## Technical design

| Conceptual record | Meaning |
|---|---|
| ModelIdentity | Ordered artifact hashes, GGUF version, architecture, source/revision and license decision, selected tokenizer/template/adapter identity and file quantization label. The loader provides base artifact identity; S04 finalizes execution/tokenizer identity. |
| TensorDesc | Unique tensor name, rank/dimensions, actual element/quant format, layout and strides where defined, logical element count, packed byte length, alignment, artifact-relative and resolved data offset |
| WeightRef | ModelIdentity + tensor ID + validated byte range/layout + storage generation; no ownership of device copies; resolved only through a valid S05 lease |
| LoadedModel | Validated metadata and index, read-only file/mapping owner, mapping lifetime/generation, bounds and unsupported feature diagnostics |

### Parsing and validation

1. Check file type, bounded size, magic/version/endian against the chosen support set. Use checked arithmetic for all offsets, align-up operations, rank/dimension products, quant block lengths and allocation sizes. Reject unknown versions or byte orders unless explicitly implemented.
2. Parse metadata in the declared format. Limit nesting, array/string counts, byte lengths, aggregate metadata bytes and tensor descriptors based on resources and the actual model. Validate key/name encoding and reject ambiguous duplicates; unknown optional keys may be retained as typed opaque metadata, but required architecture keys cannot be inferred speculatively.
3. Parse tensor descriptors separately from data. Determine aligned data start and resolve relative offsets per GGUF definition. Confirm supported tensor type/block ABI, row and block divisibility, complete packed blocks, checked byte counts and valid range within artifact. Reject overlapping ranges unless an explicit supported alias contract proves exact equivalence; ordinary tied weights are resolved by the architecture adapter rather than accidental aliasing.
4. Validate required metadata and shape inventory against S04's pinned architecture schema. The loader validates container correctness; S04 owns model-level semantics (expert count, layer layout, attention/state structure, tokenizer compatibility).
5. Create a read-only file-backed mapping once validated. Resolve ranges using bounds-checked descriptors and stable ownership; expose packed bytes/compatible views only within valid leases. Page-align mapping operations as required by OS while preserving GGUF tensor alignment. Avoid dequantized full-model allocation, full preloading or redundant packed copies by default.

Default to one whole local artifact. If chosen checkpoint really requires shards, validate a deterministic ordered shard manifest, presence, per-shard data bounds and unique global tensor mapping; otherwise reject sharded forms as unsupported and choose a suitable single-file fixture. Treat metadata and tokenizer payload as untrusted bytes; no executable template evaluation outside an explicitly supported bounded renderer. Checkpoint integrity/provenance uses a vetted SHA-256 implementation or system hash utility; do not depend on unaudited BLOOD crypto for trust. Hash in streaming chunks; avoid a second full model allocation.

### Immutability and lifetime

Pin the opened file descriptor and observed file identity. A renamed path is not permission to substitute bytes in an active model. Require an immutable published artifact, or prepare a verified private snapshot if mutability cannot be controlled; avoid routine redundant copies. Detect file identity/size changes at admission/reopen and invalidate derived state if provenance changes. Metadata checks cannot make a concurrently modified mmap intrinsically safe, so do not qualify externally writable/truncatable artifacts as stable model storage. The memory manager prevents unload while a CPU kernel, GPU transfer or cache fill holds a valid reference. Mapping generation changes invalidate stale addresses and cache keys. No raw WeightRef crosses a model replacement.

## Implementation sequence

1. Review BLOOD gguf package and existing validated format support before custom parsing; pin compatible license and exact API, select reusable components after test.
2. Build metadata/tensor parsing fixtures, checked byte math and exact type/block tables.
3. Add real selected artifact validation and compare tensor inventory, layout, quant descriptors and hashes against a current reference reader.
4. Qualify read-only mmap and bounded view access; wire ModelIdentity and WeightRef to S04/S05.
5. Add corrupted and adversarial fixtures, mutation/close safety and allocation measurements. Only then integrate a real inference path.

## Failure and recovery

Structured failures identify invalid container/version, truncated metadata, overflow, duplicate tensor, incompatible block layout, unsupported tensor/architecture, hash mismatch, mapping failure or changed artifact. Admission fails before returning usable model state. Release partially opened descriptors and mappings, report precise supported scope, leave prior active model unchanged. Never substitute a different quantized file silently. On suspected mutation/device read failure, stop active execution safely; reopen/revalidate only after in-flight work has drained. Avoid logging model path details or private content unnecessarily.

## Metrics and ablations

Measure open/parse/hash/map time separately, first page-touch latency, peak RSS/PSS and actual mapped/resident bytes, metadata/index bytes, mapping fault activity, and file-handle lifetime. Compare mmap against controlled explicit read when evidence justifies; do not conflate lazy-load response with cold inference. Confirm packed representation is not duplicated as full dequantized weights.

## Acceptance checklist and evidence

- [ ] **S03-AC01:** Valid selected checkpoint loads with exact reference tensor names, dimensions, offsets and actual storage formats; shard/version scope explicit.
- [ ] **S03-AC02:** Malformed counts, lengths, overflows, alignment, truncated blocks, ambiguous duplicates and unsupported types reject deterministically before exposure.
- [ ] **S03-AC03:** Read-only mapped packed ranges match the reference artifact, remain in bounds and do not require full dequantized copies.
- [ ] **S03-AC04:** ModelIdentity changes on artifact or relevant execution provenance changes; stale references/caches reject.
- [ ] **S03-AC05:** Mapping failure, interrupted loading, changed source and attempted unload with active lease do not leak or expose partially admitted state.
- [ ] **S03-AC06:** Actual loader measurements and reference reader parity retained; CPU/cloud results labelled separately from laptop/GPU.

Evidence: valid/malformed fixtures, descriptor diff, exact hashes, memory trace, map/unload tests and compatibility record.

## Sources and empirical decisions

[GGUF primary format specification](https://github.com/ggml-org/ggml/blob/master/docs/gguf.md), [llama.cpp](https://github.com/ggml-org/llama.cpp), [BLOOD upstream](https://github.com/anomalyco/blood). Confirm the chosen artifact version, actual tensor types, layout, licensing and whether shipped BLOOD gguf code meets the contract before implementation.
