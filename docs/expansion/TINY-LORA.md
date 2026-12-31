# Exact TinyStories output-head LoRA runtime

Explicit owner manifest, exact pinned TinyStories Q8 base SHA `2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6`. A local F32 safetensors adapter (max 2 MiB) must have precisely these two tensors: `output.lora_A.weight` [rank,288] and `output.lora_B.weight` [32000,rank], plus the exact five string metadata fields `schema=altra-lora-v1`, `base_sha256`, `target=output.weight`, `rank` (1–4), `alpha` (1–16). No unspecified file format, adapter target, dtype or base substitution. Values finite and bounded ±16.

```json
{"schema":1,"requests":[
  {"input_ids":[1,263],"adapter":{"path":"/owner/exact.safetensors","sha256":"<trusted-64-hex>","scale_bp":10000}},
  {"input_ids":[1,263,931],"adapter":{"path":"/owner/exact.safetensors","sha256":"<same-trusted-64-hex>","scale_bp":10000}},
  {"input_ids":[1,263,931],"adapter":null}
]}
```

```sh
altra tiny-lora-run /exact/stories15M-q8_0.gguf 2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6 /owner/request.json <request-SHA>
```

Each request explicitly chooses adapter/hash and scale 0–20000 basis points or null (remove); one to six requests, each one to eight raw token IDs. Every source adapter is authenticated from a no-follow immutable bounded byte snapshot before base load; exact base admission and final identity check retained. Actual scalar native graph final hidden activation drives `logits' = logits + (alpha/rank)*(scale_bp/10000)* B(Ax)`, F64 low-rank accumulation, one F32 publication. Exact full next-token logits and greedy ID result; no materialized dense merge, base modification, automatic adapter discovery or training.

Within one explicit owner manifest execution, same adapter identity and scale with strict prompt-prefix extension reuses actual existing KV state. Any adapter or scale change, removal, non-extension or restart resets/replays from token position zero. State epoch and reused token count are measured. Persistent cache is disabled. No output until all requests execute and verify, bounded 2 MiB response. No broad PEFT import, arbitrary model/target or parameter combination, HTTP endpoint, multi-adapter composition, control-vector or trained semantic quality claim. This narrow exact output-head profile is useful for proving native LoRA and safe lifecycle without pretending broad architecture support.

Independent `tests/verify_tiny_lora.py` uses actual pinned base and two disposable deterministic adapter payloads, independent NumPy B(Ax) on ordinary native base logits/activations, all 192,000 coordinates, scale/zero-scale, switch/remove, genuine prefix reuse and reset, restart and refusal checks. No model assets distributed.

## Explicit local conversion and merged export

The exact bounded PEFT-style source uses safetensors F32 `base_model.model.lm_head.lora_A.weight` [rank,288] and B [32000,rank], metadata `format=pt`, and a separately owner-pinned JSON declaration (not an inferred arbitrary PEFT model/config):

```json
{"schema":1,"peft_type":"LORA","task_type":"CAUSAL_LM","base_sha256":"2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6","target_modules":["lm_head"],"r":2,"lora_alpha":2,"bias":"none","fan_in_fan_out":false,"use_rslora":false,"use_dora":false,"adapter_license":"MIT"}
```

```sh
altra tiny-lora-convert /owner/peft.safetensors <source-SHA> /owner/config.json <config-SHA> /owner/new.safetensors 2097152
altra tiny-lora-merge /exact/stories15M-q8_0.gguf <base-SHA> /owner/new.safetensors <adapter-SHA> 7500 MIT /owner/new.gguf 100663296 allow-local-derivative
altra generate --model /owner/new.gguf --sha256 <merged-SHA> --mode scalar --max-tokens 1 --ids 1 263
```

Conversion preserves A/B F32 bytes and adds exact source/config/base digests and owner-declared adapter license (MIT, Apache-2.0, BSD-2/3-Clause, CC0-1.0 only). No arbitrary PEFT import, pickle, inference of rank/target/base, or license grant. Merge dequantizes only the exact Q8_0 output head, applies `W' = W + alpha/rank * scale * BA` into F32, preserves all other tensor bytes and metadata excluding stale global file-type hint, and embeds base/adapter digests, scale, explicit license status and merge method. Separate F32 rounding/reduction means online and merged logits need numerical comparison, not bit-exact equality. Both source and output are private local artifacts: the [original TinyLlamas author repository](https://huggingface.co/karpathy/tinyllamas) declares MIT, [the exact GGUF wrapper](https://huggingface.co/ggml-org/tiny-llamas/blob/main/stories15M-q8_0.gguf) does not independently declare its license. The owner must verify rights before redistribution; this command requires explicit local-derivative acknowledgement and does not grant redistribution rights.

Both operations preserve originals, validate exact newly written bytes/digest, recheck all inputs, use private no-follow atomic no-replace publication, sync and cleanup, bounded output and disk reserve, deterministic artifacts. `tests/verify_tiny_lora_export.py` independently checks both converted payloads, all 9,216,000 merged F32 values, 56 unchanged tensor extents, two actual prompt logits against runtime LoRA and independent matrix arithmetic, ordinary native greedy generation, repeated output digest and refusal boundaries. No trained LoRA, broad compatibility or semantic-quality claim.
