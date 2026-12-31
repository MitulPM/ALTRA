# Exact IBM Granite 4.0 350M dense native CPU scope

Official author Apache-2.0, ungated
[IBM Granite 4.0 350M GGUF](https://huggingface.co/ibm-granite/granite-4.0-350m-GGUF)
revision `e9eb7109c8415b16669bb0a2207c151babc4d18a`, Q8_0 SHA
`9595dafb4ed15aa02512c8ea26188744192a6f09530eae0a2747bd3ada96cd36`,
378,138,016 bytes. Actual bounded header offset3,562,912 SHA
`a42a5b7c4fe8961fce3f8da7b4f177dfc2fb56dd7f564dd16da47958d60def62`.
254 actual roles (197 Q8_0,57 F32), exact tied head, vocab100352, eos/bos100257,
28 attention layers, emb1024/FF2048, 16 heads/KV4 each layer, head64,
rope10M, context32768. Author config is named GraniteMoeHybrid but **all
layers are attention and experts=0**. No active SSM, MoE, vision or adapter
tensor exists; no inferred hybrid support. Exact header includes inactive
SSM metadata and explicit rope-finetuned true.

Native graph extends actual dense decoder with input embedding scale12,
attention dot scale0.015625 (not standard 1/sqrt(64)), residual scale0.263
on both attention and FFN branches, and output logits factor1/4. These
follow [pinned llama.cpp Granite model graph](https://github.com/ggml-org/llama.cpp/blob/b13368/src/models/granite.cpp)
and exact IBM author metadata. Header identity, all role shapes/formats and
complete retained artifact digest are mandatory. Native existing raw-ID
`llama-run-ids` and `llama-score-ids` scope scalar, F32 K/V only; no
generic Granite support, tokenizer text, server or accelerator claim.

Hosted witness compares all final logits against independent NumPy graph
over actual GGML-dequantized weight payload and three fixed raw cases
against pinned b13368 same source. Strict quality hold if any mismatch.
Sparse header-only specimen has no publisher weights; native runtime
must reject it by full source digest. No unauthorized Google Gemma
downloads: official small Gemma models are manually gated, and official
Google-author 270M GGUF unavailable in inspected listing. This is a
separate feasible author-published architecture, not Gemma support.
