# Explicit Llama scalar linear RoPE

The ordinary unscaled path is unchanged and still rejects scaled model metadata. Opt in explicitly to the separate generic dense Llama CPU scalar/F32 KV lane:

```sh
altra context-budget MODEL TRUSTED_DERIVED_SHA scalar CONTEXT PROMPT_COUNT MAX_OUTPUT linear:2
altra llama-rope-run MODEL TRUSTED_DERIVED_SHA linear:2 CONTEXT STEPS IDS...
altra llama-rope-score MODEL TRUSTED_DERIVED_SHA linear:2 CONTEXT 1,3,129 IDS...
```

Only `linear:2` and `linear:4` are supported here. The GGUF must explicitly declare the matching `llama.rope.scaling.type=linear`, finite exact matching `llama.rope.scaling.factor`, and positive `llama.rope.scaling.original_context_length`; its declared `llama.context_length` must equal the original window times the factor. All ordinary graph tensor, shape, adapter and unknown architecture metadata checks remain active. The caller supplies the trusted exact artifact SHA-256. No scale is inferred from a file name, silently applied to an unscaled model, or substituted for YARN/other unsupported policy. Unsupported requests refuse before opening a model path. Other CPU numerical modes, compressed KV, Qwen and recurrent paths are not enabled for this explicit lane.

The native interleaved scalar rotary operation computes angle from the fractional position `position / factor` and the original frequency base; original unscaled RoPE and existing Qwen split-half arithmetic are untouched. State identity includes the effective RoPE factor in addition to the exact artifact digest; a conflicting cached-state policy is refused before any KV commit. Typed KV mode is not silently enabled for scaled artifacts.

Context budgeting uses the actual declared scaled window and the independently enforced engine cap, with page-rounded F32 K/V, scratch, weights and headroom plus the observed host-memory upper bound. Explicit prompt+output must fit requested context. No implicit truncation, context reset, beyond-declared extrapolation, swap-as-RAM, mapping during budget inspection or quality claim. Scoring emits exact selected full FP32 logits and hashes, sorted one-based processed-token positions, and generation emits actual greedy token IDs.

The native witness makes one disposable metadata-derived TinyStories artifact at a time. All original packed tensor bytes remain exactly unchanged; the added scaling metadata is **not publisher-supplied**. An independent NumPy full graph evaluates actual positions before and beyond the original context, including fractional position angles, full logits and greedy outputs. This qualifies the explicit arithmetic and budget path only; it does not establish semantic retrieval, instruction-following or long-context quality on a publisher-trained scaled model.
