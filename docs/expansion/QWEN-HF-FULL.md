# Exact publisher Qwen HF full conversion (experimental, actual hosted gate required)

Native BLOOD opt-in conversion targets only Qwen/Qwen2.5-0.5B-Instruct
at revision `7ae557604adf67be50417f59c2c2f167def9a775`, Apache-2.0.
The author LFS pointer identifies the 988,097,824-byte BF16 weights as
SHA-256 `fdf756fa7fcbe7404d5c60e26bff1a0c8b8aa1f72ced49e7dd0210fe288fb7fe`.
All four local source files must match the fixed author pins and owner
manifest, without symlinks or unlisted files; no pickle or remote code.

`convert-qwen-hf-full <bundle> <manifest> <manifest SHA> <new.gguf> <input budget bytes> <output budget bytes>`
requires an absolute bundle directory containing config.json, tokenizer.json,
tokenizer_config.json and model.safetensors; the separate owner manifest
identifies schema 1, exact file names, sizes and digests. This exact
single-file exception does not change generic indexed imports. Output is
a private native new file, no overwriting, source verified before/after,
with all 290 roles, preserving 169 BF16 matrices and losslessly widening
121 vector roles to FP32. Embedding/output is genuinely tied; no duplicate
or invented tensor. GGUF token arrays are native-validated, HF template
stored verbatim, not executed. HF NFC normalization equivalence is not claimed.

`qwen-hf-run-ids <bundle> <manifest> <manifest SHA> <derived.gguf> <derived SHA> <context> <steps> <IDs...>`
rechecks the source and every derived role and expected output SHA, then
uses the native retained map and exact tied BF16 scalar graph, F32 KV
only, context <=128, output<=16. No existing default official Q8 model
policy is widened. This is an explicit experimental raw-ID profile.
No broader model family, FIM, arbitrary HF import, quantized HF (AWQ,
GPTQ, bitsandbytes, FP8), GPU, full tokenizer normalization, template
runtime, or quantified speed is claimed.

The dedicated hosted qualification downloads only official immutable
source files and pinned llama.cpp b13368. The independent Python witness
checks every source payload byte and converted logical role, metadata
arrays, eight refusals, unchanged source, and precise raw greedy IDs in
three fixed cases against the same derived BF16 artifact. Actual
comparison failure is held, not silently treated as passed; no source
weights are uploaded. Local disk cannot hold the 988 MB source plus
derived artifact; source-level check does not establish actual inference.
