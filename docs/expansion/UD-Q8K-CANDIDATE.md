# Explicit UD Q8_K activation reference experiment

Only the exact published, fully fingerprinted Unsloth Qwen3 UD GGUF is admitted
by these diagnostic commands. Existing scalar ordinary/UD import behavior stays
unchanged. The explicit `qwen3-ud-run-ids-q8k` path uses native packed Q8_K
activation quantization for its Q4_K/Q5_K/Q6_K/IQ4_XS projection rows: affine
minimum corrections, fixed eight-lane integer accumulation for conventional K
formats, and signed IQ4_XS group sums. The reduction is a scalar reference,
not claimed bit-equivalent to any particular GGML SIMD/FMA backend. It neither
expands all weights nor re-labels the publisher's recipe.

`qwen3-ud-score-ids` returns the full final-position raw score vector for the
explicit teacher-forced prefix and arithmetic choice. The hosted independent
oracle checks all actual selected packed rows against pinned GGML dequantization,
checks the exact Q8_K activation byte hash, and compares native packed-dot
results to independent decoded FP64 dot with an explicit arithmetic bound.
The real comparator checks both modes' free-running IDs and normalized full
pre-sampling API probabilities at original and held-case teacher-forced prefixes.
The scalar negative result remains preserved even if the candidate improves;
no model-quality promotion, default change, speed or GPU claim follows.
