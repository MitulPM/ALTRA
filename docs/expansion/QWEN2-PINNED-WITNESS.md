# Qwen2.5 exact Q8_0 raw CPU witness

Scope: experimental, exact official artifact only. No broad Qwen2/Qwen2.5 model, quantization, text tokenizer/chat, server, GPU, sustained performance or hardware qualification claim.

## Provenance

- Official artifact: [Qwen/Qwen2.5-0.5B-Instruct-GGUF at pinned revision](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/tree/9217f5db79a29953eb74d5343926648285ec7e67)
- File: `qwen2.5-0.5b-instruct-q8_0.gguf`; bytes: 675710816; LFS SHA-256 from official metadata: `ca59ca7f13d0e15a8cfa77bd17e65d24f6844b554a7b6c12e07a5f89ff76844e`. Downloaded direct from pinned official endpoint and verified SHA.
- Header: arch qwen2, 291 tensors (170 Q8_0, 121 F32), 24 layers, 896 model width, 4864 FFN width, 14 query and 2 KV heads, head/RoPE width64, 32768 metadata context, theta 1000000, epsilon ~1e-6, vocabulary 151936, EOS151645, BOS151643, separate output matrix. F32 Q/K/V bias per layer; qwen2 GPT2 pretokenizer.
- Reference code checked: pinned llama.cpp [Qwen2 graph](https://github.com/ggml-org/llama.cpp/blob/b13368/src/models/qwen2.cpp) and [RoPE type dispatch](https://github.com/ggml-org/llama.cpp/blob/b13368/src/llama-model.cpp). Native BLOOD extends existing strict dense GQA graph for pre-RoPE Q/K bias, V bias, split-half rotary layout and exact model digest.

## Actual observed execution

BLOOD v0.0.28 source check passed; built native binary; exact metadata+map hash probe succeeded with state reservation 3145728 bytes and workspace reservation 23950336 bytes for context 128. Focused native suite (existing dense graph tests plus new rotary/bias test) passed 6/6.

Official llama.cpp b13368 CPU server, loopback, offline, one thread, no GPU, one slot, F32 KV, flash attention disabled, requested context 128 (server rounded its slot to 256), batch and microbatch 32, no context shifting/caching. Candidate: `llama-run-ids <model> 128 3 q8zen4 <IDs...>`. Greedy reference completions: temperature 0, top_k=0, top_p=1, min_p=0, repeat_penalty=1, seed=1; token IDs supplied directly to both, no prompt cache. Reference tokenizer used only to obtain raw IDs. Three prompts each repeated twice, exact token sequence 6/6, all reference responses showed cache_n=0 and correct prompt_n:

| Raw prompt IDs | Expected output IDs | Native output IDs | Result |
| --- | --- | --- | --- |
| 9707 | 271 40 1079 | 271 40 1079 | 2/2 |
| 785 6722 315 9625 374 | 12095 13 1084 | 12095 13 1084 | 2/2 |
| 16 488 220 16 284 | 220 17 198 | 220 17 198 | 2/2 |

Separately observed stable `generate --model <model> --sha256 <exact> --context 128 --threads 1 --mode q8zen4 --max-tokens 3 --ids 9707` output `271 40 1079`, exit 0. Deliberately wrong expected SHA (64 zeros) returned exit 2 without output. A disposable sparse same-sized file with the genuine 16 MiB header, but zeroed remaining weights, was rejected by the retained mapping digest gate: exit 1, no output; temporary file removed. `tokenize-model <model> Hello` returned exit 2 without output, as intended. Source not yet promoted through independent integrated CI. No timings compared as competitive performance, since context slot capacity differed and run boundaries were not matched. No weights checked into repo.
