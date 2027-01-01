# Exact official Qwen3 FP8 full conversion

Explicit commands are `fp8-convert-full <official source> <publisher SHA>
<config> <tokenizer> <tokenizer config> <new GGUF> <output cap>` and
`fp8-run-ids <source> <SHA> <config> <tokenizer> <tokenizer config>
<GGUF> <GGUF SHA> <context> <steps> <IDs...>`.

Only Qwen/Qwen3-0.6B-FP8 revision
`e5be08033360965ceca7b0ffd72d521a51331ce0` is admitted. All four files have
immutable SHA-256 pins in the converter and offline qualifier. Header identity,
507 source roles, configuration and tokenizer metadata are verified. The
196 stored E4M3FN matrices use the actual BF16 positive inverse-scale
multipliers for 128 by 128 blocks, expanded to F32 without activation
quantization. Nonfinite FP8 encodings, scales or preserved BF16 are rejected.
The original 113 BF16 vectors expand losslessly to F32, including 128-element
per-head Q/K normalization vectors. Both BF16 embedding and **explicitly
stored output head** are preserved. Although the publisher config says tied
embeddings, this exporter never discards the separately stored head.

The standard GGUF has all 311 roles, Qwen3 head width 128 independent of
residual width 1024, 16 query heads, 8 KV heads, exact publisher tokenizer
arrays and verbatim template. HF merge pairs are translated to GGUF's joined
string representation. Reserved vocabulary slots retain explicit PAD entries.
The 3 GiB cap accommodates this complete F32 expansion. Ordinary Qwen3
admission remains pinned and tied; only the explicit source-backed route
admits this exact FP8-derived separate-head graph. Every run re-verifies the
entire native payload against the retained exact source and output digest.
Generation is scalar CPU raw IDs, context at most 128, at most 16 new tokens.
No runtime dependencies, weights, remote code, template execution, direct
packed FP8 inference or activation-quantized equivalence are introduced.

`tests/verify_fp8_full.py` is an offline full-artifact witness. Supply an exact
local publisher bundle, built executable, and pinned b13368 llama.cpp server:

```sh
python tests/verify_fp8_full.py --binary /absolute/altra \
  --bundle /absolute/publisher-bundle --server /absolute/llama-server \
  --work /absolute/new-private-work --output /absolute/receipt.json
```

It independently reconstructs every matrix using numerical exponent/fraction
arithmetic and expanded scale grids, checks all original roles including
unquantized bytes, tokenizer arrays/template, strict refusal behavior, unchanged
sources and output, and three actual native/reference raw generation pairs.
It records per-role digests without weights. A receipt stays on hold unless
all pairs match. Other FP8 encodings/scales, architectures, arbitrary HF files,
direct FP8 execution and activation quantization remain unsupported.

Actual baseline-bound full run: 751,632,384 values independently exact across
all 311 native roles, covering all 507 original entries; 2,390,151,712-byte
GGUF. The source embedding and stored output head are byte-identical, and both
are preserved. Six refusal cases passed. All three native/pinned llama.cpp raw
pairs matched: `[14582,198]`, `[12095,13]`, `[220,17]`. Full source and output
remained unchanged. See [compact evidence](../evidence/fp8-full-native.json).
The broader C04-R4 requirement remains partial.

Actual exact integrated S81 hosted run 53185277704 passed all named FP8 conversion gates; full native payload and independently decoded values, three raw generation comparisons, refusal and immutable identity checks. [Compact receipt](../evidence/fp8-s81-hosted-exact.json), [full per-role receipt](../evidence/fp8-s81-hosted-roles.json). C04-R4 is accepted within the four explicitly named qualified conversion routes together with existing indexed HF Safetensors support. Direct packed FP8, other formats/scales and arbitrary architectures are not claimed.
