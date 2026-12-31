# Whole official AWQ snapshot conversion (experimental, hosted gate)

Exact Qwen2.5-0.5B-Instruct-AWQ publisher revision
`db09cd27ead7fee40cdee309693cf83601b9c899`, LFS SHA
`c50d807b7bed7ff314308972e0f4bcf4e5a70bc60ad88fc7df53940831ed0c1b`.
Exact author's config, tokenizer and tokenizer_config pinned. Both tokenizer
files are byte-identical to the previously qualified original HF metadata.
Actual bounded AWQ header and matrix conversion are locally proven; this
whole model gate remains separate.

`awq-convert-full <source> <source SHA> <config> <tokenizer>
<tokenizer config> <new.gguf> <output byte cap>`: all 291 model roles.
168 exact GEMM AWQ integer/half-scale dequantized FP32 matrices, 121 F32
vectors widened losslessly, **both** explicit original F16 embedding and
LM head stored independently (no assumed tying even though config tie flag
is true). One matrix or bounded half-weight chunk at a time. Original
full digest and publisher metadata rechecked, private atomic no-overwrite
output, persisted complete payload and digest readback. Max output 2GiB.

`awq-run-ids <source> <source SHA> <config> <tokenizer> <tokenizer config>
<derived.gguf> <derived SHA> <context> <steps> <IDs...>`: authenticates
whole original and derived payload before exact scoped scalar native CPU
raw graph, F32 KV, explicit separate output head, context<=128/output<=16.
No default model admission widening, quantized kernel or template runtime.

Hosted independent NumPy verifies every original role and converted/copied
value, exact tokenizer arrays and template, six refusals, unchanged
source, three raw greedy comparisons against pinned llama.cpp b13368
using the same derived artifact. A strict mismatch stays held.
No broad architecture, generalized quantized HF, semantic quality, speed
or full inference claim until actual evidence.
