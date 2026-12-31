# Qwen3 exact Q8_0 raw CPU witness

Scope: experimental exact official artifact only; no broad model family, arbitrary quantization, tokenizer/chat, HTTP, GPU or sustained performance qualification.

## Provenance and graph intake

- Official [Qwen/Qwen3-0.6B-GGUF pinned revision](https://huggingface.co/Qwen/Qwen3-0.6B-GGUF/tree/23749fefcc72300e3a2ad315e1317431b06b590a) (Apache-2.0).
- Author Q8_0 artifact `Qwen3-0.6B-Q8_0.gguf`, 639,446,688 bytes; official LFS SHA-256 `9465e63a22add5354d9bb4b99e90117043c7124007664907259bd16d043bb031`. Direct download at exact revision, digest verified.
- Real header: qwen3, 310 tensors (197 Q8_0, 113 F32), 28 layers, residual width 1024, FFN width 3072, Q width 2048 (16×128), K/V width 1024 (8×128), context 40960, theta 1e6, epsilon ~1e-6, vocab 151936, EOS151645/BOS151643, GPT2/Qwen2 pretokenizer. Q/K RMSNorm each has 128 F32 learned entries shared across independently normalized heads; no Q/K/V projection biases; tied token embedding/output matrices.
- Pinned llama.cpp b13368 [graph reference](https://github.com/ggml-org/llama.cpp/blob/b13368/src/models/qwen3.cpp) confirms Q/K RMSNorm before RoPE, Q width independent of residual width, tied output fallback. ALTRA independently implements the restricted BLOOD graph, split-half RoPE, retained-mapping identity check, exact tensor roles and conservative fit. Nonmatching Qwen3 geometries rejected; ordinary Llama and Qwen2 remain strict.
- Isolated native source check passed, focused tests 7/7 passed (including exact-shape admission and independent per-head RMS arithmetic). Full model witness results follow.

## Actual observed execution

Full native CLI build passed; exact mapped source graph used context 128 with 29360128-byte state reservation and 50164736-byte workspace reservation.

Official llama.cpp b13368 CPU server, loopback/offline, one thread and slot, no GPU, F32 KV, flash attention disabled, requested context 128 (server rounded slot to 256), batch and microbatch 32, no context shifting/caching. Candidate: `llama-run-ids <model> 128 3 q8zen4 <IDs...>`. Greedy reference completions: temperature 0, top_k=0, top_p=1, min_p=0, repeat_penalty=1, seed=1. Reference tokenizer supplied raw IDs only; native tokenizer not used or asserted. Three prompts repeated twice, all reference responses had zero cached tokens and exact input lengths.

| Input raw IDs | Expected IDs | Native IDs | Result |
| --- | --- | --- | --- |
| 9707 | 1479 198 40 | 1479 198 40 | 2/2 exact |
| 785 6722 315 9625 374 | 12095 13 576 | 12095 13 576 | 2/2 exact |
| 16 488 220 16 284 | 220 17 11 | 220 17 11 | 2/2 exact |

The stable `generate --model <model> --sha256 <exact> --context 128 --threads 1 --mode q8zen4 --max-tokens 3 --ids 9707` path separately returned `1479 198 40` exit zero; wrong expected SHA returned exit 2 without output. A disposable same-sized sparse GGUF with genuine 16 MiB header but zeroed remaining weights failed actual digest admission with exit 1, zero output; removed immediately. Native `tokenize-model` refused Qwen3 (exit 2, zero output); no text or chat claim. Real Qwen2.5 regression: same compiled binary, official Qwen2.5 digest and raw `9707` yielded frozen `271 40 1079` exit 0.

No performance comparison: mismatched timing boundaries and comparator slot capacity. The integrated BLOOD binary independently repeated all three exact raw cases, plus Qwen2 raw and plain-chat regression; hosted qualification remains separate. No model weights tracked.
