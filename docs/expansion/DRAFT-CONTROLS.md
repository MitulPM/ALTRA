# Bounded ordinary separate-draft control (C28-R2 partial)

The ordinary exact Tiny scalar raw-ID `generate --spec-type separate` route
accepts `--draft-context 1..128`, `--draft-threads 1`, and an explicit
`--draft-quant q8-tokenizer-exact|q8-header-exact|q4k-converted-ffn-down`.
The default context is the requested target context; the target's existing
128-slot state is unchanged. No larger draft context is admitted.

The independent F32 draft allocation uses its actual requested capacity
(6 layers × capacity × 288 dimensions × 2 K/V arrays × 4 bytes), and the
temporary proposal copy reserves exactly the same size. Actual draft state
shape and both reservations are reported after admission; one byte under
the calculated joint budget is refused before mapping. Bounded attention
addresses layers by real capacity, not a fixed 128-slot stride. The
converted Q4_K profile requires exact model/header/tokenizer identities and
full selected/preserved payload verification; it never automatically
converts or silently accepts another quantization. The target remains
authoritative and no draft proposal is committed without target verification.

The independent native test exercises an explicit derived model in the
ordinary route, compares each proposal to standalone native draft inference
and every commit to ordinary target generation, compares full versus
minimum fitting allocated context, exact-cap replay, and invalid controls.
Physical GPU placement and alternate draft KV precision/worker concurrency
or MTP remain unsupported; no speed claim or trained draft quality claim.
