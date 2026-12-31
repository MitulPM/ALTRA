# Whole official GPTQ snapshot conversion (experimental, hosted gate)

Exact Qwen2.5-0.5B-Instruct-GPTQ-Int4 official revision
`c1da1a1c02295e216f275064b3df494628284359`, LFS SHA
`44a35e86a46fe9735e3d8bc85a3c015a6d5d51dbf9917f907b18593dbe8bac3a`.
Exact publisher config, tokenizer and tokenizer_config pinned. GPTQ author
chat template stored verbatim (distinct from BF16 publisher template).
Native range/header projection proof exists; this new whole model gate
is separate and requires actual hosted execution.

`gptq-convert-full <source> <source SHA> <config> <tokenizer>
<tokenizer config> <new.gguf> <output byte cap>`: all 290 model roles,
168 linear matrices dequantized exactly from 4-bit values/half scales
into FP32, 121 half vectors widened losslessly to F32, original shared
embedding/output half payload streamed unchanged. No duplicate output head.
One matrix at a time, original model exact digest before/after, metadata
pins repeated, private atomic no-replace output, complete independent
native payload readback. Max output 2GiB.

`gptq-run-ids <source> <source SHA> <config> <tokenizer> <tokenizer config>
<derived.gguf> <derived SHA> <context> <steps> <IDs...>`: exact source
and full derived payload rechecked before explicit native CPU scalar
raw-ID graph, F32 KV, context<=128 and output<=16. No default Q8/BF16
admission policy widening. No template execution, HF NFC parity or
general quantized HF format support.

Hosted qualification verifies every original role and every output
decoded/copied element using independent NumPy, exact token/merge/type
metadata and template, six refusals, original source unchanged, then
compares three raw greedy cases with pinned llama.cpp b13368 on the same
derived model. Failed strict reference comparison remains held; no
semantic quality or speed claim. Source checks alone are not acceptance.
