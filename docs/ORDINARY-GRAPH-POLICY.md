# Ordinary typed generation policies

The ordinary generator accepts independent K and V storage precision flags
`--k-precision f32|f16|bf16`, `--v-precision f32|f16|bf16` and
`--rope original|linear:2|linear:4`. F32/F32 and original remain defaults.
Use exact `--sha256` for any alternate policy. Non-F32 K/V is only admitted for
pinned Tiny scalar, one worker, context <=128 and output
<=16. The ordinary route reuses the same native graph and state implementation
as the previously qualified diagnostic command. Qwen2 reduced-precision remains diagnostic-only due to observed quality divergence; ordinary Qwen2 F32 remains unchanged. No combined lower precision
and linear RoPE, no automatic host fallback or silent lowering.

Explicit linear RoPE requires caller-pinned derived generic Llama metadata,
matching declared factor and original/scaled context, scalar one worker, F32
K/V, raw token IDs. No inferred scaling, quality or extrapolation beyond
declared engine/model context. Ordinary text input/output is refused for
linear RoPE. Independent graph and dtype constraints remain authoritative.

Plaintext profiles, explicit environment selection and SDK arguments use the
same fields. Optional env keys `ALTRA_GENERATE_K_PRECISION`,
`ALTRA_GENERATE_V_PRECISION`, `ALTRA_GENERATE_ROPE` require first-position
`--env`; defaults never change without opt-in. Existing profile revisions
remain byte-stable when these optional fields are absent. HTTP and previously
approved plan/preset receipts remain narrower; requests must not silently
alter their bound policy. Ordinary dry-run refuses alternate policies and
points to existing context-budget/typed diagnostics.

Successful generation prints actual `ALTRA feature-state` and alternate route
`ALTRA policy-storage` receipts (K/V dtype, factor, page payload bytes, actual
batch size one for prefill and decode, and conservative F32 workspace reserve).
There is no claim of RSS savings, broad numerical quality, arbitrary batch
size, flash attention, context shifting, GPU or cross-platform qualification.
