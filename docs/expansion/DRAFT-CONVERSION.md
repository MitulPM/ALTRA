# Exact scoped native derived draft conversion

```sh
altra tiny-draft-convert /exact/stories15M-q8_0.gguf 2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6 /private/new.draft.gguf
altra tiny-draft-verify /exact/stories15M-q8_0.gguf <target-SHA> /private/new.draft.gguf <draft-SHA> 128 8 4 0 cpu 1 f32 q4k-converted-ffn-down 1073741824 refuse 1 9038 2501
```

Actual exact pinned Tiny Q8 model conversion to a smaller mixed Q4_K draft: precisely all six FFN-down matrix roles (width768), remaining 51 tensor payloads and all tokenizer/architecture metadata unchanged. Native verified no-replace requantizer removes obsolete global file-type hint, records original SHA and target type, and publishes a new artifact only; no source mutation or hidden conversion. This is a derived quantized variant, not a separately trained smaller architecture.

The explicit `q4k-converted-ffn-down` separate draft mode adds no compatibility to the old policies. It compares exact raw metadata and dimensions, validates all six changed tensor codes/lengths and unchanged role type/length, exact tokenizer metadata, independently recomputes each selected row from retained authentic target bytes, and compares all unchanged payload bytes before any draft proposal. A self-consistent but altered owner digest is insufficient to counterfeit conversion. Target and draft still have independently pinned mapped identities and joint resource admission; exact target verifier governs commits. Existing exact-header and tokenizer-exact descriptive policies are unchanged.

Independent `tests/verify_draft_conversion.py` validates all 1728 converted rows (5184 Q4_K blocks) against pinned external GGML reference, actual draft-generated proposals against ordinary native draft generation, target-verifier canonical outputs, repeat artifact digest and malformed/altered payload and tokenizer refusal. No speed, semantic quality, arbitrary draft architecture, external speculative provider, or multimodal auxiliary conversion claim. This advances C05-R4; full multimodal auxiliary conversion remains held.
