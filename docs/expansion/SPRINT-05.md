# Fifth completeness integration pass

Base: develop 9a541c189bf29433d14f49ab9a859240f1e4dcaf. Original 18
specifications and v8 plan remain immutable. This pass adds native
implementation and narrow reproducible evidence, not complete bundle acceptance.

## Delivered

- 15 native reference encoders, including all six K tensor row packers;
  32 native decoders retained. 42 official K golden row witnesses compare
  exact packed bytes and decoded values; malformed inputs refused.
- Native bounded single-file Q8-to-smaller-quant requantization with explicit
  lossy permission, selected linear tensors, protected payloads, original
  source identity, no overwrite, ancestor symlink refusal and readback.
- Catalog aliases now generate using the expected digest against the admitted
  mapped model; missing and incorrect digest are rejected without output.
  This is offline and does not implement fetching or authentication.
- Exact pinned SmolLM ChatML renderer, tokenizer and generation in BLOOD.
  No generic Jinja, tool execution or unsupported-role coercion.
- Scoped macOS/Windows native memory observer with exact guarded ABI and a
  probe-only CLI; ordinary non-Linux model admission remains fail-closed.
- Logit metric corrected to clamp cosine to its valid numerical interval.

## Actual witnesses

- Integrated 363/363 native tests and 19/19 independent harness unit tests;
  native build succeeds.
- Actual official TinyStories Q8 → mixed Q4_0 conversion, 26,671,328 →
  19,077,472 bytes (28.47% smaller). An independent pinned official GGML
  oracle verified all 49,856 converted rows / 474,624 blocks, plus 9,806,976
  unchanged payload bytes, preserved metadata except stale global type
  hint and explicit lineage, and identical source digest. Binary rerun
  produces the exact output SHA. Three paired 8-step generations: two
  exactly match; one differs. No general quality or performance inference.
  [Evidence](../evidence/sprint-10-requant.json).
- Actual SmolLM native greeting and EOS on the exact official 135M Q8
  artifact. 25/25 rendered byte and token sequence comparisons against
  llama.cpp b13368. [Evidence](../evidence/sprint-10-smol-chat.json).
- Actual full 49,152-logit SmolLM comparison using identical forced prefix
  and pinned CPU oracle: q8zen4 argmax31 exact, max absolute error 9e-7,
  KL 4.065e-14. Previous q8compat argmax4253 differs. This is one aligned
  logit witness, not the broader model quality gate.
  [Evidence](../evidence/sprint-10-smollm-logits.json).
- Actual digest-bound catalog generation yields 9038,2501; bad digest
  rejected without stdout. Linux off-target memory probe returns
  unavailable, no reservation or admission.

## Limits

Full native official MoE checkpoint executed on hosted x64, but strict
quality still fails a held-out exact-token case. No physical GPU available,
macOS/Windows runtime qualification pending, sustained laptop and
competitive performance unresolved. The 180-bundle ledger remains strict;
partial rows are not accepted bundles. No published model weights, release,
main update or universal API/model/OS support claim.

Integrated Linux shared and static C ABI clients passed checksums, header
compatibility, Q4_K codec, threaded roundtrips, and checked slice contracts.
Fresh package verification passed (1,385,173 bytes, no bundled weights).
Cancellation first delivered SIGTERM after loading had already transitioned
to prefill: correct cancellation with zero committed tokens, but exact
loading observation was marked unqualified. Isolated rerun on the same
binary passed loading, prefill, decode, deadline and clean restart with
unchanged model. Both reports retained; a timing race is not silently
reclassified as a product pass.
