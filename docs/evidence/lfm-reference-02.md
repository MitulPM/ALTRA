# Evidence — official LFM2.5-2.6B reference execution

Development checkpoint, not a release or complete acceptance.

## Pinned local model

[LiquidAI/LFM2.5-2.6B-GGUF official checkpoint](https://huggingface.co/LiquidAI/LFM2.5-2.6B-GGUF), revision `e7caca5d835a3901a8e0d63e94009429bafafdfc`, file `LFM2.5-2.6B-Q8_0.gguf`, 2,874,779,648 bytes. Downloaded directly from the author’s pinned revision and verified the published SHA-256:

```
1e22128dfa128bdfb684da167e74e072d0a056baa7d06d9f280291e2839b0fc9
```

LFM Open License 1.0 applies to model weights independently of ALTRA's Apache-2.0 license. The file is not distributed with ALTRA.

## Real output

Native BLOOD binary `altra-v0-reference2` runs the read-only mapped official checkpoint on one cloud CPU, with bounded 128-position context and optional native Q8 SIMD. Header inspection: GGUF v3, 266 tensor descriptors, 36 metadata entries. Actual dense LFM2 architecture uses causal convolution layers, grouped-query attention, native position encoding, FFN and tied output embedding.

Against the official llama.cpp b13368 CPU backend, `temperature=0`, cache disabled, fixed raw tokens, 128 context, 1 thread, no GPU:

| Prompt IDs | llama.cpp | ALTRA fast |
|---|---|---|
| 124894 | 124894, 72, 585 | 124894, 72, 585 |
| 124894, 35808 (raw Hello) | 585, 1278, 1278 | 585, 1278, 1278 |

Both three-token continuations matched. Literal ASCII tokenizer matched llama.cpp b13368 on 24/24 combinations in the isolated tokenizer witness (12 prompts with BOS on/off). Integrated CLI tokenization of `Hello` gives 124894, 35808, and generation produces raw continuation `200 years years`. Raw text is not a chat-template/instruction evaluation. Unicode LFM pretokenization and chat template are unsupported.

LFM comparisons above are limited proof of genuine computation, **not full model-wide equality**. ALTRA was materially slower than llama.cpp in these early runs (ALTRA full-process wall times 5.69 s and 9.06 s for 3 output tokens, inclusive of mapping/load and prompt, versus comparator's server-side prompt plus generation timing around 0.77 s and 1.42 s). Different timing boundaries preclude a precise speedup ratio. Report this disadvantage plainly; optimize only after apples-to-apples trials.

## Native build

- BLOOD check: pass; native test suite 67/67; `blood build` pass (binary 457,064 bytes; required runtime/driver dependencies not included).
- Combined lint: 33 unwired-export findings; no clean integration-lint claim. Pure policy and speculative/math primitives remain partially wired.
- Native model inspection and true CPU generation demonstrated for TinyStories and this one LFM checkpoint. No GPU device in cloud, no GPU proof, no hybrid/complete caching, no 18-spec full acceptance.
