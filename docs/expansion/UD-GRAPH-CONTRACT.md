# Explicit UD graph arithmetic contract (diagnostic)

S69's publisher-pinned Qwen3 UD Q8_K candidate uses identical encoded Q8_K activation bytes for the selected row probes and corrected all three frozen two-token argmax sequences. However, the full vocabulary logprob difference remained material on one prefix. Do not promote this as a quality gate pass.

The candidate previously used **scalar** RMS normalization, split-half RoPE, attention dot/softmax/value accumulation and SwiGLU despite its Q8_K projections. The new explicit `q8k-contract` mode holds the same exact admitted artifact, packed Q8_K arithmetic, F32 KV storage and token/context bounds, but reuses native Qwen3 reference F32 RMS/RoPE and audited AVX2 attention/SwiGLU operations. It is not an AVX2 mixed-quant projection implementation, does not establish bit-exact upstream model execution, and leaves existing scalar/generic/ordinary policy unchanged.

- `qwen3-ud-run-ids-contract MODEL SHA CONTEXT STEPS IDS...`
- `qwen3-ud-score-ids MODEL SHA CONTEXT q8k-contract IDS...`
- `qwen3-ud-fixed-trace MODEL SHA q8k-generic|q8k-contract` (fixed public synthetic prefix only)

Exact existing hosted GGML artifacts remain independently pinned. The extended hosted witness records original scalar and generic modes, the new mode's full 151,936-token normalized score errors/KL and raw generated IDs, and fixed public native stage digests/samples identifying where the two native modes first differ. It additionally compares all selected mixed-quant row dots against independently exported pinned Haswell and generic CPU kernels using the identical reference-encoded Q8_K bytes. Row parity counts and differences are observations rather than a weakened threshold. That explicit Haswell row oracle is not proof of the comparator server's dynamically selected graph implementation.

No physical backend, arbitrary UD recipe generation, arbitrary user prompt tracing, default promotion or full quality acceptance is claimed. The existing scalar quality gate remains fixed, including retained failures. Actual hosted evidence is required before any broader claim.
