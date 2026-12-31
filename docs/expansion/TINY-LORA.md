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
