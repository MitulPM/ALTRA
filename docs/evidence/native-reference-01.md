# Evidence — first native reference build

This is an intermediate engineering checkpoint, not a product release, laptop qualification or accepted end-to-end roadmap.

## Provenance

- BLOOD 0.0.28 (#de7e0ab5), official archive checksum verified; Clang 19.1.7. Native Linux x86-64 cloud CPU, AMD EPYC 9V74, 9 observed logical CPUs; no qualified GPU visible.
- [TinyStories test fixture](https://huggingface.co/ggml-org/tiny-llamas/blob/main/stories15M-q8_0.gguf) from llama.cpp's GGUF test suite; original training model [karpathy/tinyllamas](https://huggingface.co/karpathy/tinyllamas) MIT. Local file SHA-256 `2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6`. Not a practical assistant model. Distributed weights are excluded.
- Comparator official llama.cpp b13368 (7b923e60a) Linux CPU release, archive SHA-256 `20bc773e5520fd593df1cd7f51d9845f4b7e565296fbda940db739727358ba83`. Local-only server, CPU, one sequence, one CPU thread, 128 context, temperature 0, raw token prompts, prompt cache disabled.

## Native gate

- `blood check`: pass.
- `blood test --engine native`: 57/57 native tests passed, including GGUF malformed/extent cases, kernel numerical oracles, memory-policy ownership, model math, host metadata and CLI fixtures.
- `blood build`: native executable generated and invoked for real GGUF inspection, host profile, text/token-ID generation. `inspect /dev/null` and out-of-range token ID rejected with exit 2.
- Lint is not yet clean for the integrated package: public advanced building blocks are tested but not wired into the ordinary CLI. Earlier integrated check recorded 31 unwired-export findings; resolve through actual integrations, not suppression.
- This does not establish GPU capability or an accepted complete S-spec.

## Genuine generation

Prompt: `Once upon a time,`; 24 greedy generated tokens from the actual mapped Q8_0 test artifact:

> there was a little girl named Lily. She loved to play outside in the sunshine. One day, she

Five text-tokenization fixtures (ASCII, punctuation, spacing, café and emoji byte fallback) matched the comparator IDs exactly. Greedy token-ID math matches the independent NumPy F32-dequantization reference for all three eight-token prompts, in both scalar and optional Q8 SIMD paths:

| Prompt IDs | Reference and ALTRA output IDs |
|---|---|
| 1 | 9038 2501 263 931 29892 727 471 263 |
| 1 9038 2501 | 263 931 29892 727 471 263 2217 7826 |
| 1 306 1724 | 471 278 8760 29889 739 471 263 1407 |

llama.cpp matched the first two cases. On the third, the comparator preferred token 14610 where the independent F32 oracle selects 278 (logit margin about 0.027). Different quantized arithmetic is a plausible cause, **not yet isolated**; this is not strict universal parity. The NumPy oracle is in [tests/reference_stories_oracle.py](../../tests/reference_stories_oracle.py) and is external validation only; the engine is BLOOD.

## Performance scope

Native opt-in Q8 SIMD, no activation requantization; 2048×2048 synthetic kernel measured 7 samples in each of two independent calls: median speedups 6.20× and 6.74× over this project's scalar Q8 path. These are not LLM engine or cross-engine results.

Five paired scalar/fast real reference process runs, same model/BOS prompt, generation budget 32, same cloud CPU; includes process startup, mapping and model validation:

| Pair | Scalar ms | SIMD ms |
|---:|---:|---:|
| 1 | 997.2 | 409.3 |
| 2 | 1358.0 | 532.8 |
| 3 | 1211.7 | 528.3 |
| 4 | 663.2 | 416.2 |
| 5 | 565.5 | 505.3 |

Median 997.2 ms vs 505.3 ms (1.97×), identical greedy sequence. Background work and model download were running; large variance, provisional evidence, not a certified comparison. No claim against S-tier engines. Need isolated warm and cold repeats, logits, full model benchmarks and actual laptop GPU qualification.

## Acceptance ledger

Partial only; no parent specification closed. Genuine GPU and hybrid execution require actual supported hardware. LFM2.5-2.6B Q8_0 is a separate official model target and requires its own architecture/tokenizer/quality evidence. No engine distribution release.
